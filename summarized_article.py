"""
=============================================================
Prothom Alo - Article Summarizer  (No API needed)
=============================================================
Reads : translated_output_clean.json
Writes: summarized_articles.csv

CSV columns:
    article_no | hash_id | article_url | headline_english
    summary | published_date | image_url | image_caption_english

Run : python article_summarizer.py
      (no API key, no installation needed)
"""

import re
import csv
import json
import logging
from pathlib import Path

# =============================================================
# ✅  CHANGE ONLY THESE IF NEEDED
# =============================================================
INPUT_FILE  = "translated_output_clean.json"
OUTPUT_FILE = "summarized_articles.csv"

# =============================================================
# Logging
# =============================================================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


# =============================================================
# Summarise by extracting first 3 sentences from body
# =============================================================
def summarize_article(article: dict) -> str:
    body = (article.get("body_content_english") or "").strip()

    if not body:
        # Fallback to headline if body is empty
        return article.get("headline_english", "")

    # Split into sentences
    sentences = re.split(r'(?<=[.!?])\s+', body)

    # Take first 3 sentences
    summary = " ".join(sentences[:3]).strip()

    return summary


# =============================================================
# Main
# =============================================================
def main():
    # Load JSON
    log.info("Loading: %s", INPUT_FILE)
    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        articles = json.load(f)
    log.info("Total articles: %d", len(articles))

    # CSV setup
    output_path = Path(OUTPUT_FILE)
    csv_columns = [
        "article_no",
        "hash_id",
        "article_url",
        "headline_english",
        "summary",
        "published_date",
        "image_url",
        "image_caption_english",
    ]

    with open(output_path, "w", encoding="utf-8", newline="") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=csv_columns)
        writer.writeheader()

        for i, article in enumerate(articles, start=1):
            hid = article.get("hash_id", f"unknown-{i}")
            log.info("[%d/%d] %s", i, len(articles), hid)

            summary = summarize_article(article)

            writer.writerow({
                "article_no":            article.get("article_no", ""),
                "hash_id":               hid,
                "article_url":           article.get("article_url", ""),
                "headline_english":      article.get("headline_english", ""),
                "summary":               summary,
                "published_date":        article.get("published_date", ""),
                "image_url":             article.get("image_url", ""),
                "image_caption_english": article.get("image_caption_english", ""),
            })

    log.info("=" * 50)
    log.info("Done! Saved to: %s", output_path.resolve())
    log.info("Total rows: %d", len(articles))
    log.info("=" * 50)


if __name__ == "__main__":
    main()