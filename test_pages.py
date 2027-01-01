"""Public build tests with synthetic GitHub responses. Never contact GitHub."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

import pages
from inventory import Gap
from preview import FILES
from test_preview import payload

PROJECT = "team/issues"
HOME = "https://team.github.io/issues/"


def response(query, *, owner, name, after, text, deadline=None):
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
    return dict(repository=dict(nameWithOwner=repo, visibility="PUBLIC", hasIssuesEnabled=True,
                                isDisabled=False, all=dict(totalCount=len(nodes)),
                                issues=dict(nodes=nodes, totalCount=len(nodes), pageInfo=dict(hasNextPage=False))))


def parse(files):
    html = files["index.html"].decode()
    data = payload(html)
    return data, ET.fromstring(files["all.atom"]), ET.fromstring(files["feed.atom"])


class PagesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        (self.folder / "repositories.txt").write_text("org/one\norg/two\n")
        self.revision = "ab" * 16
        (self.folder / "review-id.txt").write_text(self.revision)
        review = patch.dict(os.environ)
        review.start()
        self.addCleanup(review.stop)
        self.titles = self.folder / "with-titles.txt"
        self.exclude("")
        self.titles.touch()
        fixture = patch("listing.graphql", side_effect=response)
        self.api = fixture.start()
        self.addCleanup(fixture.stop)

    def exclude(self, names):
        os.environ["RADAR_REVIEW"] = json.dumps([self.revision, names.splitlines()])

    def build(self, **args):
        return pages.build(PROJECT, folder=self.folder, **args)

    def test_configured_sources_follow_both_permissions(self):
        # Exercise the active lists with a synthetic review. A broken live
        # review must reach the workflow's withdrawal path after offline tests.
        for name in ("repositories.txt", "with-titles.txt"):
            (self.folder / name).write_bytes((pages.POLICY / name).read_bytes())
        selected, titles, excluded, _ = pages.policy(self.folder)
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
        self.assertIsNone(data["removalUrl"])
        self.assertNotIn(b"template=opt-out", files["index.html"])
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
        self.exclude("ORG/one\n")
        changed, stats = self.build()
        self.assertEqual(self.api.call_count, 1)
        self.assertEqual(stats["entries"], 102)
        for body in changed.values():
            self.assertNotIn(b"org/one", body)
        for name in ("all.atom", "feed.atom"):
            self.assertEqual(ET.fromstring(files[name]).findtext("{*}id"),
                             ET.fromstring(changed[name]).findtext("{*}id"))

    def test_stats_follow_screening_closure_reopening_and_empty_editions(self):
        names = "org/one\norg/two\norg/three\norg/four\n"
        (self.folder / "repositories.txt").write_text(names)
        self.titles.write_text("org/one\norg/two\n")
        self.exclude("ORG/three\n")

        def fixture(*args, **kwargs):
            result = response(*args, **kwargs)
            nodes = result["repository"]["issues"]["nodes"]
            if kwargs["name"] == "two":
                for node in nodes:
                    node["title"] = "contact @private"
            elif kwargs["name"] == "one" and day == 2:
                nodes[1].update(state="CLOSED", closedAt=nodes[1]["updatedAt"])
            return result

        self.api.side_effect = fixture
        ids = {}
        for day, expected in enumerate([(202, 203, 1, 2), (201, 203, 2, 2),
                                        (202, 203, 1, 2), (0, 0, 0, 0)], 1):
            if day == 4:
                self.exclude(names)
            now = datetime(2026, 4, day, 3, 4, 5, tzinfo=timezone.utc)
            with patch("pages.datetime") as clock:
                clock.now.return_value = now
                if day == 4:
                    with self.assertRaisesRegex(Gap, "No approved source"):
                        self.build()
                    files, stats = self.build(withdraw=True)
                else:
                    files, stats = self.build()
            self.assertEqual(set(files), {"index.html", "all.atom", "feed.atom", "stats.svg"})
            self.assertEqual(stats["filtered"], 103 if day < 4 else 0)
            self.assertEqual(stats["sources"], 3 if day < 4 else 0)
            data, full, recent = parse(files)
            svg = ET.fromstring(files["stats.svg"])
            texts = [node.text.strip() for node in svg.findall(".//{*}text")]
            if day == 4:
                self.assertIn(b"Issue counts unavailable", files["stats.svg"])
            else:
                self.assertEqual([int(t.replace(",", "")) for t in texts[:4]], list(expected))
                self.assertEqual(texts[4:7], ["Indexed", "Closed", "Repositories"])
                self.assertEqual(texts[-1], now.strftime("Updated %Y-%m-%d %H:%M:%S UTC"))
            self.assertEqual(data["updated"], now.isoformat())
            self.assertEqual(full.findtext("{*}updated"), data["updated"])
            self.assertNotIn("org/", "".join(svg.itertext()))
            self.assertFalse(svg.findall(".//{*}script"))
            opened, total, closed, represented = expected
            self.assertEqual(opened + closed, total)
            rows = data["issues"]
            self.assertEqual(len(rows), total)
            self.assertEqual(sum(r["state"] == "open" for r in rows), opened)
            self.assertEqual(len({r["repo"] for r in rows}), represented)
            for name, feed, issues in (("all", full, rows), ("recent", recent, rows[:100])):
                identity = feed.findtext("{*}id")
                self.assertEqual(ids.setdefault(name, identity), identity)
                self.assertEqual([(e.findtext("{*}id"), e.findtext("{*}state"), e.findtext("{*}repo"))
                                  for e in feed.findall("{*}entry")],
                                 [(r["url"], r["state"], r["repo"]) for r in issues])
        self.assertNotIn("three", [c.kwargs["name"] for c in self.api.call_args_list])

    def test_withdrawal_without_policy_or_network(self):
        files, _ = self.build()
        self.api.reset_mock()
        os.environ["RADAR_REVIEW"] = ""
        with self.assertRaises(Gap):
            self.build()
        empty, stats = self.build(withdraw=True)
        self.assertTrue(stats["withdrawn"])
        self.assertIn(b"Issue counts unavailable", empty["stats.svg"])
        self.assertNotIn(b"open issues", empty["stats.svg"])
        self.api.assert_not_called()
        data, full, short = parse(empty)
        self.assertEqual(data["issues"], [])
        for name, doc in (("all.atom", full), ("feed.atom", short)):
            self.assertEqual(doc.findall("{*}entry"), [])
            self.assertEqual(doc.findtext("{*}id"), ET.fromstring(files[name]).findtext("{*}id"))

    def test_drop_failed_source_but_abort_on_policy_change(self):
        self.api.side_effect = [response(None, owner="org", name="one", after=None, text=False),
                                dict(repository=None)]
        files, stats = self.build()
        self.assertEqual((stats["sources"], stats["omitted"]), (1, 1))
        self.assertTrue(all(b"org/two" not in body for body in files.values()))

        def during_fetch(*args, **kwargs):
            self.exclude("org/two\n")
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
        self.exclude("org/two\n")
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

    def test_reviewed_opt_in_and_later_exclusion(self):
        source = "arm/new"
        selected = self.folder / "repositories.txt"
        before = selected.read_text()

        def edition(expected_text):
            self.api.reset_mock()
            files, _ = self.build()
            calls = [c.kwargs["text"] for c in self.api.call_args_list if c.kwargs["owner"] == "arm"]
            self.assertEqual(calls, [] if expected_text is None else [expected_text])
            data, full, recent = parse(files)
            rows = data["issues"]
            for doc, expected in ((full, rows), (recent, rows[:100])):
                entries = doc.findall("{*}entry")
                self.assertEqual([e.findtext("{*}id") for e in entries], [r["url"] for r in expected])
                for entry, row in zip(entries, expected):
                    self.assertEqual(entry.findtext("{*}title"), row["title"])
                    self.assertEqual([t.get("term") for t in entry.findall("{*}category")], row["labels"])
            for body in files.values():
                self.assertNotIn(b"contact @private", body)
                if expected_text is None:
                    self.assertNotIn(source.encode(), body)
            return rows

        # A pending or declined request leaves the lists untouched.
        original = edition(None)
        self.assertEqual(edition(None), original)

        # A duplicate edit fails before collection.
        selected.write_text(before + "ORG/One\n")
        self.api.reset_mock()
        with self.assertRaisesRegex(Gap, "only once"):
            self.build()
        self.api.assert_not_called()
        selected.write_text(before + source + "\n")
        self.exclude("ARM/New\n")
        self.titles.write_text(source + "\n")
        self.assertEqual(edition(None), original)

        # A separate restoration decision first permits links, then screened text.
        self.titles.write_text("")
        self.exclude("")
        links = edition(False)
        self.assertEqual(links[102:], original)
        self.assertEqual(links[0]["title"], "arm/new #1")
        self.assertTrue(all(not row["labels"] for row in links[:102]))
        self.titles.write_text(source + "\n")
        titled = edition(True)
        self.assertEqual(titled[101:], original)
        self.assertEqual(titled[0]["number"], 2)
        self.assertTrue(all(row["title"] == "Title from arm/new" and row["labels"] == ["bug"]
                            for row in titled[:101]))
        self.exclude("Arm/NEW\n")
        self.assertEqual(edition(None), original)

    def test_missing_stale_or_malformed_review_blocks_before_fetch(self):
        for raw in (None, "", "[]", "{}", "null", "broken", json.dumps(["0"*32, []]),
                    *[json.dumps([self.revision, bad]) for bad in
                      ("", [None], ["owner/private", "OWNER/Private"], ["owner/private?"])]):
            if raw is None:
                os.environ.pop("RADAR_REVIEW", None)
            else:
                os.environ["RADAR_REVIEW"] = raw
            with self.assertRaisesRegex(Gap, "^Missing, invalid or outdated private source review$"):
                self.build()
            self.api.assert_not_called()
        self.exclude("")
        (self.folder / "review-id.txt").write_text("1"*32)
        with self.assertRaises(Gap):
            self.build()
        self.api.assert_not_called()

    def test_contact_bound_to_project_even_during_withdrawal(self):
        project = pages.PRIVATE_REPORT_PROJECT
        target = f"https://github.com/{project}/security/advisories/new"
        for name in ("README.md", "SECURITY.md", ".github/ISSUE_TEMPLATE/config.yml"):
            self.assertIn(target, (pages.POLICY.parent / name).read_text())
        for withdrawn in (False, True):
            files, _ = pages.build(project, folder=self.folder, withdraw=withdrawn)
            self.assertEqual(parse(files)[0]["removalUrl"], target)
            self.assertNotIn(b"template=opt-out", files["index.html"])
            for repo in ("other-" + project, project + "-dev"):
                other, _ = pages.build(repo, folder=self.folder, withdraw=withdrawn)
                self.assertIsNone(parse(other)[0]["removalUrl"])
                self.assertNotIn(target.encode(), other["index.html"])

    def test_unrelated_private_names_leave_no_trace_in_public_stamp(self):
        with patch("pages.datetime") as clock:
            clock.now.return_value = datetime(2026, 4, 1, tzinfo=timezone.utc)
            original = self.build()
            self.exclude("org/unlisted")
            self.assertEqual(self.build(), original)

    def test_conflicting_node_ids_abort_the_build(self):
        one, two = [response(None, owner="org", name=name, after=None, text=False)
                    for name in ("one", "two")]
        two["repository"]["issues"]["nodes"][0]["id"] = "org/one-1"
        self.api.side_effect = [one, two]
        with self.assertRaises(Gap):
            self.build()
