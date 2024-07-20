"""Tree order, the major and minor split, the summary, and the three output files."""

from __future__ import annotations

import csv
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook

from jira_report import periods
from jira_report.excel import COLUMNS, write_xlsx
from jira_report.models import DONE, IN_PROGRESS, TODO, Issue
from jira_report.report import Report, Row, build_report, build_rows, summarize
from jira_report.text import to_markdown, write_csv, write_markdown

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


def sample_report() -> Report:
    issues = [
        issue(
            "OPS-1",
            type="Epic",
            hierarchy_level=1,
            status="In Progress",
            status_category=IN_PROGRESS,
            context=True,
        ),
        issue(
            "OPS-2",
            parent_key="OPS-1",
            status="Done",
            status_category=DONE,
            assignee="Ann",
            story_points=3.0,
            created=date(2015, 12, 7),
            due=date(2015, 12, 8),
            resolved=date(2015, 12, 9),
            labels=("k8s",),
            links=("OPS-9",),
            last_comment="[2015-12-09] Ann: shipped | done",
            summary="Ship it\nnow",
        ),
        issue("OPS-3", parent_key="OPS-2", status="To Do", due=date(2015, 12, 1)),
        issue("OPS-4", status="To Do"),
    ]
    return build_report(
        "Platform Ops", WEEK, "https://example.atlassian.net", issues, today=date(2015, 12, 16)
    )


def test_excel_file(tmp_path: Path) -> None:
    report = sample_report()
    path = write_xlsx(report, tmp_path / "sub" / "r.xlsx")
    wb = load_workbook(path)
    assert wb.sheetnames == ["2015-W50", "Summary"]
    ws = wb["2015-W50"]
    assert ws["B1"].value == "Platform Ops"
    assert ws["B2"].value == "2015-12-07 to 2015-12-13"
    assert ws["E2"].value == "0 of 1"
    assert ws["F2"].value == 1
    assert ws["A5"].value == "Major issues (3)"
    assert [ws.cell(row=6, column=c).value for c in range(1, len(COLUMNS) + 1)] == [
        name for name, _ in COLUMNS
    ]
    assert ws["A7"].value == "OPS-1" and ws["A7"].font.i
    assert ws["A7"].hyperlink.target == "https://example.atlassian.net/browse/OPS-1"
    assert ws["A8"].value == "OPS-2" and ws["C8"].alignment.indent == 2
    assert ws["D8"].fill.start_color.rgb.endswith("C6EFCE")
    assert ws["I8"].value == datetime(2015, 12, 7)
    assert ws["M8"].value == "k8s" and ws["N8"].value == "OPS-9"
    assert ws["A9"].value == "OPS-3" and ws["C9"].alignment.indent == 4
    assert ws["A11"].value == "Minor issues (1)"
    assert ws["A13"].value == "OPS-4"

    summary = wb["Summary"]
    assert [summary.cell(row=r, column=1).value for r in range(1, 5)] == [
        "Status",
        TODO,
        IN_PROGRESS,
        DONE,
    ]
    assert summary["A8"].value == "Unassigned"
    assert summary["A7"].value == "Ann" and summary["D7"].value == 3
    assert summary["A11"].value == "OPS-3"
    assert summary["A11"].hyperlink.target.endswith("/browse/OPS-3")


def test_excel_without_base_url_or_due_dates(tmp_path: Path) -> None:
    report = build_report("T", WEEK, "", [issue("X-1")], today=date(2015, 12, 16))
    ws = load_workbook(write_xlsx(report, tmp_path / "r.xlsx")).active
    assert ws is not None
    assert ws["E2"].value == "no due dates"
    assert ws["A10"].value == "X-1" and ws["A10"].hyperlink is None


def test_csv_file(tmp_path: Path) -> None:
    path = write_csv(sample_report(), tmp_path / "r.csv")
    text = path.read_text(encoding="utf-8-sig")
    rows = list(csv.DictReader(text.splitlines()))
    assert [(r["Section"], r["Key"], r["Depth"]) for r in rows] == [
        ("Major", "OPS-1", "0"),
        ("Major", "OPS-2", "1"),
        ("Major", "OPS-3", "2"),
        ("Minor", "OPS-4", "0"),
    ]
    assert rows[0]["Context Only"] == "yes"
    assert rows[1]["Story Points"] == "3" and rows[1]["Parent"] == "OPS-1"
    assert rows[1]["URL"] == "https://example.atlassian.net/browse/OPS-2"


def test_markdown(tmp_path: Path) -> None:
    md = to_markdown(sample_report())
    assert md.startswith("# Platform Ops: 2015-12-07 to 2015-12-13\n")
    assert "To Do: 2 · In Progress: 0 · Done: 1" in md
    assert "Done on time: 0 of 1" in md
    assert "| Ann | 1 | 1 | 3 |" in md
    assert "| [OPS-1](https://example.atlassian.net/browse/OPS-1) | Epic | _summary OPS-1_ |" in md
    assert "| ↳ Ship it now |" in md
    assert "## Minor issues (1)" in md
    assert "parents outside the period" in md
    assert write_markdown(sample_report(), tmp_path / "r.md").read_text(encoding="utf-8") == md


def test_markdown_empty_sections() -> None:
    md = to_markdown(build_report("T", WEEK, "", [], today=date(2015, 12, 16)))
    assert md.count("None.") == 2
    assert "Done on time" not in md
    assert "parents outside" not in md
