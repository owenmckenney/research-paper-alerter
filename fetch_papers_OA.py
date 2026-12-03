import difflib
import re
import time
from datetime import date, timedelta

import requests

import config

SEARCH_URL = "https://api.openalex.org/works"
MAX_RETRIES = 5
BASE_WAIT_SECONDS = 10
MAX_WAIT_SECONDS = 60


def load_keywords(path: str):
    keyword_groups = []

    with open(path, "r") as f:
        for line in f:
            line = line.strip()

            # skip blanks, comments, and "=== Section ===" headers
            if line == "" or line.startswith(("#", "===")):
                continue

            raw_phrases = line.split(",")
            phrases = []

            for raw_phrase in raw_phrases:
                phrase = raw_phrase.strip()

                if phrase:
                    phrases.append(phrase)

            keyword_groups.append(phrases)

    return keyword_groups


def load_authors(path: str):
    author_entries = []

    with open(path, "r") as f:
        for line in f:
            line = line.strip()

            if line == "" or line.startswith("#"):
                continue

            parts = line.split(",")
            name = parts[0].strip()
            orcid = parts[1].strip() if len(parts) > 1 else None

            author_entries.append((name, orcid))

    return author_entries


def _normalize_venue(name: str) -> str:
    name = re.sub(r"\(.*?\)", " ", name)
    name = re.sub(r"[^\w\s]", " ", name)

    return " ".join(name.split()).strip().lower()


def load_venues(path: str) -> set:
    venues = set()

    with open(path, "r") as f:
        for line in f:
            line = line.strip()

            if line == "" or line.startswith("#"):
                continue

            venues.add(_normalize_venue(line))

    return venues


def build_query(phrases: list):
    # a paper matches if any comma-separated part matches (all of that part's words, stemmed, in
    # the title/abstract). Requiring every part found ~1 relevant paper per 14 days across all
    # keyword lines; with relevance sort, papers matching more parts still come first, and
    # claude_screen.py drops the extra noise

    return " OR ".join(f"({phrase})" for phrase in phrases)


def _fetch_works(filter_value: str, sort: str = "publication_date:desc"):
    params = {
        "filter": filter_value,
        "per_page": config.MAX_RESULTS_PER_KEYWORD,
        "sort": sort,
    }

    if config.OPENALEX_MAILTO:
        params["mailto"] = config.OPENALEX_MAILTO

    # sent as a header, not ?api_key=, so the key never shows up in a logged request URL
    headers = {}

    if config.OPENALEX_API_KEY:
        headers["Authorization"] = f"Bearer {config.OPENALEX_API_KEY}"

    response = None

    for attempt in range(MAX_RETRIES):
        response = requests.get(SEARCH_URL, params=params, headers=headers, timeout=30)

        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After")

            # a wait this long means the daily budget is spent (it resets at midnight UTC), not a
            # per-second limit, so retrying would only burn minutes before failing anyway
            if retry_after and int(retry_after) > MAX_WAIT_SECONDS:
                key_note = "with an API key" if config.OPENALEX_API_KEY else "WITHOUT an API key (is the OPENALEX_API_KEY secret set?)"
                raise RuntimeError(f"OpenAlex daily budget used up; requests were sent {key_note}. Resets in {int(retry_after) // 60} min. Response: {response.text[:300]}")

            if retry_after:
                wait_seconds = min(int(retry_after), MAX_WAIT_SECONDS)
            else:
                wait_seconds = BASE_WAIT_SECONDS * (attempt + 1)

            print(f"  rate limited, waiting {wait_seconds}s before retry ({attempt + 1}/{MAX_RETRIES})")
            time.sleep(wait_seconds)
            continue

        break

    response.raise_for_status()
    data = response.json()
    results = data.get("results", [])

    papers = []

    for work in results:
        authors = []

        for authorship in work.get("authorships", []):
            author = authorship.get("author", {})
            name = author.get("display_name")

            if name:
                authors.append(name)

        source = (work.get("primary_location") or {}).get("source") or {}

        # OpenAlex stores abstracts as {word: [positions]}; rebuild the text for claude_screen.py
        inverted_abstract = work.get("abstract_inverted_index") or {}
        positioned_words = [(position, word) for word, positions in inverted_abstract.items() for position in positions]
        abstract = " ".join(word for _position, word in sorted(positioned_words))

        paper = {
            "paperId": work.get("id"),
            "title": work.get("display_name"),
            "publicationDate": work.get("publication_date"),
            "url": work.get("doi") or work.get("id"),
            "authors": authors,
            "venue": source.get("display_name"),
            "abstract": abstract,
        }
        papers.append(paper)

    return papers


def search_openalex(phrases: list, days_back: int):
    query = build_query(phrases)
    label = ", ".join(phrases)

    from_date = date.today() - timedelta(days=days_back)
    filter_value = f"title_and_abstract.search:{query},from_publication_date:{from_date.isoformat()}"

    # the looser query matches more papers than the cap, so keep the best matches, not just the newest
    papers = _fetch_works(filter_value, sort="relevance_score:desc")

    for paper in papers:
        paper["matched_keyword"] = label

    return papers


def search_by_author(author_name: str, orcid: str, days_back: int):
    from_date = date.today() - timedelta(days=days_back)

    if orcid:
        filter_value = f"authorships.author.orcid:{orcid},from_publication_date:{from_date.isoformat()}"
    else:
        filter_value = f'raw_author_name.search:"{author_name}",from_publication_date:{from_date.isoformat()}'

    papers = _fetch_works(filter_value)

    for paper in papers:
        paper["matched_keyword"] = author_name

    return papers


VENUE_FUZZY_CUTOFF = 0.9


def filter_by_venue(papers: list, venues: set):
    venues_list = list(venues)
    kept = []

    for paper in papers:
        venue = paper.get("venue")

        if not venue:
            continue

        normalized = _normalize_venue(venue)

        if normalized in venues or difflib.get_close_matches(normalized, venues_list, n=1, cutoff=VENUE_FUZZY_CUTOFF):
            kept.append(paper)

    return kept


def dedupe_papers(papers: list):
    seen_ids = set()
    seen_titles = set()
    unique_papers = []

    for paper in papers:
        paper_id = paper.get("paperId")
        title = paper.get("title")
        title_key = " ".join(title.split()).lower() if title else None

        if paper_id is not None and paper_id in seen_ids:
            continue

        if title_key is not None and title_key in seen_titles:
            continue

        if paper_id is not None:
            seen_ids.add(paper_id)

        if title_key is not None:
            seen_titles.add(title_key)

        unique_papers.append(paper)

    return unique_papers
