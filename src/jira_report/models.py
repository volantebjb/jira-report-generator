"""The issue fields the report needs, read from a Jira Cloud API v3 issue."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Any

from jira_report import adf

COMMENT_MAX_CHARS = 500

# Jira status categories, by their API key.
TODO = "To Do"
IN_PROGRESS = "In Progress"
DONE = "Done"
_CATEGORY = {"new": TODO, "indeterminate": IN_PROGRESS, "done": DONE}

FIELDS = (
    "summary",
    "status",
    "issuetype",
    "parent",
    "priority",
    "assignee",
    "reporter",
    "created",
    "updated",
    "duedate",
    "resolutiondate",
    "labels",
    "issuelinks",
    "comment",
)


@dataclass(frozen=True)
class Issue:
    key: str
    summary: str
    type: str
    hierarchy_level: int = 0
    status: str = ""
    status_category: str = TODO
    priority: str | None = None
    assignee: str | None = None
    reporter: str | None = None
    created: date | None = None
    updated: date | None = None
    due: date | None = None
    resolved: date | None = None
    labels: tuple[str, ...] = ()
    links: tuple[str, ...] = ()
    parent_key: str | None = None
    story_points: float | None = None
    last_comment: str | None = None
    # True when the issue is outside the query and was fetched only to show where a child belongs.
    context: bool = field(default=False, compare=False)

    @property
    def is_epic(self) -> bool:
        return self.hierarchy_level >= 1

    @property
    def is_done(self) -> bool:
        return self.status_category == DONE

    def as_context(self) -> Issue:
        return replace(self, context=True)


def key_order(key: str) -> tuple[str, int]:
    """Sort ABC-9 before ABC-10."""
    project, _, number = key.rpartition("-")
    return (project, int(number)) if number.isdigit() else (key, 0)


def parse_date(value: Any) -> date | None:
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    try:
        if len(text) == 10:
            return date.fromisoformat(text)
        # Jira sends "2015-12-10T09:30:00.000+0800"; Python wants "+08:00".
        text = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", text)
        return datetime.fromisoformat(text).date()
    except ValueError:
        return None


def _name(obj: Any, *keys: str) -> str | None:
    if not isinstance(obj, dict):
        return None
    for key in keys:
        if obj.get(key):
            return str(obj[key])
    return None


def _last_comment(comment_field: Any) -> str | None:
    if not isinstance(comment_field, dict):
        return None
    comments = comment_field.get("comments") or []
    if not comments:
        return None
    last = comments[-1]
    author = _name(last.get("author"), "displayName") or "unknown"
    when = parse_date(last.get("created"))
    body = adf.to_text(last.get("body"))
    if len(body) > COMMENT_MAX_CHARS:
        body = body[: COMMENT_MAX_CHARS - 1].rstrip() + "…"
    prefix = f"[{when.isoformat()}] " if when else ""
    return f"{prefix}{author}: {body}"


def _links(links: Any) -> tuple[str, ...]:
    keys: list[str] = []
    for link in links or []:
        for side in ("outwardIssue", "inwardIssue"):
            other = link.get(side) if isinstance(link, dict) else None
            if isinstance(other, dict) and other.get("key"):
                keys.append(str(other["key"]))
    return tuple(sorted(set(keys), key=key_order))


def _points(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def from_api(raw: dict[str, Any], story_points_field: str | None = None) -> Issue:
    fields = raw.get("fields") or {}
    issuetype = fields.get("issuetype") or {}
    status = fields.get("status") or {}
    category = (status.get("statusCategory") or {}).get("key", "new")
    parent = fields.get("parent") or {}
    level = issuetype.get("hierarchyLevel")
    if not isinstance(level, int):
        level = -1 if issuetype.get("subtask") else 1 if issuetype.get("name") == "Epic" else 0
    return Issue(
        key=str(raw["key"]),
        summary=str(fields.get("summary") or ""),
        type=str(issuetype.get("name") or "Issue"),
        hierarchy_level=level,
        status=str(status.get("name") or ""),
        status_category=_CATEGORY.get(category, TODO),
        priority=_name(fields.get("priority"), "name"),
        assignee=_name(fields.get("assignee"), "displayName", "emailAddress"),
        reporter=_name(fields.get("reporter"), "displayName", "emailAddress"),
        created=parse_date(fields.get("created")),
        updated=parse_date(fields.get("updated")),
        due=parse_date(fields.get("duedate")),
        resolved=parse_date(fields.get("resolutiondate")),
        labels=tuple(str(label) for label in fields.get("labels") or []),
        links=_links(fields.get("issuelinks")),
        parent_key=str(parent["key"]) if parent.get("key") else None,
        story_points=_points(fields.get(story_points_field)) if story_points_field else None,
        last_comment=_last_comment(fields.get("comment")),
    )
