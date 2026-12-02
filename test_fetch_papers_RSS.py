import os
import tempfile

from fetch_papers_RSS import author_pattern, load_seen, mark_seen, match_item, parse_feed

RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>Feed</title>
<item><title><![CDATA[Artificial hair sensors for gust rejection]]></title>
<description><![CDATA[<p>Publication date: March 2027</p><p>Author(s): Robert Wood, Ann Lee</p>]]></description>
<link>https://example.org/a?x=1</link><guid isPermaLink="false">https://example.org/a</guid>
<pubDate>FRI, 11 SEP 2026 01:06:42 -0400</pubDate></item>
</channel></rss>"""

ATOM = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Whisker arrays &amp; flow</title><link rel="alternate" href="https://example.org/b"/>
<author><name>Sarah Bergbreiter</name></author><published>2026-12-02T14:00:00Z</published>
<summary>A study of flow shadowing in whisker sensor arrays.</summary></entry></feed>"""

rss_item = parse_feed(RSS)[0]
assert rss_item["paperId"] == "https://example.org/a"
assert rss_item["url"] == "https://example.org/a?x=1"
assert rss_item["publicationDate"] == "2026-09-11"
assert "Robert Wood" in rss_item["summary"] and "<p>" not in rss_item["summary"]

atom_item = parse_feed(ATOM)[0]
assert atom_item["url"] == "https://example.org/b"
assert atom_item["title"] == "Whisker arrays & flow"
assert atom_item["publicationDate"] == "2026-12-02"
assert atom_item["authors"] == ["Sarah Bergbreiter"]

authors = [(name, author_pattern(name)) for name in ("Robert J Wood", "Sarah Bergbreiter", "Mark Yim")]

# all phrases on a line must match; plural "sensors" matches "sensor"; authors match with or without middle initial
assert match_item(rss_item, [["artificial hair sensor"], ["artificial hair sensor", "MEMS"]], authors) == ["artificial hair sensor", "Robert J Wood"]
assert match_item(atom_item, [["flow shadowing", "whisker sensor array"]], authors) == ["flow shadowing, whisker sensor array", "Sarah Bergbreiter"]

# start-of-word only: "rag" must not match inside "drag"
assert match_item({"title": "drag reduction", "summary": "", "authors": []}, [["rag"]], []) == []

# seen file round-trip; an item with no guid/link falls back to its title as ID
untitled = parse_feed(b"<rss><channel><item><title>No link here</title></item></channel></rss>")[0]
seen_path = os.path.join(tempfile.mkdtemp(), "seen.txt")
assert load_seen(seen_path) == set()
mark_seen(seen_path, [rss_item, untitled])
assert load_seen(seen_path) == {"https://example.org/a", "No link here"}

print("ok")
