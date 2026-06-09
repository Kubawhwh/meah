"""
Lightweight scraper for polovniautomobili.com using Playwright.

Usage:
  python scrape_polovnia.py [URL]

Notes:
- This script uses Playwright to run a real browser (recommended) which helps bypass Cloudflare blocks that reject plain HTTP clients.
- Respect the site's robots.txt and rate limits. The script checks robots.txt and aborts if the site disallows scraping.
"""
import re
import sys
import time
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright


DEFAULT_URL = (
    "https://www.polovniautomobili.com/auto-oglasi/pretraga"
    "?page=3&sort=price_asc&city_distance=0&showOldNew=all&without_price=1&date_limit=1"
)


def check_robots(url: str) -> str:
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        r = requests.get(robots_url, timeout=10)
        return r.text if r.status_code == 200 else ""
    except Exception:
        return ""


def extract_from_html(html: str):
    soup = BeautifulSoup(html, "html.parser")

    link_regex = re.compile(r"/auto-oglasi/")
    anchors = soup.find_all("a", href=link_regex)

    seen = set()
    results = []
    for a in anchors:
        href = a.get("href")
        if not href:
            continue
        if href.startswith("/"):
            href = f"https://www.polovniautomobili.com{href}"
        if href in seen:
            continue
        seen.add(href)

        container = a
        for _ in range(5):
            if container.name in ("article", "li", "div", "section"):
                break
            if container.parent is None:
                break
            container = container.parent

        text = container.get_text(" ", strip=True)

        year_match = re.search(r"\b(19|20)\d{2}\b", text)
        year = int(year_match.group(0)) if year_match else None

        price = None
        currency = None

        m = re.search(r"€\s?([\d\s\.,]+)", text)
        if m:
            price = int(re.sub(r"[^0-9]", "", m.group(1)))
            currency = "EUR"
        else:
            m2 = re.search(r"([\d\s\.,]+)\s*(?:din|RSD|rsd)\b", text)
            if m2:
                price = int(re.sub(r"[^0-9]", "", m2.group(1)))
                currency = "RSD"
            else:
                m3 = re.search(r"(?<!\d)(\d{1,3}(?:[.,\s]\d{3})+)(?!\d)", text)
                if m3:
                    price = int(re.sub(r"[^0-9]", "", m3.group(1)))
                    currency = "UNKNOWN"

        results.append({"href": href, "year": year, "price": price, "currency": currency})

    return results


def run(url: str = DEFAULT_URL):
    print("Checking robots.txt for crawl rules...")
    robots = check_robots(url)
    if robots and "Disallow: /" in robots:
        print("robots.txt disallows crawling the site. Aborting.")
        return

    print("Launching Playwright browser (this opens a real browser) — this helps with Cloudflare.")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False, args=["--disable-blink-features=AutomationControlled"])  # headful recommended
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/115.0.0.0 Safari/537.36"
            )
        )
        page = context.new_page()
        try:
            page.goto(url, wait_until="networkidle", timeout=60000)
        except Exception as e:
            print("Navigation error:", e)
            browser.close()
            return

        time.sleep(2)
        html = page.content()
        browser.close()

    results = extract_from_html(html)

    prices = [r["price"] for r in results if r["price"] is not None]
    years = [r["year"] for r in results if r["year"] is not None]

    print(f"Total listings found (candidates): {len(results)}")
    print(f"Prices parsed: {len(prices)}, Years parsed: {len(years)}")
    if prices:
        print(f"Average price (raw): {sum(prices)/len(prices):.2f}")
    if years:
        print(f"Average year: {sum(years)/len(years):.2f}")

    for r in results[:30]:
        print(r)


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_URL
    run(target)
