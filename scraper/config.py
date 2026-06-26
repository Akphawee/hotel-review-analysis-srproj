"""
Agoda Scraper Configuration
Anti-ban settings tuned for no-proxy scraping
"""

import random

# === CITIES TO SCRAPE ===
CITIES = {
    "bangkok": {
        "name": "Bangkok",
        "search_url": "https://www.agoda.com/search?city=9395",
        "city_id": 9395
    },
    "chiangmai": {
        "name": "Chiang Mai",
        "search_url": "https://www.agoda.com/search?city=7401",
        "city_id": 7401
    },
    "phuket": {
        "name": "Phuket",
        "search_url": "https://www.agoda.com/search?city=16056",
        "city_id": 16056
    },
    "pattaya": {
        "name": "Pattaya",
        "search_url": "https://www.agoda.com/search?city=8584",
        "city_id": 8584
    }
}

# === SCRAPING LIMITS ===
HOTELS_PER_CITY = 1000
REVIEWS_PER_HOTEL = None  # None = all reviews

# === ANTI-BAN SETTINGS (Conservative for no proxies) ===
# Delays in seconds
MIN_DELAY = 5
MAX_DELAY = 12
PAGE_LOAD_DELAY = 3  # Wait for JS to render

# Extra delay every N requests to seem more human
LONG_BREAK_EVERY = 25  # requests
LONG_BREAK_MIN = 30    # seconds
LONG_BREAK_MAX = 60    # seconds

# Retry settings
MAX_RETRIES = 3
RETRY_DELAY = 30  # Base delay for retries (will increase exponentially)

# === BROWSER SETTINGS ===
HEADLESS = False  # Set True to hide browser, False to watch it
BLOCK_IMAGES = True  # Faster loading
BLOCK_CSS = False  # Keep CSS for proper rendering

# === USER AGENTS (Rotate to avoid fingerprinting) ===
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:122.0) Gecko/20100101 Firefox/122.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:122.0) Gecko/20100101 Firefox/122.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36 Edg/121.0.0.0",
]

# === FILE PATHS ===
DATA_DIR = "data"
CHECKPOINT_DIR = "checkpoints"

# === OUTPUT FILES ===
PROPERTIES_CSV = f"{DATA_DIR}/properties.csv"
REVIEWS_CSV = f"{DATA_DIR}/reviews.csv"

# === CHECKPOINT FILES ===
def get_checkpoint_file(city: str, stage: str) -> str:
    return f"{CHECKPOINT_DIR}/{city}_{stage}_checkpoint.json"


def get_random_delay() -> float:
    """Get a random delay between requests"""
    return random.uniform(MIN_DELAY, MAX_DELAY)


def get_long_break() -> float:
    """Get a longer break for periodic rests"""
    return random.uniform(LONG_BREAK_MIN, LONG_BREAK_MAX)


def get_random_user_agent() -> str:
    """Get a random user agent"""
    return random.choice(USER_AGENTS)
