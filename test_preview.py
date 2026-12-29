"""Public-field boundary and fail-closed behavior, with fictional sources only."""
from base64 import b64encode
from datetime import datetime, timezone
from hashlib import sha256
import json
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID
from xml.etree import ElementTree as ET

from inventory import Gap
from preview import render_files, FILES, FIELDS, WEB
from test_atom_feed import NS, NOW, ROW


def payload(html, name="radar-data"):
    data = json.loads(html.split(f'id="{name}">', 1)[1].split('</script>', 1)[0])
    if name != "radar-data" or "issues" in data:
        return data  # Demo, startup summary or a previously reviewed snapshot.
    start = payload(html, "radar-start")
    blocks = html.split('class="radar-block">')[1:]
    size = data.pop("blockSize")
    if data.pop("version") != 1 or size < 1 or (start["total"] + size - 1) // size != len(blocks):
        raise ValueError("Unexpected index layout")

    def lookup(values, index):
        if type(index) is not int or index < 0:
            raise ValueError("Invalid dictionary index")
        return values[index]

    groups = [[lookup(start["labels"], i) for i in ids] for ids in data.pop("labelSets")]

    def stamp(value):
        if type(value) is int:
            return datetime.fromtimestamp(value, timezone.utc).isoformat().replace("+00:00", "Z")
        return value

    issues = []
    for block in blocks:
        offset, rows = json.loads(block.split("</script>", 1)[0])
        if offset != len(issues) or len(rows) != min(size, start["total"] - offset):
            raise ValueError("Unexpected index offset")
        for index, number, title, group, created, updated, closed in rows:
            repo = lookup(start["repos"], index)
            issues.append(dict(repo=repo, number=number, title=title, labels=lookup(groups, group),
                               state="open" if closed is None else "closed",
                               url=f"https://github.com/{repo}/issues/{number}",
                               created=stamp(created), updated=stamp(updated), closed=stamp(closed)))
    if len(issues) != start["total"]:
        raise ValueError("Incomplete index")
    return dict(data, issues=issues)


def links(folder, file):
    root = ET.parse(folder / file)
    return [entry.findtext("a:id", namespaces=NS) for entry in root.findall("a:entry", NS)]


class PreviewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "preview"

    def test_policy_tracks_only_the_two_inline_blocks(self):
        def hashes():
            with patch("preview.WEB", self.root):
                files, _ = render_files([ROW], NOW, UUID(int=1), UUID(int=2), set())
            html = files["index.html"].decode()
            marker = '<meta http-equiv="Content-Security-Policy" content="'
            self.assertEqual(html.count(marker), 1)
            for tag in ("<link", "<style", "<script"):
                self.assertLess(html.index(marker), html.index(tag))
            policy = html.split(marker)[1].split('"')[0]
            values = {}
            for tag in ("script", "style"):
                self.assertEqual(html.count(f"<{tag}>"), 1)
                block = html.split(f"<{tag}>")[1].split(f"</{tag}>")[0]
                values[tag] = b64encode(sha256(block.encode()).digest()).decode()
            self.assertEqual(policy, f"default-src 'none'; script-src 'sha256-{values['script']}'; "
                             f"style-src 'sha256-{values['style']}'; connect-src 'none'; "
                             "base-uri 'none'; form-action 'none'")
            return values

        for name in ("index.html", "style.css", "app.js"):
            (self.root / name).write_bytes((WEB / name).read_bytes())
        before = hashes()
        for filename, tag in (("app.js", "script"), ("style.css", "style")):
            with (self.root / filename).open("a", encoding="utf-8") as handle:
                handle.write("\n/* Δ */\n")
            after = hashes()
            self.assertEqual([key for key in before if before[key] != after[key]], [tag])
            before = after

    def test_allowed_fields_escaping_and_limit(self):
        def row(n, **kwargs):
            return dict(ROW, number=n, url=ROW["url"][:-1] + str(n), **kwargs)
        rows = [row(1, title="contact @demo"), row(2, labels='["a@b.invalid"]'),
                row(3, title="A </script> & <tag>")] + [row(i) for i in range(4, 106)]
        files, result = render_files(rows, NOW, UUID(int=1), UUID(int=2), set())
        self.folder.mkdir()
        for name, body in files.items():
            (self.folder / name).write_bytes(body)
        self.assertEqual((result["entries"], result["recent"], result["filtered"]), (103, 100, 2))
        self.assertEqual({p.name for p in self.folder.iterdir()}, FILES)
        packed = payload(files["index.html"].decode())
        self.assertFalse(packed["demo"])
        issues = packed["issues"]
        self.assertEqual(set(issues[0]), set(FIELDS))
        self.assertEqual(issues[0]["title"], rows[2]["title"])
        self.assertEqual(links(self.folder, "all.atom"), [i["url"] for i in issues])
        self.assertEqual(links(self.folder, "feed.atom"), [i["url"] for i in issues[:100]])
        for name in FILES:
            data = (self.folder / name).read_text()
            for forbidden in ("a@b.invalid", "contact @demo", "PRIVATE", "A </script>"):
                self.assertNotIn(forbidden, data)

    def test_startup_uses_only_screened_rows_and_includes_later_filter_options(self):
        def row(n, repo="demo/physics", **fields):
            return dict(ROW, repo=repo, number=n, url=f"https://github.com/{repo}/issues/{n}", **fields)

        marker = "__RADAR_DATA__ </script> & /*RADAR_JS*/"
        rows = [row(1, "skip/project", labels='["excluded"]'),
                row(2, title="contact @demo", labels='["withheld"]'),
                row(3, title=marker)] + [row(n) for n in range(4, 28)]
        rows.append(row(28, "demo/other", state="closed", closed=ROW["updated"],
                        labels=json.dumps(["late label", marker])))
        files, stats = render_files(rows, NOW, UUID(int=1), UUID(int=2), {"skip/project"})
        html = files["index.html"].decode()
        start = payload(html, "radar-start")
        full = payload(html)
        self.assertEqual((stats["entries"], start["total"], start["open"]), (26, 26, 25))
        self.assertEqual(start["pageSize"], 25)
        self.assertEqual(start["issues"], full["issues"][:25])
        self.assertEqual(start["issues"][0]["title"], marker)
        self.assertEqual(start["repos"], ["demo/other", "demo/physics"])
        self.assertEqual(set(start["labels"]), {'bug & "fix"', 'μ', "late label", marker})
        self.assertNotIn(marker, html)
        self.assertLess(html.index('id="radar-start"'), html.index('"use strict"'))
        self.assertLess(html.index('"use strict"'), html.index('id="radar-data"'))

    def test_compact_blocks_preserve_timestamps_labels_and_canonical_links(self):
        rows = [dict(ROW, number=n, url=ROW["url"][:-1] + str(n)) for n in range(1, 29)]
        rows[-1].update(created="2026-01-01T10:00:00.012300+00:00", state="closed",
                        updated="2026-01-02T10:00:00+00:00", closed="2026-01-02T10:00:00.000001Z",
                        labels='["z","A","z"]')
        with patch("preview.BLOCK_SIZE", 9):
            files, _ = render_files(rows, NOW, UUID(int=1), UUID(int=2), set())
        html = files["index.html"].decode()
        self.assertEqual(html.count('class="radar-block">'), 4)
        self.assertNotIn(rows[-1]["url"], html)
        self.assertEqual(payload(html)["issues"], [
            {key: json.loads(r[key]) if key == "labels" else r[key] for key in FIELDS} for r in rows])

    def test_unsafe_browser_number_cannot_create_a_rounded_link(self):
        number = 2**53 + 1
        row = dict(ROW, number=number, url=ROW["url"][:-1] + str(number))
        with self.assertRaisesRegex(Gap, "round-trip"):
            render_files([row], NOW, UUID(int=1), UUID(int=2), set())

    def test_empty_edition_has_no_startup_rows_or_options(self):
        files, _ = render_files([], NOW, UUID(int=1), UUID(int=2), set(), links_only=True)
        html = files["index.html"].decode()
        start = payload(html, "radar-start")
        self.assertTrue(start["linksOnly"])
        self.assertEqual((start["total"], start["open"]), (0, 0))
        self.assertEqual((start["issues"], start["repos"], start["labels"]), ([], [], []))
        self.assertEqual(start["issues"], payload(html)["issues"])

    def test_demo_rejects_unmanaged_data_and_symlinks(self):
        other = self.root / "other"
        other.mkdir()
        link = self.root / "link"
        link.symlink_to(other, target_is_directory=True)
        self.folder.mkdir()
        note = self.folder / "index.html"
        note.write_text("unrelated")
        for path in (link, note, self.folder):
            proc = subprocess.run([sys.executable, "-B", Path(__file__).with_name("preview.py"),
                                   "--demo", path], capture_output=True)
            self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(note.read_text(), "unrelated")
        self.assertEqual(list(other.iterdir()), [])

    def test_demo_is_self_contained_and_uses_only_fixtures(self):
        script = Path(__file__).with_name("preview.py")
        command = [sys.executable, "-B", script, "--demo", self.folder]
        subprocess.run(command, capture_output=True, check=True)
        html = (self.folder / "index.html").read_text()
        data = payload(html)
        self.assertTrue(data["demo"])
        self.assertIn("Fictional demo", (self.folder / "stats.svg").read_text())
        self.assertEqual(len(data["issues"]), 12)
        self.assertTrue(payload(html, "radar-start")["demo"])
        self.assertEqual(payload(html, "radar-start")["issues"], data["issues"])
        self.assertTrue(all(row["repo"].startswith("demo/") for row in data["issues"]))
        self.assertEqual({p.name for p in self.folder.iterdir()}, FILES)
        self.assertNotIn("<script src=", html)
        self.assertIn(script.with_name("LICENSE").read_text().strip(), html)
        self.assertTrue(all(row["url"] is None for row in data["issues"]))
        self.assertEqual(links(self.folder, "feed.atom"), links(self.folder, "all.atom"))
        for file in ("feed.atom", "all.atom"):
            feed = ET.parse(self.folder / file)
            self.assertIn("Fictional demo", feed.findtext("a:title", namespaces=NS))
            self.assertEqual(len(set(links(self.folder, file))), 12)
            self.assertFalse(feed.findall(".//a:link", NS))
            for entry in feed.findall("a:entry", NS):
                self.assertTrue(entry.findtext("a:id", namespaces=NS).startswith("urn:uuid:"))
                self.assertTrue(entry.findtext("a:content", namespaces=NS))
        self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
