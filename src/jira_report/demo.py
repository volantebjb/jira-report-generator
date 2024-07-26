"""Made-up issues in the Jira API v3 shape. `jira-report --demo` uses them to show a report offline."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

DEMO_PROJECT = "DEMO"
DEMO_TITLE = "Demo Project"
STORY_POINTS_FIELD = "customfield_10016"

_TYPES = {
    "Epic": 1,
    "Story": 0,
    "Task": 0,
    "Bug": 0,
    "Sub-task": -1,
}
_STATUS = {
    "To Do": "new",
    "In Progress": "indeterminate",
    "In Review": "indeterminate",
    "Done": "done",
}


def _adf(text: str) -> dict[str, Any]:
    return {
        "type": "doc",
        "version": 1,
        "content": [{"type": "paragraph", "content": [{"type": "text", "text": text}]}],
    }


def api_issue(
    key: str,
    summary: str,
    *,
    type_: str = "Task",
    status: str = "To Do",
    parent: str | None = None,
    assignee: str | None = None,
    points: float | None = None,
    created: date | None = None,
    due: date | None = None,
    resolved: date | None = None,
    labels: list[str] | None = None,
    comment: str | None = None,
    links: list[str] | None = None,
) -> dict[str, Any]:
    """One issue as /rest/api/3/search/jql returns it, with only the fields the report reads."""
    created = created or date(2015, 12, 1)
    fields: dict[str, Any] = {
        "summary": summary,
        "issuetype": {"name": type_, "hierarchyLevel": _TYPES.get(type_, 0)},
        "status": {"name": status, "statusCategory": {"key": _STATUS.get(status, "new")}},
        "priority": {"name": "Medium"},
        "assignee": {"displayName": assignee} if assignee else None,
        "reporter": {"displayName": "Team Lead"},
        "created": f"{created.isoformat()}T09:00:00.000+0800",
        "updated": f"{created.isoformat()}T10:00:00.000+0800",
        "duedate": due.isoformat() if due else None,
        "resolutiondate": f"{resolved.isoformat()}T17:00:00.000+0800" if resolved else None,
        "labels": labels or [],
        "issuelinks": [
            {"type": {"name": "Relates"}, "outwardIssue": {"key": k}} for k in links or []
        ],
        "comment": {"comments": []},
        STORY_POINTS_FIELD: points,
    }
    if parent:
        fields["parent"] = {"key": parent}
    if comment:
        fields["comment"]["comments"].append(
            {
                "author": {"displayName": assignee or "Team Lead"},
                "created": f"{created.isoformat()}T15:00:00.000+0800",
                "body": _adf(comment),
            }
        )
    return {"id": key.split("-")[1], "key": key, "fields": fields}


def sample(week_start: date) -> list[dict[str, Any]]:
    """A week of work for a small team. DEMO-1 is an epic from an earlier month."""
    d = week_start

    def day(n: int) -> date:
        return d + timedelta(days=n)

    return [
        api_issue(
            "DEMO-2",
            "Move build logs to object storage",
            type_="Story",
            status="In Progress",
            parent="DEMO-1",
            assignee="Alex Cruz",
            points=5,
            created=day(-10),
            due=day(4),
            comment="Bucket ready. Lifecycle rule next.",
        ),
        api_issue(
            "DEMO-3",
            "Create bucket with lifecycle rule",
            type_="Sub-task",
            status="Done",
            parent="DEMO-2",
            assignee="Alex Cruz",
            points=2,
            created=day(-9),
            due=day(1),
            resolved=day(1),
        ),
        api_issue(
            "DEMO-4",
            "Switch log shipper output",
            type_="Sub-task",
            status="To Do",
            parent="DEMO-2",
            assignee="Alex Cruz",
            points=3,
            created=day(-9),
            due=day(5),
        ),
        api_issue(
            "DEMO-5",
            "Dashboard for log volume",
            type_="Story",
            status="Done",
            parent="DEMO-1",
            assignee="Bea Santos",
            points=3,
            created=day(-5),
            due=day(2),
            resolved=day(3),
            comment="Done. Link added to the runbook.",
        ),
        api_issue(
            "DEMO-6",
            "Rotate expiring TLS certificate",
            type_="Task",
            status="Done",
            assignee="Bea Santos",
            points=1,
            created=day(0),
            due=day(2),
            resolved=day(1),
            labels=["Major"],
        ),
        api_issue(
            "DEMO-7",
            "Alert fires twice for one disk",
            type_="Bug",
            status="In Review",
            assignee="Chen Reyes",
            points=2,
            created=day(1),
            due=day(-1),
            comment="Fix in review: dedupe by host.",
            links=["DEMO-8"],
        ),
        api_issue(
            "DEMO-8",
            "Clean up old alert rules",
            type_="Task",
            status="To Do",
            assignee="Chen Reyes",
            created=day(2),
        ),
        api_issue(
            "DEMO-9",
            "Update on-call handbook",
            type_="Task",
            status="Done",
            assignee="Alex Cruz",
            points=1,
            created=day(0),
            resolved=day(4),
        ),
    ]


def sample_parents() -> list[dict[str, Any]]:
    """The epic of the sample. It is not in the week, so the report fetches it as context."""
    return [
        api_issue(
            "DEMO-1",
            "Cut logging cost by half",
            type_="Epic",
            status="In Progress",
            assignee="Alex Cruz",
            created=date(2015, 10, 1),
        ),
    ]
