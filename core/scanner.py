"""
Main scanner — orchestrates data collection, signal computation,
scoring, alerting, and the continuous scan loop.
"""

import time
import json
import schedule
from datetime import datetime

from core.collector import Collector
from core.database import Database
from core.universe import UniverseBuilder
from core.signals import SignalEngine
from core.scorer import Scorer
from alerts.telegram_bot import TelegramAlert
from alerts.console import ConsoleAlert
from utils.logger import setup_logger

log = setup_logger("scanner")


class PumpScanner:
    """The main system. Initialise → start()."""

    def __init__(self, config_path="config.json"):
        with open(config_path) as f:
            self.config = json.load(f)

        self._banner()

        log.info("[1/5] Connecting to exchanges...")
        self.collector = Collector(self.config)

        log.info("[2/5] Initializing database...")
        self.db = Database()

        log.info("[3/5] Building universe...")
        builder = UniverseBuilder(self.collector, self.config)
        self.universe = builder.build()

        log.info("[4/5] Setting up signal + scoring engines...")
        self.signals = SignalEngine(self.db)
        self.scorer = Scorer()

        log.info("[5/5] Setting up alerts...")
        self.alerts = self._setup_alerts()

        self.prev_scores = {}
        log.info("System ready.\n")

    # ── Alert setup ─────────────────────────────────────────
    def _setup_alerts(self):
        outs = [ConsoleAlert()]
        tg = self.config.get("telegram", {})
        if tg.get("enabled") and tg.get("bot_token") and tg.get("chat_id"):
            outs.append(TelegramAlert(tg["bot_token"], tg["chat_id"]))
            log.info("  ✓ Telegram alerts enabled")
        else:
            log.info("  ○ Telegram not configured — console-only alerts")
        return outs

    def _send(self, data):
        for a in self.alerts:
            try:
                a.send(data)
            except Exception as e:
                log.debug(f"Alert send error: {e}")

    def _send_summary(self, data):
        for a in self.alerts:
            try:
                a.send_summary(data)
            except Exception as e:
                log.debug(f"Summary send error: {e}")

    # ── Single scan cycle ───────────────────────────────────
    def scan(self):
        ts = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        log.info(f"{'─'*55}")
        log.info(f"SCAN  {ts} UTC   ({len(self.universe)} tokens)")
        log.info(f"{'─'*55}")

        results = []
        errors = 0

        for i, token in enumerate(self.universe):
            sym = token["symbol"]
            log.info(f"Scanning {sym}" )
            try:
                snap = self.collector.collect_snapshot(sym, self.db)
                if not snap.get("oi") and not snap.get("price"):
                    continue

                sigs = self.signals.compute(sym, snap)
                scored = self.scorer.score(sigs)

                self.db.save_scan(sym, scored["composite"], scored["level"], sigs)

                if scored["composite"] >= 33:
                    results.append({
                        "symbol": sym,
                        "score": scored["composite"],
                        "level": scored["level"],
                        "top_signals": scored["top_signals"],
                        "risk_flags": scored["risk_flags"],
                        "signals": sigs,
                    })

                    if scored["composite"] >= 48:
                        em = {"CRITICAL": "🔴", "HIGH_ALERT": "🟠", "WATCHLIST": "🟡"}.get(scored["level"], "")
                        log.info(
                            f"  {em} {sym:12s} {scored['composite']:5.1f}  "
                            f"[{scored['level']:12s}]  "
                            f"{scored['top_signals'][0][0] if scored['top_signals'] else ''}"
                        )

                # Threshold crossing alerts
                prev = self.prev_scores.get(sym, 0)
                sc = scored["composite"]

                if sc >= 62 and prev < 62:
                    self._send(self._alert_payload(sym, scored, sigs, "HIGH_ALERT"))
                if sc >= 78 and prev < 78:
                    self._send(self._alert_payload(sym, scored, sigs, "CRITICAL"))
                if sc - prev > 15 and sc > 48:
                    self._send(self._alert_payload(sym, scored, sigs, "SCORE_JUMP",
                                                    extra=f"Score {prev:.0f}→{sc:.0f}"))

                # Ignition detection
                if (sc > 50
                    and sigs.get("price_ch_24h", 0) > 0.05
                    and sigs.get("vol_vs_avg", 1) > 2.5):
                    self._send(self._alert_payload(sym, scored, sigs, "IGNITION"))

                self.prev_scores[sym] = sc

            except Exception as e:
                errors += 1
                if errors <= 3:
                    log.debug(f"  ✗ {sym}: {e}")

            time.sleep(0.25)

        results.sort(key=lambda x: x["score"], reverse=True)
        log.info(f"\nScan done: {len(results)} signals, {errors} errors")
        if results:
            log.info("Top 5:")
            for r in results[:5]:
                log.info(f"  {r['symbol']:12s} {r['score']:5.1f} [{r['level']}]")
        return results

    # ── Daily summary ───────────────────────────────────────
    def daily_summary(self):
        results = self.scan()
        self._send_summary({
            "universe_size": len(self.universe),
            "critical": [r for r in results if r["level"] == "CRITICAL"],
            "high_alert": [r for r in results if r["level"] == "HIGH_ALERT"],
            "watchlist": [r for r in results if r["level"] == "WATCHLIST"],
        })

    # ── Maintenance ─────────────────────────────────────────
    def rebuild_universe(self):
        log.info("Rebuilding universe...")
        builder = UniverseBuilder(self.collector, self.config)
        self.universe = builder.build()

    def cleanup(self):
        self.db.cleanup(keep_days=30)

    # ── Start loop ──────────────────────────────────────────
    def start(self):
        interval = self.config.get("scanner", {}).get("scan_interval_minutes", 15)
        schedule.every(interval).minutes.do(self.scan)
        schedule.every().day.at("20:00").do(self.daily_summary)
        schedule.every().sunday.at("03:00").do(self.cleanup)
        schedule.every().monday.at("07:00").do(self.rebuild_universe)

        log.info(f"Starting scan loop (every {interval} min). Ctrl+C to stop.\n")
        self.scan()  # immediate first scan

        while True:
            try:
                schedule.run_pending()
                time.sleep(10)
            except KeyboardInterrupt:
                log.info("Stopped by user.")
                break
            except Exception as e:
                log.error(f"Loop error: {e}")
                time.sleep(60)

    # ── Helpers ─────────────────────────────────────────────
    @staticmethod
    def _alert_payload(sym, scored, sigs, level, extra=None):
        d = {
            "symbol": sym,
            "level": level,
            "score": scored["composite"],
            "top_signals": scored["top_signals"],
            "oi_change": sigs.get("oi_change_72h", 0),
            "funding": sigs.get("funding_avg", 0),
            "price_change": sigs.get("price_ch_24h", 0),
            "adi": sigs.get("adi_2pct", 1),
            "llr": sigs.get("liq_leverage_ratio", 0),
            "risk_flags": scored["risk_flags"],
        }
        if extra:
            d["extra"] = extra
        return d

    @staticmethod
    def _banner():
        print()
        print("═" * 55)
        print("   PUMP DETECTOR  —  FREE EDITION")
        print("   $0 cost · All free APIs · Real signals")
        print("═" * 55)
        print()