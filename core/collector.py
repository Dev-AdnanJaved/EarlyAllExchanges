"""
Data collector — pulls ALL data from FREE exchange APIs.
No CoinGlass API, no paid subscriptions. Direct from source.
"""

import time
import ccxt
from utils.logger import setup_logger
from utils.helpers import retry

log = setup_logger("collector")


class Collector:
    """Connects to exchanges and pulls OI, funding, prices, order books."""

    def __init__(self, config):
        self.config = config
        self.futures_exchanges = {}
        self.spot_exchanges = {}
        self._connect_exchanges()

    def _connect_exchanges(self):
        """Initialize exchange connections using ccxt."""

        futures_map = {
            "binance": ccxt.binance,
            "bybit": ccxt.bybit,
            "okx": ccxt.okx,
            "bitget": ccxt.bitget,
            "gate": ccxt.gate,
        }

        spot_map = {
            "binance": ccxt.binance,
            "bybit": ccxt.bybit,
            "okx": ccxt.okx,
            "gate": ccxt.gate,
            "mexc": ccxt.mexc,
            "kucoin": ccxt.kucoin,
            "bitget": ccxt.bitget,
        }

        ex_config = self.config.get("exchanges", {})

        # ── Futures ───────
        for name, cls in futures_map.items():
            creds = ex_config.get(name, {})
            if not creds.get("api_key"):
                continue
            try:
                params = {
                    "apiKey": creds["api_key"],
                    "secret": creds["secret"],
                    "enableRateLimit": True,
                    "options": {"defaultType": "swap"},
                }
                if creds.get("password"):
                    params["password"] = creds["password"]

                ex = cls(params)
                ex.load_markets()
                self.futures_exchanges[name] = ex
                log.info(f"  ✓ {name} futures connected ({len([m for m in ex.markets.values() if m.get('swap')])} pairs)")
            except Exception as e:
                log.warning(f"  ✗ {name} futures failed: {e}")

        # ── Spot ──────────
        for name, cls in spot_map.items():
            creds = ex_config.get(name, {})
            if not creds.get("api_key"):
                continue
            try:
                params = {
                    "apiKey": creds["api_key"],
                    "secret": creds["secret"],
                    "enableRateLimit": True,
                }
                if creds.get("password"):
                    params["password"] = creds["password"]

                ex = cls(params)
                ex.load_markets()
                self.spot_exchanges[name] = ex
                log.info(f"  ✓ {name} spot connected")
            except Exception as e:
                log.warning(f"  ✗ {name} spot failed: {e}")

        if not self.futures_exchanges:
            log.error("NO futures exchanges connected! Check your API keys in config.json")

    # ── Open Interest ───────────────────────────────────────
    @retry(max_attempts=2, delay=0.5)
    def get_open_interest(self, symbol, exchange_name):
        ex = self.futures_exchanges.get(exchange_name)
        if not ex:
            return None

        pair = f"{symbol}/USDT:USDT"
        if pair not in ex.markets:
            return None

        try:
            if exchange_name == "binance":
                r = ex.fapiPublicGetOpenInterest({"symbol": f"{symbol}USDT"})
                price = self._quick_price(symbol, exchange_name)
                return float(r.get("openInterest", 0)) * price

            elif exchange_name == "bybit":
                r = ex.publicGetV5MarketOpenInterest({
                    "category": "linear", "symbol": f"{symbol}USDT"
                })
                items = r.get("result", {}).get("list", [])
                if items:
                    price = self._quick_price(symbol, exchange_name)
                    return float(items[0].get("openInterest", 0)) * price

            elif exchange_name == "okx":
                r = ex.publicGetPublicOpenInterest({
                    "instType": "SWAP", "instId": f"{symbol}-USDT-SWAP"
                })
                items = r.get("data", [])
                if items:
                    price = self._quick_price(symbol, exchange_name)
                    return float(items[0].get("oiCcy", 0)) * price

            else:
                if hasattr(ex, "fetch_open_interest"):
                    oi = ex.fetch_open_interest(pair)
                    return oi.get("openInterestValue", 0) if oi else None
        except Exception:
            pass
        return None

    # ── Funding Rate ────────────────────────────────────────
    @retry(max_attempts=2, delay=0.5)
    def get_funding_rate(self, symbol, exchange_name):
        ex = self.futures_exchanges.get(exchange_name)
        if not ex:
            return None

        try:
            if exchange_name == "binance":
                r = ex.fapiPublicGetPremiumIndex({"symbol": f"{symbol}USDT"})
                return float(r.get("lastFundingRate", 0))

            elif exchange_name == "bybit":
                r = ex.publicGetV5MarketTickers({
                    "category": "linear", "symbol": f"{symbol}USDT"
                })
                items = r.get("result", {}).get("list", [])
                if items:
                    return float(items[0].get("fundingRate", 0))

            elif exchange_name == "okx":
                r = ex.publicGetPublicFundingRate({
                    "instId": f"{symbol}-USDT-SWAP"
                })
                items = r.get("data", [])
                if items:
                    return float(items[0].get("fundingRate", 0))

            else:
                pair = f"{symbol}/USDT:USDT"
                if pair in ex.markets:
                    f = ex.fetch_funding_rate(pair)
                    return f.get("fundingRate", 0) if f else None
        except Exception:
            pass
        return None

    # ── Long/Short Ratio ────────────────────────────────────
    @retry(max_attempts=2, delay=0.5)
    def get_long_short_ratio(self, symbol, exchange_name):
        ex = self.futures_exchanges.get(exchange_name)
        if not ex:
            return None
        try:
            if exchange_name == "binance":
                r = ex.fapiPublicGetGlobalLongShortAccountRatio({
                    "symbol": f"{symbol}USDT", "period": "4h", "limit": 1,
                })
                if r:
                    return float(r[0].get("longShortRatio", 1))
            elif exchange_name == "bybit":
                r = ex.publicGetV5MarketAccountRatio({
                    "category": "linear", "symbol": f"{symbol}USDT",
                    "period": "4h", "limit": 1,
                })
                items = r.get("result", {}).get("list", [])
                if items:
                    return float(items[0].get("longShortRatio", 1))
        except Exception:
            pass
        return None

    # ── Ticker (price + volume) ─────────────────────────────
    @retry(max_attempts=2, delay=0.3)
    def get_ticker(self, symbol, exchange_name, market_type="futures"):
        exs = self.futures_exchanges if market_type == "futures" else self.spot_exchanges
        ex = exs.get(exchange_name)
        if not ex:
            return None

        pair = f"{symbol}/USDT:USDT" if market_type == "futures" else f"{symbol}/USDT"
        if pair not in ex.markets:
            return None

        try:
            t = ex.fetch_ticker(pair)
            return {
                "price": t.get("last") or 0,
                "volume_24h": t.get("quoteVolume") or 0,
                "high_24h": t.get("high") or 0,
                "low_24h": t.get("low") or 0,
                "change_pct": t.get("percentage") or 0,
            }
        except Exception:
            return None

    # ── Order book ──────────────────────────────────────────
    @retry(max_attempts=2, delay=0.3)
    def get_order_book(self, symbol, exchange_name, market_type="futures", limit=25):
        exs = self.futures_exchanges if market_type == "futures" else self.spot_exchanges
        ex = exs.get(exchange_name)
        if not ex:
            return None

        pair = f"{symbol}/USDT:USDT" if market_type == "futures" else f"{symbol}/USDT"
        if pair not in ex.markets:
            return None

        try:
            book = ex.fetch_order_book(pair, limit=limit)
            if not book.get("bids") or not book.get("asks"):
                return None

            mid = (book["bids"][0][0] + book["asks"][0][0]) / 2

            def depth(orders, pct):
                return sum(p * a for p, a in orders if abs(p - mid) / mid <= pct)

            spread = (book["asks"][0][0] - book["bids"][0][0]) / mid * 100

            return {
                "mid_price": mid,
                "spread_pct": spread,
                "bid_depth_2pct": depth(book["bids"], 0.02),
                "ask_depth_2pct": depth(book["asks"], 0.02),
                "bid_depth_5pct": depth(book["bids"], 0.05),
                "ask_depth_5pct": depth(book["asks"], 0.05),
            }
        except Exception:
            return None

    # ── OHLCV (candles) ─────────────────────────────────────
    @retry(max_attempts=2, delay=0.3)
    def get_ohlcv(self, symbol, exchange_name, timeframe="4h", limit=50):
        ex = self.futures_exchanges.get(exchange_name) or self.spot_exchanges.get(exchange_name)
        if not ex:
            return None
        try:
            pair_swap = f"{symbol}/USDT:USDT"
            pair_spot = f"{symbol}/USDT"
            pair = pair_swap if pair_swap in ex.markets else pair_spot
            if pair not in ex.markets:
                return None
            return ex.fetch_ohlcv(pair, timeframe=timeframe, limit=limit)
        except Exception:
            return None

    # ── Full snapshot ───────────────────────────────────────
    def collect_snapshot(self, symbol, db):
        """
        Collect ALL data for one token from ALL exchanges.
        Saves to database. Returns structured snapshot dict.
        """
        snap = {
            "symbol": symbol,
            "oi": {},
            "funding": {},
            "price": {},
            "volume_futures": {},
            "volume_spot": {},
            "depth_futures": {},
            "depth_spot": {},
            "ls_ratio": {},
        }

        # ── Futures data ──
        for name in self.futures_exchanges:
            try:
                # OI
                oi = self.get_open_interest(symbol, name)
                if oi and oi > 0:
                    snap["oi"][name] = oi
                    db.save_oi(symbol, name, oi)

                # Funding
                fr = self.get_funding_rate(symbol, name)
                if fr is not None:
                    snap["funding"][name] = fr
                    db.save_funding(symbol, name, fr)

                # Ticker
                t = self.get_ticker(symbol, name, "futures")
                if t and t["price"] > 0:
                    snap["price"][name] = t["price"]
                    snap["volume_futures"][name] = t["volume_24h"]
                    db.save_price(symbol, f"{name}_fut", t["price"], t["volume_24h"])

                # Depth
                bk = self.get_order_book(symbol, name, "futures")
                if bk:
                    snap["depth_futures"][name] = bk
                    db.save_depth(
                        symbol, f"{name}_fut",
                        bk["bid_depth_2pct"], bk["ask_depth_2pct"],
                        bk["bid_depth_5pct"], bk["ask_depth_5pct"],
                        bk["spread_pct"],
                    )

                # LS ratio
                ls = self.get_long_short_ratio(symbol, name)
                if ls is not None:
                    snap["ls_ratio"][name] = ls

                time.sleep(0.12)

            except Exception as e:
                log.debug(f"  {symbol}/{name} futures err: {e}")

        # ── Spot data ─────
        for name in self.spot_exchanges:
            try:
                t = self.get_ticker(symbol, name, "spot")
                if t and t["price"] > 0:
                    snap["volume_spot"][name] = t["volume_24h"]
                    db.save_price(symbol, f"{name}_spot", t["price"], t["volume_24h"])

                bk = self.get_order_book(symbol, name, "spot")
                if bk:
                    snap["depth_spot"][name] = bk
                    db.save_depth(
                        symbol, f"{name}_spot",
                        bk["bid_depth_2pct"], bk["ask_depth_2pct"],
                        bk["bid_depth_5pct"], bk["ask_depth_5pct"],
                        bk["spread_pct"],
                    )

                time.sleep(0.08)

            except Exception as e:
                log.debug(f"  {symbol}/{name} spot err: {e}")

        return snap

    # ── helpers ──────────────────────────────────────────────
    def _quick_price(self, symbol, exchange_name):
        t = self.get_ticker(symbol, exchange_name, "futures")
        return t["price"] if t else 0