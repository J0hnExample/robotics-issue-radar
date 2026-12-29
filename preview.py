"""Render the explorer, README counts and both Atom feeds, or build the offline demo."""
import argparse
from base64 import b64encode
from datetime import datetime
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import sys
from uuid import NAMESPACE_URL, uuid5

from atom_feed import write_feed
from inventory import Gap


WEB = Path(__file__).resolve().parent / "web"
FILES = {"feed.atom", "all.atom", "index.html", "stats.svg"}
FIELDS = "repo number title url state labels created updated closed".split()
PAGE_SIZE = 25
BLOCK_SIZE = 1000
# This preset affects the explorer only. Keep the complete index and feeds.
GENERAL_DEPENDENCIES = {
    "scipy/scipy": "SciPy",
    "protocolbuffers/protobuf": "Protobuf",
    "openmathlib/openblas": "OpenBLAS",
    "assimp/assimp": "Assimp",
}


def script_json(value):
    # Neither a title nor a label may close its surrounding script tag.
    data = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return data.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")


def inline_hash(text):
    return "sha256-" + b64encode(sha256(text.encode("utf-8")).digest()).decode("ascii")


def packed_time(value):
    # The feed writer has already validated the timestamp. Keep all other
    # supported UTC spellings verbatim, including subsecond precision.
    if value is not None and len(value) == 20 and value.endswith("Z"):
        return int(datetime.fromisoformat(value[:-1] + "+00:00").timestamp())
    return value


def inline_data(data, start):
    """Render inert JSON. Only the screened, canonical rows reach this point."""
    template = '<script type="application/json" id="radar-data">{}</script>'
    if data["demo"]:
        return template.format(script_json(data))
    projects = {repo: i for i, repo in enumerate(start["repos"])}
    labels = {label: i for i, label in enumerate(start["labels"])}
    groups = {}
    blocks = []
    issues = data["issues"]
    for offset in range(0, len(issues), BLOCK_SIZE):
        rows = []
        for item in issues[offset:offset + BLOCK_SIZE]:
            if item["number"] > 2**53 - 1:
                raise Gap("Issue number cannot round-trip in the browser")
            key = tuple(labels[name] for name in item["labels"])
            group = groups.setdefault(key, len(groups))
            rows.append([projects[item["repo"]], item["number"], item["title"], group,
                         packed_time(item["created"]), packed_time(item["updated"]), packed_time(item["closed"])])
        body = script_json([offset, rows])
        blocks.append(f'<script type="application/json" class="radar-block">{body}</script>')
    header = {k: v for k, v in data.items() if k != "issues"}
    header.update(version=1, blockSize=BLOCK_SIZE, labelSets=list(groups))
    return "\n  ".join([template.format(script_json(header)), *blocks])


def page(issues, updated, demo, *, project=None, contact=None, full_size=None, links_only=False, review=False):
    html = (WEB / "index.html").read_text(encoding="utf-8")
    data = dict(updated=updated, demo=demo, issues=issues, projectUrl=project, removalUrl=contact,
                fullFeedBytes=full_size, linksOnly=links_only)
    # Start with a usable first page. Derive every count and option from
    # the same screened rows as the complete offline payload and feeds.
    start = dict(data, issues=issues[:PAGE_SIZE], pageSize=PAGE_SIZE,
                 **edition_summary(issues),
                 labels=sorted({name for row in issues for name in row["labels"]}))
    if review:
        start["reviewForms"] = True
    omitted = {repo: GENERAL_DEPENDENCIES[repo.casefold()] for repo in start["repos"]
               if repo.casefold() in GENERAL_DEPENDENCIES}
    if 0 < len(omitted) < len(start["repos"]):
        # The early page must match the initial view even if the latest 25
        # updates all belong to general dependencies.
        focus = [row for row in issues if row["repo"] not in omitted]
        start["issues"] = focus[:PAGE_SIZE]
        start["focus"] = dict(omitted=omitted, total=len(focus),
                              open=sum(row["state"] == "open" for row in focus))
    # Hash the exact inline text, including whitespace. The JSON is inert.
    css = (WEB / "style.css").read_text(encoding="utf-8")
    js = (WEB / "app.js").read_text(encoding="utf-8")
    parts = {
        "__RADAR_CSS_HASH__": inline_hash(css),
        "__RADAR_JS_HASH__": inline_hash(js),
        "<style>/*RADAR_CSS*/</style>": f"<style>{css}</style>",
        "<script>/*RADAR_JS*/</script>": f"<script>{js}</script>",
        "__RADAR_START__": script_json(start),
        "__RADAR_DATA__": inline_data(data, start),
    }
    for marker in parts:
        if html.count(marker) != 1:
            raise Gap("Unexpected web template")
    # Substitute once so literal marker text in user data stays untouched.
    return re.sub("|".join(map(re.escape, parts)), lambda m: parts[m[0]], html).encode("utf-8")


