"""A fake Jira Cloud built on httpx.MockTransport. It serves the recorded responses in fixtures/."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import pytest

from jira_report.config import Settings

FIXTURES = Path(__file__).parent / "fixtures"
BASE_URL = "https://example.atlassian.net"


def load(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@dataclass
class FakeJira:
    """Answers the endpoints the client uses and records every request it gets."""

    requests: list[httpx.Request] = field(default_factory=list)
    bodies: list[dict[str, Any]] = field(default_factory=list)
    # Responses to send first, before the normal answers (for retry and error tests).
    queued: list[httpx.Response] = field(default_factory=list)

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.queued:
            return self.queued.pop(0)
        path = request.url.path
        if path == "/rest/api/3/search/jql":
            body = json.loads(request.content)
            self.bodies.append(body)
            if body["jql"].startswith("key in"):
                return httpx.Response(200, json=load("parents.json"))
            page = "search_page2.json" if body.get("nextPageToken") else "search_page1.json"
            return httpx.Response(200, json=load(page))
        if path == "/rest/api/3/field":
            return httpx.Response(200, json=load("fields.json"))
        if path.startswith("/rest/api/3/project/"):
            return httpx.Response(200, json=load("project.json"))
        return httpx.Response(404, json={"errorMessages": [f"no route {path}"]})

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)


@pytest.fixture
def fake_jira() -> FakeJira:
    return FakeJira()


@pytest.fixture
def settings() -> Settings:
    return Settings.from_env(
        {"JIRA_BASE_URL": BASE_URL, "JIRA_EMAIL": "bot@example.com", "JIRA_API_TOKEN": "test-token"}
    )


@pytest.fixture
def sleeps() -> list[float]:
    return []


@pytest.fixture
def record_sleep(sleeps: list[float]) -> Callable[[float], None]:
    return sleeps.append
