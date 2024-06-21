"""A small Jira Cloud REST API v3 client: issue search, field list and project name."""

from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable, Iterator, Sequence
from typing import Any

import httpx

from jira_report import jql
from jira_report.config import Settings

log = logging.getLogger(__name__)

PAGE_SIZE = 100
KEYS_PER_QUERY = 100
MAX_ATTEMPTS = 5
MAX_WAIT_SECONDS = 60.0
STORY_POINT_NAMES = ("story points", "story point estimate")
_RETRY_STATUS = {429, 502, 503, 504}


class JiraError(Exception):
    """Jira answered with an error, or could not be reached."""


class JiraClient:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._sleep = sleep
        self._http = httpx.Client(
            base_url=f"{settings.base_url}/rest/api/3",
            auth=(settings.email, settings.api_token),
            headers={"Accept": "application/json"},
            timeout=30.0,
            transport=transport,
        )

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> JiraClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                response = self._http.request(method, path, **kwargs)
            except httpx.TransportError as exc:
                if attempt == MAX_ATTEMPTS:
                    raise JiraError(f"cannot reach Jira: {exc}") from exc
                self._wait(attempt, None)
                continue
            if response.status_code in _RETRY_STATUS and attempt < MAX_ATTEMPTS:
                self._wait(attempt, response.headers.get("Retry-After"))
                continue
            if response.is_error:
                raise JiraError(_error_text(response))
            return response.json()
        raise JiraError("unreachable")  # pragma: no cover

    def _wait(self, attempt: int, retry_after: str | None) -> None:
        backoff = min(MAX_WAIT_SECONDS, 2.0**attempt) + random.uniform(0, 1)  # noqa: S311
        if retry_after and retry_after.isdigit():
            backoff = max(backoff, float(retry_after))
        seconds = min(backoff, MAX_WAIT_SECONDS)
        log.warning("Jira is busy, retry %d of %d in %.0f s", attempt, MAX_ATTEMPTS - 1, seconds)
        self._sleep(seconds)

    def search(self, query: str, fields: Sequence[str]) -> Iterator[dict[str, Any]]:
        """All issues that match `query`. Uses POST /search/jql and its nextPageToken paging."""
        token: str | None = None
        page = 0
        while True:
            page += 1
            body: dict[str, Any] = {"jql": query, "fields": list(fields), "maxResults": PAGE_SIZE}
            if token:
                body["nextPageToken"] = token
            data = self._request("POST", "/search/jql", json=body)
            issues = data.get("issues") or []
            log.info("page %d: %d issues", page, len(issues))
            yield from issues
            token = data.get("nextPageToken")
            if data.get("isLast", True) or not token or not issues:
                return

    def search_keys(self, keys: Sequence[str], fields: Sequence[str]) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        for i in range(0, len(keys), KEYS_PER_QUERY):
            found.extend(self.search(jql.keys_query(keys[i : i + KEYS_PER_QUERY]), fields))
        return found

    def story_points_field(self) -> str | None:
        """The id of the story points field of this site, found by its name."""
        fields = self._request("GET", "/field")
        by_name = {str(f.get("name", "")).strip().lower(): f.get("id") for f in fields}
        for name in STORY_POINT_NAMES:
            if by_name.get(name):
                return str(by_name[name])
        return None

    def project_name(self, key: str) -> str:
        data = self._request("GET", f"/project/{jql.check_project_key(key)}")
        return str(data.get("name") or key)


def _error_text(response: httpx.Response) -> str:
    text = f"Jira returned HTTP {response.status_code}"
    if response.status_code == 401:
        return text + ": check JIRA_EMAIL and JIRA_API_TOKEN"
    if response.status_code == 410:
        return text + ": this API is gone on this site"
    try:
        data = response.json()
    except ValueError:
        return text
    messages = list(data.get("errorMessages") or []) + list((data.get("errors") or {}).values())
    return f"{text}: {'; '.join(str(m) for m in messages)}" if messages else text
