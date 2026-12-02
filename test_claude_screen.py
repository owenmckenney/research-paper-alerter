import json
from types import SimpleNamespace

import claude_screen

calls = []


def fake_runs(replies: list):
    def run(command: list, input: str, **options) -> SimpleNamespace:
        calls.append((command, input))
        returncode, output = replies.pop(0)

        return SimpleNamespace(returncode=returncode, stdout=json.dumps(output), stderr="")

    return run


def verdicts(*items: tuple) -> dict:
    return {"result": "", "structured_output": {"papers": [{"index": i, "keep": keep, "reason": "r"} for i, keep in items]}}


papers = [{"title": f"paper {i}", "abstract": "", "venue": "V", "authors": [], "matched_keyword": "k"} for i in range(3)]
claude_screen.BATCH_SIZE = 2
claude_screen.shutil.which = lambda name: "claude"

# batch 1 keeps paper 0 and drops paper 1; batch 2 omits paper 2, which is kept anyway
claude_screen.subprocess.run = fake_runs([(0, verdicts((0, True), (1, False))), (0, verdicts())])
assert [p["title"] for p in claude_screen.screen_papers(papers)] == ["paper 0", "paper 2"]
command, prompt_input = calls[0]
assert command[command.index("--model") + 1] == "sonnet"
assert command[command.index("--tools") + 1] == ""
assert prompt_input.startswith("You screen candidate papers")
assert [c["title"] for c in json.loads(prompt_input[prompt_input.index("\n\n[") + 2:])] == ["paper 0", "paper 1"]

# a failed run (e.g. not logged in) stops screening and keeps everything left, without retrying
calls.clear()
claude_screen.subprocess.run = fake_runs([(1, {"result": "Not logged in"})])
assert [p["title"] for p in claude_screen.screen_papers(papers)] == ["paper 0", "paper 1", "paper 2"]
assert len(calls) == 1

# no Claude Code installed: nothing is screened
claude_screen.shutil.which = lambda name: None
assert claude_screen.screen_papers(papers) == papers

# no run at all for an empty list
assert claude_screen.screen_papers([]) == []

print("ok")
