"""Check the standalone notice and the XML contract across editions."""
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch
from uuid import NAMESPACE_URL, uuid5

import pages
from test_atom_feed import NS
from test_listing import page
from test_pages import HOME, PROJECT, parse


class CompatibilityTest(unittest.TestCase):
    def test_notice_and_feed_readers_survive_refresh_withdrawal_and_recovery(self):
        notice = Path(__file__).with_name("LICENSE").read_bytes()
        policy = (["demo/a"], {"demo/a"}, set(), "review")
        # Close #1, reopen #2, withdraw both, then restore the second edition.
        for closed in (2, 1, None, 1):
            result = page([1, 2], 2)
            nodes = result["repository"]["issues"]["nodes"]
            if closed is not None:
                node = nodes[closed - 1]
                node.update(state="CLOSED", closedAt=node["updatedAt"])
            with (patch("pages.policy", return_value=policy),
                  patch("listing.graphql", return_value=result) as api,
                  redirect_stderr(StringIO())):
                files, _ = pages.build(PROJECT, withdraw=closed is None)
            if closed is None:
                api.assert_not_called()
                nodes = []
            self.assertEqual(files["index.html"].count(notice), 1)
            self.assertIn(b"Upstream issue data is excluded.", files["index.html"])
            _, full, recent = parse(files)
            for name, feed in (("all.atom", full), ("feed.atom", recent)):
                with self.subTest(feed=name, closed=closed):
                    self.check_feed(feed, name, nodes)

    def check_feed(self, feed, name, nodes):
        self.assertEqual(feed.findtext("a:id", namespaces=NS), uuid5(NAMESPACE_URL, HOME + name).urn)
        entries = feed.findall("a:entry", NS)
        self.assertEqual(len(entries), len(nodes))
        for entry, node in zip(entries, nodes):
            for field, value in {
                "a:id": node["url"], "a:title": node["title"],
                "a:published": node["createdAt"], "a:updated": node["updatedAt"],
                "i:repo": "demo/a", "i:number": str(node["number"]),
                "i:state": node["state"].lower(), "i:closed": node["closedAt"],
            }.items():
                self.assertEqual(entry.findtext(field, namespaces=NS), value, field)
            link = entry.find("a:link[@rel='alternate']", NS)
            self.assertEqual(link.get("href"), node["url"])
            self.assertEqual([tag.get("term") for tag in entry.findall("a:category", NS)], ["bug"])
