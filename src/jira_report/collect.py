"""Fetch the issues of a report, plus the parents and epics that the tree needs."""

from __future__ import annotations

import logging
from typing import Any, Protocol

from jira_report.models import FIELDS, Issue, from_api

log = logging.getLogger(__name__)

MAX_PARENT_LEVELS = 5


class Source(Protocol):
    def search(self, query: str, fields: list[str]) -> Any: ...

    def search_keys(self, keys: list[str], fields: list[str]) -> list[dict[str, Any]]: ...


def collect(source: Source, query: str, story_points_field: str | None) -> list[Issue]:
    """Issues that match `query`, and their missing parents marked as context.

    Missing parents are fetched in batches, one level at a time (sub-task, then parent, then epic),
    so a report needs a few requests, not one per issue.
    """
    fields = list(FIELDS) + ([story_points_field] if story_points_field else [])
    issues = {
        issue.key: issue
        for issue in (from_api(raw, story_points_field) for raw in source.search(query, fields))
    }
    log.info("%d issues match the query", len(issues))

    for _ in range(MAX_PARENT_LEVELS):
        missing = sorted({i.parent_key for i in issues.values() if i.parent_key} - issues.keys())
        if not missing:
            break
        log.info("fetching %d parent issues for the tree", len(missing))
        found = [
            from_api(raw, story_points_field).as_context()
            for raw in source.search_keys(missing, fields)
        ]
        if not found:
            break
        issues.update({i.key: i for i in found if i.key not in issues})
    return list(issues.values())
