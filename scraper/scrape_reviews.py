#!/usr/bin/env python3
"""
Scrape reviews from discovered hotels
Reads from data/discovered_hotels.csv
Outputs to data/properties.csv and data/reviews.csv
"""

import asyncio
import csv
import os
import re
import hashlib
from datetime import datetime
from typing import List, Dict, Set
from playwright.async_api import async_playwright, Page

import config
from utils import (
    human_delay, safe_goto, safe_click, safe_scroll,
    save_checkpoint, load_checkpoint, append_to_csv,
    request_counter, PROPERTY_FIELDS, REVIEW_FIELDS
)

# Input/Output files
DISCOVERED_HOTELS_CSV = "data/discovered_hotels.csv"
PROPERTIES_CSV = "data/properties.csv"
REVIEWS_CSV = "data/reviews.csv"


def generate_review_id(property_id: str, reviewer: str, date: str, text: str) -> str:
    """Generate unique review ID"""
    content = f"{property_id}-{reviewer}-{date}-{text[:50]}"
    return hashlib.md5(content.encode()).hexdigest()[:16]


def load_discovered_hotels() -> List[Dict]:
    """Load hotels from discovered_hotels.csv"""
    hotels = []
    if not os.path.exists(DISCOVERED_HOTELS_CSV):
        print(f"ERROR: {DISCOVERED_HOTELS_CSV} not found. Run discover_hotels.py first.")
        return []

    with open(DISCOVERED_HOTELS_CSV, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            hotels.append(row)

    return hotels


def load_scraped_property_ids() -> Set[str]:
    """Load already scraped property IDs"""
    scraped = set()

    # Check properties CSV
    if os.path.exists(PROPERTIES_CSV):
        with open(PROPERTIES_CSV, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                scraped.add(row['property_id'])

    return scraped


def extract_neighborhood(full_address: str) -> str:
    """Extract neighborhood from address"""
    if not full_address:
        return ''

    known_areas = [
        'Sukhumvit', 'Silom', 'Sathorn', 'Siam', 'Pratunam', 'Ratchathewi',
        'Khao San', 'Riverside', 'Chinatown', 'Thonglor', 'Ekkamai', 'Asoke',
        'Phrom Phong', 'Nana', 'Ploenchit', 'Chidlom', 'Lumphini', 'Patpong',
        'Bang Rak', 'Dusit', 'Rattanakosin', 'Chatuchak', 'Lat Phrao',
        'Old City', 'Nimmanhaemin', 'Nimman', 'Night Bazaar', 'Tha Phae',
        'Patong', 'Karon', 'Kata', 'Kamala', 'Surin', 'Bang Tao', 'Rawai',
        'Walking Street', 'Jomtien', 'Naklua', 'Pratumnak', 'Wong Amat'
    ]

    for area in known_areas:
        if area.lower() in full_address.lower():
            return area

    parts = [p.strip() for p in full_address.split(',')]
    if len(parts) >= 2:
        return parts[0]

    return full_address


async def extract_property_info(page: Page, hotel: Dict) -> Dict:
    """Extract property information from hotel page"""
    property_data = {
        'property_id': hotel['property_id'],
        'property_name': '',
        'star_rating': hotel.get('star_rating', ''),
        'neighborhood': '',
        'amenities': '',
        'avg_score': '',
        'review_count': '',
        'price_per_night': '',
        'price_currency': 'THB',
        'platform': 'agoda',
        'url': hotel['url'],
        'city': hotel.get('city', ''),
        'scraped_at': datetime.now().isoformat()
    }

    try:
        await asyncio.sleep(2)

        # Property name
        for selector in ['h1[data-selenium="hotel-header-name"]', 'h1']:
            try:
                elem = await page.query_selector(selector)
                if elem:
                    text = await elem.inner_text()
                    if text and len(text) > 2:
                        property_data['property_name'] = text.strip()
                        break
            except:
                continue

        # Location/Neighborhood
        for selector in ['[data-selenium="hotel-address-map"]', '[data-testid="property-address"]']:
            try:
                elem = await page.query_selector(selector)
                if elem:
                    text = await elem.inner_text()
                    property_data['neighborhood'] = extract_neighborhood(text)
                    break
            except:
                continue

        # Average score
        for selector in ['[data-selenium="review-score"]', '[data-testid="review-score"]']:
            try:
                elem = await page.query_selector(selector)
                if elem:
                    text = await elem.inner_text()
                    match = re.search(r'([\d.]+)', text)
                    if match:
                        property_data['avg_score'] = match.group(1)
                        break
            except:
                continue

        # Review count
        for selector in ['[data-selenium="review-count"]', '[data-testid="review-count"]']:
            try:
                elem = await page.query_selector(selector)
                if elem:
                    text = await elem.inner_text()
                    match = re.search(r'([\d,]+)', text)
                    if match:
                        property_data['review_count'] = match.group(1).replace(',', '')
                        break
            except:
                continue

        # Price
        for selector in ['[data-selenium="display-price"]', '[data-testid="price-display"]']:
            try:
                elem = await page.query_selector(selector)
                if elem:
                    text = await elem.inner_text()
                    match = re.search(r'([\d,]+)', text)
                    if match:
                        property_data['price_per_night'] = match.group(1).replace(',', '')
                        break
            except:
                continue

        # Amenities
        amenities = set()
        for selector in ['[data-selenium="hotel-facility-item"]', '[data-testid="facility-item"]']:
            try:
                elems = await page.query_selector_all(selector)
                for elem in elems:
                    text = await elem.inner_text()
                    if text:
                        amenities.add(text.strip())
            except:
                continue
        property_data['amenities'] = '|'.join(sorted(amenities))

    except Exception as e:
        print(f"      [Error] Property extraction: {str(e)[:50]}")

    return property_data


async def extract_reviews(page: Page, property_id: str) -> List[Dict]:
    """Extract all reviews from current page state"""
    reviews = []

    try:
        review_selectors = [
            '[data-selenium="review-item"]',
            '[data-testid="review-item"]',
            '.Review-comment'
        ]

        review_elements = []
        for selector in review_selectors:
            review_elements = await page.query_selector_all(selector)
            if review_elements:
                break

        for elem in review_elements:
            try:
                review = {
                    'review_id': '',
                    'property_id': property_id,
                    'reviewer_name': '',
                    'reviewer_nationality': '',
                    'traveler_group': '',
                    'room_type': '',
                    'stay_duration': '',
                    'stay_date': '',
                    'review_title': '',
                    'review_text_positive': '',
                    'review_text_negative': '',
                    'review_text': '',
                    'rating_score': '',
                    'sub_rating_cleanliness': '',
                    'sub_rating_facilities': '',
                    'sub_rating_location': '',
                    'sub_rating_service': '',
                    'sub_rating_value': '',
                    'review_date': '',
                    'scraped_at': datetime.now().isoformat()
                }

                inner_text = await elem.inner_text()

                # Reviewer name
                for sel in ['[data-selenium="reviewer-name"]', '.reviewer-name']:
                    try:
                        e = await elem.query_selector(sel)
                        if e:
                            review['reviewer_name'] = (await e.inner_text()).strip()
                            break
                    except:
                        continue

                # Nationality
                for sel in ['[data-selenium="reviewer-nationality"]', '.reviewer-nationality']:
                    try:
                        e = await elem.query_selector(sel)
                        if e:
                            review['reviewer_nationality'] = (await e.inner_text()).strip()
                            break
                    except:
                        continue

                if not review['reviewer_nationality']:
                    match = re.search(r'from\s+([A-Za-z\s]+?)(?:\s+\||$)', inner_text)
                    if match:
                        review['reviewer_nationality'] = match.group(1).strip()

                # Traveler type
                for pattern in ['Solo', 'Couple', 'Family', 'Group', 'Business']:
                    if pattern.lower() in inner_text.lower():
                        review['traveler_group'] = pattern
                        break

                # Room type
                for sel in ['[data-selenium="reviewer-room-type"]', '.room-type']:
                    try:
                        e = await elem.query_selector(sel)
                        if e:
                            review['room_type'] = (await e.inner_text()).strip()
                            break
                    except:
                        continue

                # Stay duration
                match = re.search(r'(\d+)\s*night', inner_text, re.I)
                if match:
                    review['stay_duration'] = f"{match.group(1)} nights"

                # Stay date
                match = re.search(r'(?:Stayed|Traveled)\s+(?:in\s+)?([A-Za-z]+\s+\d{4})', inner_text, re.I)
                if match:
                    review['stay_date'] = match.group(1)

                # Review text
                for sel in ['[data-selenium="review-positive"]', '.review-positive']:
                    try:
                        e = await elem.query_selector(sel)
                        if e:
                            review['review_text_positive'] = (await e.inner_text()).strip()
                            break
                    except:
                        continue

                for sel in ['[data-selenium="review-negative"]', '.review-negative']:
                    try:
                        e = await elem.query_selector(sel)
                        if e:
                            review['review_text_negative'] = (await e.inner_text()).strip()
                            break
                    except:
                        continue

                # Combine review text
                parts = []
                if review['review_text_positive']:
                    parts.append(review['review_text_positive'])
                if review['review_text_negative']:
                    parts.append(review['review_text_negative'])
                review['review_text'] = ' | '.join(parts) if parts else inner_text[:500]

                # Rating score
                for sel in ['[data-selenium="review-score"]', '.review-score']:
                    try:
                        e = await elem.query_selector(sel)
                        if e:
                            text = await e.inner_text()
                            match = re.search(r'([\d.]+)', text)
                            if match:
                                review['rating_score'] = match.group(1)
                                break
                    except:
                        continue

                # Review date
                for sel in ['[data-selenium="review-date"]', '.review-date', 'time']:
                    try:
                        e = await elem.query_selector(sel)
                        if e:
                            review['review_date'] = (await e.inner_text()).strip()
                            break
                    except:
                        continue

                # Generate ID
                review['review_id'] = generate_review_id(
                    property_id,
                    review['reviewer_name'] or review['reviewer_nationality'],
                    review['review_date'],
                    review['review_text']
                )

                if review['review_text'] or review['rating_score']:
                    reviews.append(review)

            except:
                continue

    except Exception as e:
        print(f"      [Error] Review extraction: {str(e)[:50]}")

    return reviews


async def scrape_all_reviews_for_hotel(page: Page, hotel: Dict) -> tuple:
    """Scrape property info and all reviews for a hotel"""
    property_id = hotel['property_id']
    url = hotel['url']

    # Navigate to hotel page
    success = await safe_goto(page, url)
    if not success:
        return None, []

    # Extract property info
    property_info = await extract_property_info(page, hotel)

    # Navigate to reviews section
    for selector in ['[data-selenium="reviews-tab"]', 'a[href="#reviews"]', 'button:has-text("Reviews")']:
        try:
            await safe_click(page, selector, timeout=5000)
            await asyncio.sleep(2)
            break
        except:
            continue

    # Scroll to load reviews
    await safe_scroll(page, times=3, delay=1)

    all_reviews = []
    seen_ids = set()

    # Extract initial reviews
    reviews = await extract_reviews(page, property_id)
    for r in reviews:
        if r['review_id'] not in seen_ids:
            seen_ids.add(r['review_id'])
            all_reviews.append(r)

    # Load more reviews
    max_iterations = 50
    consecutive_no_new = 0

    for i in range(max_iterations):
        # Try to click "Show more" or scroll
        clicked = False
        for selector in ['button:has-text("Show more")', '[data-selenium="reviews-load-more"]']:
            try:
                btn = await page.query_selector(selector)
                if btn and await btn.is_visible():
                    await btn.click()
                    await asyncio.sleep(2)
                    clicked = True
                    break
            except:
                continue

        if not clicked:
            await safe_scroll(page, times=2, delay=1)

        await asyncio.sleep(1)

        # Extract new reviews
        reviews = await extract_reviews(page, property_id)
        new_count = 0
        for r in reviews:
            if r['review_id'] not in seen_ids:
                seen_ids.add(r['review_id'])
                all_reviews.append(r)
                new_count += 1

        if new_count == 0:
            consecutive_no_new += 1
            if consecutive_no_new >= 3:
                break
        else:
            consecutive_no_new = 0
            print(f"      +{new_count} reviews (total: {len(all_reviews)})", end="\r")

    print()  # New line
    return property_info, all_reviews


async def scrape_reviews(hotels: List[Dict], city_key: str) -> int:
    """
    Scrape reviews for a list of hotels (called from main.py)

    Args:
        hotels: List of hotel dicts with property_id and url
        city_key: City identifier for checkpoints

    Returns:
        Total number of reviews scraped
    """
    if not hotels:
        print("No hotels to scrape")
        return 0

    # Load already scraped
    scraped_ids = load_scraped_property_ids()

    # Filter out already scraped
    hotels_to_scrape = [h for h in hotels if h['property_id'] not in scraped_ids]

    print(f"  Total hotels: {len(hotels)}")
    print(f"  Already scraped: {len(scraped_ids)}")
    print(f"  To scrape: {len(hotels_to_scrape)}")

    if not hotels_to_scrape:
        print("  All hotels already scraped!")
        return 0

    total_reviews = 0
    start_time = datetime.now()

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

        if config.BLOCK_IMAGES:
            await context.route("**/*.{png,jpg,jpeg,gif,webp,svg,ico}", lambda route: route.abort())

        page = await context.new_page()

        try:
            for idx, hotel in enumerate(hotels_to_scrape):
                print(f"\n  [{idx + 1}/{len(hotels_to_scrape)}] {hotel['property_id']}")

                # Scrape
                property_info, reviews = await scrape_all_reviews_for_hotel(page, hotel)

                if reviews:
                    append_to_csv(REVIEWS_CSV, reviews, REVIEW_FIELDS)
                    total_reviews += len(reviews)
                    print(f"    Reviews: {len(reviews)}")
                else:
                    print(f"    Reviews: 0")

                # Progress
                if (idx + 1) % 5 == 0:
                    elapsed = (datetime.now() - start_time).total_seconds()
                    rate = (idx + 1) / elapsed * 3600 if elapsed > 0 else 0
                    print(f"    [Progress] {idx + 1}/{len(hotels_to_scrape)} | {total_reviews} reviews | {rate:.1f} hotels/hr")

                # Delay
                await human_delay()

                # Rotate user agent
                if (idx + 1) % 30 == 0:
                    await context.close()
                    context = await browser.new_context(
                        user_agent=config.get_random_user_agent(),
                        viewport={'width': 1920, 'height': 1080},
                        locale='en-US'
                    )
                    if config.BLOCK_IMAGES:
                        await context.route("**/*.{png,jpg,jpeg,gif,webp,svg,ico}", lambda route: route.abort())
                    page = await context.new_page()
                    print("    [Rotated user agent]")

        except KeyboardInterrupt:
            print("\n\nInterrupted. Progress saved.")
        finally:
            await browser.close()

    print(f"\n  Reviews scraped: {total_reviews}")
    return total_reviews


async def scrape_hotels(start_idx: int = 0, limit: int = None):
    """
    Scrape properties and reviews from discovered hotels

    Args:
        start_idx: Start from this index (for resuming)
        limit: Limit number of hotels to scrape (None = all)
    """
    # Load discovered hotels
    hotels = load_discovered_hotels()
    if not hotels:
        return

    # Load already scraped
    scraped_ids = load_scraped_property_ids()

    # Filter out already scraped
    hotels_to_scrape = [h for h in hotels if h['property_id'] not in scraped_ids]

    if start_idx > 0:
        hotels_to_scrape = hotels_to_scrape[start_idx:]

    if limit:
        hotels_to_scrape = hotels_to_scrape[:limit]

    print(f"\n{'='*60}")
    print(f"SCRAPING REVIEWS")
    print(f"{'='*60}")
    print(f"Total discovered: {len(hotels)}")
    print(f"Already scraped: {len(scraped_ids)}")
    print(f"To scrape: {len(hotels_to_scrape)}")
    print(f"{'='*60}\n")

    if not hotels_to_scrape:
        print("All hotels already scraped!")
        return

    total_reviews = 0
    start_time = datetime.now()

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

        if config.BLOCK_IMAGES:
            await context.route("**/*.{png,jpg,jpeg,gif,webp,svg,ico}", lambda route: route.abort())

        page = await context.new_page()

        try:
            for idx, hotel in enumerate(hotels_to_scrape):
                print(f"\n[{idx + 1}/{len(hotels_to_scrape)}] {hotel['property_id']} ({hotel.get('star_rating', '?')}⭐)")

                # Scrape
                property_info, reviews = await scrape_all_reviews_for_hotel(page, hotel)

                if property_info:
                    append_to_csv(PROPERTIES_CSV, [property_info], PROPERTY_FIELDS)
                    print(f"    Property: {property_info['property_name'][:40]}...")

                if reviews:
                    append_to_csv(REVIEWS_CSV, reviews, REVIEW_FIELDS)
                    total_reviews += len(reviews)
                    print(f"    Reviews: {len(reviews)}")
                else:
                    print(f"    Reviews: 0")

                # Progress
                if (idx + 1) % 5 == 0:
                    elapsed = (datetime.now() - start_time).total_seconds()
                    rate = (idx + 1) / elapsed * 3600
                    remaining = len(hotels_to_scrape) - (idx + 1)
                    eta = remaining / rate if rate > 0 else 0
                    print(f"    [Progress] {idx + 1}/{len(hotels_to_scrape)} | {total_reviews} reviews | {rate:.1f} hotels/hr | ETA: {eta:.1f}hr")

                # Delay
                await human_delay()

                # Rotate user agent
                if (idx + 1) % 30 == 0:
                    await context.close()
                    context = await browser.new_context(
                        user_agent=config.get_random_user_agent(),
                        viewport={'width': 1920, 'height': 1080},
                        locale='en-US'
                    )
                    if config.BLOCK_IMAGES:
                        await context.route("**/*.{png,jpg,jpeg,gif,webp,svg,ico}", lambda route: route.abort())
                    page = await context.new_page()
                    print("    [Rotated user agent]")

        except KeyboardInterrupt:
            print("\n\nInterrupted. Progress saved.")
        finally:
            await browser.close()

    print(f"\n{'='*60}")
    print(f"COMPLETE")
    print(f"{'='*60}")
    print(f"Hotels scraped: {idx + 1}")
    print(f"Total reviews: {total_reviews}")
    print(f"Output: {PROPERTIES_CSV}, {REVIEWS_CSV}")


async def main():
    import argparse

    parser = argparse.ArgumentParser(description="Scrape reviews from discovered hotels")
    parser.add_argument('--start', type=int, default=0, help='Start from this index')
    parser.add_argument('--limit', type=int, help='Limit number of hotels')
    parser.add_argument('--test', action='store_true', help='Test mode (5 hotels)')

    args = parser.parse_args()

    limit = 5 if args.test else args.limit
    await scrape_hotels(start_idx=args.start, limit=limit)


if __name__ == "__main__":
    asyncio.run(main())
