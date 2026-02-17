"""
Free on-chain monitoring using public blockchain explorers.
No Nansen or Arkham subscription needed.

OPTIONAL — enhances signals but system works without it.
Usage: Requires a free Etherscan API key (etherscan.io/apis).
"""

import requests
from utils.logger import setup_logger
from utils.helpers import retry

log = setup_logger("onchain")


class OnChainMonitor:
    """Free on-chain data from public block explorers."""

    KNOWN_EXCHANGE_WALLETS = {
        "binance": [
            "0x28C6c06298d514Db089934071355E5743bf21d60",
            "0x21a31Ee1afC51d94C2eFcCAa2092aD1028285549",
            "0xDFd5293D8e347dFe59E90eFd55b2956a1343963d",
        ],
        "okx": [
            "0x6cC5F688a315f3dC28A7781717a9A798a59fDA7b",
        ],
        "bybit": [
            "0xf89d7b9c864f589bbF53a82105107622B35EaA40",
        ],
    }

    def __init__(self, etherscan_key=""):
        self.etherscan_key = etherscan_key
        self.base = "https://api.etherscan.io/api"

    @retry(max_attempts=2, delay=1)
    def get_token_balance(self, contract, wallet):
        """Get ERC-20 token balance for a wallet. FREE."""
        r = requests.get(self.base, params={
            "module": "account",
            "action": "tokenbalance",
            "contractaddress": contract,
            "address": wallet,
            "tag": "latest",
            "apikey": self.etherscan_key,
        }, timeout=10)
        return int(r.json().get("result", 0))

    def check_exchange_balances(self, contract):
        """Check token balance on known exchange wallets."""
        results = {}
        for ex_name, wallets in self.KNOWN_EXCHANGE_WALLETS.items():
            total = 0
            for w in wallets:
                try:
                    total += self.get_token_balance(contract, w)
                except Exception:
                    pass
            results[ex_name] = total
        return results

    @retry(max_attempts=2, delay=1)
    def get_recent_large_transfers(self, contract, limit=20):
        """Get recent token transfers. FREE."""
        try:
            r = requests.get(self.base, params={
                "module": "account",
                "action": "tokentx",
                "contractaddress": contract,
                "sort": "desc",
                "page": 1,
                "offset": limit,
                "apikey": self.etherscan_key,
            }, timeout=10)
            return r.json().get("result", [])
        except Exception:
            return []