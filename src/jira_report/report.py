"""Group issues into trees (epic, then parent, then sub-task) and count the summary numbers."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime

from jira_report.models import DONE, IN_PROGRESS, TODO, Issue, key_order
from jira_report.periods import Period


@dataclass(frozen=True)
class Row:
    issue: Issue
    depth: int
    has_children: bool


@dataclass(frozen=True)
class PersonStats:
    name: str
    issues: int = 0
    done: int = 0
    done_points: float = 0.0


@dataclass(frozen=True)
class Summary:
    by_status: dict[str, int]
    by_person: list[PersonStats]
    done_with_due: int
    done_on_time: int
    overdue_open: list[Issue]


@dataclass(frozen=True)
class Report:
    title: str
    period: Period
    base_url: str
    major: list[Row]
    minor: list[Row]
    summary: Summary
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


def summarize(issues: Sequence[Issue], period: Period, today: date | None = None) -> Summary:
    """Numbers for the summary sheet. Issues fetched only as context are not counted."""
    own = [i for i in issues if not i.context]
    by_status = {TODO: 0, IN_PROGRESS: 0, DONE: 0}
    people: dict[str, list[Issue]] = defaultdict(list)
    for issue in own:
        by_status[issue.status_category] = by_status.get(issue.status_category, 0) + 1
        people[issue.assignee or "Unassigned"].append(issue)

    by_person = [
        PersonStats(
            name=name,
            issues=len(items),
            done=sum(1 for i in items if i.is_done),
            done_points=sum(i.story_points or 0.0 for i in items if i.is_done),
        )
        for name, items in people.items()
    ]
    by_person.sort(key=lambda p: (-p.done_points, -p.done, p.name.lower()))

    done_with_due = [i for i in own if i.is_done and i.due and i.resolved]
    on_time = sum(1 for i in done_with_due if i.resolved and i.due and i.resolved <= i.due)
    cutoff = min(period.end, today or date.today())
    overdue = sorted(
        (i for i in own if not i.is_done and i.due and i.due < cutoff),
        key=lambda i: (i.due, key_order(i.key)),
    )
    return Summary(by_status, by_person, len(done_with_due), on_time, overdue)


def build_report(
    title: str,
    period: Period,
    base_url: str,
    issues: Sequence[Issue],
    *,
    major_label: str = "Major",
    today: date | None = None,
) -> Report:
    major, minor = build_rows(issues, major_label)
    return Report(
        title=title,
        period=period,
        base_url=base_url,
        major=major,
        minor=minor,
        summary=summarize(issues, period, today),
    )
