"""Atom output contract with fictional issue data."""
from io import BytesIO
import json
import unittest
from xml.etree import ElementTree as ET

from atom_feed import write_feed

NS = {"a": "http://www.w3.org/2005/Atom", "i": "urn:ros2-bugindex:issue:1"}
FEED_ID = "urn:uuid:00000000-0000-4000-8000-000000000001"
NOW = "2026-01-03T00:00:00+00:00"
ROW = dict(repo="demo/physics", number=3, state="open", title="Ü & <model> fails",
           url="https://github.com/demo/physics/issues/3", labels=json.dumps(['bug & "fix"', 'μ']),
           created="2026-01-01T10:00:00Z", updated="2026-01-02T10:00:00Z", closed=None,
           body="PRIVATE", user="PRIVATE", id="PRIVATE", last_activity="PRIVATE")


class FeedTest(unittest.TestCase):
    def feed(self, rows, expected):
        buf = BytesIO()
        self.assertEqual(write_feed(buf, rows, FEED_ID, NOW), expected)
        self.assertNotIn(b"PRIVATE", buf.getvalue())
        root = ET.fromstring(buf.getvalue())
        self.assertEqual(root.findtext("a:id", namespaces=NS), FEED_ID)
        self.assertEqual(root.findtext("a:updated", namespaces=NS), NOW)
        self.assertEqual(root.findtext("a:title", namespaces=NS), "Robotics Issue Radar")
        self.assertEqual(root.findtext("a:author/a:name", namespaces=NS), "Robotics Issue Radar")
        return root.findall("a:entry", NS)

    def test_roundtrip(self):
        closed = dict(ROW, number=4, state="closed", url=ROW["url"][:-1] + "4",
                      labels="[]", closed="2026-01-02T10:00:01Z")
        first, second = self.feed([ROW, closed], (2, 0))
        for path, key in [("a:title", "title"), ("a:id", "url"), ("a:published", "created"),
                          ("a:updated", "updated"), ("i:repo", "repo"), ("i:number", "number"),
                          ("i:state", "state")]:
            self.assertEqual(first.findtext(path, namespaces=NS), str(ROW[key]))
        self.assertEqual(first.find("a:link", NS).get("href"), ROW["url"])
        self.assertEqual([x.get("term") for x in first.findall("a:category", NS)], json.loads(ROW["labels"]))
        self.assertIsNone(first.find("i:closed", NS))
        self.assertEqual(second.findtext("i:closed", namespaces=NS), closed["closed"])

    def test_suppress_whole_entry(self):
        rows = [dict(ROW, **patch) for patch in (
            dict(title="ping @demo"), dict(labels='["ok", "demo@example.invalid"]'),
            dict(url=ROW["url"] + "?extra"), dict(repo="demo/..", url="https://github.com/demo/../issues/3"),
            dict(title="invalid\uffff"), dict(title=""), dict(labels=None), dict(labels="not json"),
            dict(labels='{"label":"bug"}'), dict(labels="[1]"), dict(created=None),
            dict(created=NOW), dict(updated="2026-02-31T12:00:00Z"), dict(closed=NOW),
            dict(state="closed"), dict(state="closed", closed="2025-12-01T10:00:00Z"), dict(state="unknown"),
        )]
        self.assertEqual(self.feed(rows, (0, len(rows))), [])
