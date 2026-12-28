"""Validate source lists and query GitHub through the authenticated CLI."""
import json
import re
import subprocess
import time


class Gap(Exception):
    """A safe, actionable reason not to publish this source."""


def sources(path, *, allow_empty=False):
    names = [s.strip() for s in path.read_text().splitlines() if s.strip()]
    if not names and not allow_empty:
        raise Gap("Add at least one repository to the source list")
    if len(set(s.lower() for s in names)) != len(names):
        raise Gap("List each repository only once")
    for name in names:
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]*/[a-zA-Z0-9_.-]+", name) or name.endswith(("/.", "/..")):
            raise Gap("Use owner/repository for each source")
    return names


class RateLimit(Gap):
    pass


class Retryable(Gap):
    pass


def run(args, data):
    try:
        return subprocess.check_output(args, input=data, stderr=subprocess.PIPE, timeout=120)
    except subprocess.TimeoutExpired:
        raise Retryable(f"{args[0]}: request timed out") from None
    except subprocess.CalledProcessError as e:
        message = e.stderr.lower()
        if b"rate limit" in message:
            raise RateLimit("GitHub API rate limit reached. Retry after the quota resets.") from None
        if any(s in message for s in (b"http 500", b"http 502", b"http 503", b"http 504",
                                       b"timeout", b"timed out", b"something went wrong")):
            raise Retryable(f"{args[0]}: GitHub is temporarily unavailable") from None
        raise Gap(f"{args[0]}: request failed (exit code {e.returncode})") from None


def graphql(query, **variables):
    payload = json.dumps({"query": query, "variables": variables}).encode()
    args = ["gh", "api", "--hostname", "github.com", "graphql", "--input", "-"]
    try:
        response = json.loads(run(args, data=payload))
    except Retryable:
        time.sleep(10)
        response = json.loads(run(args, data=payload))
    if response.get("errors") or not response.get("data"):
        raise Gap("GitHub returned an incomplete GraphQL response")
    return response["data"]
