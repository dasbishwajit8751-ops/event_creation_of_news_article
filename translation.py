# =====================================================
# IMPORTS
# =====================================================

import json
import re
import time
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

# =====================================================
# CONFIGURATION
# =====================================================

MAX_ARTICLES = 1450
SAVE_INTERVAL = 100
TEST_MODE = False  # Set to True to test with fewer articles
TEST_ARTICLES = 10  # Number of articles to test

# Adaptive delay configuration
BASE_DELAY_BETWEEN_ARTICLES = 1.0
MIN_DELAY_BETWEEN_SENTENCES = 0.1
MAX_DELAY_BETWEEN_SENTENCES = 0.5

# Rate limiting protection
MAX_API_CALLS_PER_MINUTE = 20
MAX_RETRIES = 3

# Parallel processing
MAX_WORKERS_HEADLINES = 3
MAX_WORKERS_BODIES = 1  # Bodies processed sequentially to avoid rate limits

# =====================================================
# CLEAN TEXT FUNCTION
# =====================================================

def clean_text(text):
    if pd.isna(text):
        return ""
    text = str(text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[\u200c\u200d\u200e\u200f]", " ", text)
    text = re.sub(r"[৷॥]", ".", text)
    text = re.sub(r"‘|’", "'", text)
    text = re.sub(r"“|”", '"', text)
    return text.strip()

# =====================================================
# GENERATE HASH ID
# =====================================================

def generate_hash_id(published_date, published_time, article_no):
    return f"prothomalo-{published_date}-{published_time}-{article_no}"

# =====================================================
# SMART TRANSLATOR CLASS WITH ADAPTIVE DELAYS
# =====================================================

class SmartTranslator:
    def __init__(self):
        self.translator = GoogleTranslator(source='bn', target='en')
        self.api_calls_this_minute = 0
        self.last_api_call_time = time.time()
        self.consecutive_errors = 0
        self.total_api_calls = 0

    def rate_limit_wait(self):
        """Ensure we don't exceed API limits"""
        current_time = time.time()
        time_passed = current_time - self.last_api_call_time

        # Reset counter every minute
        if time_passed >= 60:
            self.api_calls_this_minute = 0
            self.last_api_call_time = current_time

        # If we're approaching limit, wait
        if self.api_calls_this_minute >= MAX_API_CALLS_PER_MINUTE:
            wait_time = 60 - time_passed + 2
            print(f"    ⚠️ Rate limit approaching. Waiting {wait_time:.1f} seconds...")
            time.sleep(wait_time)
            self.api_calls_this_minute = 0
            self.last_api_call_time = time.time()

    def calculate_dynamic_delay(self, text_length, chunk_size=500):
        """Calculate appropriate delay based on content length"""
        # Estimate number of API calls needed
        estimated_calls = max(1, text_length // chunk_size)

        # Longer articles need longer delays
        if estimated_calls <= 5:
            return MIN_DELAY_BETWEEN_SENTENCES
        elif estimated_calls <= 20:
            return 0.3
        elif estimated_calls <= 50:
            return 0.6
        else:
            return MAX_DELAY_BETWEEN_SENTENCES

    def translate_text_safe(self, text, max_retries=MAX_RETRIES):
        """Translate with rate limiting and adaptive delays"""
        if not text or len(str(text).strip()) == 0:
            return ""

        text = clean_text(text)
        text_length = len(text)

        # Calculate delay based on length
        dynamic_delay = self.calculate_dynamic_delay(text_length)

        for attempt in range(max_retries):
            try:
                # Rate limiting check
                self.rate_limit_wait()

                # Apply delay
                time.sleep(dynamic_delay)

                # Translate
                result = self.translator.translate(text)

                # Success! Reset error counter
                self.consecutive_errors = 0
                self.api_calls_this_minute += 1
                self.total_api_calls += 1

                # For very long texts, add extra delay
                if text_length > 2000:
                    time.sleep(0.3)

                return result if result else ""

            except Exception as e:
                error_msg = str(e).lower()
                self.consecutive_errors += 1

                # Handle rate limiting specifically
                if "429" in error_msg or "too many" in error_msg:
                    wait_time = 30 * (attempt + 1)
                    print(f"    ⚠️ Rate limited! Waiting {wait_time} seconds...")
                    time.sleep(wait_time)
                    continue

                if attempt < max_retries - 1:
                    wait_time = (2 ** attempt) + random.uniform(1, 3)
                    print(f"    ⚠️ Error (attempt {attempt+1}/{max_retries}). Waiting {wait_time:.1f}s...")
                    time.sleep(wait_time)
                else:
                    print(f"    ❌ Failed after {max_retries} attempts")
                    return ""

        return ""

    def smart_split_text(self, text, max_chunk_size=500):
        """Split text intelligently at sentence boundaries"""
        # Split at sentence boundaries
        sentences = re.split(r'(?<=[।!?.])\s+', text)

        chunks = []
        current_chunk = []
        current_length = 0

        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue

            sentence_len = len(sentence)

            # If a single sentence is too long, split it further
            if sentence_len > max_chunk_size:
                # Split long sentence by commas or spaces
                parts = re.split(r'(?<=[,،])\s+|(?<=\s)\s', sentence)
                for part in parts:
                    if len(part) > max_chunk_size:
                        # Force split by character if still too long
                        for i in range(0, len(part), max_chunk_size):
                            chunks.append(part[i:i+max_chunk_size])
                    else:
                        chunks.append(part)
                continue

            # Build chunks
            if current_length + sentence_len + 2 <= max_chunk_size:
                current_chunk.append(sentence)
                current_length += sentence_len + 2
            else:
                if current_chunk:
                    chunks.append(" ".join(current_chunk))
                current_chunk = [sentence]
                current_length = sentence_len + 2

        # Add last chunk
        if current_chunk:
            chunks.append(" ".join(current_chunk))

        return chunks

    def translate_long_text_adaptive(self, text, max_retries=MAX_RETRIES):
        """Smart splitting for long texts with adaptive delays"""
        if not text or len(str(text).strip()) == 0:
            return ""

        text = clean_text(text)
        text_length = len(text)

        # Very short texts: translate directly
        if text_length < 800:
            return self.translate_text_safe(text, max_retries)

        # Medium texts: translate in chunks
        if text_length < 3000:
            chunks = self.smart_split_text(text, max_chunk_size=600)
        else:
            # Long texts: smaller chunks with more delays
            chunks = self.smart_split_text(text, max_chunk_size=400)

        translated_chunks = []
        total_chunks = len(chunks)

        for chunk_idx, chunk in enumerate(chunks):
            if not chunk.strip() or len(chunk) < 10:
                continue

            # Progress indicator for long articles
            if total_chunks > 15 and chunk_idx % 5 == 0:
                print(f"      Progress: {chunk_idx+1}/{total_chunks} chunks...")

            # Translate chunk
            result = self.translate_text_safe(chunk, max_retries)
            translated_chunks.append(result)

            # Extra delay for long articles between chunks
            if text_length > 5000 and chunk_idx < total_chunks - 1:
                time.sleep(0.2)

        return " ".join(translated_chunks).strip()

    def translate_short_text_batch(self, texts, text_type="text"):
        """Translate multiple short texts in parallel"""
        results = []

        with ThreadPoolExecutor(max_workers=MAX_WORKERS_HEADLINES) as executor:
            future_to_text = {executor.submit(self.translate_text_safe, text): idx
                             for idx, text in enumerate(texts) if text and len(text.strip()) > 0}

            for future in tqdm(as_completed(future_to_text),
                              total=len(future_to_text),
                              desc=f"Translating {text_type}"):
                idx = future_to_text[future]
                try:
                    result = future.result()
                    results.append((idx, result))
                except Exception as e:
                    print(f"Error translating {text_type} {idx}: {e}")
                    results.append((idx, ""))

        # Reconstruct in original order
        ordered_results = [""] * len(texts)
        for idx, result in results:
            ordered_results[idx] = result

        return ordered_results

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
    print(f"\n✓ Checkpoint saved: {len(processed_articles)} articles processed")

def load_checkpoint():
    if os.path.exists(CHECKPOINT_FILE):
        with open(CHECKPOINT_FILE, "r", encoding="utf-8") as f:
            checkpoint = json.load(f)
        print(f"\n📌 Found checkpoint: {len(checkpoint['processed_articles'])} articles already processed")
        print(f"   Resuming from article {checkpoint['current_index'] + 1}")
        return checkpoint
    return None

# =====================================================
# MAIN PROCESSING
# =====================================================

def main():
    print("="*70)
    print("BENGALI TO ENGLISH TRANSLATION - PROTHOM ALO ARTICLES")
    print("="*70)

    # Handle test mode
    if TEST_MODE:
        print(f"⚠️  TEST MODE ENABLED - Processing only {TEST_ARTICLES} articles")
        max_articles = TEST_ARTICLES
    else:
        max_articles = MAX_ARTICLES
        print(f"📊 Total articles to process: {max_articles}")

    print(f"💾 Save interval: Every {SAVE_INTERVAL} articles")
    print(f"⚡ Parallel workers: {MAX_WORKERS_HEADLINES} for short texts")
    print(f"🐌 Sequential processing for long body content")
    print("="*70)

    # Load CSV
    print(f"\n📂 Loading CSV: {INPUT_FILE}")
    try:
        df = pd.read_csv(INPUT_FILE, header=None, quotechar='"', escapechar='\\')
        print(f"✓ Loaded {len(df)} rows with {df.shape[1]} columns")
    except Exception as e:
        print(f"❌ Error loading CSV: {e}")
        return

    # Define column indices
    HEADLINE_COL = 4
    REPORTER_COL = 5
    BODY_COL = 6
    CAPTION_COL = 7
    URL_COL = 3
    DATE_COL = 7
    TIME_COL = 8
    SCRAPED_DATE_COL = 9
    SCRAPED_TIME_COL = 10
    IMAGE_URL_COL = 11
    IMAGE_CAPTION_COL = 12

    # Limit to max_articles
    if len(df) > max_articles:
        df = df.head(max_articles)
        print(f"✓ Processing first {max_articles} articles")

    # Load checkpoint
    checkpoint = load_checkpoint()
    output = []
    start_index = 0

    if checkpoint:
        output = checkpoint["processed_articles"]
        start_index = checkpoint["current_index"]

    # Extract data - SKIP VIDEO ARTICLES (empty body)
    print(f"\n📋 Extracting articles with written content...")
    headlines = []
    bodies = []
    reporter_names = []
    image_captions = []
    metadata = []
    valid_indices = []

    for idx in range(len(df)):
        body_val = df.iloc[idx, BODY_COL] if BODY_COL < df.shape[1] else ""
        body_str = str(body_val) if pd.notna(body_val) else ""

        # Only include articles with body content (skip video articles)
        if body_str and len(clean_text(body_str)) > 50:
            # Extract all data
            headline_val = df.iloc[idx, HEADLINE_COL] if HEADLINE_COL < df.shape[1] else ""
            reporter_val = df.iloc[idx, REPORTER_COL] if REPORTER_COL < df.shape[1] else ""
            caption_val = df.iloc[idx, IMAGE_CAPTION_COL] if IMAGE_CAPTION_COL < df.shape[1] else ""

            headlines.append(clean_text(str(headline_val)) if pd.notna(headline_val) else "")
            bodies.append(body_str)
            reporter_names.append(clean_text(str(reporter_val)) if pd.notna(reporter_val) else "")
            image_captions.append(clean_text(str(caption_val)) if pd.notna(caption_val) else "")

            # Store metadata
            metadata.append({
                'idx': idx,
                'url': clean_text(str(df.iloc[idx, URL_COL])) if URL_COL < df.shape[1] else "",
                'date': clean_text(str(df.iloc[idx, DATE_COL])) if DATE_COL < df.shape[1] else "",
                'time': clean_text(str(df.iloc[idx, TIME_COL])) if TIME_COL < df.shape[1] else "",
                'scraped_date': clean_text(str(df.iloc[idx, SCRAPED_DATE_COL])) if SCRAPED_DATE_COL < df.shape[1] else "",
                'scraped_time': clean_text(str(df.iloc[idx, SCRAPED_TIME_COL])) if SCRAPED_TIME_COL < df.shape[1] else "",
                'image_url': clean_text(str(df.iloc[idx, IMAGE_URL_COL])) if IMAGE_URL_COL < df.shape[1] else None
            })
            valid_indices.append(idx)

    total_written_articles = len(headlines)
    print(f"✓ Found {total_written_articles} written articles (skipped {len(df) - total_written_articles} video/articles without content)")

    if total_written_articles == 0:
        print("❌ No valid articles found! Exiting.")
        return

    # Initialize smart translator
    print(f"\n🔄 Initializing Smart Translator...")
    translator = SmartTranslator()

    # Determine what needs translation
    if start_index > 0 and len(output) > 0:
        print(f"\n📌 Resuming from checkpoint...")
        existing_headlines = [item['headline_english'] for item in output]
        existing_bodies = [item['body_content_english'] for item in output]
        existing_reporters = [item.get('reporter_name_english', '') for item in output]
        existing_captions = [item.get('image_caption_english', '') for item in output]

        headlines_en = existing_headlines
        bodies_en = existing_bodies
        reporters_en = existing_reporters
        captions_en = existing_captions

        remaining_headlines = headlines[start_index:]
        remaining_bodies = bodies[start_index:]
        remaining_reporters = reporter_names[start_index:]
        remaining_captions = image_captions[start_index:]
    else:
        print(f"\n🆕 Starting fresh translation...")
        headlines_en = []
        bodies_en = []
        reporters_en = []
        captions_en = []

        remaining_headlines = headlines
        remaining_bodies = bodies
        remaining_reporters = reporter_names
        remaining_captions = image_captions

    # =====================================================
    # TRANSLATE HEADLINES (Short texts - Parallel)
    # =====================================================
    if remaining_headlines:
        print(f"\n📰 Translating {len(remaining_headlines)} headlines...")
        new_headlines = translator.translate_short_text_batch(remaining_headlines, "headlines")
        headlines_en.extend(new_headlines)
        print(f"✓ Completed headline translations")

    # =====================================================
    # TRANSLATE REPORTER NAMES (Short texts - Parallel)
    # =====================================================
    if remaining_reporters:
        # Filter out empty reporter names
        non_empty_reporters = [(i, name) for i, name in enumerate(remaining_reporters) if name and len(name.strip()) > 0]
        if non_empty_reporters:
            print(f"\n👤 Translating {len(non_empty_reporters)} reporter names...")
            reporter_indices = [i for i, _ in non_empty_reporters]
            reporter_texts = [name for _, name in non_empty_reporters]

            translated_reporters = translator.translate_short_text_batch(reporter_texts, "reporter names")

            # Place back in correct positions
            temp_reporters = [""] * len(remaining_reporters)
            for idx, trans in zip(reporter_indices, translated_reporters):
                temp_reporters[idx] = trans
            reporters_en.extend(temp_reporters)
        else:
            reporters_en.extend([""] * len(remaining_reporters))
        print(f"✓ Completed reporter name translations")

    # =====================================================
    # TRANSLATE IMAGE CAPTIONS (Short texts - Parallel)
    # =====================================================
    if remaining_captions:
        # Filter out empty captions
        non_empty_captions = [(i, cap) for i, cap in enumerate(remaining_captions) if cap and len(cap.strip()) > 0]
        if non_empty_captions:
            print(f"\n🖼️ Translating {len(non_empty_captions)} image captions...")
            caption_indices = [i for i, _ in non_empty_captions]
            caption_texts = [cap for _, cap in non_empty_captions]

            translated_captions = translator.translate_short_text_batch(caption_texts, "image captions")

            # Place back in correct positions
            temp_captions = [""] * len(remaining_captions)
            for idx, trans in zip(caption_indices, translated_captions):
                temp_captions[idx] = trans
            captions_en.extend(temp_captions)
        else:
            captions_en.extend([""] * len(remaining_captions))
        print(f"✓ Completed image caption translations")

    # =====================================================
    # TRANSLATE BODY CONTENT (Long texts - Sequential with adaptive delays)
    # =====================================================
    print(f"\n📄 Translating {len(remaining_bodies)} body contents...")
    print("   (Using adaptive delays based on article length)")
    print("="*70)

    for i, body in enumerate(tqdm(remaining_bodies, desc="Body translation", unit="article")):
        current_idx = start_index + i
        body_length = len(str(body))

        # Calculate estimates
        if body_length < 800:
            estimated_chunks = 1
            estimated_time = 2
        elif body_length < 3000:
            estimated_chunks = max(1, body_length // 600)
            estimated_time = estimated_chunks * 0.8
        else:
            estimated_chunks = max(1, body_length // 400)
            estimated_time = estimated_chunks * 1.2

        print(f"\n  📌 Article {current_idx + 1}/{total_written_articles}")
        print(f"     Length: {body_length:,} characters")
        print(f"     Estimated API calls: ~{estimated_chunks}")
        print(f"     Estimated time: ~{estimated_time:.1f} seconds")

        start_time = time.time()
        translated = translator.translate_long_text_adaptive(body)
        elapsed_time = time.time() - start_time

        bodies_en.append(translated if translated else "")

        # Show result
        translated_length = len(translated) if translated else 0
        print(f"     ✓ Translated: {translated_length:,} characters in {elapsed_time:.1f}s")

        # Adaptive delay between articles based on length
        if body_length > 5000:
            delay = 2.0
            print(f"     ⏱️  Long article cooldown: {delay}s")
        elif body_length > 2000:
            delay = 1.0
        else:
            delay = BASE_DELAY_BETWEEN_ARTICLES

        time.sleep(delay)

        # =====================================================
        # SAVE CHECKPOINT PERIODICALLY
        # =====================================================
        if (current_idx + 1) % SAVE_INTERVAL == 0 or current_idx + 1 == total_written_articles:
            print(f"\n💾 Saving checkpoint at article {current_idx + 1}...")

            # Build output so far
            temp_output = []
            for j in range(current_idx + 1):
                article_no = f"{j+1:04d}"
                hash_id = generate_hash_id(metadata[j]['date'], metadata[j]['time'], article_no)

                temp_output.append({
                    "article_no": article_no,
                    "hash_id": hash_id,
                    "article_url": metadata[j]['url'],
                    "headline": headlines[j],
                    "headline_english": headlines_en[j],
                    "body_content": bodies[j],
                    "body_content_english": bodies_en[j],
                    "published_date": metadata[j]['date'],
                    "published_time": metadata[j]['time'],
                    "scraped_at_date": metadata[j]['scraped_date'],
                    "scraped_at_time": metadata[j]['scraped_time'],
                    "reporter_name": reporter_names[j] if reporter_names[j] else None,
                    "reporter_name_english": reporters_en[j] if reporters_en[j] else None,
                    "image_url": metadata[j]['image_url'],
                    "image_caption": image_captions[j] if image_captions[j] else None,
                    "image_caption_english": captions_en[j] if captions_en[j] else None
                })

            # Save to file
            with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
                json.dump(temp_output, f, ensure_ascii=False, indent=2)

            # Save checkpoint
            save_checkpoint(temp_output, current_idx + 1)
            print(f"✓ Checkpoint saved at article {current_idx + 1}")

    # =====================================================
    # BUILD FINAL OUTPUT
    # =====================================================
    print(f"\n📦 Building final output for {total_written_articles} articles...")

    final_output = []
    for j in range(total_written_articles):
        article_no = f"{j+1:04d}"
        hash_id = generate_hash_id(metadata[j]['date'], metadata[j]['time'], article_no)

        final_output.append({
            "article_no": article_no,
            "hash_id": hash_id,
            "article_url": metadata[j]['url'],
            "headline": headlines[j],
            "headline_english": headlines_en[j],
            "body_content": bodies[j],
            "body_content_english": bodies_en[j],
            "published_date": metadata[j]['date'],
            "published_time": metadata[j]['time'],
            "scraped_at_date": metadata[j]['scraped_date'],
            "scraped_at_time": metadata[j]['scraped_time'],
            "reporter_name": reporter_names[j] if reporter_names[j] else None,
            "reporter_name_english": reporters_en[j] if reporters_en[j] else None,
            "image_url": metadata[j]['image_url'],
            "image_caption": image_captions[j] if image_captions[j] else None,
            "image_caption_english": captions_en[j] if captions_en[j] else None
        })

    # Save final output
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(final_output, f, ensure_ascii=False, indent=2)

    # Clean up checkpoint file
    if os.path.exists(CHECKPOINT_FILE):
        os.remove(CHECKPOINT_FILE)
        print("✓ Checkpoint file cleaned up")

    # =====================================================
    # FINAL SUMMARY
    # =====================================================
    print("\n" + "="*70)
    print("✅ TRANSLATION COMPLETE!")
    print("="*70)

    # Calculate success rates
    successful_headlines = sum(1 for item in final_output if item['headline_english'])
    successful_bodies = sum(1 for item in final_output if item['body_content_english'])
    successful_reporters = sum(1 for item in final_output if item.get('reporter_name_english'))
    successful_captions = sum(1 for item in final_output if item.get('image_caption_english'))

    print(f"\n📊 TRANSLATION STATISTICS:")
    print(f"   Total written articles: {len(final_output)}")
    print(f"   ✓ Headlines translated: {successful_headlines}/{len(final_output)} ({successful_headlines/len(final_output)*100:.1f}%)")
    print(f"   ✓ Body content translated: {successful_bodies}/{len(final_output)} ({successful_bodies/len(final_output)*100:.1f}%)")
    print(f"   ✓ Reporter names translated: {successful_reporters}/{len(final_output)} ({successful_reporters/len(final_output)*100:.1f}%)")
    print(f"   ✓ Image captions translated: {successful_captions}/{len(final_output)} ({successful_captions/len(final_output)*100:.1f}%)")

    print(f"\n📁 Output saved to: {OUTPUT_FILE}")
    print(f"🔄 Total API calls made: {translator.total_api_calls}")

    # Show sample of first article
    if len(final_output) > 0:
        print("\n📝 SAMPLE OUTPUT (First article):")
        print("-" * 70)
        sample = final_output[0]
        print(f"Article No: {sample['article_no']}")
        print(f"Hash ID: {sample['hash_id']}")
        print(f"Headline (BN): {sample['headline'][:100]}...")
        print(f"Headline (EN): {sample['headline_english'][:100]}...")
        if sample.get('reporter_name_english'):
            print(f"Reporter (EN): {sample['reporter_name_english']}")
        if sample.get('image_caption_english'):
            print(f"Image Caption (EN): {sample['image_caption_english'][:100]}...")
        print("-" * 70)

    print("\n✨ Done!")

    if TEST_MODE:
        print("\n⚠️  Test mode completed. Set TEST_MODE = False to process all 1450 articles.")

# =====================================================
# RUN
# =====================================================

if __name__ == "__main__":
    main()