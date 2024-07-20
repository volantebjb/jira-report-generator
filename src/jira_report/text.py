"""Write the report as CSV (for other tools) or Markdown (to paste into a chat or a wiki page)."""

from __future__ import annotations

import csv
from pathlib import Path

from jira_report.report import Report, Row

CSV_COLUMNS = (
    "Section",
    "Depth",
    "Key",
    "Parent",
    "Type",
    "Summary",
    "Status",
    "Status Category",
    "Priority",
    "Assignee",
    "Reporter",
    "Story Points",
    "Created",
    "Due",
    "Resolved",
    "Last Update",
    "Labels",
    "Links",
    "Context Only",
    "URL",
)


def _csv_row(report: Report, section: str, row: Row) -> list[str]:
    i = row.issue

    def text(value: object) -> str:
        return "" if value is None else str(value)

    points = "" if i.story_points is None else f"{i.story_points:g}"
    return [
        section,
        str(row.depth),
        i.key,
        text(i.parent_key),
        i.type,
        i.summary,
        i.status,
        i.status_category,
        text(i.priority),
        text(i.assignee),
        text(i.reporter),
        points,
        text(i.created),
        text(i.due),
        text(i.resolved),
        text(i.last_comment),
        ";".join(i.labels),
        ";".join(i.links),
        "yes" if i.context else "",
        report.browse_url(i.key),
    ]


def write_csv(report: Report, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    # utf-8-sig adds a BOM, so Excel opens the file with the right encoding.
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(CSV_COLUMNS)
        for section, rows in (("Major", report.major), ("Minor", report.minor)):
            for row in rows:
                writer.writerow(_csv_row(report, section, row))
    return path


def _cell(value: object) -> str:
    return "" if value is None else str(value).replace("|", "\\|").replace("\n", " ")


def _md_rows(report: Report, rows: list[Row]) -> list[str]:
    lines = [
        "| Key | Type | Summary | Status | Assignee | Points | Due |",
        "|---|---|---|---|---|---:|---|",
    ]
    for row in rows:
        i = row.issue
        url = report.browse_url(i.key)
        key = f"[{i.key}]({url})" if url else i.key
        summary = "↳ " * row.depth + _cell(i.summary)
        if i.context:
            summary = f"_{summary}_"
        points = "" if i.story_points is None else f"{i.story_points:g}"
        lines.append(
            f"| {key} | {_cell(i.type)} | {summary} | {_cell(i.status)} | {_cell(i.assignee)} "
            f"| {points} | {_cell(i.due)} |"
        )
    return lines


def to_markdown(report: Report) -> str:
    s = report.summary
    lines = [
        f"# {report.title}: {report.period.text}",
        "",
        " · ".join(f"{status}: {count}" for status, count in s.by_status.items()),
        "",
    ]
    if s.done_with_due:
        lines.append(f"Done on time: {s.done_on_time} of {s.done_with_due}")
    lines.append(f"Overdue open issues: {len(s.overdue_open)}")
    lines += ["", "## Story points done", "", "| Assignee | Issues | Done | Done points |"]
    lines.append("|---|---:|---:|---:|")
    for p in s.by_person:
        lines.append(f"| {_cell(p.name)} | {p.issues} | {p.done} | {p.done_points:g} |")
    for title, rows in (("Major issues", report.major), ("Minor issues", report.minor)):
        lines += ["", f"## {title} ({len(rows)})", ""]
        lines += _md_rows(report, rows) if rows else ["None."]
    if any(r.issue.context for r in report.major + report.minor):
        lines += ["", "_Rows in italics are parents outside the period, shown for context._"]
    return "\n".join(lines) + "\n"


def write_markdown(report: Report, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(to_markdown(report), encoding="utf-8")
    return path
