"""
Telegram alert sender — 100 % free.
Uses simple HTTP POST to Telegram Bot API.
"""

import requests
from datetime import datetime
from utils.logger import setup_logger
from utils.helpers import format_pct, format_usd

log = setup_logger("telegram")


class TelegramAlert:
    """Send alerts via Telegram bot (free)."""

    def __init__(self, bot_token, chat_id):
        self.token = bot_token
        self.chat_id = chat_id
        self.url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        self.cooldown = {}  # symbol → last sent time

    def send(self, data):
        sym = data.get("symbol", "?")

        # Cooldown: max 1 alert per symbol per 30 min
        now = datetime.utcnow()
        last = self.cooldown.get(sym)
        if last and (now - last).total_seconds() < 1800:
            return

        emoji = {
            "CRITICAL": "🔴🔴🔴",
            "HIGH_ALERT": "🟠🟠",
            "WATCHLIST": "🟡",
            "IGNITION": "🚀🚀🚀",
            "SCORE_JUMP": "📈📈",
        }.get(data.get("level", ""), "⚪")

        lines = [
            f"{emoji} {data.get('level','')}: {sym} {emoji}",
            "",
            f"📊 Score: {data.get('score',0):.1f} / 100",
        ]

        if data.get("top_signals"):
            lines.append("")
            lines.append("🎯 Top Signals:")
            for name, val in data["top_signals"]:
                bar = "█" * int(val / 10) + "░" * (10 - int(val / 10))
                lines.append(f"  {name}: {bar} {val:.0f}")

        lines.append("")
        lines.append("📈 Metrics:")
        if "oi_change" in data:
            lines.append(f"  OI 72h: {format_pct(data['oi_change'])}")
        if "funding" in data:
            lines.append(f"  Funding: {data['funding']:.4%}")
        if "price_change" in data:
            lines.append(f"  Price 24h: {format_pct(data['price_change'])}")
        if "adi" in data:
            lines.append(f"  Depth Imbal: {data['adi']:.2f}x")
        if "llr" in data:
            lines.append(f"  Liq Leverage: {data['llr']:.1f}x")

        if data.get("risk_flags"):
            lines.append("")
            lines.append("⚠️ Risks:")
            for f in data["risk_flags"]:
                lines.append(f"  • {f}")

        if data.get("extra"):
            lines.append("")
            lines.append(f"ℹ️ {data['extra']}")

        lines.append("")
        lines.append(f"🕐 {now.strftime('%H:%M:%S')} UTC")

        msg = "\n".join(lines)

        try:
            requests.post(self.url, json={
                "chat_id": self.chat_id,
                "text": msg,
            }, timeout=10)
            self.cooldown[sym] = now
        except Exception as e:
            log.debug(f"Telegram send error: {e}")

    def send_summary(self, data):
        lines = [
            "📋 DAILY SCAN SUMMARY",
            f"🕐 {datetime.utcnow().strftime('%Y-%m-%d %H:%M')} UTC",
            f"📊 Universe: {data.get('universe_size',0)} tokens",
            "",
        ]

        for label, key, emoji in [
            ("CRITICAL", "critical", "🔴"),
            ("HIGH ALERT", "high_alert", "🟠"),
            ("WATCHLIST", "watchlist", "🟡"),
        ]:
            items = data.get(key, [])
            if items:
                lines.append(f"{emoji} {label}:")
                for t in items[:8]:
                    lines.append(f"  • {t['symbol']}: {t['score']:.0f}")
                lines.append("")

        if not any(data.get(k) for k in ["critical", "high_alert", "watchlist"]):
            lines.append("No significant signals today.")

        lines.append("─" * 30)
        lines.append("System running ✓")

        try:
            requests.post(self.url, json={
                "chat_id": self.chat_id,
                "text": "\n".join(lines),
            }, timeout=10)
        except Exception as e:
            log.debug(f"Telegram summary error: {e}")