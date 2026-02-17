# 🔍 PUMP DETECTOR — Free Edition

**Detect crypto pumps BEFORE they happen. $0 cost. All free APIs.**

A real-time scanning system that monitors 150–400+ futures-listed
coins across Binance, OKX, Bybit, Bitget, Gate, and MEXC for
pre-pump signals — using only free exchange APIs.

---

## ⚡ Quick Start (5 minutes)

### 1. Clone / Download

```bash
git clone <repo-url> pump_detector
cd pump_detector
```

Or download all files into a `pump_detector/` folder.

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure

```bash
cp config.example.json config.json
```

Edit `config.json`:

- Add your exchange API keys (FREE — read-only keys from each exchange)
- Optional: Add Telegram bot token for mobile alerts

**Minimum setup:** You need API keys from **at least 1 exchange**
(Binance or Bybit recommended). More exchanges = better detection.

### 4. Run

```bash
# Continuous scanning (every 15 minutes):
python run.py

# Single scan:
python run.py --once

# Full guided setup:
python setup.py
```

---

## 🔑 Getting API Keys (All FREE)

| Exchange | URL         | Steps                                             |
| -------- | ----------- | ------------------------------------------------- |
| Binance  | binance.com | Account → API Management → Create Key (Read Only) |
| Bybit    | bybit.com   | Account → API → Create Key (Read Only)            |
| OKX      | okx.com     | Account → API → Create Key (Read Only)            |
| Bitget   | bitget.com  | Account → API → Create Key (Read Only)            |
| Gate.io  | gate.io     | Account → API → Create Key (Read Only)            |
| MEXC     | mexc.com    | Account → API → Create Key (Read Only)            |

> **You do NOT need to deposit money.** Read-only keys cannot trade.

---

## 📱 Telegram Alerts (FREE, Optional)

1. Open Telegram → search **@BotFather** → send `/newbot`
2. Follow prompts → copy the **bot token**
3. Search **@userinfobot** → send any message → copy your **chat ID**
4. Send `/start` to YOUR new bot (required first step)
5. Add both to `config.json` under `"telegram"`

You'll receive alerts like:

```
🔴🔴🔴 CRITICAL: TOKEN_A 🔴🔴🔴

📊 Score: 87.3 / 100

🎯 Top Signals:
  oi: ████████░░ 82
  funding: ███████░░░ 71
  liquidation: ██████░░░░ 65

📈 Metrics:
  OI 72h: +43.2%
  Funding: -0.0340%
  Price 24h: +1.2%
  Liq Leverage: 6.3x

🕐 14:32:15 UTC
```

---

## 🖥️ Commands

```bash
python run.py              # Continuous scanning (default)
python run.py --once       # Single scan, print results, exit
python run.py --stats      # Show database statistics
python run.py --cleanup    # Delete data older than 30 days
python setup.py            # Guided first-time setup
```

---

## ⚙️ Configuration

All settings in `config.json`:

| Setting                 | Default | Description                              |
| ----------------------- | ------- | ---------------------------------------- |
| `scan_interval_minutes` | 15      | Minutes between scans                    |
| `min_futures_exchanges` | 1       | Min exchanges with futures for inclusion |
| `alert_score_threshold` | 50      | Min score to include in results          |

---

## 📊 Understanding Scores

| Score  | Level         | Meaning                                     |
| ------ | ------------- | ------------------------------------------- |
| 78–100 | 🔴 CRITICAL   | Multiple strong signals. Active monitoring. |
| 62–77  | 🟠 HIGH_ALERT | Significant signals. Prepare for entry.     |
| 48–61  | 🟡 WATCHLIST  | Developing signals. Check 2–3x daily.       |
| 33–47  | ⚪ MONITOR    | Weak signals. Background awareness.         |
| 0–32   | —             | No actionable signal.                       |

---

## 🏗️ Project Structure

```
pump_detector/
├── run.py                 ← Start here
├── setup.py               ← First-time setup
├── config.json            ← Your API keys
├── requirements.txt
│
├── core/
│   ├── scanner.py         ← Main scan loop
│   ├── collector.py       ← Exchange data collection
│   ├── signals.py         ← Signal computation
│   ├── scorer.py          ← Composite scoring
│   ├── universe.py        ← Token universe builder
│   └── database.py        ← SQLite storage
│
├── alerts/
│   ├── telegram_bot.py    ← Telegram notifications
│   └── console.py         ← Terminal output
│
├── extras/
│   ├── onchain.py         ← Free on-chain monitoring
│   └── social.py          ← Free social monitoring
│
├── data/                  ← Database file (auto-created)
└── logs/                  ← Log files (auto-created)
```

---

## 🔧 Run 24/7 for FREE

**Option A: Your computer** — just leave `python run.py` running.

**Option B: Oracle Cloud (forever free):**

1. Sign up at cloud.oracle.com (free tier never expires)
2. Create a free VM instance
3. SSH in, install Python, upload files
4. Run: `nohup python run.py > /dev/null 2>&1 &`

**Option C: Any old laptop / Raspberry Pi** — leave it plugged in.

---

## ⚠️ Disclaimer

This is a **research and detection tool**, not financial advice.
Crypto markets are risky. Never trade with money you can't afford
to lose. Always use stop losses. The system detects patterns —
it does not guarantee profits.

---

## 📝 License

MIT — use freely, modify freely, no warranty.
