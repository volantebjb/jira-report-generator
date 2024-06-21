"""Build the JQL query for a report. Every user value is quoted, so it cannot change the query."""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import timedelta

from jira_report.periods import Period

_PROJECT_KEY = re.compile(r"^[A-Z][A-Z0-9_]{0,254}$")


def quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _in_list(field: str, values: Sequence[str]) -> str:
    return f"{field} in ({', '.join(quote(v) for v in values)})"


def check_project_key(key: str) -> str:
    if not _PROJECT_KEY.match(key):
        raise ValueError(f"not a Jira project key: {key!r} (use upper case, for example ABC)")
    return key


def build(
    project: str,
    period: Period,
    *,
    assignees: Sequence[str] = (),
    reporters: Sequence[str] = (),
    resolved_only: bool = False,
) -> str:
    """Issues of `project` with activity in `period`.

    Activity means: created in the period, resolved in the period, or updated in the period while
    still open. An issue resolved before the period and only edited later is left out.
    With `resolved_only`, only issues resolved in the period are kept.
    """
    start = quote(period.start.isoformat())
    end = quote((period.end + timedelta(days=1)).isoformat())

    def between(field: str) -> str:
        return f"{field} >= {start} AND {field} < {end}"

    if resolved_only:
        when = f"({between('resolved')})"
    else:
        when = (
            f"(({between('created')}) OR ({between('resolved')})"
            f" OR ({between('updated')} AND resolution IS EMPTY))"
        )

    parts = [f"project = {quote(check_project_key(project))}", when]
    people = []
    if assignees:
        people.append(_in_list("assignee", assignees))
    if reporters:
        people.append(_in_list("reporter", reporters))
    if people:
        parts.append(f"({' OR '.join(people)})")
    return " AND ".join(parts) + " ORDER BY key ASC"


def keys_query(keys: Sequence[str]) -> str:
    return f"{_in_list('key', keys)} ORDER BY key ASC"
