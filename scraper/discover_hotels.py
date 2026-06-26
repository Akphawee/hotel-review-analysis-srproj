#!/usr/bin/env python3
"""
Discover hotels from Agoda - Balanced by star rating
Collects 200 hotels per star rating (1-5 stars) = 1000 total
Saves unique hotels to CSV file
"""

import asyncio
import csv
import os
import re
from datetime import datetime, timedelta
from typing import Set, List, Dict
from playwright.async_api import async_playwright, Page

import config
from utils import save_checkpoint


# Output file for discovered hotels
DISCOVERED_HOTELS_CSV = "data/discovered_hotels.csv"


def build_search_url(city_id: int, page_num: int = 1) -> str:
    """Build Agoda search URL (without star filter - we'll click checkbox instead)"""
    checkin = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")
    checkout = (datetime.now() + timedelta(days=31)).strftime("%Y-%m-%d")

    url = (
        f"https://www.agoda.com/search?"
        f"city={city_id}"
        f"&checkIn={checkin}"
        f"&checkOut={checkout}"
        f"&rooms=1"
        f"&adults=2"
        f"&priceCur=THB"
        f"&pageSize=45"
    )
    return url


async def click_star_filter(page: Page, star_rating: int) -> bool:
    """Click the star rating checkbox filter on the left sidebar"""
    try:
        # Selector for star rating checkbox
        selector = f'label[data-element-name="search-filter-starratingwithluxury"][data-element-value="{star_rating}"]'

        # Wait for filter to be visible
        await page.wait_for_selector(selector, timeout=10000)

        # Click the checkbox
        await page.click(selector)

        # Wait for page to update
        await asyncio.sleep(3)

        print(f"    ✓ Clicked {star_rating}-star filter")
        return True

    except Exception as e:
        print(f"    ✗ Failed to click star filter: {str(e)[:50]}")
        return False


async def unclick_star_filter(page: Page, star_rating: int) -> bool:
    """Uncheck the star rating filter"""
    try:
        selector = f'label[data-element-name="search-filter-starratingwithluxury"][data-element-value="{star_rating}"]'
        await page.click(selector)
        await asyncio.sleep(2)
        return True
    except:
        return False


async def scroll_to_bottom(page: Page):
    """
    Scroll STEADILY down the page to trigger lazy loading.
    Scrolls in small increments, waiting for content to load.
    """
    scroll_position = 0
    scroll_step = 500  # Small steps to trigger lazy load
    last_hotel_count = 0
    stable_count = 0

    print("      Scrolling steadily...", end="")

    while True:
        # Get current page height
        page_height = await page.evaluate("document.body.scrollHeight")

        # Scroll down by small step
        scroll_position += scroll_step
        await page.evaluate(f"window.scrollTo(0, {scroll_position})")

        # Wait for content to load
        await asyncio.sleep(2)

        # Count hotels
        hotel_links = await page.query_selector_all('a[href*="/hotel/"]')
        current_hotel_count = len(hotel_links)

        print(f"\r      Scrolling... pos={scroll_position}/{page_height}, hotels={current_hotel_count}", end="")

        # Check if we're past the bottom
        if scroll_position >= page_height:
            # We've scrolled past current height
            new_height = await page.evaluate("document.body.scrollHeight")

            if new_height > page_height:
                # Page grew, keep scrolling
                continue
            else:
                # Page didn't grow, check if hotels stopped loading
                if current_hotel_count == last_hotel_count:
                    stable_count += 1
                    if stable_count >= 5:
                        # No new content for 5 checks, we're done
                        break
                else:
                    stable_count = 0

        last_hotel_count = current_hotel_count

    print(f"\n      Fully loaded: {current_hotel_count} hotels")

    # Scroll back to top
    await page.evaluate("window.scrollTo(0, 0)")
    await asyncio.sleep(0.5)

    return current_hotel_count


