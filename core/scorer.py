"""
Composite scoring engine.
Converts raw signals → 0-100 score + alert classification.
"""

from utils.helpers import clamp, safe_divide
from utils.logger import setup_logger

log = setup_logger("scorer")


def _scale(value, low, mid, high):
    """Map a raw value to 0-100 using three thresholds."""
    if value <= 0:
        return 0
    if value <= low:
        return clamp(value / low * 30)
    if value <= mid:
        return clamp(30 + (value - low) / max(mid - low, 1e-9) * 35)
    if value <= high:
        return clamp(65 + (value - mid) / max(high - mid, 1e-9) * 35)
    return 100


class Scorer:
    """Produces composite score + alert level from signals dict."""

    # Weights must sum to ~0.90 (remaining 0.10 from interaction bonuses)
    WEIGHTS = {
        "oi": 0.15,
        "funding": 0.15,
        "liquidation": 0.13,
        "ls_ratio": 0.05,
        "fv_div": 0.05,
        "cevd": 0.10,
        "adi": 0.10,
        "vci": 0.07,
        "vpd": 0.07,
    }

    def score(self, signals: dict) -> dict:
        s = {}

        # ── A: Futures ──────────────────────────────────────
        oi_sc = _scale(abs(signals.get("oi_change_72h", 0)), 0.10, 0.25, 0.50)
        if signals.get("oi_price_divergence", 0) > 5:
            oi_sc = clamp(oi_sc * 1.4)
        if signals.get("oi_ratchet"):
            oi_sc = clamp(oi_sc + 20)
        s["oi"] = oi_sc

        fund_sc = 0
        if signals.get("funding_is_negative"):
            fund_sc = _scale(signals.get("funding_severity", 0), 0.0001, 0.0003, 0.0008)
        if signals.get("funding_flip"):
            fund_sc = max(fund_sc, 75)
        if signals.get("consecutive_neg", 0) >= 6:
            fund_sc = clamp(fund_sc + 15)
        s["funding"] = fund_sc

        s["liquidation"] = _scale(signals.get("liq_leverage_ratio", 0), 2.0, 5.0, 8.0)

        ls_sc = 0
        if signals.get("shorts_dominant"):
            ls_sc = _scale(signals.get("ls_signal", 0), 0.1, 0.3, 0.5)
        s["ls_ratio"] = ls_sc

        s["fv_div"] = _scale(signals.get("fv_ratio", 1), 1.5, 3.0, 5.0)

        # ── B: Spot ─────────────────────────────────────────
        s["cevd"] = _scale(signals.get("cevd_skew", 0), 1.5, 2.5, 4.0)
        s["adi"] = _scale(signals.get("adi_2pct", 1), 1.3, 2.0, 3.0)

        vci = signals.get("vci", 50)
        s["vci"] = _scale(max(50 - vci, 0), 10, 25, 40)

        vol_r = signals.get("vol_vs_avg", 1)
        p_ch = abs(signals.get("price_ch_72h", 0))
        vpd_sc = 0
        if vol_r > 1.5 and p_ch < 0.05:
            vpd_sc = _scale(vol_r, 1.5, 2.5, 4.0)
        s["vpd"] = vpd_sc

        # ── Weighted composite ──────────────────────────────
        composite = sum(s.get(k, 0) * self.WEIGHTS.get(k, 0) for k in self.WEIGHTS)

        # ── Interaction bonuses ─────────────────────────────
        if (signals.get("oi_change_72h", 0) > 0.15
                and signals.get("funding_is_negative")
                and signals.get("vci", 50) < 30):
            composite *= 1.25

        if (signals.get("liq_leverage_ratio", 0) > 4
                and signals.get("funding_is_negative")
                and signals.get("shorts_dominant")):
            composite *= 1.30

        if (signals.get("oi_ratchet")
                and signals.get("vol_vs_avg", 1) > 1.5
                and abs(signals.get("price_ch_72h", 0)) < 0.05):
            composite *= 1.20

        # ── Penalty ─────────────────────────────────────────
        if signals.get("already_extended"):
            composite *= 0.60

        composite = clamp(composite)

        # ── Classify ────────────────────────────────────────
        if composite >= 78:
            level = "CRITICAL"
        elif composite >= 62:
            level = "HIGH_ALERT"
        elif composite >= 48:
            level = "WATCHLIST"
        elif composite >= 33:
            level = "MONITOR"
        else:
            level = "NO_SIGNAL"

        top = sorted(s.items(), key=lambda x: x[1], reverse=True)[:3]

        # Risk flags
        flags = []
        if signals.get("already_extended"):
            flags.append("EXTENDED: up >15% in 7d")
        if (signals.get("oi_total") or 0) < 500_000:
            flags.append("LOW OI: <$500K total")
        if (signals.get("total_spot_vol") or 0) < 300_000:
            flags.append("LOW VOL: spot <$300K")
        if signals.get("price_ch_24h", 0) < -0.05:
            flags.append(f"DROP: {signals['price_ch_24h']:.1%} 24h")

        return {
            "composite": round(composite, 1),
            "level": level,
            "sub_scores": {k: round(v, 1) for k, v in s.items()},
            "top_signals": [(n, round(v, 1)) for n, v in top],
            "risk_flags": flags,
        }