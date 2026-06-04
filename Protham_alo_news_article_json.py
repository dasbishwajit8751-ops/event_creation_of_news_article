# -*- coding: utf-8 -*-

import pandas as pd
import requests
from bs4 import BeautifulSoup
import json
from datetime import datetime
import re
import time

# =========================
# CONFIG
# =========================

CSV_FILE = r"D:\another_project\prothom_alo_links.csv"
OUTPUT_JSON = r"D:\another_project\prothom_alo_articles.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0"
}

# =========================
# LOAD CSV
# =========================

df = pd.read_csv(CSV_FILE)

# CHANGE COLUMN NAME IF NEEDED
URL_COLUMN = "url"

# =========================
# HELPER FUNCTIONS
# =========================

def clean_text(text):

    if not text:
        return ""

    text = re.sub(r'\s+', ' ', text)

    return text.strip()


# CUSTOM HASH FORMAT
# Example:
# prothom_alo-12-05-2026-08:12:30-0001

def generate_hash(
    source_name,
    published_date,
    published_time,
    article_no
):

    return (
        f"{source_name}-"
        f"{published_date}-"
        f"{published_time}-"
        f"{article_no}"
    )

# =========================
# SCRAPE FUNCTION
# =========================

def scrape_article(url, article_no):

    try:

        response = requests.get(
            url,
            headers=HEADERS,
            timeout=20
        )

        response.raise_for_status()

        soup = BeautifulSoup(
            response.text,
            "html.parser"
        )

        # =====================================
        # HEADLINE
        # =====================================

        headline = ""

        h1 = soup.find("h1")

        if h1:

            headline = clean_text(
                h1.get_text()
            )

        # =====================================
        # REPORTER NAME
        # =====================================

        reporter_name = ""

        reporter_selectors = [

            {
                "tag": "span",
                "class_": re.compile(
                    r"author|writer|reporter",
                    re.I
                )
            },

            {
                "tag": "div",
                "class_": re.compile(
                    r"author|writer|reporter",
                    re.I
                )
            },

            {
                "tag": "a",
                "class_": re.compile(
                    r"author|writer|reporter",
                    re.I
                )
            }
        ]

        for selector in reporter_selectors:

            reporter_tag = soup.find(
                selector["tag"],
                class_=selector["class_"]
            )

            if reporter_tag:

                reporter_name = clean_text(
                    reporter_tag.get_text()
                )

                break

        # =====================================
        # BODY CONTENT
        # =====================================

        body_list = []

        paragraphs = soup.find_all("p")

        for p in paragraphs:

            txt = clean_text(
                p.get_text()
            )

            # Ignore short text
            if len(txt) > 30:

                body_list.append(txt)

        body_content = "\n".join(body_list)

        # =====================================
        # PUBLISHED DATE & TIME
        # =====================================

        article_published_date = ""
        article_published_time = ""

        time_tag = soup.find("time")

        if time_tag:

            datetime_value = time_tag.get(
                "datetime"
            )

            if datetime_value:

                try:

                    dt = datetime.fromisoformat(
                        datetime_value.replace(
                            "Z",
                            "+00:00"
                        )
                    )

                    article_published_date = dt.strftime(
                        "%d-%m-%Y"
                    )

                    article_published_time = dt.strftime(
                        "%H:%M:%S"
                    )

                except:
                    pass

        # =====================================
        # ARTICLE IMAGE
        # =====================================

        article_image = ""
        image_caption = ""

        meta_img = soup.find(
            "meta",
            property="og:image"
        )

        if meta_img and meta_img.get("content"):

            article_image = meta_img["content"]

        figcaption = soup.find(
            "figcaption"
        )

        if figcaption:

            image_caption = clean_text(
                figcaption.get_text()
            )

        # =====================================
        # SCRAPED DATE & TIME
        # =====================================

        now = datetime.now()

        scraped_date = now.strftime(
            "%d-%m-%Y"
        )

        scraped_time = now.strftime(
            "%H:%M:%S"
        )

        # =====================================
        # HASH ID
        # =====================================

        hash_id = generate_hash(
            "prothom_alo",
            article_published_date,
            article_published_time,
            article_no
        )

        # =====================================
        # FINAL JSON DATA
        # =====================================

        article_data = {

            "Article_number": article_no,

            "hash_id": hash_id,

            "article_url": url,

            "headline": headline,

            "reporter_name": reporter_name,

            "body_content": body_content,

            "article_published_date": article_published_date,

            "article_published_time": article_published_time,

            "scraped_date": scraped_date,

            "scraped_time": scraped_time,

            "article_image": article_image,

            "image_caption": image_caption
        }

        print(f"[SUCCESS] {article_no}")

        return article_data

    except Exception as e:

        print(f"\n[ERROR] {url}")
        print(e)

        return None

# =========================
# MAIN SCRAPING
# =========================

all_articles = []

for idx, row in df.iterrows():

    try:

        url = str(
            row[URL_COLUMN]
        ).strip()

        # Skip empty URLs
        if not url or url == "nan":

            continue

        # ARTICLE NUMBER
        # Example: 0001

        article_no = str(
            idx + 1
        ).zfill(4)

        data = scrape_article(
            url,
            article_no
        )

        if data:

            all_articles.append(data)

        # Delay to avoid blocking
        time.sleep(1)

    except Exception as e:

        print(f"[ROW ERROR] {e}")

# =========================
# SAVE JSON
# =========================

with open(
    OUTPUT_JSON,
    "w",
    encoding="utf-8"
) as f:

    json.dump(
        all_articles,
        f,
        ensure_ascii=False,
        indent=4
    )

# =========================
# DONE
# =========================

print("\n===================================")
print("JSON FILE SAVED SUCCESSFULLY")
print("===================================")

print(f"Location: {OUTPUT_JSON}")

print(f"Total Articles: {len(all_articles)}")