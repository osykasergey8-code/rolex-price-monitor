"""
Rolex Price Monitor - Chrono24 Tracker (Demo / Portfolio Edition)
Author: Sergey Osyka
Architecture: Production-ready scraper with anti-bot, self-healing parser, SQLite history

Usage:
    python src/scraper.py --demo                    # Run with mock data (for GitHub demo)
    python src/scraper.py --targets "Rolex Pepsi" "Rolex Daytona Panda"
"""

import argparse
import csv
import json
import logging
import random
import re
import sqlite3
import time
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

import requests
from bs4 import BeautifulSoup

# --- Configuration ---
BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "prices.db"
EXPORT_DIR = BASE_DIR / "data" / "exports"
LOG_DIR = BASE_DIR / "logs"

# Default targets - client can edit or pass via CLI
TARGETS: List[str] = [
    "Rolex Submariner Date 126610LN",
    "Rolex Daytona 116500LN Panda",
    "Rolex GMT-Master II 126710BLRO Pepsi",
    "Rolex GMT-Master II 126710BLNR Batman",
]

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_2_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
]

DELAY_MIN = 2.0
DELAY_MAX = 5.0
REQUEST_TIMEOUT = 15

@dataclass
class PriceSnapshot:
    model: str
    lowest_price: float
    currency: str
    listings_count: int
    timestamp: str
    url: str
    is_new_low: bool = False

def setup_logging() -> logging.Logger:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOG_DIR / f"scraper_{datetime.now().strftime('%Y-%m-%d')}.log"
    
    logger = logging.getLogger("rolex-monitor")
    logger.setLevel(logging.INFO)
    
    if not logger.handlers:
        fh = logging.FileHandler(log_file, encoding='utf-8')
        fh.setLevel(logging.INFO)
        ch = logging.StreamHandler()
        ch.setLevel(logging.INFO)
        formatter = logging.Formatter('%(asctime)s [%(levelname)s] %(message)s', datefmt='%Y-%m-%d %H:%M:%S')
        fh.setFormatter(formatter)
        ch.setFormatter(formatter)
        logger.addHandler(fh)
        logger.addHandler(ch)
    
    return logger

logger = setup_logging()

def get_random_headers() -> dict:
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Referer": "https://www.chrono24.com/",
        "DNT": "1",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
    }

def create_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(get_random_headers())
    return session

def build_search_url(query: str) -> str:
    # Chrono24 sorts by price asc with sortorder=1
    encoded = requests.utils.quote(query)
    return f"https://www.chrono24.com/search/index.htm?query={encoded}&sortorder=1&dosearch=true&searchexplain=1"

def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS price_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                model TEXT NOT NULL,
                lowest_price REAL NOT NULL,
                currency TEXT NOT NULL,
                listings_count INTEGER NOT NULL,
                timestamp TEXT NOT NULL,
                url TEXT NOT NULL,
                is_new_low INTEGER DEFAULT 0
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_model_ts ON price_history(model, timestamp)")
        conn.commit()
    logger.info(f"DB initialized at {DB_PATH}")

def get_previous_lowest(model: str) -> Optional[float]:
    try:
        with sqlite3.connect(DB_PATH) as conn:
            cur = conn.execute(
                "SELECT MIN(lowest_price) FROM price_history WHERE model = ?", (model,)
            )
            row = cur.fetchone()
            return row[0] if row and row[0] is not None else None
    except Exception as e:
        logger.warning(f"DB read failed for {model}: {e}")
        return None

def save_snapshot(snapshot: PriceSnapshot):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            INSERT INTO price_history (model, lowest_price, currency, listings_count, timestamp, url, is_new_low)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            snapshot.model, snapshot.lowest_price, snapshot.currency,
            snapshot.listings_count, snapshot.timestamp, snapshot.url,
            int(snapshot.is_new_low)
        ))
        conn.commit()

# --- Self-Healing Parser (3 strategies) ---

