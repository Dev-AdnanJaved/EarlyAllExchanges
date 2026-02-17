"""
SQLite database — zero cost, no server, no subscription.
Stores all historical data locally in a single file.
"""

import os
import json
import sqlite3
from datetime import datetime, timedelta
from utils.logger import setup_logger

log = setup_logger("database")


class Database:
    def __init__(self, db_path=None):
        if db_path is None:
            db_path = os.path.join("data", "pump_detector.db")
        os.makedirs(os.path.dirname(db_path), exist_ok=True)

        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self._create_tables()
        log.debug(f"Database ready: {db_path}")

    # ── Table creation ──────────────────────────────────────
    def _create_tables(self):
        c = self.conn.cursor()

        c.execute("""
            CREATE TABLE IF NOT EXISTS oi_snapshots (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol    TEXT    NOT NULL,
                exchange  TEXT    NOT NULL,
                oi_usd    REAL,
                ts        TEXT    DEFAULT (datetime('now'))
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS funding_snapshots (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol       TEXT    NOT NULL,
                exchange     TEXT    NOT NULL,
                funding_rate REAL,
                ts           TEXT    DEFAULT (datetime('now'))
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS price_snapshots (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol     TEXT    NOT NULL,
                exchange   TEXT    NOT NULL,
                price      REAL,
                volume_24h REAL,
                ts         TEXT    DEFAULT (datetime('now'))
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS depth_snapshots (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol         TEXT    NOT NULL,
                exchange       TEXT    NOT NULL,
                bid_depth_2pct REAL,
                ask_depth_2pct REAL,
                bid_depth_5pct REAL,
                ask_depth_5pct REAL,
                spread_pct     REAL,
                ts             TEXT    DEFAULT (datetime('now'))
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS scan_results (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol          TEXT    NOT NULL,
                composite_score REAL,
                alert_level     TEXT,
                signals_json    TEXT,
                ts              TEXT    DEFAULT (datetime('now'))
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS trade_log (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol           TEXT,
                side             TEXT    DEFAULT 'LONG',
                entry_price      REAL,
                entry_time       TEXT,
                exit_price       REAL,
                exit_time        TEXT,
                size_usd         REAL,
                pnl_pct          REAL,
                pnl_usd          REAL,
                score_at_entry   REAL,
                signals_at_entry TEXT,
                notes            TEXT,
                status           TEXT    DEFAULT 'OPEN'
            )
        """)

        # Indexes for fast lookups
        for tbl, cols in [
            ("oi_snapshots", "symbol, ts"),
            ("funding_snapshots", "symbol, ts"),
            ("price_snapshots", "symbol, exchange, ts"),
            ("depth_snapshots", "symbol, ts"),
            ("scan_results", "symbol, ts"),
        ]:
            idx = f"idx_{tbl}_{'_'.join(cols.split(', '))}"
            c.execute(f"CREATE INDEX IF NOT EXISTS {idx} ON {tbl}({cols})")

        self.conn.commit()

    # ── Save methods ────────────────────────────────────────
    def save_oi(self, symbol, exchange, oi_usd):
        self.conn.execute(
            "INSERT INTO oi_snapshots(symbol,exchange,oi_usd) VALUES(?,?,?)",
            (symbol, exchange, oi_usd),
        )
        self.conn.commit()

    def save_funding(self, symbol, exchange, rate):
        self.conn.execute(
            "INSERT INTO funding_snapshots(symbol,exchange,funding_rate) VALUES(?,?,?)",
            (symbol, exchange, rate),
        )
        self.conn.commit()

    def save_price(self, symbol, exchange, price, volume):
        self.conn.execute(
            "INSERT INTO price_snapshots(symbol,exchange,price,volume_24h) VALUES(?,?,?,?)",
            (symbol, exchange, price, volume),
        )
        self.conn.commit()

    def save_depth(self, symbol, exchange, b2, a2, b5, a5, spread):
        self.conn.execute(
            """INSERT INTO depth_snapshots
               (symbol,exchange,bid_depth_2pct,ask_depth_2pct,
                bid_depth_5pct,ask_depth_5pct,spread_pct)
               VALUES(?,?,?,?,?,?,?)""",
            (symbol, exchange, b2, a2, b5, a5, spread),
        )
        self.conn.commit()

    def save_scan(self, symbol, score, level, signals_dict):
        self.conn.execute(
            "INSERT INTO scan_results(symbol,composite_score,alert_level,signals_json) VALUES(?,?,?,?)",
            (symbol, score, level, json.dumps(signals_dict, default=str)),
        )
        self.conn.commit()

    # ── Query methods ───────────────────────────────────────
    def _ts_ago(self, hours):
        return (datetime.utcnow() - timedelta(hours=hours)).isoformat()

    def get_oi_aggregate(self, symbol, hours_ago=0):
        """Sum of latest OI per exchange at or before hours_ago."""
        if hours_ago == 0:
            cutoff = datetime.utcnow().isoformat()
        else:
            cutoff = self._ts_ago(hours_ago)

        rows = self.conn.execute("""
            SELECT exchange, oi_usd FROM oi_snapshots
            WHERE symbol=? AND ts <= ?
            ORDER BY ts DESC
        """, (symbol, cutoff)).fetchall()

        per_ex = {}
        for ex, oi in rows:
            if ex not in per_ex:
                per_ex[ex] = oi
        return sum(per_ex.values()) if per_ex else None

    def get_oi_series(self, symbol, days=7):
        """Daily OI totals for ratchet detection."""
        series = []
        for d in range(days, -1, -1):
            val = self.get_oi_aggregate(symbol, hours_ago=d * 24)
            if val is not None:
                series.append(val)
        return series

    def get_price_at(self, symbol, hours_ago=0):
        """Average price across exchanges at a point in time."""
        if hours_ago == 0:
            cutoff = datetime.utcnow().isoformat()
        else:
            cutoff = self._ts_ago(hours_ago)

        rows = self.conn.execute("""
            SELECT price FROM price_snapshots
            WHERE symbol=? AND ts <= ?
            ORDER BY ts DESC LIMIT 10
        """, (symbol, cutoff)).fetchall()

        if not rows:
            return None
        return sum(r[0] for r in rows) / len(rows)

    def get_volume_avg(self, symbol, days=20):
        cutoff = self._ts_ago(days * 24)
        row = self.conn.execute("""
            SELECT AVG(volume_24h) FROM price_snapshots
            WHERE symbol=? AND ts >= ?
        """, (symbol, cutoff)).fetchone()
        return row[0] if row and row[0] else None

    def get_exchange_volume_avg(self, symbol, exchange, days=20):
        cutoff = self._ts_ago(days * 24)
        row = self.conn.execute("""
            SELECT AVG(volume_24h) FROM price_snapshots
            WHERE symbol=? AND exchange=? AND ts >= ?
        """, (symbol, exchange, cutoff)).fetchone()
        return row[0] if row and row[0] else None

    def get_funding_history(self, symbol, hours=72):
        cutoff = self._ts_ago(hours)
        rows = self.conn.execute("""
            SELECT funding_rate FROM funding_snapshots
            WHERE symbol=? AND ts >= ?
            ORDER BY ts ASC
        """, (symbol, cutoff)).fetchall()
        return [r[0] for r in rows]

    def get_previous_score(self, symbol):
        row = self.conn.execute("""
            SELECT composite_score FROM scan_results
            WHERE symbol=? ORDER BY ts DESC LIMIT 1
        """, (symbol,)).fetchone()
        return row[0] if row else 0

    def get_scan_history(self, symbol, hours=48):
        cutoff = self._ts_ago(hours)
        rows = self.conn.execute("""
            SELECT composite_score, alert_level, ts
            FROM scan_results
            WHERE symbol=? AND ts >= ?
            ORDER BY ts ASC
        """, (symbol, cutoff)).fetchall()
        return rows

    def get_all_latest_scores(self):
        """Get most recent score for each symbol."""
        rows = self.conn.execute("""
            SELECT symbol, composite_score, alert_level, ts
            FROM scan_results
            WHERE ts >= ?
            ORDER BY ts DESC
        """, (self._ts_ago(2),)).fetchall()

        latest = {}
        for sym, score, level, ts in rows:
            if sym not in latest:
                latest[sym] = {"score": score, "level": level, "ts": ts}
        return latest

    # ── Maintenance ─────────────────────────────────────────
    def cleanup(self, keep_days=30):
        cutoff = self._ts_ago(keep_days * 24)
        for tbl in [
            "oi_snapshots", "funding_snapshots",
            "price_snapshots", "depth_snapshots",
        ]:
            self.conn.execute(f"DELETE FROM {tbl} WHERE ts < ?", (cutoff,))
        self.conn.commit()
        self.conn.execute("VACUUM")
        log.info(f"Cleaned data older than {keep_days} days")

    def get_db_stats(self):
        stats = {}
        for tbl in [
            "oi_snapshots", "funding_snapshots",
            "price_snapshots", "depth_snapshots", "scan_results",
        ]:
            row = self.conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()
            stats[tbl] = row[0]
        return stats