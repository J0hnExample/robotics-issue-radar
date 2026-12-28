"""Public-field boundary and fail-closed behavior, with fictional sources only."""
import json
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from uuid import UUID
from xml.etree import ElementTree as ET

from preview import render_files, FILES, FIELDS
from test_atom_feed import NS, NOW, ROW


def payload(folder):
    html = (folder / "index.html").read_text()
    return json.loads(html.split('id="radar-data">', 1)[1].split('</script>', 1)[0])


def links(folder, file):
    root = ET.parse(folder / file)
    return [entry.findtext("a:id", namespaces=NS) for entry in root.findall("a:entry", NS)]


class PreviewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "preview"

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
        packed = payload(self.folder)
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
        data = payload(self.folder)
        self.assertTrue(data["demo"])
        self.assertEqual(len(data["issues"]), 12)
        self.assertTrue(all(row["repo"].startswith("demo/") for row in data["issues"]))
        self.assertEqual({p.name for p in self.folder.iterdir()}, FILES)
        html = (self.folder / "index.html").read_text()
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
