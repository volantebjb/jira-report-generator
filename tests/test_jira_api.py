from __future__ import annotations

import base64
import json
from collections.abc import Callable

import httpx
import pytest

from jira_report.collect import collect
from jira_report.config import Settings
from jira_report.jira_api import JiraClient, JiraError
from jira_report.models import FIELDS

from .conftest import FakeJira, load


def client(fake: FakeJira, settings: Settings, sleep: Callable[[float], None]) -> JiraClient:
    return JiraClient(settings, transport=fake.transport, sleep=sleep)


def test_search_follows_next_page_token(
    fake_jira: FakeJira, settings: Settings, record_sleep: Callable[[float], None]
) -> None:
    with client(fake_jira, settings, record_sleep) as c:
        keys = [raw["key"] for raw in c.search("project = OPS", ["summary"])]
    assert keys == ["OPS-12", "OPS-13", "OPS-20"]
    assert [b.get("nextPageToken") for b in fake_jira.bodies] == [None, "token-page-2"]
    assert fake_jira.bodies[0]["fields"] == ["summary"]
    assert fake_jira.bodies[0]["maxResults"] == 100


def test_search_sends_basic_auth_to_v3(
    fake_jira: FakeJira, settings: Settings, record_sleep: Callable[[float], None]
) -> None:
    with client(fake_jira, settings, record_sleep) as c:
        list(c.search("project = OPS", ["summary"]))
    request = fake_jira.requests[0]
    assert str(request.url) == "https://example.atlassian.net/rest/api/3/search/jql"
    assert request.method == "POST"
    token = base64.b64encode(b"bot@example.com:test-token").decode()
    assert request.headers["Authorization"] == f"Basic {token}"


def test_search_stops_on_empty_page(
    settings: Settings, record_sleep: Callable[[float], None]
) -> None:
    fake = FakeJira(queued=[httpx.Response(200, json={"issues": [], "nextPageToken": "x"})])
    with client(fake, settings, record_sleep) as c:
        assert list(c.search("project = OPS", ["summary"])) == []
    assert len(fake.requests) == 1


def test_retries_after_429_with_retry_after(
    settings: Settings, sleeps: list[float], record_sleep: Callable[[float], None]
) -> None:
    fake = FakeJira(queued=[httpx.Response(429, headers={"Retry-After": "7"})])
    with client(fake, settings, record_sleep) as c:
        assert c.story_points_field() == "customfield_10016"
    assert len(fake.requests) == 2
    assert sleeps and 7 <= sleeps[0] <= 60


def test_retries_network_errors_then_gives_up(
    settings: Settings, sleeps: list[float], record_sleep: Callable[[float], None]
) -> None:
    def broken(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    c = JiraClient(settings, transport=httpx.MockTransport(broken), sleep=record_sleep)
    with pytest.raises(JiraError, match="cannot reach Jira"):
        c.project_name("OPS")
    assert len(sleeps) == 4


def test_gives_up_after_many_503(
    settings: Settings, sleeps: list[float], record_sleep: Callable[[float], None]
) -> None:
    fake = FakeJira(queued=[httpx.Response(503) for _ in range(5)])
    with client(fake, settings, record_sleep) as c, pytest.raises(JiraError, match="HTTP 503"):
        c.project_name("OPS")
    assert len(sleeps) == 4


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(401, text="Unauthorized"), "check JIRA_EMAIL and JIRA_API_TOKEN"),
        (httpx.Response(410), "this API is gone"),
        (httpx.Response(400, json=load("error_400.json")), "reserved JQL character"),
        (httpx.Response(400, json={"errors": {"jql": "bad field"}}), "bad field"),
        (httpx.Response(500, text="<html>oops</html>"), r"^Jira returned HTTP 500$"),
        (httpx.Response(404, json={}), r"^Jira returned HTTP 404$"),
    ],
)
def test_error_messages(
    settings: Settings,
    record_sleep: Callable[[float], None],
    response: httpx.Response,
    message: str,
) -> None:
    fake = FakeJira(queued=[response])
    with client(fake, settings, record_sleep) as c, pytest.raises(JiraError, match=message):
        list(c.search("project = OPS", ["summary"]))


def test_story_points_field_by_name(
    fake_jira: FakeJira, settings: Settings, record_sleep: Callable[[float], None]
) -> None:
    with client(fake_jira, settings, record_sleep) as c:
        assert c.story_points_field() == "customfield_10016"


def test_story_points_field_missing(
    settings: Settings, record_sleep: Callable[[float], None]
) -> None:
    fake = FakeJira(queued=[httpx.Response(200, json=[{"id": "summary", "name": "Summary"}])])
    with client(fake, settings, record_sleep) as c:
        assert c.story_points_field() is None


def test_project_name(
    fake_jira: FakeJira, settings: Settings, record_sleep: Callable[[float], None]
) -> None:
    with client(fake_jira, settings, record_sleep) as c:
        assert c.project_name("OPS") == "Platform Operations"
    assert fake_jira.requests[0].url.path == "/rest/api/3/project/OPS"


def test_search_keys_in_chunks(settings: Settings, record_sleep: Callable[[float], None]) -> None:
    fake = FakeJira()
    keys = [f"OPS-{n}" for n in range(1, 151)]
    with client(fake, settings, record_sleep) as c:
        c.search_keys(keys, ["summary"])
    assert len(fake.bodies) == 2
    assert fake.bodies[0]["jql"].count('"OPS-') == 100
    assert fake.bodies[1]["jql"].count('"OPS-') == 50


def test_collect_adds_missing_parents_as_context(
    fake_jira: FakeJira, settings: Settings, record_sleep: Callable[[float], None]
) -> None:
    with client(fake_jira, settings, record_sleep) as c:
        issues = {i.key: i for i in collect(c, "project = OPS", "customfield_10016")}
    assert sorted(issues) == ["OPS-12", "OPS-13", "OPS-20", "OPS-3"]
    assert issues["OPS-3"].context and issues["OPS-3"].is_epic
    assert not issues["OPS-12"].context
    assert issues["OPS-12"].story_points == 5.0
    parent_query = fake_jira.bodies[-1]
    assert parent_query["jql"] == 'key in ("OPS-3") ORDER BY key ASC'
    assert parent_query["fields"] == [*FIELDS, "customfield_10016"]


def test_collect_stops_when_parent_cannot_be_read(
    settings: Settings, record_sleep: Callable[[float], None]
) -> None:
    fake = FakeJira()
    original = fake.handler

    def no_parents(request: httpx.Request) -> httpx.Response:
        if b"key in" in request.content:
            fake.requests.append(request)
            return httpx.Response(200, json={"issues": [], "isLast": True})
        return original(request)

    c = JiraClient(settings, transport=httpx.MockTransport(no_parents), sleep=record_sleep)
    issues = collect(c, "project = OPS", None)
    assert {i.key for i in issues} == {"OPS-12", "OPS-13", "OPS-20"}
    assert all(i.story_points is None for i in issues)
    assert json.loads(fake.requests[-1].content)["jql"].startswith("key in")
