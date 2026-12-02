import json

import anthropic

import config

MODEL = "claude-sonnet-5-5"

# papers per request, so each reply stays well under max_tokens
BATCH_SIZE = 40

VERDICT_SCHEMA = {
    "type": "object",
    "properties": {
        "papers": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "index": {"type": "integer"},
                    "keep": {"type": "boolean"},
                    "reason": {"type": "string"},
                },
                "required": ["index", "keep", "reason"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["papers"],
    "additionalProperties": False,
}


def build_system_prompt() -> str:
    with open(config.KEYWORDS_FILE, "r", encoding="utf-8") as f:
        keywords = f.read()

    with open(config.AUTHORS_FILE, "r", encoding="utf-8") as f:
        authors = f.read()

    return f"""You screen candidate papers for a researcher's weekly reading digest. The candidates came from a loose keyword search, so many of them only share words with the researcher's topics.

Keep a paper if this researcher would plausibly want to read it: it is on, or closely adjacent to, one of their topics, or one of the authors they follow wrote it. Drop papers that only share vocabulary with a keyword but belong to an unrelated field. When unsure, keep it: a missed relevant paper costs the researcher more than skimming past an irrelevant one.

Their search keywords (one query per line; commas separate terms of one query, "===" lines are topic headings, "#" lines are comments):
<keywords>
{keywords}
</keywords>

Authors they follow (name, then ORCID if known):
<authors>
{authors}
</authors>

You will get a JSON list of papers. Return a verdict for every paper by its index, with a one-sentence reason."""


def screen_papers(papers: list[dict], client: anthropic.Anthropic | None = None) -> list[dict]:
    if not papers:
        return papers

    if client is None:
        if not config.ANTHROPIC_API_KEY:
            print("ANTHROPIC_API_KEY not set, skipping Claude screening")
            return papers

        client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)

    system_prompt = build_system_prompt()
    kept = []

    for start in range(0, len(papers), BATCH_SIZE):
        batch = papers[start:start + BATCH_SIZE]
        candidates = []

        for index, paper in enumerate(batch):
            candidates.append({
                "index": index,
                "title": paper.get("title"),
                "abstract": paper.get("abstract") or "",
                "venue": paper.get("venue"),
                "authors": paper.get("authors", []),
                "found_by": paper.get("matched_keyword"),
            })

        print(f"screening papers {start + 1}-{start + len(batch)} of {len(papers)} with {MODEL}")
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            # if Sonnet declines a request, the API reruns it on a fallback model instead of failing
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            # the system prompt is identical for every batch, so later batches read it from cache
            system=[{"type": "text", "text": system_prompt, "cache_control": {"type": "ephemeral"}}],
            output_config={
                "effort": "medium",
                "format": {"type": "json_schema", "schema": VERDICT_SCHEMA},
            },
            messages=[{"role": "user", "content": json.dumps(candidates, ensure_ascii=False)}],
        )

        # a refusal or cut-off reply has no usable verdicts: keep the batch rather than lose papers
        if response.stop_reason != "end_turn":
            print(f"  Claude stopped with '{response.stop_reason}', keeping these {len(batch)} paper(s) unscreened")
            kept.extend(batch)
            continue

        text = next(block.text for block in response.content if block.type == "text")
        verdicts = {verdict["index"]: verdict for verdict in json.loads(text)["papers"]}

        for index, paper in enumerate(batch):
            verdict = verdicts.get(index)

            # a paper Claude skipped is kept, for the same reason
            if verdict is None or verdict["keep"]:
                kept.append(paper)
            else:
                print(f"  dropped: {paper.get('title')} ({verdict['reason']})")

    print(f"Claude kept {len(kept)} of {len(papers)} paper(s)")

    return kept
