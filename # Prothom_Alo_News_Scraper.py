"""
Prothom Alo - Last 5 Days News Articles

Install:
    pip install requests beautifulsoup4 lxml

Run:
    python prothom_alo_last5days.py
"""

import requests
import csv
import time
import random

from bs4 import BeautifulSoup
from datetime import datetime, timedelta, timezone
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────

BASE_URL = "https://www.prothomalo.com"

SITEMAP_URL = f"{BASE_URL}/sitemap.xml"

OUTPUT_FILE = "prothom_alo_last5days_news.csv"

CUTOFF = datetime.now(timezone.utc) - timedelta(days=5)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0 Safari/537.36"
    )
}


# ─────────────────────────────────────────────
# SESSION
# ─────────────────────────────────────────────

session = requests.Session()

session.headers.update(HEADERS)

retry = Retry(
    total=3,
    backoff_factor=1,
    status_forcelist=[429, 500, 502, 503, 504]
)

adapter = HTTPAdapter(max_retries=retry)

session.mount("http://", adapter)
session.mount("https://", adapter)


# ─────────────────────────────────────────────
# REQUEST
# ─────────────────────────────────────────────

def get(url, timeout=25):

    try:

        r = session.get(url, timeout=timeout)

        r.raise_for_status()

        r.encoding = "utf-8"

        return r

    except Exception as e:

        print(f"[!] Failed: {url}")

        print(f"    Error: {e}")

        return None


# ─────────────────────────────────────────────
# COLLECT LINKS
# ─────────────────────────────────────────────

def collect_links():

    links = {}

    print("Fetching sitemap index...\n")

    r = get(SITEMAP_URL)

    if not r:
        return links

    soup = BeautifulSoup(r.content, "xml")

    sitemap_tags = soup.find_all("sitemap")

    sitemap_urls = []

    for tag in sitemap_tags:

        loc = tag.find("loc")

        if loc:
            sitemap_urls.append(loc.text.strip())

    print(f"Found {len(sitemap_urls)} sitemap files\n")

    for sm_url in sitemap_urls:

        try:

            r = get(sm_url)

            if not r:
                continue

            sm_soup = BeautifulSoup(r.content, "xml")

            urls = sm_soup.find_all("url")

            added = 0

            for u in urls:

                loc_tag = u.find("loc")
                lastmod_tag = u.find("lastmod")

                if not loc_tag or not lastmod_tag:
                    continue

                article_url = loc_tag.text.strip()

                try:

                    pub_date = datetime.fromisoformat(
                        lastmod_tag.text.strip().replace("Z", "+00:00")
                    )

                except:
                    continue

                if pub_date >= CUTOFF:

                    links[article_url] = pub_date

                    added += 1

            print(f"✓ Recent articles: {added}")

        except Exception as e:

            print(f"[!] Failed sitemap: {sm_url}")

            print(f"    Error: {e}")

        time.sleep(0.2)

    return links


# ─────────────────────────────────────────────
# PARSE ARTICLE
# ─────────────────────────────────────────────

def parse_article(url):

    r = get(url)

    if not r:
        return None

    soup = BeautifulSoup(r.text, "html.parser")

    # TITLE
    title = ""

    h1 = soup.find("h1")

    if h1:
        title = h1.get_text(strip=True)

    # BODY
    body = ""

    article_tag = soup.find("article")

    if article_tag:

        paragraphs = article_tag.find_all("p")

        body = "\n".join(
            p.get_text(strip=True)
            for p in paragraphs
            if len(p.get_text(strip=True)) > 20
        )

    if not title or not body:
        return None

    return title, body


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def main():

    print("=" * 60)

    print("PROTHOM ALO LAST 5 DAYS NEWS ARTICLES")

    print("=" * 60)

    print(
        f"\nCutoff date: "
        f"{CUTOFF.strftime('%Y-%m-%d %H:%M UTC')}\n"
    )

    links = collect_links()

    print(f"\nTotal recent article links: {len(links)}\n")

    if not links:

        print("No articles found.")

        return

    saved = 0
    failed = 0

    with open(
        OUTPUT_FILE,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as f:

        writer = csv.writer(f)

        writer.writerow([
            "url",
            "published_date",
            "title",
            "body"
        ])

        for url, pub_date in links.items():

            result = parse_article(url)

            if result:

                title, body = result

                writer.writerow([
                    url,
                    pub_date.strftime("%Y-%m-%d %H:%M UTC"),
                    title,
                    body
                ])

                saved += 1

            else:

                failed += 1

            time.sleep(random.uniform(0.5, 1.0))

    print("\n" + "=" * 60)

    print(f"✅ Saved articles : {saved}")

    print(f"❌ Failed articles: {failed}")

    print(f"📄 Output file    : {OUTPUT_FILE}")

    print("=" * 60)


# ─────────────────────────────────────────────

if __name__ == "__main__":
    main()