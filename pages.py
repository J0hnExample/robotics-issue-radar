"""Build the public GitHub Pages site in a new directory. No upload."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
from uuid import NAMESPACE_URL, uuid5

from inventory import Gap, sources
from listing import fetch
from preview import render_files

POLICY = Path(__file__).resolve().parent / "public"
FIELDS = "repo number id title url updated state labels created closed".split()


def policy(folder):
    def read(name, empty=True):
        path = folder / name
        if not path.is_file() or path.is_symlink():
            raise Gap(f"Expected a regular {name} file")
        return set(sources(path, allow_empty=empty))

    allowed = read("repositories.txt", False)
    excluded = {name.casefold() for name in read("exclusions.txt")}
    titles = read("with-titles.txt")
    if not titles <= allowed:
        raise Gap("Every source in with-titles.txt must appear in repositories.txt")
    selected = {name for name in allowed if name.casefold() not in excluded}
    return sorted(selected), titles & selected, excluded


def site(repo):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]*/[a-zA-Z0-9_.-]+", repo) or repo.endswith(("/.", "/..")):
        raise Gap("Expected a GitHub project in owner/repository format")
    owner, project = repo.split("/")
    return (f"https://{owner.lower()}.github.io/{project}/",
            f"https://github.com/{repo}/issues/new?template=opt-out.yml")


def build(repo, *, withdraw=False, folder=POLICY):
    home, removal = site(repo)
    selected, titles, excluded = ([], set(), set()) if withdraw else policy(folder)
    rows, seen = [], set()
    for name in selected:
        try:
            issues = fetch(name, text=name in titles)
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
                                home=home, removal=removal, links_only=not titles)
    if not withdraw and policy(folder) != (selected, titles, excluded):
        raise Gap("Source policy changed during the build")
    return files, dict(stats, withdrawn=withdraw, sources=len(selected), with_titles=len(titles))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True, help="GitHub Pages project, owner/repository")
    parser.add_argument("--withdraw", action="store_true", help="Build a page and feeds with no issues")
    parser.add_argument("output", type=Path, help="New directory outside any Git checkout")
    args = parser.parse_args()
    output = args.output.resolve()
    if args.output.is_symlink() or output.exists() or any((p / ".git").exists() for p in output.parents):
        raise Gap("Use a new directory outside Git")
    files, stats = build(args.repository, withdraw=args.withdraw)
    output.mkdir(mode=0o700)
    for name, body in files.items():
        with (output / name).open("xb") as handle:
            handle.write(body)
    print(json.dumps(stats))


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except (Gap, OSError, ValueError, TypeError, KeyError) as exc:
        sys.exit(str(exc) if isinstance(exc, Gap) else type(exc).__name__)
