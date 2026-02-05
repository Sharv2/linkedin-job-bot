"""Job filtering engine for crypto/web3 jobs."""
import re
from typing import List

from src.config import get_keywords, SETTINGS
from src.logger import logger


def is_remote_job(job: dict) -> bool:
    """Check if job is remote."""
    remote_indicators = [
        "remote",
        "work from home",
        "wfh",
        "anywhere",
        "distributed",
        "telecommute",
        "worldwide",
        "global"
    ]

    # Check location
    location = job.get("location", "").lower()
    for indicator in remote_indicators:
        if indicator in location:
            return True

    # Check title
    title = job.get("title", "").lower()
    for indicator in remote_indicators:
        if indicator in title:
            return True

    # Since we're searching with f_WT=2 (remote filter), assume remote if not obvious
    # LinkedIn's remote filter should already be filtering
    return True  # Be lenient since LinkedIn search already filters for remote


def match_keywords(job: dict, keywords: List[str]) -> List[str]:
    """Find which keywords match the job."""
    matched = []

    # Combine title and company for matching
    searchable = f"{job.get('title', '')} {job.get('company', '')}".lower()

    for keyword in keywords:
        keyword_lower = keyword.lower()

        # Direct substring match for multi-word keywords
        if " " in keyword_lower:
            if keyword_lower in searchable:
                matched.append(keyword)
        else:
            # Word boundary match for single words
            pattern = r'\b' + re.escape(keyword_lower) + r'\b'
            if re.search(pattern, searchable):
                matched.append(keyword)

    # Also check if the search query that found this job is a keyword match
    search_query = job.get("search_query", "").lower()
    if search_query and search_query not in [m.lower() for m in matched]:
        matched.append(search_query)

    return matched


def is_crypto_related(job: dict) -> bool:
    """Check if job is crypto/blockchain/web3 related."""
    crypto_terms = [
        "crypto", "cryptocurrency", "blockchain", "web3", "defi",
        "bitcoin", "ethereum", "solidity", "smart contract", "nft",
        "dao", "token", "decentralized", "dapp", "layer 2", "l2",
        "trading", "exchange", "wallet", "protocol", "consensus",
        "staking", "yield", "liquidity", "amm", "dex"
    ]

    searchable = f"{job.get('title', '')} {job.get('company', '')}".lower()

    for term in crypto_terms:
        if term in searchable:
            return True

    # Check if found via crypto search query
    search_query = job.get("search_query", "").lower()
    if search_query in ["blockchain", "crypto", "web3", "defi", "cryptocurrency"]:
        return True

    return False


def filter_jobs(jobs: List[dict]) -> List[dict]:
    """Filter jobs for crypto/web3 positions.

    Since we're using targeted crypto searches, most jobs should be relevant.
    We just need to:
    1. Verify they're crypto-related
    2. Add matched keywords
    """
    keywords = get_keywords()
    filtered = []

    for job in jobs:
        # Check if crypto related (should be, since we searched for crypto terms)
        if not is_crypto_related(job):
            logger.debug(f"Skipping non-crypto job: {job.get('title')}")
            continue

        # Get matched keywords
        matched_keywords = match_keywords(job, keywords)

        # If no keywords matched, use the search query
        if not matched_keywords:
            search_query = job.get("search_query", "")
            if search_query:
                matched_keywords = [search_query]

        job["matched_keywords"] = matched_keywords
        filtered.append(job)

    logger.info(f"Filtered {len(filtered)} crypto jobs from {len(jobs)} total")
    return filtered


def test_filter():
    """Test the filter with sample jobs."""
    sample_jobs = [
        {
            "job_id": "1",
            "title": "Blockchain Developer",
            "company": "Crypto Startup",
            "location": "Remote",
            "link": "https://linkedin.com/jobs/1",
            "search_query": "blockchain"
        },
        {
            "job_id": "2",
            "title": "Software Engineer",
            "company": "Regular Tech Corp",
            "location": "New York, NY",
            "link": "https://linkedin.com/jobs/2",
            "search_query": "blockchain"
        },
        {
            "job_id": "3",
            "title": "DeFi Protocol Engineer",
            "company": "Web3 Foundation",
            "location": "Remote - Worldwide",
            "link": "https://linkedin.com/jobs/3",
            "search_query": "defi"
        }
    ]

    filtered = filter_jobs(sample_jobs)

    print(f"\nFiltered {len(filtered)} jobs:\n")
    for job in filtered:
        print(f"Title: {job['title']}")
        print(f"Company: {job['company']}")
        print(f"Matched: {job['matched_keywords']}")
        print("-" * 50)


if __name__ == "__main__":
    test_filter()
