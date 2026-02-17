"""
Universe builder — discovers all available futures-listed tokens
across exchanges using only FREE APIs.
"""

from utils.helpers import should_skip_token
from utils.logger import setup_logger

log = setup_logger("universe")


class UniverseBuilder:
    """Builds the list of tokens to scan."""

    def __init__(self, collector, config):
        self.collector = collector
        self.config = config

    def build(self):
        """
        Discover all perpetual-futures tokens across exchanges.
        Filter by configuration. Return list of dicts.
        """
        log.info("Building token universe from exchange markets...")
        raw = {}

        for name, ex in self.collector.futures_exchanges.items():
            count = 0
            for sym, mkt in ex.markets.items():
                if not (mkt.get("swap") or mkt.get("linear")):
                    continue
                if not mkt.get("active"):
                    continue
                if "USDT" not in sym:
                    continue

                base = mkt.get("base", "")
                if not base:
                    continue

                if should_skip_token(base, self.config):
                    continue

                if base not in raw:
                    raw[base] = {"exchanges": [], "pairs": {}}
                if name not in raw[base]["exchanges"]:
                    raw[base]["exchanges"].append(name)
                raw[base]["pairs"][name] = sym
                count += 1

            log.info(f"  {name}: {count} qualifying futures pairs")

        # Apply minimum-exchange filter
        min_ex = self.config.get("scanner", {}).get("min_futures_exchanges", 1)

        universe = []
        for base, info in raw.items():
            if len(info["exchanges"]) >= min_ex:
                universe.append({
                    "symbol": base,
                    "futures_exchanges": info["exchanges"],
                    "pairs": info["pairs"],
                    "exchange_count": len(info["exchanges"]),
                })

        # Sort by exchange count descending (more liquid first)
        universe.sort(key=lambda x: x["exchange_count"], reverse=True)

        log.info(f"Universe built: {len(universe)} tokens on {min_ex}+ futures exchanges")
        return universe