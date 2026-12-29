"""Build the public GitHub Pages site in a new directory. No upload."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import time
from uuid import NAMESPACE_URL, uuid5

from inventory import EXPORT_SECONDS, Gap, Retryable, remaining, sources, validate_sources
from listing import fetch
from preview import FILES, render_files, stats_svg
from retention import matches_edition, matches_hosted, stamp

POLICY = Path(__file__).resolve().parent / "public"
FIELDS = "repo number id title url updated state labels created closed".split()


# Only this project has opted into the shared GitHub reporting form.
PRIVATE_REPORT_PROJECT = "J0hnExample/robotics-issue-radar"


def private_review(folder):
    """Match the private decision to this checkout without exposing its contents."""
    path = folder / "review-id.txt"
    try:
        if path.is_symlink() or not path.is_file() or (folder / "exclusions.txt").exists():
            raise ValueError
        revision = path.read_text(encoding="ascii").strip()
        decision = json.loads(os.environ["RADAR_REVIEW"])
        if (not re.fullmatch("[0-9a-f]{32}", revision) or not isinstance(decision, list)
                or len(decision) != 2 or decision[0] != revision
                or not isinstance(decision[1], list) or not all(isinstance(n, str) for n in decision[1])):
            raise ValueError
        names = validate_sources(decision[1], allow_empty=True)
    except (OSError, KeyError, ValueError, RecursionError, Gap):
        raise Gap("Missing, invalid or outdated private source review") from None
    return {name.casefold() for name in names}, revision


def policy(folder):
    def read(name, empty=True):
        path = folder / name
        if not path.is_file() or path.is_symlink():
            raise Gap(f"Expected a regular {name} file")
        return set(sources(path, allow_empty=empty))

    allowed = read("repositories.txt", False)
    excluded, revision = private_review(folder)
    titles = read("with-titles.txt")
    if not titles <= allowed:
        raise Gap("Every source in with-titles.txt must appear in repositories.txt")
    selected = {name for name in allowed if name.casefold() not in excluded}
    return sorted(selected), titles & selected, excluded, revision


def site(repo):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]*/[a-zA-Z0-9_.-]+", repo) or repo.endswith(("/.", "/..")):
        raise Gap("Expected a GitHub project in owner/repository format")
    owner, project = repo.split("/")
    return (f"https://{owner.lower()}.github.io/{project}/",
            f"https://github.com/{repo}")


def build(repo, *, withdraw=False, folder=POLICY, deadline=None):
    home, project = site(repo)
    contact = project + "/security/advisories/new" if repo == PRIVATE_REPORT_PROJECT else None
    if deadline is None:
        deadline = time.monotonic() + EXPORT_SECONDS
    selected, titles, excluded, revision = ([], set(), set(), None) if withdraw else policy(folder)
    rows, seen = [], set()
    for name in selected:
        try:
            issues = fetch(name, text=name in titles, deadline=deadline)
        except Retryable as exc:
            raise Retryable(f"{name}: {exc}") from exc
        except Gap as exc:
            raise Gap(f"{name}: {exc}") from exc
        for item in issues.values():
            row = dict(zip(FIELDS, item, strict=True))
            if row["repo"] != name or row["id"] in seen:
                raise Gap("A source or issue changed during collection")
            seen.add(row.pop("id"))
            if name not in titles:
                row.update(title=f"{name} #{row['number']}", labels="[]")
            rows.append(row)
        print(f"{name}: {len(issues)} issues", file=sys.stderr, flush=True)

    # Break ties by repository and issue number, independently of API order.
    rows.sort(key=lambda r: (r["repo"], r["number"]))
    rows.sort(key=lambda r: r["updated"], reverse=True)
    updated = datetime.now(timezone.utc).isoformat(timespec="seconds")
    files, stats = render_files(rows, updated, uuid5(NAMESPACE_URL, home + "all.atom"),
                                uuid5(NAMESPACE_URL, home + "feed.atom"), excluded,
                                home=home, project=project, contact=contact,
                                links_only=not titles, withdrawn=withdraw)
    if not withdraw:
        choices = (selected, titles, excluded, revision)
        if policy(folder) != choices:
            raise Gap("Source policy changed during the build")
        files["index.html"] += stamp(home, choices, files)
        remaining(deadline)
    return files, dict(stats, withdrawn=withdraw, sources=len(selected), with_titles=len(titles))


def check_upload(folder, *, withdrawn, repo):
    """Reject unexpected files and mismatched statistics before packaging."""
    if ({p.name for p in folder.iterdir()} != FILES or
            any((folder / name).is_symlink() or not (folder / name).is_file() for name in FILES)):
        raise Gap("Expected only the explorer, both feeds and stats.svg")
    if not withdrawn:
        files = {name: (folder / name).read_bytes() for name in FILES}
        if not matches_edition(site(repo)[0], policy(POLICY), files):
            raise Gap("Edition does not match the current project or source review")
    # Parse only the startup summary when checking the graphic.
    with (folder / "index.html").open(encoding="utf-8") as page:
        for line in page:
            _, marker, payload = line.partition('id="radar-start">')
            if marker:
                start = json.loads(payload.partition("</script>")[0])
                expected = stats_svg(start, start["updated"], withdrawn=withdrawn)
                if (start["demo"] or start.get("reviewForms") or (withdrawn and start["total"]) or
                        (folder / "stats.svg").read_bytes() != expected):
                    raise Gap("Unexpected edition or mismatched stats.svg")
                return
    raise Gap("Missing explorer summary")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True, help="GitHub Pages project, owner/repository")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--withdraw", action="store_true", help="Build a page and feeds with no issues")
    mode.add_argument("--keep-verified", action="store_true",
                      help="On a temporary failure, exit 75 if the hosted edition can stay")
    parser.add_argument("output", type=Path, help="New directory outside any Git checkout")
    args = parser.parse_args()
    output = args.output.resolve()
    if args.output.is_symlink() or output.exists() or any((p / ".git").exists() for p in output.parents):
        raise Gap("Use a new directory outside Git")
    deadline = time.monotonic() + EXPORT_SECONDS
    try:
        files, stats = build(args.repository, withdraw=args.withdraw, deadline=deadline)
    except Retryable as exc:
        if args.keep_verified and matches_hosted(site(args.repository)[0], policy(POLICY), deadline):
            print(f"{exc}. Keeping the verified hosted edition.", file=sys.stderr)
            return 75
        raise
    output.mkdir(mode=0o700)
    for name, body in files.items():
        with (output / name).open("xb") as handle:
            handle.write(body)
    print(json.dumps(stats))


if __name__ == "__main__":
    os.umask(0o077)
    try:
        sys.exit(main())
    except (Gap, OSError, ValueError, TypeError, KeyError) as exc:
        sys.exit(str(exc) if isinstance(exc, Gap) else type(exc).__name__)
