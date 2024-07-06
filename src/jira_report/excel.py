"""Write the report as a styled Excel workbook: one report sheet and one summary sheet."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.hyperlink import Hyperlink
from openpyxl.worksheet.worksheet import Worksheet

from jira_report.models import DONE, IN_PROGRESS, TODO, Issue
from jira_report.report import Report, Row

FONT = "Segoe UI"
DARK = "3A3838"
PURPLE = "6F30A0"
LIGHT_PURPLE = "EBD3FF"
CONTEXT_GRAY = "7F7F7F"
STATUS_COLORS = {
    TODO: ("BDD7EE", "1F4E78"),
    IN_PROGRESS: ("FFEB9C", "9C6500"),
    DONE: ("C6EFCE", "006100"),
}
GOOD = ("C6EFCE", "006100")
BAD = ("FFC7CE", "9C0006")

# (header, width). The last four columns are empty for the team lead to fill in.
COLUMNS = (
    ("Key", 13),
    ("Type", 11),
    ("Summary", 50),
    ("Status", 14),
    ("Priority", 10),
    ("Assignee", 18),
    ("Reporter", 18),
    ("Story Points", 8),
    ("Created", 11),
    ("Due", 11),
    ("Resolved", 11),
    ("Last Update", 45),
    ("Labels", 14),
    ("Links", 14),
    ("Risk / Issue", 28),
    ("Proactive Plan", 28),
    ("Reactive Plan", 28),
    ("Resolution / Action Taken", 28),
)
PLAN_COLUMNS = 4
WRAP_COLUMNS = {"Summary", "Last Update", "Risk / Issue", "Proactive Plan", "Reactive Plan"}

_thin = Side(style="thin", color="BFBFBF")
BORDER = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)


def _fill(color: str) -> PatternFill:
    return PatternFill(start_color=color, end_color=color, fill_type="solid")


def _font(
    color: str = "000000", *, bold: bool = False, italic: bool = False, size: int = 10
) -> Font:
    return Font(name=FONT, color=color, bold=bold, italic=italic, size=size)


def _header(ws: Worksheet, row: int, col: int, value: str, *, size: int = 10) -> None:
    cell = ws.cell(row=row, column=col, value=value)
    cell.fill = _fill(DARK)
    cell.font = _font("FFFFFF", bold=True, size=size)
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    cell.border = BORDER


def _value(ws: Worksheet, row: int, col: int, value: Any) -> None:
    cell = ws.cell(row=row, column=col, value=value)
    cell.font = _font()
    cell.alignment = Alignment(horizontal="center", vertical="center")
    cell.border = BORDER


def _badge(ws: Worksheet, row: int, col: int, value: Any, colors: tuple[str, str]) -> None:
    cell = ws.cell(row=row, column=col, value=value)
    cell.fill = _fill(colors[0])
    cell.font = _font(colors[1], bold=True)
    cell.alignment = Alignment(horizontal="center", vertical="center")
    cell.border = BORDER


def _link(ws: Worksheet, row: int, col: int, url: str) -> None:
    cell = ws.cell(row=row, column=col)
    cell.hyperlink = Hyperlink(ref=cell.coordinate, target=url)


def _row_values(issue: Issue) -> list[Any]:
    return [
        issue.key,
        issue.type,
        issue.summary,
        issue.status,
        issue.priority,
        issue.assignee,
        issue.reporter,
        issue.story_points,
        issue.created,
        issue.due,
        issue.resolved,
        issue.last_comment,
        ", ".join(issue.labels),
        ", ".join(issue.links),
        None,
        None,
        None,
        None,
    ]


def _write_section(ws: Worksheet, report: Report, start: int, title: str, rows: list[Row]) -> int:
    split = len(COLUMNS) - PLAN_COLUMNS
    ws.merge_cells(start_row=start, end_row=start, start_column=1, end_column=split)
    _header(ws, start, 1, f"{title} ({len(rows)})", size=14)
    ws.merge_cells(start_row=start, end_row=start, start_column=split + 1, end_column=len(COLUMNS))
    _header(ws, start, split + 1, "Risks", size=14)
    for col, (name, _) in enumerate(COLUMNS, 1):
        _header(ws, start + 1, col, name)

    for offset, row in enumerate(rows):
        r = start + 2 + offset
        issue = row.issue
        fill: PatternFill | None = None
        font = _font()
        if issue.context:
            font = _font(CONTEXT_GRAY, italic=True)
        elif issue.is_epic:
            fill, font = _fill(PURPLE), _font("FFFFFF", bold=True)
        elif row.has_children:
            fill, font = _fill(LIGHT_PURPLE), _font(bold=True)

        for col, value in enumerate(_row_values(issue), 1):
            name = COLUMNS[col - 1][0]
            cell = ws.cell(row=r, column=col, value=value)
            cell.border = BORDER
            cell.font = font
            if fill is not None:
                cell.fill = fill
            if isinstance(value, date):
                cell.number_format = "yyyy-mm-dd"
            wrap = name in WRAP_COLUMNS
            cell.alignment = Alignment(
                horizontal="left" if wrap or name == "Labels" else "center",
                vertical="top" if wrap else "center",
                wrap_text=wrap,
                indent=row.depth * 2 if name == "Summary" else 0,
            )
        key_cell = ws.cell(row=r, column=1)
        url = report.browse_url(issue.key)
        if url:
            _link(ws, r, 1, url)
            if fill is None and not issue.context:
                key_cell.font = _font("0563C1")
        colors = STATUS_COLORS.get(issue.status_category)
        if colors and not issue.context:
            status_cell = ws.cell(row=r, column=4)
            status_cell.fill = _fill(colors[0])
            status_cell.font = _font(colors[1], bold=True)
    return start + 2 + len(rows) + 1


def _report_sheet(ws: Worksheet, report: Report) -> None:
    ws.title = report.period.label[:31]
    _header(ws, 1, 1, "Project")
    ws.merge_cells("B1:C1")
    _value(ws, 1, 2, report.title)
    _header(ws, 2, 1, "Period")
    ws.merge_cells("B2:C2")
    _value(ws, 2, 2, report.period.text)
    _header(ws, 3, 1, "Generated")
    ws.merge_cells("B3:C3")
    _value(ws, 3, 2, report.generated.strftime("%Y-%m-%d %H:%M"))

    s = report.summary
    _header(ws, 1, 5, "Done on time")
    on_time = f"{s.done_on_time} of {s.done_with_due}" if s.done_with_due else "no due dates"
    good = s.done_on_time == s.done_with_due
    _badge(ws, 2, 5, on_time, GOOD if good else BAD)
    _header(ws, 1, 6, "Overdue open")
    _badge(ws, 2, 6, len(s.overdue_open), BAD if s.overdue_open else GOOD)

    for col, (_, width) in enumerate(COLUMNS, 1):
        ws.column_dimensions[get_column_letter(col)].width = width

    row = 5
    row = _write_section(ws, report, row, "Major issues", report.major)
    _write_section(ws, report, row, "Minor issues", report.minor)
    ws.freeze_panes = "B5"


def _summary_sheet(ws: Worksheet, report: Report) -> None:
    s = report.summary
    for col, width in enumerate((26, 10, 10, 14, 50), 1):
        ws.column_dimensions[get_column_letter(col)].width = width

    _header(ws, 1, 1, "Status")
    _header(ws, 1, 2, "Issues")
    for i, (status, count) in enumerate(s.by_status.items(), 2):
        _badge(ws, i, 1, status, STATUS_COLORS.get(status, GOOD))
        _value(ws, i, 2, count)

    row = len(s.by_status) + 3
    for col, name in enumerate(("Assignee", "Issues", "Done", "Done points"), 1):
        _header(ws, row, col, name)
    for person in s.by_person:
        row += 1
        for col, value in enumerate(
            (person.name, person.issues, person.done, person.done_points), 1
        ):
            _value(ws, row, col, value)

    row += 2
    for col, name in enumerate(("Overdue open issue", "Due", "Status", "Assignee", "Summary"), 1):
        _header(ws, row, col, name)
    for issue in s.overdue_open:
        row += 1
        values = (issue.key, issue.due, issue.status, issue.assignee, issue.summary)
        for col, value in enumerate(values, 1):
            _value(ws, row, col, value)
        if issue.due:
            ws.cell(row=row, column=2).number_format = "yyyy-mm-dd"
        url = report.browse_url(issue.key)
        if url:
            _link(ws, row, 1, url)


def write_xlsx(report: Report, path: Path) -> Path:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    _report_sheet(ws, report)
    _summary_sheet(wb.create_sheet("Summary"), report)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path
