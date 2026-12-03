from types import SimpleNamespace

import config
import fetch_papers_OA

WORK = {
    "id": "https://openalex.org/W1",
    "display_name": "Hair sensors for gusts",
    "publication_date": "2026-12-01",
    "doi": "https://doi.org/10.1/x",
    "authorships": [{"author": {"display_name": "Aimy Wissa"}}],
    "primary_location": {"source": {"display_name": "Bioinspiration & Biomimetics"}},
    "abstract_inverted_index": {"sensors": [1], "Hair": [0], "detect": [2, 4], "gusts": [3]},
}
sent = []


def fake_get(url: str, params: dict, headers: dict, timeout: int) -> SimpleNamespace:
    sent.append({**params, **headers})

    return SimpleNamespace(status_code=200, raise_for_status=lambda: None, json=lambda: {"results": [WORK]})


fetch_papers_OA.requests.get = fake_get
config.OPENALEX_API_KEY = "test-key"
paper = fetch_papers_OA.search_openalex(["artificial hair sensor", "gust"], 7)[0]

# any part may match (OR), ranked by relevance, with the key and the larger cap
assert sent[0]["filter"].startswith("title_and_abstract.search:(artificial hair sensor) OR (gust),")
assert sent[0]["sort"] == "relevance_score:desc"
assert sent[0]["Authorization"] == "Bearer test-key"
assert "api_key" not in sent[0]
assert sent[0]["per_page"] == config.MAX_RESULTS_PER_KEYWORD
# the inverted index is rebuilt in word order
assert paper["abstract"] == "Hair sensors detect gusts detect"
assert paper["matched_keyword"] == "artificial hair sensor, gust"

# author searches keep the newest-first sort (relevance needs a text search)
fetch_papers_OA.search_by_author("Aimy Wissa", "0000-0002-8468-511X", 7)
assert sent[1]["sort"] == "publication_date:desc"

# a spent daily budget (long Retry-After) fails at once, without sleeping, and says whether a key was sent
fetch_papers_OA.requests.get = lambda url, params, headers, timeout: SimpleNamespace(status_code=429, headers={"Retry-After": "3600"}, text='{"reason": "daily_budget"}')
fetch_papers_OA.time.sleep = lambda seconds: (_ for _ in ()).throw(AssertionError("should not sleep"))
config.OPENALEX_API_KEY = None

try:
    fetch_papers_OA.search_openalex(["gust"], 7)
    raise AssertionError("expected a failure")
except RuntimeError as error:
    assert "WITHOUT an API key" in str(error) and "daily_budget" in str(error)

print("ok")
