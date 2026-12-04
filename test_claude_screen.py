import json
import os
import tempfile
from types import SimpleNamespace

import claude_screen
import config

calls = []


def fake_runs(replies: list):
    def run(command: list, input: str, **options) -> SimpleNamespace:
        calls.append((command, input))
        returncode, output = replies.pop(0)

        return SimpleNamespace(returncode=returncode, stdout=json.dumps(output), stderr="")

    return run


def verdicts(*items: tuple) -> dict:
    papers = [{"index": i, "bucket": bucket, "labels": labels, "reason": "r"} for i, bucket, labels in items]

    return {"result": "", "structured_output": {"papers": papers}}


# small stand-in config files, so edits to the real keywords/authors/buckets don't break this test
tmp = tempfile.mkdtemp()
files = {
    "BUCKETS_FILE": "# comment\n\n=== Gusts ===\nGust loads on aircraft\n\n=== LSTM/RNN/SNN ===\nSome RNN paper\n",
    "KEYWORDS_FILE": "# comment\n=== Section ===\ngust loads on aircraft\nfly-by-feel, machine learning\n",
    "AUTHORS_FILE": "Aimy Wissa, 0000-0002-8468-511X\n",
}

for name, text in files.items():
    path = os.path.join(tmp, name)

    with open(path, "w", encoding="utf-8") as f:
        f.write(text)

    setattr(config, name, path)

assert claude_screen.load_bucket_names(config.BUCKETS_FILE) == ["Gusts", "LSTM/RNN/SNN"]
assert claude_screen.load_labels() == ["gust loads on aircraft", "fly-by-feel, machine learning", "Aimy Wissa"]

papers = [{"title": f"paper {i}", "abstract": "", "venue": "V", "authors": [], "matched_keyword": "loose"} for i in range(3)]
claude_screen.BATCH_SIZE = 2
claude_screen.shutil.which = lambda name: "claude"

# paper 0 fits a bucket and keeps only real labels; paper 1 fits none and is dropped;
# batch 2 omits paper 2, which is kept but marked unscreened
claude_screen.subprocess.run = fake_runs([
    (0, verdicts((0, "Gusts", ["gust loads on aircraft", "made-up label", "Aimy Wissa"]), (1, "none", []))),
    (0, verdicts()),
])
screened = claude_screen.screen_papers(papers)
assert [(p["title"], p["bucket"], p["matched_keyword"]) for p in screened] == [
    ("paper 0", "Gusts", "gust loads on aircraft; Aimy Wissa"),
    ("paper 2", "UNSCREENED", "loose"),
]

command, prompt_input = calls[0]
assert command[command.index("--model") + 1] == "sonnet"
assert command[command.index("--tools") + 1] == ""
schema = json.loads(command[command.index("--json-schema") + 1])
verdict_schema = schema["properties"]["papers"]["items"]["properties"]
assert verdict_schema["bucket"]["enum"] == ["Gusts", "LSTM/RNN/SNN", "none"]
assert verdict_schema["labels"]["items"]["enum"] == ["gust loads on aircraft", "fly-by-feel, machine learning", "Aimy Wissa"]
assert prompt_input.startswith("You screen candidate papers")
assert "=== Gusts ===\nGust loads on aircraft" in prompt_input
assert [c["title"] for c in json.loads(prompt_input[prompt_input.index("\n\n[") + 2:])] == ["paper 0", "paper 1"]

# a bucket outside the list (if the schema ever let one through) is dropped like "none"
calls.clear()
claude_screen.subprocess.run = fake_runs([(0, verdicts((0, "Made-up bucket", []), (1, "LSTM/RNN/SNN", []))), (0, verdicts((0, "none", [])))])
assert [(p["title"], p["matched_keyword"]) for p in claude_screen.screen_papers(papers)] == [("paper 1", "")]

# a failed run (e.g. not logged in) stops screening and keeps everything left unscreened, without retrying
calls.clear()
claude_screen.subprocess.run = fake_runs([(1, {"result": "Not logged in"})])
assert [(p["title"], p["bucket"]) for p in claude_screen.screen_papers(papers)] == [("paper 0", "UNSCREENED"), ("paper 1", "UNSCREENED"), ("paper 2", "UNSCREENED")]
assert len(calls) == 1

# no Claude Code installed: nothing is screened, everything is marked
claude_screen.shutil.which = lambda name: None
assert [p["bucket"] for p in claude_screen.screen_papers(papers)] == ["UNSCREENED"] * 3

# no run at all for an empty list
assert claude_screen.screen_papers([]) == []

print("ok")