async def extract_hotel_links(page: Page) -> List[Dict]:
    """Extract hotel links from current page (star rating comes from filter)"""
    hotels = []
    seen_ids = set()

    # Find all hotel card links
    links = await page.query_selector_all('a[href*="/hotel/"]')

    for link in links:
        try:
            href = await link.get_attribute('href')
            if not href or '/hotel/' not in href:
                continue

            # Clean up URL
            if not href.startswith('http'):
                href = f"https://www.agoda.com{href}"

            # Remove query parameters for cleaner URL
            base_url = href.split('?')[0]

            # Extract property ID from URL
            property_id = None

            match = re.search(r'propertyId=(\d+)', href)
            if match:
                property_id = match.group(1)
            else:
                match = re.search(r'/([^/]+)/hotel/(?:all/)?[^/]+\.html', href)
                if match:
                    property_id = match.group(1)
                else:
                    match = re.search(r'/h(\d+)/hotel/', href)
                    if match:
                        property_id = f"h{match.group(1)}"

            if not property_id or property_id in ['hotel', 'all']:
                continue

            if property_id in seen_ids:
                continue
            seen_ids.add(property_id)

            # Star rating will be set by discover_hotels_by_star based on clicked filter
            hotels.append({
                'property_id': property_id,
                'url': base_url,
                'star_rating': ''  # Set by caller based on filter
            })

        except:
            continue

    return hotels


async def click_next_page(page: Page) -> bool:
    """Try to click next page button"""
    next_selectors = [
        '[data-selenium="next-page"]',
        'button[aria-label="Next page"]',
        'a[aria-label="Next page"]',
        '.pagination-next',
        'button:has-text("Next")',
        'a:has-text("Next")',
        '[class*="pagination"] button:last-child',
        '[class*="Pagination"] button:last-child',
    ]

    for selector in next_selectors:
        try:
            button = await page.query_selector(selector)
            if button:
                is_visible = await button.is_visible()
                is_disabled = await button.get_attribute('disabled')
                if is_visible and not is_disabled:
                    await button.click()
                    await asyncio.sleep(3)  # Wait for page load
                    return True
        except:
            continue

    return False


