"""Validate source lists and query GitHub through the authenticated CLI."""
from email.parser import BytesHeaderParser
import json
import os
import re
import subprocess
import time

EXPORT_SECONDS = 35 * 60


class Gap(Exception):
    """A safe, actionable reason not to publish this source."""


def sources(path, *, allow_empty=False):
    names = [s.strip() for s in path.read_text().splitlines() if s.strip()]
    return validate_sources(names, allow_empty=allow_empty)


def validate_sources(names, *, allow_empty=False):
    if not names and not allow_empty:
        raise Gap("Add at least one repository to the source list")
    if len(set(s.lower() for s in names)) != len(names):
        raise Gap("List each repository only once")
    for name in names:
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]*/[a-zA-Z0-9_.-]+", name) or name.endswith(("/.", "/..")):
            raise Gap("Use owner/repository for each source")
    return names


class Retryable(Gap):
    """Only timeouts and temporary server failures permit a hosted check."""

    delay = 10


class GlobalFailure(Gap):
    """The remaining sources cannot be checked safely in this run."""


class Deferred(GlobalFailure):
    """Do not make another API call until the server permits one."""

    def __init__(self, message, delay):
        super().__init__(message)
        self.delay = delay


def remaining(deadline):
    seconds = deadline - time.monotonic() if deadline is not None else 120
    if seconds <= 0:
        raise GlobalFailure("Refresh time budget exhausted")
    return seconds


def retry_delay(headers):
    # GitHub supplies seconds for Retry-After and UTC epoch seconds for reset.
    waits = []
    if "retry-after" in headers:
        value = headers["retry-after"]
        if not re.fullmatch(r"[0-9]{1,10}", value):
            return None
        waits.append(int(value))
    if headers.get("x-ratelimit-remaining") == "0":
        reset = headers.get("x-ratelimit-reset", "")
        if not re.fullmatch(r"[0-9]{1,12}", reset):
            return None
        waits.append(int(reset) + 1 - int(time.time()))
    return max(1, *waits) if waits else None


def public_env():
    return {k: v for k, v in os.environ.items() if k != "RADAR_REVIEW"}


def run(args, data, deadline=None):
    failure = None
    try:
        raw = subprocess.check_output(args, input=data, env=public_env(), stderr=subprocess.PIPE,
                                      timeout=min(120, remaining(deadline)))
    except subprocess.TimeoutExpired:
        raise Retryable("gh: request timed out") from None
    except subprocess.CalledProcessError as e:
        failure = e
        raw = e.output or b""

    # gh --include returns headers on stdout, including on HTTP errors.
    head, headers, body = b"", {}, raw
    if raw.startswith(b"HTTP/"):
        parts = re.split(rb"\r?\n\r?\n", raw, maxsplit=1)
        if len(parts) != 2:
            raise Gap("Incomplete GitHub response headers")
        head, _, fields = parts[0].partition(b"\n")
        headers = BytesHeaderParser().parsebytes(fields)
        body = parts[1]
    message = (failure.stderr or b"").lower() if failure else b""
    match = re.search(rb"HTTP(?:/[0-9.]+)? (\d{3})\b", head or message, re.I)
    code = int(match[1]) if match else None
    deferred = "retry-after" in headers or headers.get("x-ratelimit-remaining") == "0"
    if code == 401:
        raise GlobalFailure("GitHub authentication failed")
    if (code == 429 or b"rate limit" in message or b"rate_limited" in message
            or (code == 200 and failure and deferred)
            or (code == 403 and deferred)):
        raise Deferred("GitHub API rate limit reached. Retry after the quota resets.", retry_delay(headers))
    if (code and 500 <= code < 600) or (not code and b"timed out" in message):
        if deferred:
            raise Deferred("gh: GitHub requested a delay", retry_delay(headers))
        raise Retryable("gh: GitHub is temporarily unavailable")
    if failure or code not in (None, 200):
        raise Gap("gh: request failed")
    return body


def graphql(query, *, deadline=None, **variables):
    if deadline is None:
        deadline = time.monotonic() + EXPORT_SECONDS
    payload = json.dumps({"query": query, "variables": variables}).encode()
    args = ["gh", "api", "--hostname", "github.com", "graphql", "--include", "--input", "-"]
    try:
        raw = run(args, data=payload, deadline=deadline)
    except (Retryable, Deferred) as error:
        if error.delay is None or error.delay >= remaining(deadline):
            raise
        time.sleep(error.delay)
        raw = run(args, data=payload, deadline=deadline)
    response = json.loads(raw)
    if not isinstance(response, dict) or response.get("errors") or not response.get("data"):
        raise Gap("GitHub returned an incomplete GraphQL response")
    return response["data"]
