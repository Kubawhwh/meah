# polovniautomobili scraper

This small scraper uses Playwright to load the page in a real browser and BeautifulSoup to extract numbers (price/year) from the rendered HTML.

Setup (Windows / PowerShell):

1. Create a venv and activate it:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

2. Install requirements and Playwright browsers:

```powershell
pip install -r requirements.txt
playwright install
```

3. Run the scraper:

```powershell
python scrape_polovnia.py
```

Notes:

- The site blocks simple HTTP clients (403 / Cloudflare). Using Playwright with a real browser usually works but still respect robots.txt and rate limits.
- This script is a small prototype: extraction rules are fuzzy and may capture wrong numbers (e.g., mileage). Improve by inspecting the page and writing targeted selectors.
