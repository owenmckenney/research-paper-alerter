import time
from datetime import date, timedelta

import requests

import config

SEARCH_URL = "https://api.semanticscholar.org/graph/v1/paper/search"
FIELDS = "title,url,publicationDate,authors"
MAX_RETRIES = 5
BASE_WAIT_SECONDS = 10


def load_keywords(path: str):
    keywords = []

    with open(path, "r") as f:
        for line in f:
            line = line.strip()

            if line == "" or line.startswith("#"):
                continue

            keywords.append(line)

    return keywords


def search_semantic_scholar(keyword: str, days_back: int):
    headers = {}

    if config.S2_API_KEY:
        headers["x-api-key"] = config.S2_API_KEY

    params = {
        "query": keyword,
        "fields": FIELDS,
        "limit": config.MAX_RESULTS_PER_KEYWORD,
    }

    response = None

    for attempt in range(MAX_RETRIES):
        response = requests.get(SEARCH_URL, params=params, headers=headers, timeout=30)

        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After")

            if retry_after:
                wait_seconds = int(retry_after)
            else:
                wait_seconds = BASE_WAIT_SECONDS * (attempt + 1)

            print(f"  rate limited, waiting {wait_seconds}s before retry ({attempt + 1}/{MAX_RETRIES})")
            time.sleep(wait_seconds)
            continue

        break

    response.raise_for_status()
    data = response.json()
    results = data.get("data", [])

    cutoff = date.today() - timedelta(days=days_back)
    recent_papers = []

    for paper in results:
        pub_date_str = paper.get("publicationDate")

        if not pub_date_str:
            continue

        pub_date = date.fromisoformat(pub_date_str)

        if pub_date >= cutoff:
            paper["matched_keyword"] = keyword
            recent_papers.append(paper)

    return recent_papers


def dedupe_papers(papers: list):
    seen_ids = set()
    unique_papers = []

    for paper in papers:
        paper_id = paper.get("paperId")

        if paper_id in seen_ids:
            continue

        seen_ids.add(paper_id)
        unique_papers.append(paper)

    return unique_papers
