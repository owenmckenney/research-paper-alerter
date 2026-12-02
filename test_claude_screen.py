import json
from types import SimpleNamespace

import claude_screen


class FakeMessages:
    def __init__(self, replies: list):
        self.replies = replies
        self.requests = []

    def create(self, **request):
        self.requests.append(request)
        stop_reason, verdicts = self.replies.pop(0)
        text = json.dumps({"papers": verdicts})

        return SimpleNamespace(stop_reason=stop_reason, content=[SimpleNamespace(type="text", text=text)])


def fake_client(replies: list) -> SimpleNamespace:
    return SimpleNamespace(beta=SimpleNamespace(messages=FakeMessages(replies)))


papers = [{"title": f"paper {i}", "abstract": "", "venue": "V", "authors": [], "matched_keyword": "k"} for i in range(3)]
claude_screen.BATCH_SIZE = 2

# batch 1 keeps paper 0 and drops paper 1; batch 2 omits paper 2, which is kept anyway
client = fake_client([
    ("end_turn", [{"index": 0, "keep": True, "reason": "on topic"}, {"index": 1, "keep": False, "reason": "unrelated"}]),
    ("end_turn", []),
])
assert [p["title"] for p in claude_screen.screen_papers(papers, client)] == ["paper 0", "paper 2"]
request = client.beta.messages.requests[0]
assert request["model"] == "claude-sonnet-5-5"
assert [c["title"] for c in json.loads(request["messages"][0]["content"])] == ["paper 0", "paper 1"]

# a refused batch is kept whole instead of being lost
client = fake_client([("refusal", []), ("end_turn", [{"index": 0, "keep": False, "reason": "unrelated"}])])
assert [p["title"] for p in claude_screen.screen_papers(papers, client)] == ["paper 0", "paper 1"]

# no request at all for an empty list
assert claude_screen.screen_papers([], fake_client([])) == []

print("ok")
