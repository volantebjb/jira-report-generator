"""Group issues into trees (epic, then parent, then sub-task)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from jira_report.models import Issue, key_order
from jira_report.periods import Period


@dataclass(frozen=True)
class Row:
    issue: Issue
    depth: int
    has_children: bool


@dataclass(frozen=True)
class Report:
    title: str
    period: Period
    base_url: str
    major: list[Row]
    minor: list[Row]
    generated: datetime = field(default_factory=datetime.now)

    def browse_url(self, key: str) -> str:
        return f"{self.base_url}/browse/{key}" if self.base_url else ""


def build_rows(issues: Iterable[Issue], major_label: str = "Major") -> tuple[list[Row], list[Row]]:
    """Split the issues into a major and a minor list, each in tree order.

    A tree is major when its top issue is an epic, or when any issue in it has the major label.
    """
    by_key = {issue.key: issue for issue in issues}
    children: dict[str, list[Issue]] = defaultdict(list)
    roots: list[Issue] = []
    for issue in by_key.values():
        if issue.parent_key and issue.parent_key in by_key and issue.parent_key != issue.key:
            children[issue.parent_key].append(issue)
        else:
            roots.append(issue)

    def walk(issue: Issue, depth: int, seen: set[str]) -> list[Row]:
        seen.add(issue.key)
        kids = sorted(
            (k for k in children[issue.key] if k.key not in seen), key=lambda i: key_order(i.key)
        )
        rows = [Row(issue, depth, bool(kids))]
        for kid in kids:
            rows.extend(walk(kid, depth + 1, seen))
        return rows

    major: list[Row] = []
    minor: list[Row] = []
    seen: set[str] = set()
    for root in sorted(roots, key=lambda i: (not i.is_epic, key_order(i.key))):
        tree = walk(root, 0, seen)
        is_major = root.is_epic or any(major_label in row.issue.labels for row in tree)
        (major if is_major else minor).extend(tree)
    # A parent loop (A is the parent of B, B is the parent of A) has no root; list it as minor.
    for issue in sorted(by_key.values(), key=lambda i: key_order(i.key)):
        if issue.key not in seen:
            minor.extend(walk(issue, 0, seen))
    return major, minor


def build_report(
    title: str,
    period: Period,
    base_url: str,
    issues: Sequence[Issue],
    *,
    major_label: str = "Major",
) -> Report:
    major, minor = build_rows(issues, major_label)
    return Report(
        title=title,
        period=period,
        base_url=base_url,
        major=major,
        minor=minor,
    )
