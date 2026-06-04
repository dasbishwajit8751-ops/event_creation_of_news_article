# =====================================================
# IMPORTS
# =====================================================

import json
import re
import time
import threading
import pandas as pd
from tqdm import tqdm
from deep_translator import GoogleTranslator
import random
import os
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

# =====================================================
# FILE PATHS
# =====================================================

INPUT_FILE = "D:/another_project/Prothom_alo_first_database_csv.csv"
OUTPUT_FILE = "D:/another_project/translated_output.json"
CHECKPOINT_FILE = "D:/another_project/translation_checkpoint.json"
FAILED_LOG_FILE = "D:/another_project/failed_articles.json"        # Articles that failed translation
EXCLUDED_LOG_FILE = "D:/another_project/excluded_articles.json"    # Articles excluded from output

# =====================================================
# CONFIGURATION
# =====================================================

MAX_ARTICLES = 1450
SAVE_INTERVAL = 100
TEST_MODE = False
TEST_ARTICLES = 10

BASE_DELAY_BETWEEN_ARTICLES = 1.0
MIN_DELAY_BETWEEN_SENTENCES = 0.1
MAX_DELAY_BETWEEN_SENTENCES = 0.5

MAX_API_CALLS_PER_MINUTE = 20
MAX_RETRIES = 5
MAX_CHUNK_SIZE = 4500           # Safe limit under deep_translator's 5000-char cap

MAX_WORKERS_HEADLINES = 3
MAX_WORKERS_BODIES = 1


# =====================================================
# CLEAN TEXT
# =====================================================

