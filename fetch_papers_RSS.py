import html
import os
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime

import requests

import config
from fetch_papers_OA import dedupe_papers, load_authors, load_keywords

# generic client name, no personal details sent to publishers
HEADERS = {"User-Agent": "paper-alert-rss/1.0"}

DATE_TAGS = ("pubDate", "pubdate", "date", "published", "updated", "publicationDate")
SUMMARY_TAGS = ("description", "summary", "abstract", "encoded", "content")
AUTHOR_TAGS = ("author", "creator", "authors", "contributor")


def load_venue_feeds(venues_path: str, feeds_path: str) -> tuple[dict[str, list[str]], list[str]]:
    feeds = {}

    with open(feeds_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()

            if line == "" or line.startswith("#"):
                continue

            venue, url = line.rsplit("|", 1)
            feeds.setdefault(venue.strip(), []).append(url.strip())

    venue_feeds = {}
    missing = []

    with open(venues_path, "r", encoding="utf-8") as f:
        for line in f:
            venue = line.strip()

            if venue == "" or venue.startswith("#") or venue in venue_feeds or venue in missing:
                continue

            if venue in feeds:
                venue_feeds[venue] = feeds[venue]
            else:
                missing.append(venue)

    return venue_feeds, missing


def _normalize(text: str) -> str:
    text = re.sub(r"[^\w\s]", " ", text.lower())

    return " ".join(text.split())


def _parse_date(text: str) -> str | None:
    for parser in (parsedate_to_datetime, datetime.fromisoformat):
        try:
            parsed = parser(text.strip())
        except (TypeError, ValueError, IndexError):
            continue

        return parsed.date().isoformat()

    return None


def parse_feed(xml_bytes: bytes) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    items = []

    # RSS 2.0 <item>, RSS 1.0/RDF <item> and Atom <entry> all hold one paper each
    for element in root.iter():
        if element.tag.rsplit("}", 1)[-1] not in ("item", "entry"):
            continue

        fields = {}
        link = None

        for child in element:
            name = child.tag.rsplit("}", 1)[-1]
            text = " ".join("".join(child.itertext()).split())
            fields.setdefault(name, []).append(text)

            if name == "link" and link is None:
                link = child.get("href") or text or None

        summary = " ".join(text for tag in SUMMARY_TAGS for text in fields.get(tag, []))
        summary = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", summary)).split())
        dates = [_parse_date(text) for tag in DATE_TAGS for text in fields.get(tag, [])]
        guid = fields.get("guid", [None])[0]
        title = fields.get("title", [""])[0]

        items.append({
            "paperId": guid or link or title,
            "title": title,
            "url": link,
            "publicationDate": next((d for d in dates if d), None),
            "authors": [text for tag in AUTHOR_TAGS for text in fields.get(tag, [])],
            "summary": summary,
        })

    return items


def fetch_feed(url: str) -> list[dict]:
    response = requests.get(url, headers=HEADERS, timeout=30)
    response.raise_for_status()

    return parse_feed(response.content)


def author_pattern(name: str) -> re.Pattern:
    # ponytail: name-only match (RSS has no ORCIDs); "First [Middle] Last" only, misses "Last, F." styles
    tokens = _normalize(name).split()

    return re.compile(rf"\b{tokens[0]}\b(?: \w+){{0,2}} {tokens[-1]}\b")


def match_item(item: dict, keyword_groups: list[list[str]], author_patterns: list[tuple[str, re.Pattern]]) -> list[str]:
    text = _normalize(item["title"] + " " + item["summary"])
    author_text = _normalize(" ".join(item["authors"]) + " " + item["summary"])
    labels = []

    # every phrase on a keyword line must appear (start-of-word match, so plurals still hit)
    for phrases in keyword_groups:
        if all(re.search(r"\b" + re.escape(_normalize(phrase)), text) for phrase in phrases):
            labels.append(", ".join(phrases))

    for name, pattern in author_patterns:
        if pattern.search(author_text):
            labels.append(name)

    return labels


def load_seen(path: str) -> set[str]:
    if not os.path.exists(path):
        return set()

    with open(path, "r", encoding="utf-8") as f:
        seen = set(f.read().splitlines())

    return seen


def mark_seen(path: str, papers: list[dict]) -> None:
    # call only after the digest email is sent, so a failed send doesn't lose papers
    with open(path, "a", encoding="utf-8") as f:
        for paper in papers:
            f.write(paper["paperId"] + "\n")


def search_feeds(venue_feeds: dict[str, list[str]], keyword_groups: list[list[str]], authors: list[tuple[str, str | None]], seen: set[str]) -> list[dict]:
    # "new" means "not emailed before", not "dated in the last N days": IEEE/SAGE/AIAA issue feeds
    # list papers with their original online date, often months old, so a date window misses them
    author_patterns = [(name, author_pattern(name)) for name, _orcid in authors]
    fetched_urls = set()
    papers = []

    for venue, urls in venue_feeds.items():
        for url in urls:
            if url in fetched_urls:
                continue

            fetched_urls.add(url)

            try:
                items = fetch_feed(url)
            except (requests.RequestException, ET.ParseError) as error:
                print(f"  FAILED {venue}: {error}")
                continue

            unseen = [item for item in items if item["paperId"] not in seen]
            print(f"{venue}: {len(items)} item(s), {len(unseen)} not emailed before")

            for item in unseen:
                for label in match_item(item, keyword_groups, author_patterns):
                    papers.append({**item, "venue": venue, "matched_keyword": label})

    return papers


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    venue_feeds, missing = load_venue_feeds(config.VENUES_FILE, config.FEEDS_FILE)
    print(f"{len(venue_feeds)} venue(s) with feeds, {len(missing)} without:")

    for venue in missing:
        print(f"  no RSS feed: {venue}")

    keyword_groups = load_keywords(config.KEYWORDS_FILE)
    authors = load_authors(config.AUTHORS_FILE)
    # console test only: doesn't call mark_seen, so reruns show the same matches
    papers = dedupe_papers(search_feeds(venue_feeds, keyword_groups, authors, load_seen(config.SEEN_FILE)))
    print(f"\n{len(papers)} matching paper(s):")

    for paper in papers:
        print(f"- [{paper['venue']}] {paper['title']}\n    {paper['url']}  ({paper['matched_keyword']})")
