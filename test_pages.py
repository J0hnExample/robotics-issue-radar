"""Public build tests with synthetic GitHub responses. Never contact GitHub."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

import pages
from inventory import Gap
from preview import FILES

PROJECT = "team/issues"
HOME = "https://team.github.io/issues/"


def response(query, *, owner, name, after, text):
    assert after is None
    repo = f"{owner}/{name}"
    nodes = []
    for i in range(1, 103):
        node = dict(id=f"{repo}-{i}", number=i, state="OPEN" if i > 1 else "CLOSED",
                    url=f"https://github.com/{repo}/issues/{i}", createdAt="2026-03-01T10:00:00Z",
                    updatedAt="2026-03-01T11:00:00Z", closedAt=None if i > 1 else "2026-03-01T11:00:00Z")
        if text:
            node.update(title=f"Title from {repo}" if i > 1 else "contact @private",
                        labels=dict(nodes=[dict(name="bug")], totalCount=1))
        nodes.append(node)
    return dict(repository=dict(nameWithOwner=repo, visibility="PUBLIC", all=dict(totalCount=len(nodes)),
                                issues=dict(nodes=nodes, totalCount=len(nodes), pageInfo=dict(hasNextPage=False))))


def parse(files):
    html = files["index.html"].decode()
    data = json.loads(html.split('id="radar-data">', 1)[1].split('</script>', 1)[0])
    return data, ET.fromstring(files["all.atom"]), ET.fromstring(files["feed.atom"])


class PagesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        (self.folder / "repositories.txt").write_text("org/one\norg/two\n")
        self.blocked = self.folder / "exclusions.txt"
        self.titles = self.folder / "with-titles.txt"
        self.blocked.touch()
        self.titles.touch()
        fixture = patch("listing.graphql", side_effect=response)
        self.api = fixture.start()
        self.addCleanup(fixture.stop)

    def build(self, **args):
        return pages.build(PROJECT, folder=self.folder, **args)

    def test_configured_sources_follow_both_permissions(self):
        # Exercise the shipped lists too, without requiring a second copy of them.
        selected, titles, excluded = pages.policy(pages.POLICY)
        allowed = (pages.POLICY / "repositories.txt").read_text().split()
        approved = (pages.POLICY / "with-titles.txt").read_text().split()
        self.assertEqual(selected, sorted(repo for repo in allowed if repo.casefold() not in excluded))
        self.assertEqual(titles, set(approved).intersection(selected))

    def test_links_do_not_request_upstream_text(self):
        files, stats = self.build()
        data, full, short = parse(files)
        self.assertEqual(set(files), FILES)
        self.assertEqual(stats["entries"], 204)
        self.assertEqual(stats["recent"], 100)
        self.assertTrue(all(not call.kwargs["text"] for call in self.api.call_args_list))
        self.assertTrue(data["linksOnly"])
        self.assertFalse(data["demo"])
        self.assertEqual(data["fullFeedBytes"], len(files["all.atom"]))
        self.assertEqual(data["projectUrl"], "https://github.com/team/issues")
        self.assertNotIn(b"template=opt-out", files["index.html"])
        self.assertIn(b"template=opt-in.yml", files["index.html"])
        self.assertEqual(set(data["issues"][0]), {"repo", "number", "title", "state", "labels",
                                                  "created", "updated", "closed", "url"})
        self.assertEqual(data["issues"][0]["title"], "org/one #1")
        self.assertEqual(data["issues"][0]["state"], "closed")
        urls = [i["url"] for i in data["issues"]]
        for doc, name, expected in ((full, "all.atom", urls), (short, "feed.atom", urls[:100])):
            self.assertEqual([e.text for e in doc.findall("{*}entry/{*}id")], expected)
            self.assertEqual(doc.find("{*}link[@rel='self']").get("href"), HOME + name)
            self.assertEqual(doc.find("{*}link[@rel='alternate']").get("href"), HOME)
        self.assertNotEqual(full.findtext("{*}title"), short.findtext("{*}title"))
        self.assertNotEqual(full.findtext("{*}id"), short.findtext("{*}id"))

    def test_release_preserves_titles_and_labels_across_all_selected_repositories(self):
        self.titles.write_text("org/one\norg/two\n")
        files, stats = self.build()
        data, full, recent = parse(files)
        self.assertFalse(data["linksOnly"])
        self.assertTrue(all(call.kwargs["text"] for call in self.api.call_args_list))
        self.assertEqual(stats["filtered"], 2)
        self.assertEqual(stats["entries"], 202)
        for row in data["issues"]:
            self.assertEqual(row["title"], "Title from " + row["repo"])
            self.assertEqual(row["labels"], ["bug"])
        for feed, expected in ((full, data["issues"]), (recent, data["issues"][:100])):
            entries = feed.findall("{*}entry")
            self.assertEqual(len(entries), len(expected))
            for entry, row in zip(entries, expected):
                self.assertEqual(entry.findtext("{*}title"), row["title"])
                self.assertEqual([t.get("term") for t in entry.findall("{*}category")], row["labels"])
                self.assertEqual(entry.find("{*}link").get("href"), row["url"])
        self.assertTrue(all(b"contact @private" not in body for body in files.values()))

    def test_text_selection_is_per_repository_and_opt_out_wins(self):
        self.titles.write_text("org/one\n")
        files, stats = self.build()
        self.assertEqual(stats["filtered"], 1)
        self.assertIn(b"Title from org/one", files["all.atom"])
        for body in files.values():
            self.assertNotIn(b"@private", body)
            self.assertNotIn(b"Title from org/two", body)
        self.api.reset_mock()
        self.blocked.write_text("ORG/one\n")
        changed, stats = self.build()
        self.assertEqual(self.api.call_count, 1)
        self.assertEqual(stats["entries"], 102)
        for body in changed.values():
            self.assertNotIn(b"org/one", body)
        for name in ("all.atom", "feed.atom"):
            self.assertEqual(ET.fromstring(files[name]).findtext("{*}id"),
                             ET.fromstring(changed[name]).findtext("{*}id"))

    def test_withdrawal_without_policy_or_network(self):
        files, _ = self.build()
        self.api.reset_mock()
        self.blocked.rename(self.folder / "saved.txt")
        with self.assertRaises(Gap):
            self.build()
        empty, stats = self.build(withdraw=True)
        self.assertTrue(stats["withdrawn"])
        self.api.assert_not_called()
        data, full, short = parse(empty)
        self.assertEqual(data["issues"], [])
        for name, doc in (("all.atom", full), ("feed.atom", short)):
            self.assertEqual(doc.findall("{*}entry"), [])
            self.assertEqual(doc.findtext("{*}id"), ET.fromstring(files[name]).findtext("{*}id"))

    def test_no_partial_results_on_failure_or_policy_change(self):
        self.api.side_effect = [response(None, owner="org", name="one", after=None, text=False),
                                dict(repository=None)]
        with self.assertRaises(Gap):
            self.build()

        def during_fetch(*args, **kwargs):
            self.blocked.write_text("org/two\n")
            return response(*args, **kwargs)
        self.api.side_effect = during_fetch
        with self.assertRaisesRegex(Gap, "changed"):
            self.build()

    def test_invalid_policy_and_paths(self):
        for project in ("user/..", "user/sub/site", "a/name?x", "https://example.org"):
            with self.assertRaises(Gap):
                pages.site(project)
        self.titles.write_text("unlisted/repo")
        with self.assertRaises(Gap):
            self.build()
        self.api.assert_not_called()

    def test_refresh_replaces_the_snapshot_without_changing_feed_identity(self):
        self.titles.write_text("org/one\n")
        self.blocked.write_text("org/two\n")
        first, _ = self.build()
        old, old_full, old_short = parse(first)
        updated = response(None, owner="org", name="one", after=None, text=True)
        nodes = updated["repository"]["issues"]["nodes"]
        nodes[1].update(id="new", number=103, url="https://github.com/org/one/issues/103")
        nodes[2].update(title="Updated issue", state="CLOSED", closedAt="2026-03-02T10:00:00Z",
                        updatedAt="2026-03-02T10:00:00Z")
        self.api.side_effect = None
        self.api.return_value = updated
        for _ in range(2):
            files, _ = self.build()
            data, full, short = parse(files)
            self.assertEqual(data["issues"][0]["title"], "Updated issue")
            self.assertEqual(data["issues"][0]["state"], "closed")
            self.assertEqual({i["number"] for i in data["issues"]}, set(range(3, 104)))
            self.assertEqual(len(data["issues"]), len(old["issues"]))
            for doc, previous, limit in ((full, old_full, 101), (short, old_short, 100)):
                self.assertEqual(doc.findtext("{*}id"), previous.findtext("{*}id"))
                self.assertEqual([e.text for e in doc.findall("{*}entry/{*}id")],
                                 [i["url"] for i in data["issues"][:limit]])

    def test_conflicting_node_ids_abort_the_build(self):
        one, two = [response(None, owner="org", name=name, after=None, text=False)
                    for name in ("one", "two")]
        two["repository"]["issues"]["nodes"][0]["id"] = "org/one-1"
        self.api.side_effect = [one, two]
        with self.assertRaises(Gap):
            self.build()
