"""
Signal computation engine.
Converts raw exchange data into actionable signals.
"""

import numpy as np
from utils.helpers import safe_divide
from utils.logger import setup_logger

log = setup_logger("signals")


class SignalEngine:
    """Computes all detection signals from a snapshot + historical data."""

    def __init__(self, db):
        self.db = db

    def compute(self, symbol, snapshot):
        """Compute every signal. Returns flat dict of signal values."""
        signals = {"symbol": symbol}
        signals.update(self._oi_signals(symbol, snapshot))
        signals.update(self._funding_signals(symbol, snapshot))
        signals.update(self._ls_signals(snapshot))
        signals.update(self._liquidation_signals(snapshot))
        signals.update(self._volume_signals(symbol, snapshot))
        signals.update(self._depth_signals(snapshot))
        signals.update(self._volatility_signals(symbol))
        signals.update(self._price_signals(symbol, snapshot))
        return signals

    # ── A1: Open Interest ───────────────────────────────────
    def _oi_signals(self, symbol, snap):
        oi_now = sum(snap.get("oi", {}).values()) or 0
        oi_24h = self.db.get_oi_aggregate(symbol, hours_ago=24)
        oi_72h = self.db.get_oi_aggregate(symbol, hours_ago=72)
        oi_7d = self.db.get_oi_aggregate(symbol, hours_ago=168)

        price_now = np.mean(list(snap.get("price", {}).values())) if snap.get("price") else 0
        price_72h = self.db.get_price_at(symbol, hours_ago=72) or price_now or 1

        ch_24 = safe_divide(oi_now - (oi_24h or oi_now), oi_24h)
        ch_72 = safe_divide(oi_now - (oi_72h or oi_now), oi_72h)
        ch_7d = safe_divide(oi_now - (oi_7d or oi_now), oi_7d)

        price_ch_72 = abs(safe_divide(price_now - price_72h, price_72h))
        oi_price_div = safe_divide(abs(ch_72), price_ch_72 + 0.001)

        # Ratchet detection
        series = self.db.get_oi_series(symbol, days=7)
        ratchet = False
        ratchet_str = 0
        if len(series) >= 4:
            ratchet = all(series[i] >= series[max(0, i - 2)] * 0.97 for i in range(2, len(series)))
            if ratchet and series[0] > 0:
                ratchet_str = safe_divide(series[-1] - series[0], series[0])

        # Concentration
        oi_vals = list(snap.get("oi", {}).values())
        concentration = safe_divide(max(oi_vals, default=0), np.mean(oi_vals) if oi_vals else 1)

        return {
            "oi_total": oi_now,
            "oi_change_24h": ch_24,
            "oi_change_72h": ch_72,
            "oi_change_7d": ch_7d,
            "oi_price_divergence": oi_price_div,
            "oi_ratchet": ratchet,
            "oi_ratchet_strength": ratchet_str,
            "oi_concentration": concentration,
        }

    # ── A2: Funding Rate ───────────────────────────────────
    def _funding_signals(self, symbol, snap):
        vals = list(snap.get("funding", {}).values())
        if not vals:
            return {
                "funding_avg": 0, "funding_is_negative": False,
                "funding_severity": 0, "funding_flip": False,
                "funding_divergence": 0, "consecutive_neg": 0,
            }

        avg = float(np.mean(vals))
        hist = self.db.get_funding_history(symbol, hours=72)

        flip = False
        consec = 0
        if len(hist) >= 3:
            older = np.mean(hist[:-1])
            flip = hist[-1] > 0 and older < -0.0001
            for v in reversed(hist):
                if v < 0:
                    consec += 1
                else:
                    break

        return {
            "funding_avg": avg,
            "funding_is_negative": avg < -0.0001,
            "funding_severity": abs(min(avg, 0)),
            "funding_flip": flip,
            "funding_divergence": max(vals) - min(vals) if len(vals) > 1 else 0,
            "consecutive_neg": consec,
        }

    # ── A3: Long/Short Ratio ───────────────────────────────
    def _ls_signals(self, snap):
        ls = list(snap.get("ls_ratio", {}).values())
        if not ls:
            return {"ls_ratio": 1.0, "ls_signal": 0, "shorts_dominant": False}
        avg_ls = float(np.mean(ls))
        return {
            "ls_ratio": avg_ls,
            "ls_signal": max(0, 1.0 / avg_ls - 1) if avg_ls > 0 else 0,
            "shorts_dominant": avg_ls < 0.85,
        }

    # ── A4: Liquidation estimates ───────────────────────────
    def _liquidation_signals(self, snap):
        oi_total = sum(snap.get("oi", {}).values()) or 0
        funding = list(snap.get("funding", {}).values())
        avg_f = float(np.mean(funding)) if funding else 0

        if avg_f < -0.0003:
            short_pct = 0.65
        elif avg_f < -0.0001:
            short_pct = 0.58
        elif avg_f < 0:
            short_pct = 0.52
        else:
            short_pct = 0.45

        short_oi = oi_total * short_pct

        # Estimate short liquidation $ within 15% above price
        leverage_dist = {5: 0.10, 10: 0.25, 20: 0.30, 25: 0.15, 50: 0.12, 100: 0.08}
        liq_15 = sum(
            short_oi * w for lev, w in leverage_dist.items() if 0.80 / lev <= 0.15
        )

        # Total ask resistance within ~15%
        ask_total = 0
        for bk in list(snap.get("depth_futures", {}).values()) + list(snap.get("depth_spot", {}).values()):
            ask_total += bk.get("ask_depth_5pct", 0) * 3  # rough 5%→15%

        llr = safe_divide(liq_15, ask_total)

        return {
            "liq_leverage_ratio": llr,
            "est_short_liq_15pct": liq_15,
            "total_ask_resist_15pct": ask_total,
            "short_oi_est": short_oi,
        }

    # ── B1: Volume ──────────────────────────────────────────
    def _volume_signals(self, symbol, snap):
        spot_v = snap.get("volume_spot", {})
        fut_v = snap.get("volume_futures", {})

        total_spot = sum(spot_v.values())
        total_fut = sum(fut_v.values())

        vol_avg = self.db.get_volume_avg(symbol, days=20) or 1

        # CEVD
        cevd_ratios = []
        for ex, v in spot_v.items():
            ex_avg = self.db.get_exchange_volume_avg(symbol, f"{ex}_spot", days=20) or 1
            cevd_ratios.append(safe_divide(v, ex_avg))

        mx = max(cevd_ratios, default=0)
        mn = float(np.mean(cevd_ratios)) if cevd_ratios else 1

        return {
            "total_spot_vol": total_spot,
            "total_fut_vol": total_fut,
            "fv_ratio": safe_divide(total_fut, total_spot),
            "vol_vs_avg": safe_divide(total_spot, vol_avg),
            "cevd_max": mx,
            "cevd_mean": mn,
            "cevd_skew": safe_divide(mx, mn) if mn > 0.01 else 0,
        }

    # ── B2: Order Book Depth ────────────────────────────────
    def _depth_signals(self, snap):
        b2 = a2 = b5 = a5 = 0
        for bk in list(snap.get("depth_spot", {}).values()) + list(snap.get("depth_futures", {}).values()):
            b2 += bk.get("bid_depth_2pct", 0)
            a2 += bk.get("ask_depth_2pct", 0)
            b5 += bk.get("bid_depth_5pct", 0)
            a5 += bk.get("ask_depth_5pct", 0)
        return {
            "adi_2pct": safe_divide(b2, a2, default=1),
            "adi_5pct": safe_divide(b5, a5, default=1),
            "total_bid_depth": b2,
            "total_ask_depth": a2,
        }

    # ── B3: Volatility compression ──────────────────────────
    def _volatility_signals(self, symbol):
        prices = []
        for h in range(0, 168, 4):
            p = self.db.get_price_at(symbol, hours_ago=h)
            if p and p > 0:
                prices.append(p)

        if len(prices) < 10:
            return {"vci": 50, "vol_compressed": False}

        prices = list(reversed(prices))
        rets = [(prices[i] - prices[i - 1]) / prices[i - 1] for i in range(1, len(prices))]

        recent = np.std(rets[-5:]) if len(rets) >= 5 else 0
        full = np.std(rets) if rets else 1

        ratio = safe_divide(recent, full) * 100

        return {
            "vci": ratio,
            "vol_compressed": ratio < 40,
        }

    # ── B4: Price action ────────────────────────────────────
    def _price_signals(self, symbol, snap):
        prices = list(snap.get("price", {}).values())
        p_now = float(np.mean(prices)) if prices else 0
        p_24 = self.db.get_price_at(symbol, hours_ago=24) or p_now or 1
        p_72 = self.db.get_price_at(symbol, hours_ago=72) or p_now or 1
        p_7d = self.db.get_price_at(symbol, hours_ago=168) or p_now or 1

        return {
            "price_now": p_now,
            "price_ch_24h": safe_divide(p_now - p_24, p_24),
            "price_ch_72h": safe_divide(p_now - p_72, p_72),
            "price_ch_7d": safe_divide(p_now - p_7d, p_7d),
            "already_extended": abs(safe_divide(p_now - p_7d, p_7d)) > 0.15,
        }