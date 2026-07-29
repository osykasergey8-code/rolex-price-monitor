# Rolex Price Monitor — Chrono24 Automated Tracker

![Python](https://img.shields.io/badge/Python-3.9%2B-blue)
![License](https://img.shields.io/badge/License-MIT-green)
![Status](https://img.shields.io/badge/Status-Production--Ready-brightgreen)
![Scraper](https://img.shields.io/badge/Scraper-Anti--Bot%20%26%20Self--Healing-orange)

> Production-ready, low-volume tracker for Rolex models on Chrono24. Built for portfolio, dealers, collectors and flip-market analysis. Demo mode included.

### 🔥 What This Does

- **Track any reference** — edit `TARGETS` list or pass via CLI `--targets "Rolex Pepsi" "Rolex Batman"`
- **Finds cheapest listing** for each model (sorted by price on Chrono24)
- **SQLite price history** — perfect for trend charts, dashboards, analytics
- **New Lowest Price detection** — flags `🔥 NEW LOWEST!` automatically vs. historical min
- **Daily CSV exports** — `data/exports/rolex_prices_YYYY-MM-DD.csv` + `latest.csv`
- **Anti-bot:** rotating User-Agents, random delays (2-5s), persistent session
- **Self-healing parser:** 3 fallback strategies + auto debug HTML dump if layout changes
- **Logging:** daily rotating logs in `/logs`
- **Demo mode:** `--demo` runs with realistic mock data — no requests, perfect for GitHub / Upwork demo

Built as a Fiverr / Upwork deliverable: clean, PEP8, type-hinted, commented, easy to customize.

---

### 🚀 Quick Start (Demo — works instantly)

```bash
git clone https://github.com/osykasergey8-code/rolex-price-monitor.git
cd rolex-price-monitor

python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

pip install -r requirements.txt

# Run demo (no Chrono24 requests, perfect for portfolio review)
python src/scraper.py --demo

# Track custom models (live)
python src/scraper.py --targets "Rolex Submariner 126610LN" "Rolex Daytona 116500LN Panda"
```

**Example Output:**
```
============================================================
ROLEX PRICE MONITOR - 2026-07-29 14:30
Mode: DEMO (mock data) | Models: 4
============================================================

   Rolex Submariner Date 126610LN: EUR 13280.0 (67 listings) (first record)
🔥 NEW LOWEST! Rolex Daytona 116500LN Panda: USD 28350.0 (31 listings) (prev low: 28700.0)
   Rolex GMT-Master II 126710BLRO Pepsi: EUR 19650.0 (48 listings) (first record)
   Rolex GMT-Master II 126710BLNR Batman: EUR 17120.0 (52 listings) (first record)

------------------------------------------------------------
✅ Done. Exported 4 models to data/exports/rolex_prices_2026-07-29.csv
DB: data/prices.db
------------------------------------------------------------
```

---

### 📦 Project Structure

```
rolex-price-monitor/
├── src/
│   ├── __init__.py
│   └── scraper.py          # Main logic: scraper, parser, storage, export
├── data/
│   ├── prices.db           # SQLite history (auto-created)
│   └── exports/            # daily CSV snapshots
│       ├── rolex_prices_YYYY-MM-DD.csv
│       └── latest.csv
├── logs/                   # daily logs + debug HTML dumps
├── requirements.txt
├── config.example.py       # Template for client customization
├── .gitignore
├── README.md
└── LICENSE
```

### 🏗 Architecture

1.  **Session Layer:** `requests.Session` + rotating UA + polite delay
2.  **Parser Layer (Self-Healing):**
    - V1: CSS selectors for article cards (`js-article-item`, `article-item-container`)
    - V2: JSON-LD extraction (`application/ld+json` offers)
    - V3: Regex fallback for price patterns
    - On failure → saves `logs/debug_MODEL_TIMESTAMP.html` for selector health check
3.  **Storage Layer:** SQLite `price_history` with index on `(model, timestamp)`
4.  **Logic Layer:** Compare current lowest vs. `MIN(lowest_price)` history → flag `is_new_low`
5.  **Export Layer:** CSV daily + latest

### ⚙️ Customization for Clients

```python
# src/scraper.py or config.py
TARGETS = ["Rolex Datejust 126334", "Rolex Oyster Perpetual 124300"]
DELAY_MIN = 3.0 # more polite
```

**Cron (run daily at 9am):**
```bash
0 9 * * * /usr/bin/python3 /path/to/rolex-price-monitor/src/scraper.py >> /path/to/logs/cron.log 2>&1
```

### 📈 Premium Features You Can Offer (Upsell)

- Telegram / Email / Discord alerts on new low
- Price trend charts: `pandas` → `matplotlib` / `plotly`
- Web Dashboard: Streamlit / FastAPI
- Multi-currency normalization via exchangerate.host API
- Proxy rotation + Dockerized deployment
- Excel report with formatting

Snippet for Telegram (PRO):
```python
# if snapshot.is_new_low:
#   requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage", ...)
```

### 🛡️ Important Notes / Compliance

This tool is for **personal portfolio tracking / low-volume monitoring**.

- Chrono24 ToS restricts high-frequency scraping. Implementation uses polite delays (1 req per 2-5 sec) and low volume.
- Recommend clients verify ToS for commercial use.
- Includes Selector Health Check guide in code comments + auto-debug dump.

### 🧪 Tech Stack

- Python 3.9+
- Requests, BeautifulSoup4 + lxml
- SQLite3, csv, logging, argparse

### License

MIT — free for commercial resale as part of your service.

---
**Built by Sergey Osyka | Senior Python Engineer | Optimized for Upwork / Fiverr delivery**
For portfolio demo: use `--demo` flag — client can see full flow without triggering anti-bot.
