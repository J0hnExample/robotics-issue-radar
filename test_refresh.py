"""Offline retry, hosted edition and withdrawal checks for the Pages build."""
from contextlib import redirect_stderr
from datetime import datetime, timezone
from io import StringIO
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from inventory import Deferred, Gap, Retryable, graphql
import pages
import retention
from test_pages import HOME, PROJECT, parse, response


def http(status, headers=b"", data=None):
    raw = f"HTTP/2.0 {status}\r\n".encode() + headers + b"Date: Wed, 01 Jan 2025 00:00:00 GMT\r\n\r\n"
    if data is not None:
        return raw + json.dumps({"data": data}).encode()
    return subprocess.CalledProcessError(1, "gh", output=raw + b"private body", stderr=b"private message")


class RetryTest(unittest.TestCase):
    def setUp(self):
        for attr, target in (("api", "inventory.subprocess.check_output"),
                             ("clock", "inventory.time.monotonic"), ("sleep", "inventory.time.sleep")):
            mock = patch(target)
            setattr(self, attr, mock.start())
            self.addCleanup(mock.stop)
        self.clock.return_value = 0

    def test_retry_same_query_within_remaining_budget(self):
        for failure, delay in [
            (http(502), 10),
            (http(503, b"Retry-After: 16\r\n"), 16),
            (http(429, b"Retry-After: 12\r\n"), 12),
            (http(403, b"X-RateLimit-Remaining: 0\r\nX-RateLimit-Reset: 1014\r\n"), 15),
            (http(200, b"Retry-After: 11\r\n"), 11),
        ]:
            with self.subTest(delay=delay), patch("inventory.time.time", return_value=1000):
                self.api.reset_mock()
                self.sleep.reset_mock()
                self.clock.side_effect = [0, 0, delay]
                self.api.side_effect = [failure, http(200, data={"ok": True})]
                self.assertEqual(graphql("query", deadline=30, after="p2"), {"ok": True})
                self.sleep.assert_called_once_with(delay)
                first, second = self.api.call_args_list
                self.assertIn("--include", first.args[0])
                self.assertEqual(first.kwargs["input"], second.kwargs["input"])
                self.assertEqual([c.kwargs["timeout"] for c in (first, second)], [30, 30 - delay])

    def test_no_blind_retry_and_no_raw_errors(self):
        for failures, kind in [
            ([http(429)], Deferred),
            ([http(429, b"Retry-After: invalid\r\n")], Deferred),
            ([http(429, b"Retry-After: 2100\r\n")], Deferred),
            ([http(403)], Gap),
            ([http(404)], Gap),
            ([http(502), http(502)], Retryable),
            ([http(502), http(429)], Deferred),
            ([http(503, b"Retry-After: 2101\r\n")], Deferred),
            ([http(502), http(503, b"Retry-After: 15\r\n")], Deferred),
        ]:
            self.api.reset_mock()
            self.api.side_effect = failures
            with self.assertRaises(kind) as error:
                graphql("query", deadline=2100)
            self.assertIs(type(error.exception), kind)
            self.assertNotIn("private", str(error.exception))
            self.assertEqual(self.api.call_count, len(failures))
        self.clock.return_value = 2100
        self.api.reset_mock()
        with self.assertRaisesRegex(Gap, "budget"):
            graphql("query", deadline=2100)
        self.api.assert_not_called()


class HostedTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.policy = (["org/one", "org/two"], {"org/one", "org/two"}, set(), "review")
        self.visibility = {f"r{i}": dict(nameWithOwner=name, visibility="PUBLIC",
                                         hasIssuesEnabled=True, isDisabled=False)
                           for i, name in enumerate(self.policy[0])}
        with patch("pages.datetime") as clock:
            clock.now.return_value = datetime(2019, 1, 1, tzinfo=timezone.utc)
            self.hosted = self.build(self.policy)

    def build(self, policy, withdraw=False):
        with (patch("pages.policy", return_value=policy),
              patch("listing.graphql", side_effect=response) as api, redirect_stderr(StringIO())):
            files, _ = pages.build(PROJECT, withdraw=withdraw)
        self.assertEqual([c.kwargs["name"] for c in api.call_args_list],
                         [] if withdraw else [repo.split("/")[1] for repo in policy[0]])
        return files

    def refresh(self, policy, hosted, visibility, result=75):
        args = ["pages.py", "--repository", PROJECT, "--keep-verified", str(self.folder / "current")]
        errors = StringIO()
        with (patch("sys.argv", args), patch("pages.policy", return_value=policy),
              patch("inventory.time.sleep"), redirect_stderr(errors),
              patch("inventory.subprocess.check_output") as run):
            attempts = 2 * len(policy[0])
            run.side_effect = [*(http(502) for _ in range(attempts)),
                               *(hosted[name] + b"200" for name in ("index.html", "all.atom", "feed.atom", "stats.svg")),
                               http(200, data=visibility)]
            if result == 75:
                self.assertEqual(pages.main(), 75)
                self.assertIn("Keeping", errors.getvalue())
                self.assertEqual(run.call_count, attempts + 5)
                calls = run.call_args_list
                self.assertEqual([c.args[0][-1] for c in calls[attempts:-1]],
                                 [HOME + name for name in ("index.html", "all.atom", "feed.atom", "stats.svg")])
                query = json.loads(calls[-1].kwargs["input"])["query"]
                self.assertEqual(query.count("nameWithOwner visibility"), len(visibility))
                self.assertIn("hasIssuesEnabled isDisabled", query)
                self.assertNotIn("issues(", query)
            else:
                with self.assertRaises(Gap):
                    pages.main()
                self.assertNotIn("Keeping", errors.getvalue())
            self.assertNotIn("private", errors.getvalue())
            self.assertFalse((self.folder / "current").exists())

    def test_unchanged_edition_has_no_age_limit(self):
        original = self.hosted.copy()
        self.refresh(self.policy, self.hosted, self.visibility)
        self.assertEqual(original, self.hosted)
        self.assertTrue(parse(original)[0]["updated"].startswith("2019-01-01"))
        self.assertIn(b"Updated 2019-01-01 00:00:00 UTC", original["stats.svg"])

    def test_only_a_previously_complete_subset_can_remain_during_an_outage(self):
        def partial(*args, **kwargs):
            return dict(repository=None) if kwargs["name"] == "one" else response(*args, **kwargs)

        with (patch("pages.policy", return_value=self.policy), redirect_stderr(StringIO()),
              patch("listing.graphql", side_effect=partial)):
            files, stats = pages.build(PROJECT)
        self.assertEqual((stats["sources"], stats["omitted"]), (1, 1))
        self.assertTrue(all(b"org/one" not in body for body in files.values()))
        visible = self.visibility["r1"]
        self.refresh(self.policy, files, {"r0": visible})
        for change in (dict(hasIssuesEnabled=False), dict(isDisabled=True),
                       dict(visibility="PRIVATE"), dict(nameWithOwner="org/moved")):
            self.refresh(self.policy, files, {"r0": dict(visible, **change)}, result=1)

    def test_push_and_next_cron_verify_what_was_served(self):
        blocked = (["org/two"], {"org/two"}, {"org/one"}, "review")
        revoked = (self.policy[0], {"org/two"}, set(), "review")
        for choices in (blocked, revoked, (*self.policy[:3], "changed")):
            for event in ("push", "schedule"):
                with self.subTest(choices=choices, event=event):
                    self.refresh(choices, self.hosted, self.visibility, result=1)
        for previous in (None, dict(nameWithOwner="org/two", visibility="PRIVATE"),
                         dict(nameWithOwner="org/renamed", visibility="PUBLIC")):
            for event in ("push", "schedule"):
                with self.subTest(previous=previous, event=event):
                    self.refresh(self.policy, self.hosted, dict(self.visibility, r1=previous), result=1)

    def test_missing_stamp_and_mixed_editions_cannot_be_kept(self):
        for name in self.hosted:
            self.refresh(self.policy, {**self.hosted, name: b"stale"}, self.visibility, result=1)
        with patch("retention.subprocess.check_output", return_value=b"redirect302"):
            with self.assertRaises(Gap):
                retention.download(HOME, None)

    def test_withdrawal_and_recovery_only_restore_visible_rows(self):
        empty = self.build(self.policy, withdraw=True)
        self.refresh(self.policy, empty, self.visibility, result=1)
        recovered = self.build((["org/two"], {"org/two"}, {"org/one"}, "review"))
        self.assertIn(b"Issue counts unavailable", empty["stats.svg"])
        self.assertIn(b"101 open issues, 101 indexed, 0 closed, 1 repository", recovered["stats.svg"])
        feeds = parse(self.hosted)[1:]
        for files, count in [(empty, 0), (recovered, 101)]:
            data, full, short = parse(files)
            urls = [row["url"] for row in data["issues"]]
            self.assertEqual(len(urls), count)
            for body in files.values():
                self.assertNotIn(b"org/one", body)
            for feed, old, expected in zip((full, short), feeds, (urls, urls[:100])):
                self.assertEqual(feed.findtext("{*}id"), old.findtext("{*}id"))
                self.assertEqual([e.text for e in feed.findall("{*}entry/{*}id")], expected)