def extract_price_from_text(text: str) -> Tuple[Optional[float], Optional[str]]:
    """
    Extract price and currency from raw text.
    Supports EUR $, USD, etc.
    """
    if not text:
        return None, None
    # Normalize: 12.500, 12,500 -> 12500
    text = text.strip()
    # Pattern: $ 28,500 or EUR 12.500 or 12 500 €
    currency_map = {"$": "USD", "€": "EUR", "EUR": "EUR", "USD": "USD", "£": "GBP"}
    
    # Try to find currency
    curr = "EUR" # default for Chrono24 EU
    for symbol, code in currency_map.items():
        if symbol in text:
            curr = code
            break
    
    # Extract number
    match = re.search(r"[\d\s.,]+", text)
    if not match:
        return None, None
    num_str = match.group(0)
    # Clean: remove spaces, handle comma/dot
    # Heuristic: if both , and . present, last separator is decimal
    num_str = num_str.replace(" ", "")
    if "," in num_str and "." in num_str:
        if num_str.rfind(",") > num_str.rfind("."):
            num_str = num_str.replace(".", "").replace(",", ".")
        else:
            num_str = num_str.replace(",", "")
    elif "," in num_str:
        # 12,500 -> 12500 if no decimal part, else 12,50 -> 12.5
        parts = num_str.split(",")
        if len(parts[-1]) == 3: # thousand separator
            num_str = num_str.replace(",", "")
        else:
            num_str = num_str.replace(",", ".")
    
    try:
        return float(num_str), curr
    except ValueError:
        return None, None

def parse_strategy_v1(soup: BeautifulSoup) -> List[Tuple[float, str]]:
    """Strategy 1: Current Chrono24 layout 2024-2026 - article cards"""
    results = []
    # Multiple selector candidates
    selectors = [
        "div.js-article-item",
        "article.article-item-container",
        "[data-article-id]",
        ".article-item"
    ]
    articles = []
    for sel in selectors:
        articles = soup.select(sel)
        if articles:
            logger.info(f"Strategy V1 hit with selector: {sel} ({len(articles)} items)")
            break
    
    for art in articles[:50]:
        price_el = art.select_one(".text-bold, .article-price, [data-price], .price")
        if price_el:
            price, curr = extract_price_from_text(price_el.get_text())
            if price:
                results.append((price, curr))
    return results

def parse_strategy_v2(soup: BeautifulSoup) -> List[Tuple[float, str]]:
    """Strategy 2: JSON-LD / embedded data"""
    results = []
    scripts = soup.find_all("script", type="application/ld+json")
    for script in scripts:
        try:
            data = json.loads(script.string or "")
            # Handle list or dict
            items = data if isinstance(data, list) else [data]
            for item in items:
                if isinstance(item, dict) and "offers" in item:
                    offers = item["offers"]
                    if isinstance(offers, dict) and "lowPrice" in offers:
                        price = float(offers["lowPrice"])
                        curr = offers.get("priceCurrency", "EUR")
                        results.append((price, curr))
        except Exception:
            continue
    if results:
        logger.info(f"Strategy V2 hit: {len(results)} prices from JSON-LD")
    return results

def parse_strategy_v3(html: str) -> List[Tuple[float, str]]:
    """Strategy 3: Regex fallback - last resort"""
    results = []
    # Look for patterns like "price": "12500" or EUR 12.500
    patterns = [
        r'"price"\s*:\s*"?(?P<price>[\d.,]+)"?\s*,\s*"priceCurrency"\s*:\s*"(?P<curr>[A-Z]{3})"',
        r'(?P<curr>EUR|USD|\$|€)\s*(?P<price>[\d\s.,]{4,})',
    ]
    for pat in patterns:
        for m in re.finditer(pat, html):
            price, curr = extract_price_from_text(m.group(0))
            if price and price > 1000: # filter noise - Rolex is > 1k
                results.append((price, curr or "EUR"))
    if results:
        logger.info(f"Strategy V3 hit: {len(results)} prices via regex")
    return results

def parse_listings(html: str) -> Tuple[Optional[float], str, int]:
    soup = BeautifulSoup(html, "lxml")
    all_prices: List[Tuple[float, str]] = []

    # Try in order
    for strategy in [parse_strategy_v1, parse_strategy_v2]:
        prices = strategy(soup)
        if prices:
            all_prices.extend(prices)
            break
    
    if not all_prices:
        all_prices = parse_strategy_v3(html)

    if not all_prices:
        return None, "EUR", 0

    # Filter outliers (Rolex realistic range 3k-200k)
    filtered = [(p, c) for p, c in all_prices if 3000 <= p <= 250000]
    if not filtered:
        filtered = all_prices

    filtered.sort(key=lambda x: x[0])
    lowest_price, currency = filtered[0]
    return lowest_price, currency, len(filtered)

def save_debug_html(model: str, html: str):
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        safe_name = re.sub(r'[^a-zA-Z0-9_-]', '_', model)
        path = LOG_DIR / f"debug_{safe_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
        path.write_text(html[:200000], encoding='utf-8') # limit size
        logger.warning(f"Saved debug HTML to {path}")
    except Exception as e:
        logger.error(f"Failed to save debug HTML: {e}")

