"""
Utility / helper functions used across the project.
"""

import time
import functools
from datetime import datetime, timedelta


# ── Tokens to always skip ──────────────────────────────────
STABLECOINS = {
    "USDT", "USDC", "BUSD", "DAI", "TUSD", "USDP", "USDD",
    "FDUSD", "FRAX", "PYUSD", "GUSD", "SUSD", "LUSD", "CRVUSD",
    "EUSD", "USDJ", "UST", "MIM", "USDN", "FEI", "TRIBE",
}

WRAPPED_TOKENS = {
    "WBTC", "WETH", "WBNB", "WSOL", "STETH", "RETH", "CBETH",
    "WSTETH", "SFRXETH", "METH", "BETH", "SETH2",
}

TOP_COINS = {
    "BTC", "ETH", "BNB", "SOL", "XRP", "ADA", "DOGE",
    "DOT", "AVAX", "SHIB", "TRX", "LINK", "MATIC", "TON",
    "BCH", "LTC", "UNI", "ATOM", "XLM", "ETC", "FIL",
    "NEAR", "APT", "ICP", "HBAR",
}


def should_skip_token(symbol: str, config: dict) -> bool:
    """Check if a token should be skipped based on filters."""
    filters = config.get("filters", {})
    upper = symbol.upper()

    if filters.get("skip_stablecoins", True) and upper in STABLECOINS:
        return True
    if upper in WRAPPED_TOKENS:
        return True
    if filters.get("skip_top_coins", True) and upper in TOP_COINS:
        return True
    return False


def safe_divide(a, b, default=0):
    """Safe division that never raises."""
    try:
        if b is None or b == 0:
            return default
        return a / b
    except (TypeError, ZeroDivisionError):
        return default


def retry(max_attempts=3, delay=1, backoff=2):
    """Decorator: retry a function on exception."""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_err = None
            wait = delay
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    last_err = e
                    if attempt < max_attempts:
                        time.sleep(wait)
                        wait *= backoff
            return None  # all retries failed
        return wrapper
    return decorator


def timestamp_now():
    return datetime.utcnow().isoformat()


def hours_ago(hours):
    return (datetime.utcnow() - timedelta(hours=hours)).isoformat()


def format_pct(value, decimals=2):
    """Format a decimal as percentage string."""
    if value is None:
        return "N/A"
    return f"{value * 100:+.{decimals}f}%"


def format_usd(value):
    """Format a number as USD string."""
    if value is None:
        return "N/A"
    if abs(value) >= 1_000_000:
        return f"${value / 1_000_000:.2f}M"
    if abs(value) >= 1_000:
        return f"${value / 1_000:.1f}K"
    return f"${value:.2f}"


def clamp(value, lo=0, hi=100):
    return max(lo, min(hi, value))