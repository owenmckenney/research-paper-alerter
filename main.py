import sys
import time

import claude_screen
import config
import fetch_papers_OA as fetch_papers
import format_email
import send_email

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SECONDS_BETWEEN_KEYWORDS = 3


def main():
    # without a key, a run gets only the shared 1,000-credit daily budget and fails about 100 searches in
    print(f"OpenAlex API key: {'set' if config.OPENALEX_API_KEY else 'NOT SET'}")

    keyword_groups = fetch_papers.load_keywords(config.KEYWORDS_FILE)
    print(f"loaded {len(keyword_groups)} keyword line(s)")

    all_papers = []

    for i, phrases in enumerate(keyword_groups):
        print(f"searching for: {', '.join(phrases)}")
        papers = fetch_papers.search_openalex(phrases, config.DAYS_BACK)
        print(f"  found {len(papers)} paper(s)")
        all_papers.extend(papers)

        if i < len(keyword_groups) - 1:
            time.sleep(SECONDS_BETWEEN_KEYWORDS)

    authors = fetch_papers.load_authors(config.AUTHORS_FILE)
    print(f"loaded {len(authors)} author(s)")

    for i, (author_name, orcid) in enumerate(authors):
        if orcid:
            print(f"searching for author: {author_name} ({orcid})")
        else:
            print(f"searching for author: {author_name}")

        papers = fetch_papers.search_by_author(author_name, orcid, config.DAYS_BACK)
        print(f"  found {len(papers)} paper(s)")
        all_papers.extend(papers)

        if i < len(authors) - 1:
            time.sleep(SECONDS_BETWEEN_KEYWORDS)

    venues = fetch_papers.load_venues(config.VENUES_FILE)
    print(f"loaded {len(venues)} venue(s)")

    venue_matched_papers = fetch_papers.filter_by_venue(all_papers, venues)
    print(f"{len(venue_matched_papers)} paper(s) after venue filter")

    unique_papers = fetch_papers.dedupe_papers(venue_matched_papers)
    print(f"{len(unique_papers)} unique paper(s) after dedup")

    # falls back to sending every paper if Claude Code is missing or fails
    screened_papers = claude_screen.screen_papers(unique_papers)

    subject = format_email.build_subject()
    intro = format_email.build_intro()
    paper_list_html = format_email.build_html(screened_papers)
    html_body = f"<p>{intro}</p>\n{paper_list_html}"

    send_email.send_email(subject, html_body)
    print("email sent")


if __name__ == "__main__":
    main()
