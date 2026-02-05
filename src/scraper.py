"""LinkedIn job scraper using Playwright - Multi-query crypto/web3 focused."""
import asyncio
import random
import re
from typing import List, Optional, Set
from urllib.parse import quote_plus

from src.config import SETTINGS
from src.logger import logger

try:
    from playwright.async_api import async_playwright, Page, Browser
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False
    logger.warning("Playwright not installed. Run: pip install playwright && playwright install chromium")

# Rotate user agents to avoid detection
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
]


async def random_delay(min_sec: float = None, max_sec: float = None) -> None:
    """Add random delay for rate limiting."""
    min_sec = min_sec or SETTINGS.get("rate_limit_min_seconds", 3)
    max_sec = max_sec or SETTINGS.get("rate_limit_max_seconds", 8)
    delay = random.uniform(min_sec, max_sec)
    await asyncio.sleep(delay)


def build_search_url(query: str, location: str = "") -> str:
    """Build LinkedIn job search URL for a single query."""
    encoded_query = quote_plus(query)

    # f_WT=2 means remote jobs filter, sortBy=DD sorts by date
    url = f"https://www.linkedin.com/jobs/search/?keywords={encoded_query}&f_WT=2&sortBy=DD"

    if location:
        url += f"&location={quote_plus(location)}"

    return url


async def extract_job_data(card) -> Optional[dict]:
    """Extract data from a single job card."""
    try:
        # Title
        title_el = await card.query_selector(".base-search-card__title")
        title = await title_el.inner_text() if title_el else ""
        title = title.strip()

        # Company
        company_el = await card.query_selector(".base-search-card__subtitle")
        company = await company_el.inner_text() if company_el else ""
        company = company.strip()

        # Location
        location_el = await card.query_selector(".job-search-card__location")
        location = await location_el.inner_text() if location_el else ""
        location = location.strip()

        # Link
        link_el = await card.query_selector("a.base-card__full-link")
        link = await link_el.get_attribute("href") if link_el else ""

        # Posted date
        date_el = await card.query_selector("time")
        posted_date = await date_el.inner_text() if date_el else ""
        posted_date = posted_date.strip()

        # Extract job ID from link
        job_id = ""
        if link:
            # Try to extract LinkedIn job ID from URL
            patterns = [
                r'-(\d{10,})(?:\?|$)',  # ID at end
                r'/view/(\d+)',          # /view/ID
                r'/jobs/view/(\d+)',     # /jobs/view/ID
            ]
            for pattern in patterns:
                match = re.search(pattern, link)
                if match:
                    job_id = match.group(1)
                    break

        # Fallback: use title + company as stable ID
        if not job_id:
            job_id = f"{title}_{company}".lower().replace(" ", "_")[:100]

        if not title or not link:
            return None

        # Clean the link
        clean_link = link.split("?")[0] if link else ""

        return {
            "job_id": job_id,
            "title": title,
            "company": company,
            "location": location,
            "link": clean_link,
            "posted_date": posted_date
        }

    except Exception as e:
        logger.debug(f"Error extracting job data: {e}")
        return None


async def scrape_single_query(page: Page, query: str, seen_ids: Set[str]) -> List[dict]:
    """Scrape jobs for a single search query."""
    jobs = []

    try:
        url = build_search_url(query)
        logger.info(f"Searching: '{query}' ...")

        # Navigate with retry
        for attempt in range(3):
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=45000)
                break
            except Exception as e:
                if attempt < 2:
                    logger.warning(f"Retry {attempt + 1} for '{query}': {e}")
                    await random_delay(2, 5)
                else:
                    raise

        await random_delay(2, 4)

        # Scroll to load more jobs
        for _ in range(3):
            await page.evaluate("window.scrollBy(0, 800)")
            await asyncio.sleep(0.5)

        # Wait for job cards
        try:
            await page.wait_for_selector(".jobs-search__results-list li", timeout=10000)
        except:
            logger.warning(f"No job cards found for '{query}'")
            return []

        # Extract jobs
        job_cards = await page.query_selector_all(".jobs-search__results-list li")
        logger.info(f"Found {len(job_cards)} cards for '{query}'")

        for card in job_cards[:30]:  # Limit per query
            try:
                job = await extract_job_data(card)
                if job and job["job_id"] not in seen_ids:
                    seen_ids.add(job["job_id"])
                    job["search_query"] = query  # Track which query found it
                    jobs.append(job)
            except:
                continue

        logger.info(f"Extracted {len(jobs)} unique jobs from '{query}'")

    except Exception as e:
        logger.error(f"Error scraping '{query}': {e}")

    return jobs


async def scrape_linkedin_jobs(keywords: List[str]) -> List[dict]:
    """Scrape LinkedIn using multiple targeted searches for crypto/web3 jobs."""
    if not PLAYWRIGHT_AVAILABLE:
        logger.error("Playwright not available")
        return []

    # Get search queries from settings, or use default crypto-focused queries
    search_queries = SETTINGS.get("search_queries", [
        "blockchain",
        "crypto",
        "web3",
        "defi",
        "cryptocurrency"
    ])

    all_jobs = []
    seen_ids: Set[str] = set()
    browser = None

    try:
        async with async_playwright() as p:
            # Launch browser with stealth settings
            browser = await p.chromium.launch(
                headless=True,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                    "--disable-dev-shm-usage"
                ]
            )

            context = await browser.new_context(
                viewport={"width": 1920, "height": 1080},
                user_agent=random.choice(USER_AGENTS)
            )

            page = await context.new_page()

            # Run each search query
            for query in search_queries:
                jobs = await scrape_single_query(page, query, seen_ids)
                all_jobs.extend(jobs)

                # Delay between queries to avoid rate limiting
                if query != search_queries[-1]:
                    await random_delay(3, 6)

            await browser.close()

    except Exception as e:
        logger.error(f"Scraping error: {e}")
        if browser:
            try:
                await browser.close()
            except:
                pass

    logger.info(f"Total unique jobs found: {len(all_jobs)}")
    return all_jobs


async def test_scraper():
    """Test the scraper."""
    from src.config import get_keywords
    keywords = get_keywords()
    jobs = await scrape_linkedin_jobs(keywords)

    print(f"\n{'='*60}")
    print(f"Found {len(jobs)} unique crypto/web3 jobs:")
    print(f"{'='*60}\n")

    for job in jobs[:10]:
        print(f"Title: {job['title']}")
        print(f"Company: {job['company']}")
        print(f"Location: {job['location']}")
        print(f"Query: {job.get('search_query', 'N/A')}")
        print(f"Link: {job['link']}")
        print("-" * 50)


if __name__ == "__main__":
    asyncio.run(test_scraper())
