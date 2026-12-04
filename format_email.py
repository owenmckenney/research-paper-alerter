from datetime import date

import config
import fetch_papers_OA


def build_subject():
    today = date.today().strftime("%B %d, %Y")

    return f"Paper Alert: New Papers as of {today}"


def build_intro():
    keyword_groups = fetch_papers_OA.load_keywords(config.KEYWORDS_FILE)
    labels = []

    for phrases in keyword_groups:
        labels.append(", ".join(phrases))

    keyword_text = "; ".join(labels)

    return f"Here are the papers found this week matching: {keyword_text}"


def build_html(papers: list):
    if not papers:
        return "<p>No new papers this week.</p>"

    items = []

    for paper in papers:
        title = paper.get("title")
        url = paper.get("url")
        # "Zotero bucket: keyword lines that match", either part may be missing
        label = ": ".join(part for part in (paper.get("bucket"), paper.get("matched_keyword")) if part)
        items.append(f'<li style="margin-bottom: 1em">{title}<br>&nbsp;&nbsp;&nbsp;&nbsp;{url}&nbsp;&nbsp;&nbsp;&nbsp;<b>({label})</b></li>')

    return "<ol>\n" + "\n".join(items) + "\n</ol>"
