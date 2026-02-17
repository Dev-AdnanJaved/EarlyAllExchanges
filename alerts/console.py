"""
Console (terminal) alert output.
Always active — no setup needed.
"""

from datetime import datetime
from utils.helpers import format_pct


class ConsoleAlert:
    """Print alerts to the terminal."""

    def send(self, data):
        sym = data.get("symbol", "?")
        level = data.get("level", "?")
        score = data.get("score", 0)

        emoji = {
            "CRITICAL": "🔴",
            "HIGH_ALERT": "🟠",
            "WATCHLIST": "🟡",
            "IGNITION": "🚀",
            "SCORE_JUMP": "📈",
        }.get(level, "⚪")

        ts = datetime.utcnow().strftime("%H:%M:%S")

        print()
        print(f"  {emoji}  ALERT  {level}  {sym}  Score={score:.1f}  [{ts} UTC]")

        if data.get("top_signals"):
            for n, v in data["top_signals"]:
                print(f"        ├─ {n}: {v:.0f}/100")

        extras = []
        if "oi_change" in data:
            extras.append(f"OI:{format_pct(data['oi_change'])}")
        if "funding" in data:
            extras.append(f"FR:{data['funding']:.4%}")
        if "price_change" in data:
            extras.append(f"Price:{format_pct(data['price_change'])}")
        if extras:
            print(f"        └─ {' | '.join(extras)}")

        if data.get("risk_flags"):
            for f in data["risk_flags"]:
                print(f"        ⚠ {f}")
        print()

    def send_summary(self, data):
        print()
        print("=" * 55)
        print("  DAILY SUMMARY")
        print("=" * 55)
        for label, key in [
            ("CRITICAL", "critical"),
            ("HIGH_ALERT", "high_alert"),
            ("WATCHLIST", "watchlist"),
        ]:
            items = data.get(key, [])
            if items:
                print(f"\n  {label}:")
                for t in items:
                    print(f"    {t['symbol']:12s}  Score: {t['score']:.1f}")
        print("=" * 55)
        print()