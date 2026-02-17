"""
Free social monitoring — Twitter, Reddit, Google Trends.
No LunarCrush or Santiment subscription.

OPTIONAL — helps with narrative signals.
"""

import requests
from utils.logger import setup_logger
from utils.helpers import retry

log = setup_logger("social")


class SocialMonitor:
    """Free social signal monitoring."""

    @staticmethod
    @retry(max_attempts=2, delay=1)
    def reddit_mentions(token_name, subreddit="cryptocurrency"):
        """Count recent Reddit mentions. FREE, no auth needed."""
        try:
            headers = {"User-Agent": "PumpDetector/1.0"}
            r = requests.get(
                f"https://www.reddit.com/r/{subreddit}/search.json",
                params={"q": token_name, "sort": "new", "restrict_sr": True,
                        "t": "week", "limit": 25},
                headers=headers, timeout=10,
            )
            posts = r.json().get("data", {}).get("children", [])
            return {
                "count_7d": len(posts),
                "top_posts": [
                    {"title": p["data"]["title"], "score": p["data"]["score"]}
                    for p in posts[:3]
                ],
            }
        except Exception:
            return None

    @staticmethod
    @retry(max_attempts=2, delay=1)
    def coingecko_data(coin_id):
        """
        Pull market + community data from CoinGecko FREE API.
        30 requests / min, no key needed.
        """
        try:
            r = requests.get(
                f"https://api.coingecko.com/api/v3/coins/{coin_id}",
                params={"localization": "false", "tickers": "false",
                        "market_data": "true", "community_data": "true",
                        "developer_data": "true"},
                timeout=10,
            )
            d = r.json()
            md = d.get("market_data", {})
            cd = d.get("community_data", {})
            dd = d.get("developer_data", {})
            return {
                "market_cap": md.get("market_cap", {}).get("usd", 0),
                "volume_24h": md.get("total_volume", {}).get("usd", 0),
                "price_change_7d": md.get("price_change_percentage_7d", 0),
                "twitter_followers": cd.get("twitter_followers", 0),
                "reddit_subscribers": cd.get("reddit_subscribers", 0),
                "github_commits_4w": dd.get("commit_count_4_weeks", 0),
            }
        except Exception:
            return None

    @staticmethod
    def google_trends(keyword):
        """
        Google Trends interest. Requires: pip install pytrends
        Fully FREE.
        """
        try:
            from pytrends.request import TrendReq
            pt = TrendReq()
            pt.build_payload([keyword], timeframe="now 7-d")
            df = pt.interest_over_time()
            if df.empty:
                return None
            recent = float(df[keyword].iloc[-1])
            avg = float(df[keyword].mean())
            return {
                "current": recent,
                "average": avg,
                "ratio": recent / max(avg, 1),
            }
        except Exception:
            return None