def edition_summary(issues):
    return dict(total=len(issues), open=sum(row["state"] == "open" for row in issues),
                repos=sorted({row["repo"] for row in issues}))


def render_files(rows, synced, full_id, short_id, excluded, *, demo=False, home=None,
                 project=None, contact=None, links_only=False, withdrawn=False, review=False):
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
    summary = edition_summary(issues)
    html = page(issues, synced, demo, project=project, contact=contact,
                full_size=full.tell(), links_only=links_only, review=review)
    files = {"all.atom": full.getvalue(), "feed.atom": short.getvalue(), "index.html": html,
             "stats.svg": stats_svg(summary, synced, demo=demo, withdrawn=withdrawn)}
    return files, dict(entries=included, recent=count, filtered=withheld,
                       repositories=len(summary["repos"]))


def stats_svg(summary, updated, *, demo=False, withdrawn=False):
    """Render only the explorer's aggregate counts and validated UTC edition time."""
    when = datetime.fromisoformat(updated.replace("Z", "+00:00")).strftime("%Y-%m-%d %H:%M:%S UTC")
    if withdrawn:
        height = 94
        title = "Issue counts unavailable"
        body = f'<text x="20" y="40" fill="#ffdb9c" font-size="25" font-weight="700">{title}</text>'
        footer = f"Withdrawn {when}"
    else:
        height = 174
        opened, total, repos = summary["open"], summary["total"], len(summary["repos"])
        closed = total - opened
        label = "open issue" if opened == 1 else "open issues"
        sources = "repository" if repos == 1 else "repositories"
        title = f"{opened:,} {label}, {total:,} indexed, {closed:,} closed, {repos:,} {sources}"
        footer = ("Fictional demo" if demo else "Updated") + " " + when
        body = f"""
  <circle cx="34" cy="35" r="13" fill="none" stroke="#77f4cf" stroke-width="3"/>
  <circle cx="34" cy="35" r="4" fill="#77f4cf"/>
  <text x="60" y="48" fill="#77f4cf" font-size="38" font-weight="700">{opened:,} <tspan font-size="22">{label}</tspan></text>
  <path d="M20 64H394 M20 134H394 M138 76V122 M270 76V122" stroke="#40606a"/>
  <g text-anchor="middle" font-size="23" font-weight="700">
    <text x="72" y="94">{total:,}</text>
    <text x="204" y="94">{closed:,}</text>
    <text x="342" y="94">{repos:,}</text>
  </g>
  <g text-anchor="middle" fill="#d2e8e7">
    <text x="72" y="119">Indexed</text>
    <text x="204" y="119">Closed</text>
    <text x="342" y="119">Repositories</text>
  </g>"""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="414" height="{height}" viewBox="0 0 414 {height}"
     font-family="system-ui, sans-serif" font-size="18" fill="white" role="img" aria-labelledby="summary">
  <title id="summary">{title}. {footer}</title>
  <rect width="414" height="{height}" rx="14" fill="#112c36"/>
{body}
  <text x="207" text-anchor="middle" y="{height - 13}" fill="#d2e8e7">{footer}</text>
</svg>""".encode("utf-8")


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
