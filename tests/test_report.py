"""Tree order, the major and minor split, the summary, and the output files."""

from __future__ import annotations

from datetime import date

from jira_report import periods
from jira_report.models import Issue
from jira_report.report import Row, build_rows

WEEK = periods.week(date(2015, 12, 9))


def issue(key: str, **kw: object) -> Issue:
    defaults: dict[str, object] = {"summary": f"summary {key}", "type": "Task"}
    return Issue(key=key, **(defaults | kw))  # type: ignore[arg-type]


def keys(rows: list[Row]) -> list[tuple[str, int]]:
    return [(r.issue.key, r.depth) for r in rows]


def test_tree_order_and_split() -> None:
    issues = [
        issue("A-10"),
        issue("A-5", parent_key="A-1", type="Story"),
        issue("A-6", parent_key="A-5", type="Sub-task", hierarchy_level=-1),
        issue("A-1", type="Epic", hierarchy_level=1),
        issue("A-2", labels=("Major",)),
        issue("A-3", parent_key="A-2"),
        issue("A-4", parent_key="A-99"),
        issue("A-7", parent_key="A-10", labels=("Major",)),
        issue("A-11", parent_key="A-1"),
    ]
    major, minor = build_rows(issues)
    assert keys(major) == [
        ("A-1", 0),
        ("A-5", 1),
        ("A-6", 2),
        ("A-11", 1),
        ("A-2", 0),
        ("A-3", 1),
        ("A-10", 0),
        ("A-7", 1),
    ]
    assert keys(minor) == [("A-4", 0)]
    assert major[0].has_children and not major[2].has_children


def test_custom_major_label() -> None:
    major, minor = build_rows(
        [issue("A-1", labels=("Major",)), issue("A-2", labels=("Big",))], "Big"
    )
    assert keys(major) == [("A-2", 0)] and keys(minor) == [("A-1", 0)]


def test_parent_loop_is_listed_once() -> None:
    major, minor = build_rows([issue("A-1", parent_key="A-2"), issue("A-2", parent_key="A-1")])
    assert major == []
    assert keys(minor) == [("A-1", 0), ("A-2", 1)]
