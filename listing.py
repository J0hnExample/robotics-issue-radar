"""Read a complete, validated listing of public GitHub issues."""
import json

from inventory import Gap, graphql

QUERY = """query($owner:String!, $name:String!, $after:String, $text:Boolean! = true) {
  repository(owner:$owner, name:$name) {
    nameWithOwner visibility hasIssuesEnabled isDisabled
    all:issues {totalCount}
    issues(first:100, after:$after, orderBy:{field:CREATED_AT,direction:ASC}) {
      totalCount pageInfo {hasNextPage endCursor}
      nodes {id number state url createdAt updatedAt closedAt
             title @include(if:$text) labels(first:100) @include(if:$text){totalCount nodes{name}}}
    }
  }
}"""


class InventoryChanged(Gap):
    """Re-read a moving result set at most once."""


def issue(repo, node):
    labels = node["labels"]
    names = [item["name"] for item in labels["nodes"]]
    state = node["state"].lower()
    number = node["number"]
    if (not node["id"] or not isinstance(number, int) or number < 1
            or node["url"] != f"https://github.com/{repo}/issues/{number}"
            or not isinstance(node["title"], str) or state not in ("open", "closed")
            or not node["createdAt"] or node["createdAt"] > node["updatedAt"]
            or (state == "closed") != (node["closedAt"] is not None)
            or (node["closedAt"] is not None and node["closedAt"] < node["createdAt"])
            or len(names) != labels["totalCount"] or not all(isinstance(n, str) for n in names)):
        raise Gap("Incomplete issue metadata")
    return (repo, number, node["id"], node["title"], node["url"], node["updatedAt"],
            state, json.dumps(names, ensure_ascii=False), node["createdAt"], node["closedAt"])


def fetch(repo, *, text=True, deadline=None):
    for attempt in range(2):
        try:
            return read_pages(repo, text=text, deadline=deadline)
        except InventoryChanged:
            if attempt:
                raise
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise Gap("Invalid source response") from exc


def read_pages(repo, *, text=True, deadline=None):
    owner, name = repo.split("/")
    rows, cursors = {}, set()
    after = counts = None
    while True:
        view = graphql(QUERY, owner=owner, name=name, after=after, text=text,
                       deadline=deadline)["repository"]
        if not view or view["visibility"] != "PUBLIC" or view["nameWithOwner"] != repo:
            raise Gap("No canonical public repository")
        if view.get("hasIssuesEnabled") is not True or view.get("isDisabled") is not False:
            raise Gap("Issue tracker unavailable")
        page = view["issues"]
        current = (view["all"]["totalCount"], page["totalCount"])
        if counts is not None and counts != current:
            raise InventoryChanged("Issue counts changed during pagination")
        counts = current
        for node in page["nodes"]:
            if not text:
                node = dict(node, title=f"{repo} #{node['number']}", labels={"nodes": [], "totalCount": 0})
            row = issue(repo, node)
            if row[1] in rows:
                raise Gap("Duplicate issue number")
            rows[row[1]] = row
        if not page["pageInfo"]["hasNextPage"]:
            if len(rows) != counts[1] or len(rows) != counts[0]:
                raise Gap("Incomplete issue listing")
            return rows
        after = page["pageInfo"]["endCursor"]
        if not after or after in cursors or not page["nodes"]:
            raise Gap("No pagination progress")
        cursors.add(after)
