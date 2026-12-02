import json
import shutil
import subprocess

import config

# Claude Code alias for the latest Sonnet; runs on your Claude subscription, not API billing
MODEL = "sonnet"

# papers per Claude Code run
BATCH_SIZE = 40

# a run that takes longer than this counts as failed
TIMEOUT_SECONDS = 600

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


def build_instructions() -> str:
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

The papers follow as a JSON list. Return a verdict for every paper by its index, with a one-sentence reason."""


def screen_papers(papers: list[dict]) -> list[dict]:
    if not papers:
        return papers

    claude = shutil.which("claude")

    if claude is None:
        print("Claude Code (claude) not found on PATH, skipping screening")

        return papers

    instructions = build_instructions()
    command = [
        claude, "-p", "Screen the papers in the input, following the instructions at its top.",
        "--model", MODEL,
        "--effort", "medium",
        "--output-format", "json",
        "--json-schema", json.dumps(VERDICT_SCHEMA),
        # a pure judging job: no tools, and none of your CLAUDE.md, hooks, plugins or MCP servers
        "--tools", "",
        "--safe-mode",
        "--no-session-persistence",
    ]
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

        print(f"screening papers {start + 1}-{start + len(batch)} of {len(papers)} with Claude Code ({MODEL})")
        prompt_input = instructions + "\n\n" + json.dumps(candidates, ensure_ascii=False)

        try:
            run = subprocess.run(command, input=prompt_input, capture_output=True, text=True, encoding="utf-8", timeout=TIMEOUT_SECONDS)
            output = json.loads(run.stdout)
        except subprocess.TimeoutExpired:
            output = {"result": f"timed out after {TIMEOUT_SECONDS}s"}
        except json.JSONDecodeError:
            output = {"result": run.stderr or run.stdout}

        verdicts = output.get("structured_output")

        # not logged in, usage limit, timeout: the next batch would fail the same way, so stop
        # screening and keep the rest rather than lose papers
        if verdicts is None:
            print(f"  Claude Code failed ({str(output.get('result'))[:300]}), keeping the remaining {len(papers) - start} paper(s) unscreened")
            kept.extend(papers[start:])
            break

        verdicts_by_index = {verdict["index"]: verdict for verdict in verdicts["papers"]}

        for index, paper in enumerate(batch):
            verdict = verdicts_by_index.get(index)

            # a paper Claude skipped is kept, for the same reason
            if verdict is None or verdict["keep"]:
                kept.append(paper)
            else:
                print(f"  dropped: {paper.get('title')} ({verdict['reason']})")

    print(f"Claude kept {len(kept)} of {len(papers)} paper(s)")

    return kept
