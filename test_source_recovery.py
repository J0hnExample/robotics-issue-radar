"""Exercise source isolation, re-entry and publication with fictional projects."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from inventory import Gap, GlobalFailure, Retryable
import pages
import retention
from test_listing import page
from test_pages import HOME, PROJECT, parse
from test_refresh import http


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.names = [f"demo/p{i:02}" for i in range(47)]
        self.bad = self.names[5]
        self.good = [name for name in self.names if name != self.bad]
        self.review = self.root / "policy"
        self.review.mkdir()
        for name in ("repositories.txt", "with-titles.txt"):
            (self.review / name).write_text("\n".join(self.names + ["private/blocked"]))
        (self.review / "review-id.txt").write_text("ab" * 16)
        self.summary = self.root / "summary"
        env = patch.dict(os.environ, RADAR_REVIEW=json.dumps(["ab" * 16, ["PRIVATE/blocked"]]),
                         GITHUB_STEP_SUMMARY=str(self.summary))
        env.start()
        self.addCleanup(env.stop)

    def api(self, args, *, input, env, **kwargs):
        self.assertNotIn("RADAR_REVIEW", env)
        params = json.loads(input)["variables"]
        name = params["owner"] + "/" + params["name"]
        self.assertIn(name, self.names)
        second = params["after"] is not None
        self.requests.append((name, second))
        result = page([2, 3], 3) if second else page([1], 3, "more")
        repo = result["repository"]
        repo["nameWithOwner"] = name
        for node in repo["issues"]["nodes"]:
            node.update(id=f"{name}-{node['number']}", title=self.edition,
                        url=f"https://github.com/{name}/issues/{node['number']}")
        if name == self.bad and second:
            if self.error == "timeout":
                raise subprocess.TimeoutExpired("gh", 120)
            if self.error in (401, 403, 404, 429, 503):
                raise http(self.error)
            if self.error == "incomplete":
                repo["issues"]["nodes"].pop()
            elif self.error == "missing":
                result["repository"] = None
            elif self.error == "renamed":
                repo["nameWithOwner"] = "demo/replacement"
            elif self.error == "private":
                repo["visibility"] = "PRIVATE"
            elif self.error == "disabled":
                repo["isDisabled"] = True
            elif self.error == "no issues":
                repo["hasIssuesEnabled"] = False
        return http(200, data=result)

    def collect(self, edition, error=None):
        self.edition, self.error, self.requests = edition, error, []
        with (patch("inventory.subprocess.check_output", side_effect=self.api),
              patch("inventory.time.sleep") as wait, redirect_stderr(StringIO()) as log):
            files, stats = pages.build(PROJECT, folder=self.review)
            pages.report_coverage(stats)
        if error in (503, "timeout"):
            wait.assert_called_once_with(10)
        else:
            wait.assert_not_called()
        self.assertEqual([name for name, cursor in self.requests if not cursor], self.names)
        self.assertNotIn("private/blocked", log.getvalue())
        self.assertTrue(all(b"private/blocked" not in body for body in files.values()))
        return files, stats

    def assert_edition(self, files, names, title):
        data, full, recent = parse(files)
        urls = [f"https://github.com/{name}/issues/{i}" for name in names for i in (1, 2, 3)]
        self.assertEqual([r["url"] for r in data["issues"]], urls)
        self.assertEqual({r["title"] for r in data["issues"]}, {title})
        for feed, expected in ((full, urls), (recent, urls[:100])):
            entries = feed.findall("{*}entry")
            self.assertEqual([e.findtext("{*}id") for e in entries], expected)
            self.assertEqual([e.find("{*}link").get("href") for e in entries], expected)
            self.assertEqual({e.findtext("{*}title") for e in entries}, {title})
        self.assertEqual(retention.verified_sources(HOME, pages.policy(self.review), files), names)
        return full.findtext("{*}id"), recent.findtext("{*}id")

    def test_one_of_47_stops_after_page_one_then_returns_automatically(self):
        initial, _ = self.collect("Initial")
        ids = self.assert_edition(initial, self.names, "Initial")
        for error in ("renamed", "private", "missing", "no issues", "disabled",
                      "incomplete", 403, 404, 503, "timeout"):
            with self.subTest(error=error):
                files, stats = self.collect("Fresh", error)
                self.assertEqual((stats["sources"], stats["omitted"], stats["with_titles"]), (46, 1, 46))
                self.assertEqual(self.assert_edition(files, self.good, "Fresh"), ids)
                self.assertTrue(all(self.bad.encode() not in body for body in files.values()))
                self.assertIn(b"138 indexed", files["stats.svg"])
                self.assertEqual(self.requests.count((self.bad, True)), 2 if error in (503, "timeout") else 1)
                restored, stats = self.collect("Restored")
                self.assertEqual((stats["sources"], stats["omitted"]), (47, 0))
                self.assertEqual(self.assert_edition(restored, self.names, "Restored"), ids)
        lines = self.summary.read_text().splitlines()
        self.assertEqual(len(lines), 10)
        self.assertTrue(all("46 of 47" in line and "1 omitted" in line and "/" not in line for line in lines))

    def test_only_the_verified_subset_can_be_uploaded_or_retained(self):
        files, _ = self.collect("Reduced", "no issues")
        folder = self.root / "site"
        folder.mkdir()
        for name, body in files.items():
            (folder / name).write_bytes(body)
        with patch("pages.POLICY", self.review):
            self.assertEqual(pages.check_upload(folder, withdrawn=False, repo=PROJECT), self.good)
            bad = files["index.html"].replace(retention.MARKER + b"111110", retention.MARKER + b"111111")
            (folder / "index.html").write_bytes(bad)
            with self.assertRaises(Gap):
                pages.check_upload(folder, withdrawn=False, repo=PROJECT)
        choices = pages.policy(self.review)
        with (patch("retention.download", side_effect=lambda url, _: files[url[len(HOME):]]),
              patch("retention.still_public", return_value=True) as visible):
            self.assertTrue(retention.matches_hosted(HOME, choices, 123))
            visible.assert_called_once_with(self.good, 123)
            visible.return_value = False
            self.assertFalse(retention.matches_hosted(HOME, choices, 123))
            visible.reset_mock()
            self.assertFalse(retention.matches_hosted(HOME, (*choices[:3], "changed"), 123))
            visible.assert_not_called()

    def test_global_failure_after_good_sources_does_not_publish_a_subset(self):
        for failure in (401, 429):
            with self.subTest(failure=failure), patch("pages.render_files") as render:
                with self.assertRaises(GlobalFailure):
                    self.collect("Failed", failure)
                render.assert_not_called()
                self.assertEqual(self.requests[-1][0], self.bad)

    def test_no_verified_source_or_mixed_outage_forbids_retention(self):
        argv = ["pages.py", "--repository", PROJECT, "--keep-verified", str(self.root / "absent")]
        for last in (Gap("unavailable"), Retryable("timeout")):
            failures = [Gap("unavailable")] + [last] * 46
            with (patch("sys.argv", argv), patch("pages.POLICY", self.review),
                  patch("pages.policy", return_value=pages.policy(self.review)),
                  patch("pages.fetch", side_effect=failures), patch("pages.matches_hosted") as hosted,
                  redirect_stdout(StringIO()), self.assertRaises(Gap)):
                pages.main()
            hosted.assert_not_called()
            self.assertFalse((self.root / "absent").exists())
