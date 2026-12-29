"""RAD-013. The default preview is a view of the same screened, ordered index."""
import unittest
from uuid import UUID
from xml.etree import ElementTree as ET

from preview import render_files
from test_atom_feed import NOW, ROW, NS
from test_preview import payload


def row(repo, number, **fields):
    return dict(ROW, repo=repo, number=number, **fields,
                url=f"https://github.com/{repo}/issues/{number}")


def mixed_rows():
    # Simulate the last 100 updates coming entirely from general dependencies.
    projects = ["SciPy/SciPy", "protocolbuffers/protobuf", "OpenMathLib/OpenBLAS", "assimp/assimp"]
    dependencies = [row(projects[n % 4], n) for n in range(1, 101)]
    arm = [row("demo/arm", n) for n in range(101, 127)]
    return dependencies + arm + [
        row("ros2/rclcpp", 127, title="Timer closed", state="closed", closed=ROW["updated"]),
        row("ros2/rclcpp", 128, title="Timer open"),
    ]


def export(rows, excluded=frozenset()):
    return render_files(rows, NOW, UUID(int=1), UUID(int=2), excluded)[0]


class FocusTest(unittest.TestCase):
    def test_only_the_first_screen_changes(self):
        rows = mixed_rows()
        files = export([row("demo/removed", 130), row("demo/arm", 131, title="contact @demo")] + rows,
                       {"demo/removed"})
        html = files["index.html"].decode()
        start = payload(html, "radar-start")
        full = payload(html)["issues"]
        self.assertEqual(full[100:125], start["issues"])
        self.assertEqual((start["total"], start["open"], len(start["repos"])), (128, 127, 6))
        self.assertEqual((start["focus"]["total"], start["focus"]["open"]), (28, 27))
        self.assertEqual(set(start["focus"]["omitted"]), {row["repo"] for row in rows[:100]})
        expected = [r["url"] for r in rows]
        self.assertEqual([r["url"] for r in full], expected)
        for file, urls in [("all.atom", expected), ("feed.atom", expected[:100])]:
            entries = ET.fromstring(files[file]).findall("a:entry", NS)
            self.assertEqual([entry.findtext("a:id", namespaces=NS) for entry in entries], urls)

    def test_screened_repositories_determine_if_a_preset_is_useful(self):
        rows = [row("demo/arm", 1), row("SciPy/SciPy", 2)]
        for excluded in [set(), {"scipy/scipy"}, {"demo/arm"}, {"demo/arm", "scipy/scipy"}]:
            with self.subTest(excluded=excluded):
                html = export(rows, excluded)["index.html"].decode()
                start = payload(html, "radar-start")
                self.assertEqual("focus" in start, not excluded)
                if excluded:
                    self.assertEqual(start["issues"], payload(html)["issues"])
                else:
                    self.assertEqual([r["repo"] for r in start["issues"]], ["demo/arm"])
