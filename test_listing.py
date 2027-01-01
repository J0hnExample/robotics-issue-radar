"""Offline checks for complete issue snapshots from the public API."""
import unittest
from unittest.mock import patch

from inventory import Gap
from listing import fetch


def page(numbers, total, cursor=None):
    nodes = [dict(id=f"node-{n}", number=n, state="OPEN", title=f"Report {n}",
                  url=f"https://github.com/demo/a/issues/{n}", createdAt="2026-01-01T10:00:00Z",
                  updatedAt="2026-01-02T10:00:00Z", closedAt=None,
                  labels=dict(totalCount=1, nodes=[dict(name="bug")])) for n in numbers]
    return dict(repository=dict(nameWithOwner="demo/a", visibility="PUBLIC", hasIssuesEnabled=True,
                                isDisabled=False, all=dict(totalCount=total),
                                issues=dict(totalCount=total, nodes=nodes,
                                            pageInfo=dict(hasNextPage=cursor is not None, endCursor=cursor))))


class ListingTest(unittest.TestCase):
    def test_complete_pages_and_query_scope(self):
        with patch("listing.graphql", side_effect=[page([1], 2, "next"), page([3], 2)]) as api:
            self.assertEqual(list(fetch("demo/a")), [1, 3])
        self.assertEqual([call.kwargs["after"] for call in api.call_args_list], [None, "next"])
        query = api.call_args.args[0]
        for field in ("body", "comments", "reviews", "pullRequests", "author", "since"):
            self.assertNotIn(field, query)

    def test_moving_source_restarts_only_once(self):
        moving = [page([1], 2, "next"), page([2, 3], 3)]
        with patch("listing.graphql", side_effect=moving + [page([2, 3, 4], 3)]) as api:
            self.assertEqual(list(fetch("demo/a")), [2, 3, 4])
            self.assertEqual([c.kwargs["after"] for c in api.call_args_list], [None, "next", None])
        with patch("listing.graphql", side_effect=moving * 2), self.assertRaises(Gap):
            fetch("demo/a")

    def test_reject_incomplete_or_repeated_pages(self):
        for replies in ([page([], 1)], [page([1, 1], 2)], [page([], 1, "next")],
                        [page([1], 3, "next"), page([2], 3, "next")]):
            with self.subTest(replies=replies), patch("listing.graphql", side_effect=replies):
                with self.assertRaises(Gap):
                    fetch("demo/a")

    def test_visibility_identity_and_labels(self):
        for change in (dict(visibility="PRIVATE"), dict(nameWithOwner="other/a")):
            data = page([1], 1)
            data["repository"].update(change)
            with patch("listing.graphql", return_value=data), self.assertRaises(Gap):
                fetch("demo/a")
        for change in (dict(labels=dict(nodes=[], totalCount=101)), dict(url="https://example.invalid/"),
                       dict(state="CLOSED"), dict(id="")):
            data = page([1], 1)
            data["repository"]["issues"]["nodes"][0].update(change)
            with patch("listing.graphql", return_value=data), self.assertRaises(Gap):
                fetch("demo/a")
