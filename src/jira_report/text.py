"""Write the report as CSV (for other tools)."""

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
