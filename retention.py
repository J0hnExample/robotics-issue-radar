"""Verify the edition actually served by Pages before keeping it on failure."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from inventory import Gap, graphql, public_env, remaining


MARKER = b"\n<!-- radar-edition-v4 "
ASSETS = ("all.atom", "feed.atom", "stats.svg")


def stamp(home, policy, files, verified):
    """Bind coverage to this policy and edition, including verified empty sources."""
    selected, titles, _, revision = policy
    covered = set(verified)
    if not covered or not covered.issubset(selected):
        raise Gap("No valid source coverage")
    # Positions refer only to the approved lists after private exclusions.
    mask = "".join("1" if name in covered else "0" for name in selected)
    digest = sha256(json.dumps([home, selected, sorted(titles), revision, mask]).encode())
    for module in ("privacy.py", "atom_feed.py", "pages.py", "listing.py", "retention.py"):
        digest.update(sha256(Path(__file__).with_name(module).read_bytes()).digest())
    for name in ("index.html", *ASSETS):
        digest.update(sha256(files[name]).digest())
    return MARKER + mask.encode() + b" " + digest.hexdigest().encode() + b" -->\n"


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
                      '{nameWithOwner visibility hasIssuesEnabled isDisabled}')
    return "query { " + " ".join(fields) + " }" if fields else ""


def still_public(selected, deadline):
    if not selected:
        return False
    data = graphql(visibility_query(selected), deadline=deadline)
    return data == {f"r{i}": {"nameWithOwner": repo, "visibility": "PUBLIC",
                             "hasIssuesEnabled": True, "isDisabled": False}
                    for i, repo in enumerate(selected)}


def verified_sources(home, policy, files):
    """Recover the exact nonempty selection only from a complete, matching package."""
    page, marker, value = files["index.html"].rpartition(MARKER)
    mask = value.partition(b" ")[0]
    if not marker or len(mask) != len(policy[0]) or b"1" not in mask or mask.strip(b"01"):
        return []
    selected = [name for name, flag in zip(policy[0], mask) if flag == ord("1")]
    expected = stamp(home, policy, {**files, "index.html": page}, selected)
    return selected if marker + value == expected else []


def matches_edition(home, policy, files):
    return bool(verified_sources(home, policy, files))


def matches_hosted(home, policy, deadline):
    html = download(home + "index.html", deadline)
    if MARKER not in html:
        return False
    files = {"index.html": html}
    for name in ASSETS:
        files[name] = download(home + name, deadline)
    selected = verified_sources(home, policy, files)
    return bool(selected) and still_public(selected, deadline)
