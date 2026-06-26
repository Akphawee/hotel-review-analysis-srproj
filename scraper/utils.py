"""
Utility functions for anti-ban measures and data handling
"""

import asyncio
import json
import os
import csv
import random
from datetime import datetime
from typing import Optional, Dict, List, Any
from pathlib import Path

import config


class RequestCounter:
    """Track requests and trigger long breaks"""

    def __init__(self):
        self.count = 0
        self.start_time = datetime.now()

    async def increment(self):
        """Increment counter and take long break if needed"""
        self.count += 1

        if self.count % config.LONG_BREAK_EVERY == 0:
            break_time = config.get_long_break()
            print(f"    [Break] Taking {break_time:.0f}s break after {self.count} requests...")
            await asyncio.sleep(break_time)

    def get_stats(self) -> str:
        elapsed = (datetime.now() - self.start_time).total_seconds()
        rate = self.count / elapsed * 60 if elapsed > 0 else 0
        return f"{self.count} requests in {elapsed/60:.1f}min ({rate:.1f}/min)"


# Global request counter
request_counter = RequestCounter()


async def human_delay(min_delay: float = None, max_delay: float = None):
    """Add a random human-like delay"""
    min_d = min_delay or config.MIN_DELAY
    max_d = max_delay or config.MAX_DELAY
    delay = random.uniform(min_d, max_d)
    await asyncio.sleep(delay)


async def safe_goto(page, url: str, wait_for: str = "networkidle", timeout: int = 30000) -> bool:
    """
    Safely navigate to a URL with retries
    Returns True if successful, False otherwise
    """
    for attempt in range(config.MAX_RETRIES):
        try:
            await request_counter.increment()
            response = await page.goto(url, wait_until=wait_for, timeout=timeout)

            if response and response.status == 200:
                await asyncio.sleep(config.PAGE_LOAD_DELAY)
                return True
            elif response and response.status == 403:
                print(f"    [BLOCKED] Got 403 - taking extended break...")
                await asyncio.sleep(config.RETRY_DELAY * (attempt + 2))
            elif response and response.status == 429:
                print(f"    [RATE LIMITED] Got 429 - backing off...")
                await asyncio.sleep(config.RETRY_DELAY * (attempt + 3))
            else:
                print(f"    [Warning] Got status {response.status if response else 'None'}")

        except Exception as e:
            print(f"    [Error] Navigation failed (attempt {attempt + 1}): {str(e)[:100]}")
            if attempt < config.MAX_RETRIES - 1:
                await asyncio.sleep(config.RETRY_DELAY * (attempt + 1))

    return False


async def safe_click(page, selector: str, timeout: int = 10000) -> bool:
    """Safely click an element with error handling"""
    try:
        await page.click(selector, timeout=timeout)
        await asyncio.sleep(1)
        return True
    except Exception as e:
        print(f"    [Warning] Click failed on {selector}: {str(e)[:50]}")
        return False


async def safe_scroll(page, times: int = 3, delay: float = 1.5):
    """Scroll down the page to trigger lazy loading"""
    for _ in range(times):
        await page.evaluate("window.scrollBy(0, window.innerHeight)")
        await asyncio.sleep(delay)


async def wait_for_selector_safe(page, selector: str, timeout: int = 10000) -> bool:
    """Wait for selector with error handling"""
    try:
        await page.wait_for_selector(selector, timeout=timeout)
        return True
    except:
        return False


def save_checkpoint(city: str, stage: str, data: Dict):
    """Save progress checkpoint"""
    filepath = config.get_checkpoint_file(city, stage)
    os.makedirs(config.CHECKPOINT_DIR, exist_ok=True)

    data['last_updated'] = datetime.now().isoformat()

    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"    [Checkpoint] Saved to {filepath}")


def load_checkpoint(city: str, stage: str) -> Optional[Dict]:
    """Load progress checkpoint if exists"""
    filepath = config.get_checkpoint_file(city, stage)

    if os.path.exists(filepath):
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
            print(f"    [Checkpoint] Loaded from {filepath}")
            return data
    return None


def append_to_csv(filepath: str, rows: List[Dict], fieldnames: List[str]):
    """Append rows to CSV file, creating if doesn't exist"""
    os.makedirs(os.path.dirname(filepath) or '.', exist_ok=True)

    file_exists = os.path.exists(filepath)

    with open(filepath, 'a', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, quoting=csv.QUOTE_ALL)

        if not file_exists:
            writer.writeheader()

        for row in rows:
            # Ensure all fields exist
            clean_row = {k: row.get(k, '') for k in fieldnames}
            writer.writerow(clean_row)


def get_scraped_property_ids(filepath: str) -> set:
    """Get set of already scraped property IDs from CSV"""
    if not os.path.exists(filepath):
        return set()

    ids = set()
    with open(filepath, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            if 'property_id' in row:
                ids.add(row['property_id'])
    return ids


# CSV field definitions
PROPERTY_FIELDS = [
    'property_id',
    'property_name',
    'star_rating',
    'neighborhood',
    'amenities',
    'avg_score',
    'review_count',
    'price_per_night',
    'price_currency',
    'platform',
    'url',
    'city',
    'scraped_at'
]

REVIEW_FIELDS = [
    'review_id',
    'property_id',
    'reviewer_name',
    'reviewer_nationality',
    'traveler_group',
    'room_type',
    'stay_duration',
    'stay_date',
    'review_title',
    'review_text_positive',
    'review_text_negative',
    'review_text',
    'rating_score',
    'sub_rating_cleanliness',
    'sub_rating_facilities',
    'sub_rating_location',
    'sub_rating_service',
    'sub_rating_value',
    'review_date',
    'scraped_at'
]


def print_progress(current: int, total: int, prefix: str = "Progress"):
    """Print a progress bar"""
    pct = current / total * 100 if total > 0 else 0
    bar_len = 30
    filled = int(bar_len * current / total) if total > 0 else 0
    bar = '█' * filled + '░' * (bar_len - filled)
    print(f"\r{prefix}: [{bar}] {current}/{total} ({pct:.1f}%)", end='', flush=True)


def estimate_time_remaining(current: int, total: int, elapsed_seconds: float) -> str:
    """Estimate remaining time based on current progress"""
    if current == 0:
        return "calculating..."

    rate = current / elapsed_seconds
    remaining = (total - current) / rate

    if remaining < 60:
        return f"{remaining:.0f}s"
    elif remaining < 3600:
        return f"{remaining/60:.0f}min"
    else:
        return f"{remaining/3600:.1f}hr"
