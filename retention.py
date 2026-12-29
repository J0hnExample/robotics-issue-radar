"""Verify the edition actually served by Pages before keeping it on failure."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from inventory import Gap, graphql, public_env, remaining


MARKER = b"\n<!-- radar-edition-v3 "
ASSETS = ("all.atom", "feed.atom", "stats.svg")


def stamp(home, policy, files):
    """Bind all four files to the same project, source choices and screening."""
    selected, titles, _, revision = policy
    digest = sha256(json.dumps([home, selected, sorted(titles), revision]).encode())
    for module in ("privacy.py", "atom_feed.py", "pages.py"):
        digest.update(sha256(Path(__file__).with_name(module).read_bytes()).digest())
    for name in ("index.html", *ASSETS):
        digest.update(sha256(files[name]).digest())
    return MARKER + digest.hexdigest().encode() + b" -->\n"


def download(url, deadline):
    # Read the canonical HTTPS origin only. Reject redirects and error pages.
    try:
        result = subprocess.check_output(
            ["curl", "-q", "-fsS", "--proto", "=https", "-H", "Cache-Control: no-cache",
             "--write-out", "%{http_code}", url],
            timeout=min(90, remaining(deadline)), env=public_env(), stderr=subprocess.PIPE)
    except subprocess.SubprocessError:
        raise Gap("Hosted edition unavailable") from None
    if not result.endswith(b"200"):
        raise Gap("Hosted edition unavailable")
    return result[:-3]


def visibility_query(selected):
    # One visibility-only query. Include sources not reached by the failed run.
    fields = []
    for i, repo in enumerate(selected):
        owner, name = repo.split("/")
        fields.append(f'r{i}:repository(owner:{json.dumps(owner)},name:{json.dumps(name)})'
                      '{nameWithOwner visibility}')
    return "query { " + " ".join(fields) + " }" if fields else ""


def still_public(selected, deadline):
    if not selected:
        return False
    data = graphql(visibility_query(selected), deadline=deadline)
    return data == {f"r{i}": {"nameWithOwner": repo, "visibility": "PUBLIC"}
                    for i, repo in enumerate(selected)}


def matches_edition(home, policy, files):
    page, marker, value = files["index.html"].rpartition(MARKER)
    return bool(marker) and marker + value == stamp(home, policy, {**files, "index.html": page})


def matches_hosted(home, policy, deadline):
    html = download(home + "index.html", deadline)
    if MARKER not in html:
        return False
    files = {"index.html": html}
    for name in ASSETS:
        files[name] = download(home + name, deadline)
    return matches_edition(home, policy, files) and still_public(policy[0], deadline)
