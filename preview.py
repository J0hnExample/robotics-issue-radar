"""Render the issue explorer and both Atom feeds, or build the offline demo."""
import argparse
import io
import json
import os
from pathlib import Path
import sys
from uuid import NAMESPACE_URL, uuid5

from atom_feed import write_feed
from inventory import Gap


WEB = Path(__file__).resolve().parent / "web"
FILES = {"feed.atom", "all.atom", "index.html"}
FIELDS = "repo number title url state labels created updated closed".split()


def page(issues, updated, demo, *, removal=None, full_size=None, links_only=False):
    html = (WEB / "index.html").read_text(encoding="utf-8")
    data = json.dumps(dict(updated=updated, demo=demo, issues=issues,
                           removalUrl=removal, fullFeedBytes=full_size, linksOnly=links_only),
                      ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    # Titles may contain a closing script tag. No untrusted markup enters the DOM.
    data = data.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
    for marker, content in (
            ("/*RADAR_CSS*/", (WEB / "style.css").read_text(encoding="utf-8")),
            ("/*RADAR_JS*/", (WEB / "app.js").read_text(encoding="utf-8")),
            ("__RADAR_DATA__", data)):
        if html.count(marker) != 1:
            raise Gap("Unexpected web template")
        html = html.replace(marker, content)
    return html.encode("utf-8")


def render_files(rows, synced, full_id, short_id, excluded, *, demo=False, home=None,
                 removal=None, links_only=False):
    """Use one screened stream for the page, the complete feed and the latest 100."""
    issues, recent = [], []
    full, short = io.BytesIO(), io.BytesIO()

    def capture(row):
        safe = {key: row[key] for key in FIELDS}
        if len(recent) < 100:
            recent.append(safe.copy())
        if demo:
            safe["url"] = None
        safe["labels"] = json.loads(safe["labels"])
        issues.append(safe)

    eligible = (r for r in rows if r["repo"].casefold() not in excluded)
    included, withheld = write_feed(full, eligible, full_id.urn, synced,
                                    accepted=capture, demo=demo, edition="all",
                                    self_url=home and home + "all.atom", home=home)
    count, _ = write_feed(short, recent, short_id.urn, synced, demo=demo, edition="recent",
                          self_url=home and home + "feed.atom", home=home)
    html = page(issues, synced, demo, removal=removal, full_size=full.tell(), links_only=links_only)
    files = {"all.atom": full.getvalue(), "feed.atom": short.getvalue(), "index.html": html}
    return files, dict(entries=included, recent=count, filtered=withheld,
                       repositories=len({r["repo"] for r in issues}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", required=True, type=Path, help="Build fictional examples in an empty directory")
    folder = parser.parse_args().demo
    if folder.is_symlink() or (folder.exists() and (not folder.is_dir() or any(folder.iterdir()))):
        raise Gap("Use a fresh directory for the fictional demo")
    sample = json.loads((WEB / "sample.json").read_text(encoding="utf-8"))
    rows = sorted(sample["issues"], key=lambda r: r["updated"], reverse=True)
    for row in rows:
        row["labels"] = json.dumps(row["labels"])
    full_id = uuid5(NAMESPACE_URL, "robotics-issue-radar:demo")
    files, stats = render_files(rows, sample["updated"], full_id, uuid5(full_id, "recent-100"),
                                set(), demo=True)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name, body in files.items():
        with (folder / name).open("xb") as handle:
            handle.write(body)
    print(json.dumps(stats))


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except (Gap, OSError, ValueError) as exc:
        sys.exit(str(exc) if isinstance(exc, Gap) else type(exc).__name__)
