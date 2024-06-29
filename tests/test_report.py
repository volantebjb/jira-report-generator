"""Tree order, the major and minor split, the summary, and the output files."""

from __future__ import annotations

from datetime import date

from jira_report import periods
from jira_report.models import DONE, IN_PROGRESS, TODO, Issue
from jira_report.report import Row, build_rows, summarize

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


def test_summary_numbers() -> None:
    issues = [
        issue(
            "A-1",
            status_category=DONE,
            assignee="Ann",
            story_points=3.0,
            due=date(2015, 12, 10),
            resolved=date(2015, 12, 9),
        ),
        issue(
            "A-2",
            status_category=DONE,
            assignee="Ann",
            story_points=2.0,
            due=date(2015, 12, 8),
            resolved=date(2015, 12, 9),
        ),
        issue("A-3", status_category=IN_PROGRESS, assignee="Bo", due=date(2015, 12, 9)),
        issue("A-4", status_category=TODO, due=date(2015, 12, 13)),
        issue("A-5", status_category=TODO, due=date(2015, 12, 1)),
        issue("A-6", status_category=DONE, assignee="Bo", story_points=8.0, context=True),
    ]
    s = summarize(issues, WEEK, today=date(2015, 12, 11))
    assert s.by_status == {TODO: 2, IN_PROGRESS: 1, DONE: 2}
    assert [(p.name, p.issues, p.done, p.done_points) for p in s.by_person] == [
        ("Ann", 2, 2, 5.0),
        ("Bo", 1, 0, 0.0),
        ("Unassigned", 2, 0, 0.0),
    ]
    assert (s.done_with_due, s.done_on_time) == (2, 1)
    assert [i.key for i in s.overdue_open] == ["A-5", "A-3"]
