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
import urllib.robotparser as robotparser
import argparse

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright


DEFAULT_URL = (
    "https://www.polovniautomobili.com/auto-oglasi/pretraga"
    "?page=3&sort=price_asc&city_distance=0&showOldNew=all&without_price=1&date_limit=1"
)


def get_robots_info(url: str):
    """Return a RobotFileParser (or None) and the raw robots.txt content.

    We'll use RobotFileParser.can_fetch to determine if crawling is allowed for '*'.
    """
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    text = ""
    try:
        r = requests.get(robots_url, timeout=10)
        if r.status_code == 200:
            text = r.text
    except Exception:
        text = ""

    rp = None
    if text:
        rp = robotparser.RobotFileParser()
        try:
            rp.parse(text.splitlines())
        except Exception:
            rp = None

    return rp, text


def parse_crawl_delay(robots_text: str, agent: str = "*"):
    """Try to extract a Crawl-delay value for the given user-agent from robots.txt text.

    Returns integer seconds or None if not found.
    """
    if not robots_text:
        return None
    lines = [l.strip() for l in robots_text.splitlines()]
    agent = agent.lower()
    in_group = False
    for line in lines:
        if line.lower().startswith("user-agent:"):
            ua = line.split(":", 1)[1].strip().lower()
            in_group = (ua == agent or ua == "*")
            continue
        if in_group and line.lower().startswith("crawl-delay:"):
            try:
                return int(line.split(":", 1)[1].strip())
            except Exception:
                return None
        if line.lower().startswith("user-agent:"):
            in_group = False
    return None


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


def run(url: str = DEFAULT_URL, ignore_robots: bool = False):
    print("Checking robots.txt for crawl rules...")
    rp, robots_text = get_robots_info(url)

    parsed = urlparse(url)
    path = parsed.path or "/"

    if not ignore_robots and rp is not None:
        try:
            allowed = rp.can_fetch("*", path)
        except Exception:
            allowed = True
        if not allowed:
            print("robots.txt disallows crawling the requested URL. Aborting.")
            return

    # honor crawl-delay if provided (best-effort)
    crawl_delay = parse_crawl_delay(robots_text, agent="*")
    if crawl_delay is None:
        crawl_delay = 2  # fallback default
    print(f"Crawl delay to respect: {crawl_delay}s")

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
    parser = argparse.ArgumentParser(description="Scrape polovniautomobili listings")
    parser.add_argument("url", nargs="?", default=DEFAULT_URL, help="Target URL to scrape")
    parser.add_argument("--ignore-robots", action="store_true", help="Ignore robots.txt and force scraping")
    args = parser.parse_args()

    run(args.url, ignore_robots=args.ignore_robots)
