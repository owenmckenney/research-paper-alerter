import json
import shutil
import subprocess

import config
import fetch_papers_OA

# Claude Code alias for the latest Sonnet; runs on your Claude subscription, not API billing
MODEL = "sonnet"

# papers per Claude Code run
BATCH_SIZE = 40

# a run that takes longer than this counts as failed
TIMEOUT_SECONDS = 600

# bucket shown for papers Claude couldn't screen, so they stand out in the email
UNSCREENED = "UNSCREENED"


def load_bucket_names(path: str) -> list[str]:
    with open(path, "r", encoding="utf-8") as f:
        names = [line.strip().strip("=").strip() for line in f if line.startswith("===")]

    return names


def load_labels() -> list[str]:
    keyword_labels = [", ".join(phrases) for phrases in fetch_papers_OA.load_keywords(config.KEYWORDS_FILE)]
    author_names = [name for name, _orcid in fetch_papers_OA.load_authors(config.AUTHORS_FILE)]

    return list(dict.fromkeys(keyword_labels + author_names))


def build_schema(buckets: list[str], labels: list[str]) -> dict:
    # enums keep Claude to real bucket names and exact keyword lines; screen_papers checks again anyway
    verdict = {
        "type": "object",
        "properties": {
            "index": {"type": "integer"},
            "bucket": {"type": "string", "enum": buckets + ["none"]},
            "labels": {"type": "array", "items": {"type": "string", "enum": labels}},
            "reason": {"type": "string"},
        },
        "required": ["index", "bucket", "labels", "reason"],
        "additionalProperties": False,
    }

    return {
        "type": "object",
        "properties": {"papers": {"type": "array", "items": verdict}},
        "required": ["papers"],
        "additionalProperties": False,
    }


def build_instructions(labels: list[str]) -> str:
    with open(config.BUCKETS_FILE, "r", encoding="utf-8") as f:
        buckets = f.read()

    label_lines = "\n".join(labels)

    return f"""You screen candidate papers for a researcher's weekly reading digest. The candidates came from a loose keyword search, so many of them only share words with the researcher's topics. Be strict.

The researcher's interests are defined by their Zotero library, sorted into buckets. Each bucket below lists the titles of the papers already filed in it:
<buckets>
{buckets}
</buckets>

For every candidate paper, decide two things.

1. bucket: the one bucket this paper belongs in, meaning the researcher would file it next to the papers listed there because it studies the same kind of problem, with comparable systems or methods. Answer "none" if it fits no bucket. Sharing vocabulary is not enough: a paper that mentions flow, sensors, gusts, wings, reinforcement learning or neural networks but belongs to another field (medicine, energy systems, chemistry, civil engineering, generic computer vision, and so on) is "none". When unsure, answer "none". This applies to papers by followed authors too.

2. labels: the keyword lines (copied exactly from the list below) and followed authors that genuinely describe this paper. A keyword line applies only if every one of its comma-separated parts describes what the paper is actually about, not just a word that appears in its abstract. Give at most the 3 most specific lines. Include a followed author's name only if that person is in the paper's author list. Give an empty list if nothing applies. "found_by" is the search that surfaced the paper; it is often a poor match and is not evidence on its own.

Keyword lines and followed authors:
<labels>
{label_lines}
</labels>

The papers follow as a JSON list. Return a verdict for every paper by its index, with a one-sentence reason."""


def mark_unscreened(papers: list[dict]) -> list[dict]:

    return [{**paper, "bucket": UNSCREENED} for paper in papers]


def screen_papers(papers: list[dict]) -> list[dict]:
    if not papers:
        return papers

    claude = shutil.which("claude")

    if claude is None:
        print("Claude Code (claude) not found on PATH, skipping screening")

        return mark_unscreened(papers)

    buckets = load_bucket_names(config.BUCKETS_FILE)
    labels = load_labels()
    instructions = build_instructions(labels)
    command = [
        claude, "-p", "Screen the papers in the input, following the instructions at its top.",
        "--model", MODEL,
        "--effort", "medium",
        "--output-format", "json",
        "--json-schema", json.dumps(build_schema(buckets, labels)),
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
        # screening and send the rest marked UNSCREENED rather than lose papers
        if verdicts is None:
            print(f"  Claude Code failed ({str(output.get('result'))[:300]}), keeping the remaining {len(papers) - start} paper(s) unscreened")
            kept.extend(mark_unscreened(papers[start:]))
            break

        verdicts_by_index = {verdict["index"]: verdict for verdict in verdicts["papers"]}

        for index, paper in enumerate(batch):
            verdict = verdicts_by_index.get(index)

            # a paper Claude skipped is kept unscreened, for the same reason
            if verdict is None:
                kept.extend(mark_unscreened([paper]))
            elif verdict["bucket"] in buckets:
                # the email shows Claude's checked labels, not the loose search that found the paper
                checked_labels = [label for label in verdict["labels"] if label in labels]
                kept.append({**paper, "bucket": verdict["bucket"], "matched_keyword": "; ".join(checked_labels)})
            else:
                print(f"  dropped: {paper.get('title')} ({verdict['reason']})")

    print(f"Claude kept {len(kept)} of {len(papers)} paper(s)")

    return kept
