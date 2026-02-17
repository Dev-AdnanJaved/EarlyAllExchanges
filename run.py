#!/usr/bin/env python3
"""
PUMP DETECTOR — Main Entry Point

Usage:
    python run.py              Run continuous scanning (every 15 min)
    python run.py --once       Run a single scan and exit
    python run.py --stats      Show database statistics
    python run.py --cleanup    Clean old data from database
"""

import sys
import json
import os


def main():
    # Check config exists
    if not os.path.exists("config.json"):
        print()
        print("ERROR: config.json not found!")
        print()
        print("To set up:")
        print("  1. Copy config.example.json → config.json")
        print("  2. Add your exchange API keys (free, read-only)")
        print("  3. Run: python run.py")
        print()
        print("Or run: python setup.py (for guided setup)")
        print()
        sys.exit(1)

    # Parse args
    args = set(sys.argv[1:])

    from core.scanner import PumpScanner

    if "--stats" in args:
        from core.database import Database
        db = Database()
        stats = db.get_db_stats()
        print("\nDatabase Statistics:")
        for table, count in stats.items():
            print(f"  {table:25s}: {count:>10,} rows")
        total = sum(stats.values())
        print(f"  {'TOTAL':25s}: {total:>10,} rows")
        size = os.path.getsize(os.path.join("data", "pump_detector.db")) / 1024 / 1024
        print(f"\n  Database size: {size:.1f} MB")
        return

    if "--cleanup" in args:
        from core.database import Database
        db = Database()
        db.cleanup(keep_days=30)
        print("Cleanup complete.")
        return

    scanner = PumpScanner("config.json")

    if "--once" in args:
        print("\nRunning single scan...\n")
        results = scanner.scan()
        print(f"\nScan complete. {len(results)} tokens with signals.")

        if results:
            print("\n" + "=" * 60)
            print("  ALL RESULTS")
            print("=" * 60)
            for r in results:
                em = {"CRITICAL": "🔴", "HIGH_ALERT": "🟠",
                      "WATCHLIST": "🟡", "MONITOR": "⚪"}.get(r["level"], "")
                print(f"  {em} {r['symbol']:12s} Score: {r['score']:5.1f}  [{r['level']}]")

                if r.get("top_signals"):
                    for name, val in r["top_signals"]:
                        print(f"       ├─ {name}: {val:.0f}")

                sigs = r.get("signals", {})
                parts = []
                if sigs.get("oi_change_72h"):
                    parts.append(f"OI:{sigs['oi_change_72h']:+.0%}")
                if sigs.get("funding_avg"):
                    parts.append(f"FR:{sigs['funding_avg']:.4%}")
                if sigs.get("price_ch_24h"):
                    parts.append(f"P:{sigs['price_ch_24h']:+.1%}")
                if parts:
                    print(f"       └─ {' | '.join(parts)}")
                print()
        return

    # Default: continuous scanning
    scanner.start()


if __name__ == "__main__":
    main()