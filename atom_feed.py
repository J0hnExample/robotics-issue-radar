"""Write a metadata-only Atom feed from locally approved sources."""
from datetime import datetime
import json
import re
from uuid import NAMESPACE_URL, UUID, uuid5
from xml.etree import ElementTree as ET
from xml.sax.saxutils import quoteattr

from privacy import sensitive


ATOM = "http://www.w3.org/2005/Atom"
ISSUE = "urn:ros2-bugindex:issue:1"
FEED_NAME = "Robotics Issue Radar"


def _utc(value):
    if not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|\+00:00)", value):
        raise ValueError("Expected a UTC timestamp")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _safe(text):
    return (isinstance(text, str) and text.strip() and not sensitive(text)
            and "\ufffe" not in text and "\uffff" not in text)


def _entry(row, *, demo=False):
    repo, number, url = row["repo"], row["number"], row["url"]
    state, title = row["state"], row["title"]
    if (not _safe(repo) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]*/[a-zA-Z0-9_.-]+", repo)
            or repo.endswith(("/.", "/..")) or type(number) is not int or number < 1
            or url != f"https://github.com/{repo}/issues/{number}"
            or state not in ("open", "closed") or not _safe(title)):
        return None

    labels = json.loads(row["labels"]) if isinstance(row["labels"], str) else None
    if not isinstance(labels, list) or not all(_safe(label) for label in labels):
        return None
    created, updated, closed = row["created"], row["updated"], row["closed"]
    start, end = _utc(created), _utc(updated)
    if start > end or (state == "closed") != (closed is not None):
        return None
    # GitHub can report closedAt later than updatedAt. Preserve both clocks.
    if closed is not None and _utc(closed) < start:
        return None

    entry = ET.Element("entry")
    identity = uuid5(NAMESPACE_URL, "robotics-issue-radar:demo:" + url).urn if demo else url
    ET.SubElement(entry, "id").text = identity
    ET.SubElement(entry, "title").text = title
    if demo:
        # Standalone Atom entries without an alternate link need content.
        ET.SubElement(entry, "content", type="text").text = "Fictional example for Robotics Issue Radar."
    else:
        ET.SubElement(entry, "link", href=url, rel="alternate")
    ET.SubElement(entry, "published").text = created
    ET.SubElement(entry, "updated").text = updated
    ET.SubElement(entry, "summary").text = f"{repo} #{number} ({state})"
    for label in labels:
        ET.SubElement(entry, "category", term=label)
    ET.SubElement(entry, "issue:repo").text = repo
    ET.SubElement(entry, "issue:number").text = str(number)
    ET.SubElement(entry, "issue:state").text = state
    if closed is not None:
        ET.SubElement(entry, "issue:closed").text = closed
    return entry


def write_feed(stream, rows, feed_id, updated, *, accepted=None, demo=False,
               edition=None, self_url=None, home=None) -> tuple[int, int]:
    """Stream Atom to a binary file. Return the included and withheld row counts."""
    if UUID(feed_id).urn != feed_id:
        raise ValueError("Expected a canonical UUID URN")
    _utc(updated)
    title = FEED_NAME + " · Fictional demo" if demo else FEED_NAME
    if edition:
        title += " · " + {"all": "All issues", "recent": "Recent updates"}[edition]
    stream.write(f'<?xml version="1.0" encoding="utf-8"?>\n'
                 f'<feed xmlns="{ATOM}" xmlns:issue="{ISSUE}">\n'
                 f'<id>{feed_id}</id><title>{title}</title><updated>{updated}</updated>\n'
                 f'<author><name>{FEED_NAME}</name></author>\n'.encode())
    if self_url:
        stream.write(f'<link rel="self" type="application/atom+xml" href={quoteattr(self_url)}/>\n'.encode())
    if home:
        stream.write(f'<link rel="alternate" type="text/html" href={quoteattr(home)}/>\n'.encode())
    included = withheld = 0
    for row in rows:
        try:
            entry = _entry(row, demo=demo)
        except (ValueError, KeyError, IndexError, RecursionError):
            entry = None
        if entry is None:
            withheld += 1
            continue
        stream.write(ET.tostring(entry, encoding="utf-8") + b"\n")
        if accepted is not None:
            accepted(row)
        included += 1
    stream.write(b"</feed>\n")
    return included, withheld