def load_existing_hotels() -> Set[str]:
    """Load already discovered hotel IDs from CSV"""
    existing_ids = set()
    if os.path.exists(DISCOVERED_HOTELS_CSV):
        with open(DISCOVERED_HOTELS_CSV, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                existing_ids.add(row['property_id'])
    return existing_ids


def save_hotels_to_csv(hotels: List[Dict], mode: str = 'a'):
    """Save hotels to CSV file"""
    os.makedirs('data', exist_ok=True)
    file_exists = os.path.exists(DISCOVERED_HOTELS_CSV) and mode == 'a'

    with open(DISCOVERED_HOTELS_CSV, mode, newline='', encoding='utf-8') as f:
        fieldnames = ['property_id', 'url', 'star_rating', 'city', 'discovered_at']
        writer = csv.DictWriter(f, fieldnames=fieldnames, quoting=csv.QUOTE_ALL)

        if not file_exists:
            writer.writeheader()

        for hotel in hotels:
            writer.writerow(hotel)


async def discover_all_hotels_simple(
    page: Page,
    city_key: str,
    target_count: int,
    existing_ids: Set[str]
) -> List[Dict]:
    """
    Discover ALL hotels without star filtering.
    Simpler approach - just scroll through pages and collect everything.

    If target_count is 0, collect ALL hotels until no more pages.
    """
    city = config.CITIES[city_key]
    discovered = []
    seen_ids = existing_ids.copy()
    page_num = 1
    max_pages = 200  # High limit for collecting all
    consecutive_no_new = 0
    unlimited = (target_count == 0)

    if unlimited:
        print(f"\n  Collecting ALL hotels (no limit)")
    else:
        print(f"\n  Collecting hotels (target: {target_count})")
    print(f"  {'-'*50}")

    # Navigate to search page (no filter)
    url = build_search_url(city['city_id'])
    print(f"    Loading search page...")
    try:
        await page.goto(url, wait_until='domcontentloaded', timeout=30000)
        await asyncio.sleep(3)
    except Exception as e:
        print(f"    Error loading page: {str(e)[:50]}")
        return discovered

    # Loop through pages
    while (unlimited or len(discovered) < target_count) and page_num <= max_pages:
        print(f"\n    Page {page_num}:")

        try:
            # Scroll to absolute bottom
            await scroll_to_bottom(page)

            # Extract hotels
            hotels_on_page = await extract_hotel_links(page)

            # Filter duplicates
            new_hotels = []
            for hotel in hotels_on_page:
                if hotel['property_id'] not in seen_ids:
                    seen_ids.add(hotel['property_id'])
                    hotel['star_rating'] = ''  # Will be filled later or from card
                    hotel['city'] = city_key
                    hotel['discovered_at'] = datetime.now().isoformat()
                    new_hotels.append(hotel)
                    discovered.append(hotel)

                    if not unlimited and len(discovered) >= target_count:
                        break

            print(f"    Found {len(hotels_on_page)} hotels on page, {len(new_hotels)} new")
            if unlimited:
                print(f"    Total collected: {len(discovered)}")
            else:
                print(f"    Total collected: {len(discovered)}/{target_count}")

            # Save incrementally
            if new_hotels:
                save_hotels_to_csv(new_hotels)
                consecutive_no_new = 0
            else:
                consecutive_no_new += 1
                if consecutive_no_new >= 3:
                    print(f"    No new hotels for 3 pages, stopping...")
                    break

            # Check if we have enough (only if not unlimited)
            if not unlimited and len(discovered) >= target_count:
                print(f"    Reached target!")
                break

            # Try to go to next page
            print(f"    Clicking next page...")
            next_clicked = await click_next_page(page)
            if not next_clicked:
                print(f"    No more pages available")
                break

            page_num += 1

            # Random delay between pages
            delay = config.get_random_delay()
            print(f"    Waiting {delay:.1f}s...")
            await asyncio.sleep(delay)

        except Exception as e:
            print(f"    Error: {str(e)[:50]}")
            page_num += 1
            await asyncio.sleep(5)

    return discovered


async def discover_all_hotels(city_key: str, target_count: int = 1000):
    """
    Discover hotels (simple mode - no star filtering)

    Args:
        city_key: City to search (bangkok, chiangmai, phuket, pattaya)
        target_count: Total number of hotels to discover (0 = unlimited/all)
    """
    city = config.CITIES[city_key]

    print(f"\n{'='*60}")
    print(f"DISCOVERING HOTELS IN {city['name'].upper()}")
    if target_count == 0:
        print(f"Target: ALL hotels (no limit)")
    else:
        print(f"Target: {target_count} hotels")
    print(f"{'='*60}")

    # Load existing
    existing_ids = load_existing_hotels()
    print(f"Already discovered: {len(existing_ids)} hotels")

    all_discovered = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=config.HEADLESS,
            args=['--disable-blink-features=AutomationControlled']
        )

        context = await browser.new_context(
            user_agent=config.get_random_user_agent(),
            viewport={'width': 1920, 'height': 1080},
            locale='en-US'
        )

        # Block images for speed
        if config.BLOCK_IMAGES:
            await context.route("**/*.{png,jpg,jpeg,gif,webp,svg,ico}", lambda route: route.abort())

        page = await context.new_page()

        try:
            hotels = await discover_all_hotels_simple(
                page, city_key, target_count, existing_ids
            )
            all_discovered.extend(hotels)

        finally:
            await browser.close()

    # Summary
    print(f"\n{'='*60}")
    print(f"DISCOVERY COMPLETE")
    print(f"{'='*60}")
    print(f"Total discovered this run: {len(all_discovered)}")
    print(f"Total in CSV: {len(load_existing_hotels())}")
    print(f"Output: {DISCOVERED_HOTELS_CSV}")

    return all_discovered


async def discover_hotels_in_city(city_key: str, target_count: int = 1000) -> List[Dict]:
    """
    Discover hotels in a city (wrapper for main.py compatibility)

    Args:
        city_key: City to search (bangkok, chiangmai, phuket, pattaya)
        target_count: Total number of hotels to discover

    Returns:
        List of discovered hotel dicts with property_id and url
    """
    hotels = await discover_all_hotels(city_key, target_count)

    # Save checkpoint for main.py to use
    if hotels:
        save_checkpoint(city_key, "discover", {
            'hotels': hotels,
            'completed': True
        })

    return hotels


async def main():
    import argparse

    parser = argparse.ArgumentParser(description="Discover hotels from Agoda")
    parser.add_argument('--city', default='bangkok', choices=list(config.CITIES.keys()))
    parser.add_argument('--count', type=int, default=1000, help='Total hotels to discover')
    parser.add_argument('--all', action='store_true', help='Collect ALL hotels (no limit)')
    parser.add_argument('--clear', action='store_true', help='Clear existing CSV and start fresh')

    args = parser.parse_args()

    if args.clear and os.path.exists(DISCOVERED_HOTELS_CSV):
        os.remove(DISCOVERED_HOTELS_CSV)
        print(f"Cleared {DISCOVERED_HOTELS_CSV}")

    # If --all flag, set count to 0 (unlimited)
    target = 0 if args.all else args.count
    await discover_all_hotels(args.city, target)


if __name__ == "__main__":
    asyncio.run(main())