def scrape_model(model: str, session: requests.Session, demo_mode: bool = False) -> PriceSnapshot:
    timestamp = datetime.now().isoformat()
    url = build_search_url(model)

    if demo_mode:
        # Mock realistic data for portfolio demo without hitting Chrono24
        base_prices = {
            "Submariner": 13500, "Daytona": 28500, "Pepsi": 19800,
            "Batman": 17200, "Datejust": 8500, "Oyster": 7200
        }
        base = 15000
        for k, v in base_prices.items():
            if k.lower() in model.lower():
                base = v
                break
        mock_price = base + random.randint(-400, 400)
        mock_currency = random.choice(["EUR", "USD"])
        mock_count = random.randint(25, 95)
        logger.info(f"[DEMO] {model}: {mock_currency} {mock_price} ({mock_count} listings)")
        time.sleep(0.3)
        return PriceSnapshot(
            model=model, lowest_price=float(mock_price), currency=mock_currency,
            listings_count=mock_count, timestamp=timestamp, url=url
        )

    try:
        logger.info(f"Scraping: {model} -> {url}")
        time.sleep(random.uniform(DELAY_MIN, DELAY_MAX))
        
        resp = session.get(url, headers=get_random_headers(), timeout=REQUEST_TIMEOUT)
        
        if resp.status_code == 403 or "captcha" in resp.text.lower() or "blocked" in resp.text.lower():
            logger.warning(f"Possible bot detection for {model}: status {resp.status_code}")
            save_debug_html(model, resp.text)
            raise RuntimeError("Blocked by anti-bot (403/captcha)")

        resp.raise_for_status()
        
        lowest, curr, count = parse_listings(resp.text)

        if lowest is None:
            logger.warning(f"No price found for {model}, saving debug")
            save_debug_html(model, resp.text)
            raise ValueError("Parser failed - no price extracted (layout changed?)")

        return PriceSnapshot(
            model=model, lowest_price=lowest, currency=curr,
            listings_count=count, timestamp=timestamp, url=url
        )

    except Exception as e:
        logger.error(f"Failed to scrape {model}: {e}")
        # Return placeholder to keep pipeline alive
        return PriceSnapshot(
            model=model, lowest_price=0.0, currency="EUR",
            listings_count=0, timestamp=timestamp, url=url
        )

def export_csv(snapshots: List[PriceSnapshot]):
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    date_str = datetime.now().strftime("%Y-%m-%d")
    dated_file = EXPORT_DIR / f"rolex_prices_{date_str}.csv"
    latest_file = EXPORT_DIR / "latest.csv"

    fieldnames = ["model", "lowest_price", "currency", "listings_count", "timestamp", "url", "is_new_low"]

    for path in [dated_file, latest_file]:
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for s in snapshots:
                writer.writerow(asdict(s))
    
    logger.info(f"Exported CSV: {dated_file} and {latest_file}")
    return dated_file

def main():
    parser = argparse.ArgumentParser(description="Rolex Price Monitor - Chrono24 Tracker")
    parser.add_argument("--targets", nargs="+", help="List of Rolex models to track")
    parser.add_argument("--demo", action="store_true", help="Run in demo mode with mock data (no requests)")
    args = parser.parse_args()

    targets = args.targets if args.targets else TARGETS
    demo_mode = args.demo

    init_db()
    session = create_session()

    print("\n" + "="*60)
    print(f"ROLEX PRICE MONITOR - {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"Mode: {'DEMO (mock data)' if demo_mode else 'LIVE'} | Models: {len(targets)}")
    print("="*60 + "\n")

    snapshots: List[PriceSnapshot] = []

    for model in targets:
        prev_low = get_previous_lowest(model)
        snap = scrape_model(model, session, demo_mode=demo_mode)

        if snap.lowest_price > 0:
            is_new_low = prev_low is None or snap.lowest_price < prev_low
            snap.is_new_low = is_new_low
            save_snapshot(snap)
            snapshots.append(snap)

            status_icon = "🔥 NEW LOWEST!" if is_new_low else "  "
            prev_str = f"(prev low: {prev_low})" if prev_low else "(first record)"
            print(f"{status_icon} {snap.model}: {snap.currency} {snap.lowest_price:.1f} ({snap.listings_count} listings) {prev_str}")
            logger.info(f"Saved: {model} -> {snap.currency} {snap.lowest_price}")
        else:
            print(f"⚠️  {model}: FAILED to parse")

    if snapshots:
        csv_path = export_csv(snapshots)
        print("\n" + "-"*60)
        print(f"✅ Done. Exported {len(snapshots)} models to {csv_path}")
        print(f"DB: {DB_PATH}")
        print("-"*60 + "\n")
    else:
        print("\n⚠️ No data collected. Check logs/ folder.\n")

if __name__ == "__main__":
    main()