def clean_text(text):
    if pd.isna(text):
        return ""
    text = str(text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[\u200c\u200d\u200e\u200f]", " ", text)
    text = re.sub(r"[৷॥]", ".", text)
    text = re.sub(u'[\u2018\u2019]', "'", text)
    text = re.sub(u'[\u201c\u201d]', '"', text)
    return text.strip()


# =====================================================
# GENERATE HASH ID
# =====================================================

def generate_hash_id(published_date, published_time, article_no):
    return f"prothomalo-{published_date}-{published_time}-{article_no}"


# =====================================================
# SMART TRANSLATOR CLASS
# =====================================================

class SmartTranslator:
    def __init__(self):
        self.translator = GoogleTranslator(source='bn', target='en')
        self.api_calls_this_minute = 0
        self.last_api_call_time = time.time()
        self.consecutive_errors = 0
        self.total_api_calls = 0
        self.failed_articles = []
        self._lock = threading.Lock()   # Thread-safe counter

    # --------------------------------------------------
    # RATE LIMITING — thread-safe
    # --------------------------------------------------
    def rate_limit_wait(self):
        with self._lock:
            current_time = time.time()
            time_passed = current_time - self.last_api_call_time

            if time_passed >= 60:
                self.api_calls_this_minute = 0
                self.last_api_call_time = current_time

            if self.api_calls_this_minute >= MAX_API_CALLS_PER_MINUTE:
                wait_time = 60 - time_passed + 2
                print(f"\n    ⚠️  Rate limit hit. Waiting {wait_time:.1f}s...")
                time.sleep(wait_time)
                self.api_calls_this_minute = 0
                self.last_api_call_time = time.time()

    def _increment_api_counter(self):
        with self._lock:
            self.api_calls_this_minute += 1
            self.total_api_calls += 1

    # --------------------------------------------------
    # CORE TRANSLATE — single chunk with retries
    # --------------------------------------------------
    def translate_text_safe(self, text, max_retries=MAX_RETRIES, article_id=None):
        if not text or len(str(text).strip()) == 0:
            return ""

        text = clean_text(text)

        # Safety net: if chunk is still too large, split and recurse
        if len(text) > MAX_CHUNK_SIZE:
            mid = MAX_CHUNK_SIZE
            left = self.translate_text_safe(text[:mid], max_retries, article_id)
            right = self.translate_text_safe(text[mid:], max_retries, article_id)
            return (left + " " + right).strip()

        for attempt in range(max_retries):
            try:
                self.rate_limit_wait()
                time.sleep(random.uniform(0.1, 0.4))   # Jitter for parallel threads

                result = self.translator.translate(text)
                self.consecutive_errors = 0
                self._increment_api_counter()
                return result if result else ""

            except Exception as e:
                error_msg = str(e).lower()
                self.consecutive_errors += 1

                if "429" in error_msg or "too many" in error_msg:
                    wait_time = 45 * (attempt + 1)
                    print(f"\n    ⚠️  429 Rate limited! Waiting {wait_time}s (attempt {attempt+1})...")
                    time.sleep(wait_time)
                    continue

                if attempt < max_retries - 1:
                    wait_time = (2 ** attempt) + random.uniform(1, 4)
                    print(f"\n    ⚠️  Error attempt {attempt+1}/{max_retries}: {str(e)[:60]}. Retry in {wait_time:.1f}s...")
                    time.sleep(wait_time)
                else:
                    failure = {
                        "article_id": article_id,
                        "text_snippet": text[:80],
                        "error": str(e)
                    }
                    self.failed_articles.append(failure)
                    print(f"\n    ❌ Failed after {max_retries} attempts. Logged.")
                    return ""

        return ""

    # --------------------------------------------------
    # SMART SPLIT — never exceeds MAX_CHUNK_SIZE
    # --------------------------------------------------
    def smart_split_text(self, text, max_chunk_size=None):
        if max_chunk_size is None:
            max_chunk_size = MAX_CHUNK_SIZE

        sentences = re.split(r'(?<=[।!?.])\s+', text)
        chunks = []
        current_chunk = []
        current_length = 0

        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue
            sentence_len = len(sentence)

            # Sentence too long — force split by characters
            if sentence_len > max_chunk_size:
                if current_chunk:
                    chunks.append(" ".join(current_chunk))
                    current_chunk = []
                    current_length = 0
                for i in range(0, sentence_len, max_chunk_size):
                    chunks.append(sentence[i:i + max_chunk_size])
                continue

            if current_length + sentence_len + 2 <= max_chunk_size:
                current_chunk.append(sentence)
                current_length += sentence_len + 2
            else:
                if current_chunk:
                    chunks.append(" ".join(current_chunk))
                current_chunk = [sentence]
                current_length = sentence_len + 2

        if current_chunk:
            chunks.append(" ".join(current_chunk))

        return chunks

    # --------------------------------------------------
    # TRANSLATE LONG TEXT — adaptive chunking
    # --------------------------------------------------
    def translate_long_text_adaptive(self, text, article_id=None):
        if not text or len(str(text).strip()) == 0:
            return ""

        text = clean_text(text)
        text_length = len(text)

        if text_length < MAX_CHUNK_SIZE:
            return self.translate_text_safe(text, article_id=article_id)

        chunks = self.smart_split_text(text)
        translated_chunks = []
        total_chunks = len(chunks)

        for chunk_idx, chunk in enumerate(chunks):
            if not chunk.strip() or len(chunk) < 5:
                continue

            if total_chunks > 10 and chunk_idx % 5 == 0:
                print(f"      Chunk {chunk_idx+1}/{total_chunks}...")

            result = self.translate_text_safe(chunk, article_id=article_id)
            translated_chunks.append(result)

            if text_length > 5000 and chunk_idx < total_chunks - 1:
                time.sleep(0.25)

        return " ".join(translated_chunks).strip()

    # --------------------------------------------------
    # BATCH SHORT TEXTS — parallel
    # --------------------------------------------------
    def translate_short_text_batch(self, texts, text_type="text"):
        results = []

        with ThreadPoolExecutor(max_workers=MAX_WORKERS_HEADLINES) as executor:
            future_to_idx = {
                executor.submit(self.translate_text_safe, text): idx
                for idx, text in enumerate(texts)
                if text and len(text.strip()) > 0
            }

            for future in tqdm(as_completed(future_to_idx),
                               total=len(future_to_idx),
                               desc=f"Translating {text_type}"):
                idx = future_to_idx[future]
                try:
                    results.append((idx, future.result()))
                except Exception as e:
                    print(f"  Error in {text_type}[{idx}]: {e}")
                    results.append((idx, ""))

        ordered = [""] * len(texts)
        for idx, res in results:
            ordered[idx] = res
        return ordered

    # --------------------------------------------------
    # RETRY PASS — re-translate empty fields
    # --------------------------------------------------
    def retry_failed_articles(self, output_list):
        """
        After the main loop, find any article where headline_english
        or body_content_english is empty and try again with smaller chunks.
        """
        failed_indices = [
            i for i, item in enumerate(output_list)
            if not item.get("headline_english") or not item.get("body_content_english")
        ]

        if not failed_indices:
            print("\n✅ No failed articles — retry pass skipped!")
            return output_list

        print(f"\n🔁 RETRY PASS: {len(failed_indices)} articles need re-translation...")

        for idx in tqdm(failed_indices, desc="Retrying"):
            item = output_list[idx]
            article_id = item.get("article_no", str(idx))

            # Retry headline
            if not item.get("headline_english") and item.get("headline"):
                print(f"\n  🔄 Retry headline → article {article_id}")
                translated = self.translate_text_safe(
                    item["headline"], max_retries=MAX_RETRIES, article_id=article_id
                )
                output_list[idx]["headline_english"] = translated

            # Retry body with smaller chunks for safety
            if not item.get("body_content_english") and item.get("body_content"):
                print(f"\n  🔄 Retry body → article {article_id} ({len(item['body_content']):,} chars)")
                chunks = self.smart_split_text(item["body_content"], max_chunk_size=800)
                translated_parts = []
                for chunk in chunks:
                    if chunk.strip():
                        part = self.translate_text_safe(chunk, article_id=article_id)
                        translated_parts.append(part)
                        time.sleep(0.5)
                output_list[idx]["body_content_english"] = " ".join(translated_parts).strip()

            time.sleep(2.0)  # Breathing room between retried articles

        return output_list


# =====================================================
# CHECKPOINT FUNCTIONS
# =====================================================

def save_checkpoint(processed_articles, current_index):
    checkpoint = {
        "processed_articles": processed_articles,
        "current_index": current_index,
        "timestamp": datetime.now().isoformat()
    }
    with open(CHECKPOINT_FILE, "w", encoding="utf-8") as f:
        json.dump(checkpoint, f, ensure_ascii=False, indent=2)
    print(f"\n✓ Checkpoint saved: {len(processed_articles)} articles")


def load_checkpoint():
    if os.path.exists(CHECKPOINT_FILE):
        with open(CHECKPOINT_FILE, "r", encoding="utf-8") as f:
            checkpoint = json.load(f)
        print(f"\n📌 Checkpoint found: {len(checkpoint['processed_articles'])} articles done")
        print(f"   Resuming from article {checkpoint['current_index'] + 1}")
        return checkpoint
    return None


# =====================================================
# MAIN
# =====================================================

def main():
    print("=" * 70)
    print("BENGALI → ENGLISH TRANSLATION  |  PROTHOM ALO  |  FINAL VERSION")
    print("=" * 70)

    max_articles = TEST_ARTICLES if TEST_MODE else MAX_ARTICLES
    if TEST_MODE:
        print(f"⚠️  TEST MODE — {TEST_ARTICLES} articles only")

    print(f"📊 Articles to process  : {max_articles}")
    print(f"💾 Save interval        : every {SAVE_INTERVAL} articles")
    print(f"🔒 Max chunk size       : {MAX_CHUNK_SIZE} chars")
    print(f"🔁 Max retries          : {MAX_RETRIES}")
    print(f"🚫 Incomplete articles  : EXCLUDED from output")
    print("=" * 70)

    # Load CSV
    print(f"\n📂 Loading: {INPUT_FILE}")
    try:
        df = pd.read_csv(INPUT_FILE, header=None, quotechar='"', escapechar='\\')
        print(f"✓ {len(df)} rows, {df.shape[1]} columns")
    except Exception as e:
        print(f"❌ Could not load CSV: {e}")
        return

    # Column indices
    HEADLINE_COL      = 4
    REPORTER_COL      = 5
    BODY_COL          = 6
    URL_COL           = 3
    DATE_COL          = 7
    TIME_COL          = 8
    SCRAPED_DATE_COL  = 9
    SCRAPED_TIME_COL  = 10
    IMAGE_URL_COL     = 11
    IMAGE_CAPTION_COL = 12

    if len(df) > max_articles:
        df = df.head(max_articles)

    # Extract valid (written) articles
    print("\n📋 Extracting written articles...")
    headlines, bodies, reporter_names, image_captions, metadata = [], [], [], [], []

    for idx in range(len(df)):
        body_val = df.iloc[idx, BODY_COL] if BODY_COL < df.shape[1] else ""
        body_str = str(body_val) if pd.notna(body_val) else ""

        if body_str and len(clean_text(body_str)) > 50:
            def safe_col(col):
                return clean_text(str(df.iloc[idx, col])) \
                    if col < df.shape[1] and pd.notna(df.iloc[idx, col]) else ""

            headlines.append(safe_col(HEADLINE_COL))
            bodies.append(body_str)
            reporter_names.append(safe_col(REPORTER_COL))
            image_captions.append(safe_col(IMAGE_CAPTION_COL))
            metadata.append({
                'idx': idx,
                'url': safe_col(URL_COL),
                'date': safe_col(DATE_COL),
                'time': safe_col(TIME_COL),
                'scraped_date': safe_col(SCRAPED_DATE_COL),
                'scraped_time': safe_col(SCRAPED_TIME_COL),
                'image_url': safe_col(IMAGE_URL_COL) or None
            })

    total = len(headlines)
    skipped = len(df) - total
    print(f"✓ {total} written articles  |  {skipped} skipped (video/empty)")

    if total == 0:
        print("❌ No valid articles found. Exiting.")
        return

    # Load checkpoint
    checkpoint = load_checkpoint()
    output = []
    start_index = 0

    if checkpoint:
        output = checkpoint["processed_articles"]
        start_index = checkpoint["current_index"]

    # Initialize translator
    translator = SmartTranslator()

    # Prepare translation buckets
    if start_index > 0 and output:
        headlines_en        = [item['headline_english'] for item in output]
        bodies_en           = [item['body_content_english'] for item in output]
        reporters_en        = [item.get('reporter_name_english', '') for item in output]
        captions_en         = [item.get('image_caption_english', '') for item in output]
        remaining_headlines = headlines[start_index:]
        remaining_bodies    = bodies[start_index:]
        remaining_reporters = reporter_names[start_index:]
        remaining_captions  = image_captions[start_index:]
    else:
        headlines_en        = []
        bodies_en           = []
        reporters_en        = []
        captions_en         = []
        remaining_headlines = headlines
        remaining_bodies    = bodies
        remaining_reporters = reporter_names
        remaining_captions  = image_captions

    # ── Headlines (parallel) ──────────────────────────────────────────────
    if remaining_headlines:
        print(f"\n📰 Translating {len(remaining_headlines)} headlines...")
        headlines_en.extend(
            translator.translate_short_text_batch(remaining_headlines, "headlines")
        )

    # ── Reporter names (parallel) ─────────────────────────────────────────
    if remaining_reporters:
        non_empty = [(i, n) for i, n in enumerate(remaining_reporters) if n and n.strip()]
        if non_empty:
            print(f"\n👤 Translating {len(non_empty)} reporter names...")
            idxs = [i for i, _ in non_empty]
            txts = [n for _, n in non_empty]
            translated = translator.translate_short_text_batch(txts, "reporter names")
            temp = [""] * len(remaining_reporters)
            for i, t in zip(idxs, translated):
                temp[i] = t
            reporters_en.extend(temp)
        else:
            reporters_en.extend([""] * len(remaining_reporters))

    # ── Image captions (parallel) ─────────────────────────────────────────
    if remaining_captions:
        non_empty = [(i, c) for i, c in enumerate(remaining_captions) if c and c.strip()]
        if non_empty:
            print(f"\n🖼️  Translating {len(non_empty)} image captions...")
            idxs = [i for i, _ in non_empty]
            txts = [c for _, c in non_empty]
            translated = translator.translate_short_text_batch(txts, "image captions")
            temp = [""] * len(remaining_captions)
            for i, t in zip(idxs, translated):
                temp[i] = t
            captions_en.extend(temp)
        else:
            captions_en.extend([""] * len(remaining_captions))

    # ── Body content (sequential, adaptive) ──────────────────────────────
    print(f"\n📄 Translating {len(remaining_bodies)} body contents...")
    print("=" * 70)

    for i, body in enumerate(tqdm(remaining_bodies, desc="Body", unit="article")):
        current_idx = start_index + i
        body_length = len(str(body))
        article_id = f"{current_idx+1:04d}"

        print(f"\n  📌 Article {current_idx+1}/{total}  |  {body_length:,} chars")

        t0 = time.time()
        translated = translator.translate_long_text_adaptive(body, article_id=article_id)
        elapsed = time.time() - t0

        bodies_en.append(translated or "")

        status = "✓" if translated else "❌ EMPTY"
        print(f"     {status}  →  {len(translated):,} chars in {elapsed:.1f}s")

        delay = 2.0 if body_length > 5000 else (1.0 if body_length > 2000 else BASE_DELAY_BETWEEN_ARTICLES)
        time.sleep(delay)

        # Save checkpoint
        if (current_idx + 1) % SAVE_INTERVAL == 0 or current_idx + 1 == total:
            temp_output = []
            for j in range(current_idx + 1):
                no = f"{j+1:04d}"
                temp_output.append({
                    "article_no": no,
                    "hash_id": generate_hash_id(metadata[j]['date'], metadata[j]['time'], no),
                    "article_url": metadata[j]['url'],
                    "headline": headlines[j],
                    "headline_english": headlines_en[j],
                    "body_content": bodies[j],
                    "body_content_english": bodies_en[j],
                    "published_date": metadata[j]['date'],
                    "published_time": metadata[j]['time'],
                    "scraped_at_date": metadata[j]['scraped_date'],
                    "scraped_at_time": metadata[j]['scraped_time'],
                    "reporter_name": reporter_names[j] or None,
                    "reporter_name_english": reporters_en[j] or None,
                    "image_url": metadata[j]['image_url'],
                    "image_caption": image_captions[j] or None,
                    "image_caption_english": captions_en[j] or None
                })

            with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
                json.dump(temp_output, f, ensure_ascii=False, indent=2)
            save_checkpoint(temp_output, current_idx + 1)

    # ── Build full raw output (before filtering) ──────────────────────────
    print(f"\n📦 Building output for {total} articles...")
    raw_output = []
    for j in range(total):
        no = f"{j+1:04d}"
        raw_output.append({
            "article_no": no,
            "hash_id": generate_hash_id(metadata[j]['date'], metadata[j]['time'], no),
            "article_url": metadata[j]['url'],
            "headline": headlines[j],
            "headline_english": headlines_en[j],
            "body_content": bodies[j],
            "body_content_english": bodies_en[j],
            "published_date": metadata[j]['date'],
            "published_time": metadata[j]['time'],
            "scraped_at_date": metadata[j]['scraped_date'],
            "scraped_at_time": metadata[j]['scraped_time'],
            "reporter_name": reporter_names[j] or None,
            "reporter_name_english": reporters_en[j] or None,
            "image_url": metadata[j]['image_url'],
            "image_caption": image_captions[j] or None,
            "image_caption_english": captions_en[j] or None
        })

    # ── RETRY PASS — give every empty article one more chance ─────────────
    print("\n" + "=" * 70)
    print("🔁 RETRY PASS — re-translating any empty fields...")
    raw_output = translator.retry_failed_articles(raw_output)

    # =====================================================
    # YOUR REQUIREMENT:
    # EXCLUDE articles where headline OR body failed to translate.
    # Only 100% complete articles go into the final output file.
    # =====================================================
    print("\n" + "=" * 70)
    print("🔍 FILTERING — removing incomplete articles from output...")

    final_output = []
    excluded_articles = []

    for item in raw_output:
        headline_ok = bool(item.get("headline_english", "").strip())
        body_ok     = bool(item.get("body_content_english", "").strip())

        if headline_ok and body_ok:
            # ✅ Fully translated — include in output
            final_output.append(item)
        else:
            # ❌ Incomplete — log and skip
            missing = []
            if not headline_ok:
                missing.append("headline")
            if not body_ok:
                missing.append("body")

            excluded_articles.append({
                "article_no": item["article_no"],
                "article_url": item["article_url"],
                "headline_bengali": item["headline"],
                "missing_fields": missing,
                "reason": f"Translation failed for: {', '.join(missing)}"
            })
            print(f"  🚫 Article {item['article_no']} excluded — missing: {', '.join(missing)}")

    # ── Re-number final output cleanly ───────────────────────────────────
    for new_no, item in enumerate(final_output, start=1):
        item["article_no"] = f"{new_no:04d}"

    # ── Save final (clean) output ─────────────────────────────────────────
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(final_output, f, ensure_ascii=False, indent=2)
    print(f"\n✓ Final clean output saved → {OUTPUT_FILE}")

    # ── Save excluded articles log ────────────────────────────────────────
    if excluded_articles:
        with open(EXCLUDED_LOG_FILE, "w", encoding="utf-8") as f:
            json.dump(excluded_articles, f, ensure_ascii=False, indent=2)
        print(f"📋 Excluded articles log saved → {EXCLUDED_LOG_FILE}")

    # ── Save API-level failures log ───────────────────────────────────────
    if translator.failed_articles:
        with open(FAILED_LOG_FILE, "w", encoding="utf-8") as f:
            json.dump(translator.failed_articles, f, ensure_ascii=False, indent=2)
        print(f"📋 API failure log saved → {FAILED_LOG_FILE}")

    # ── Cleanup checkpoint ────────────────────────────────────────────────
    if os.path.exists(CHECKPOINT_FILE):
        os.remove(CHECKPOINT_FILE)
        print("✓ Checkpoint cleaned up")

    # =====================================================
    # FINAL SUMMARY
    # =====================================================
    total_processed  = len(raw_output)
    total_included   = len(final_output)
    total_excluded   = len(excluded_articles)
    ok_reporters     = sum(1 for x in final_output if x.get("reporter_name_english"))
    ok_captions      = sum(1 for x in final_output if x.get("image_caption_english"))

    print("\n" + "=" * 70)
    print("✅ TRANSLATION COMPLETE!")
    print("=" * 70)
    print(f"\n📊 SUMMARY:")
    print(f"  Total articles processed  : {total_processed}")
    print(f"  ✅ Included in output     : {total_included}  ({total_included/total_processed*100:.1f}%)")
    print(f"  🚫 Excluded (incomplete)  : {total_excluded}  ({total_excluded/total_processed*100:.1f}%)")
    print(f"  👤 Reporter names ✓       : {ok_reporters}/{total_included}")
    print(f"  🖼️  Image captions ✓      : {ok_captions}/{total_included}")
    print(f"  🔄 Total API calls        : {translator.total_api_calls}")
    print(f"\n📁 Output file            : {OUTPUT_FILE}")
    if excluded_articles:
        print(f"📋 Excluded log           : {EXCLUDED_LOG_FILE}")
    if translator.failed_articles:
        print(f"📋 API failures log       : {FAILED_LOG_FILE}")

    # Sample output
    if final_output:
        print("\n📝 SAMPLE (first included article):")
        print("-" * 70)
        s = final_output[0]
        print(f"  Article No  : {s['article_no']}")
        print(f"  Hash ID     : {s['hash_id']}")
        print(f"  Headline BN : {s['headline'][:80]}...")
        print(f"  Headline EN : {s['headline_english'][:80]}...")
        if s.get("reporter_name_english"):
            print(f"  Reporter    : {s['reporter_name_english']}")
        if s.get("image_caption_english"):
            print(f"  Caption EN  : {s['image_caption_english'][:80]}...")
        print("-" * 70)

    if TEST_MODE:
        print("\n⚠️  TEST MODE done. Set TEST_MODE = False for the full run.")

    print("\n✨ Done!")


# =====================================================
# RUN
# =====================================================

if __name__ == "__main__":
    main()