"""Settings, periods, JQL, ADF text and the issue model."""

from __future__ import annotations

from datetime import date

import pytest

from jira_report import adf, jql, periods
from jira_report.config import ConfigError, Settings
from jira_report.models import DONE, IN_PROGRESS, TODO, from_api, key_order, parse_date
from jira_report.periods import Period, PeriodKind

from .conftest import load

GOOD_ENV = {
    "JIRA_BASE_URL": "https://example.atlassian.net/",
    "JIRA_EMAIL": "bot@example.com",
    "JIRA_API_TOKEN": "t",
}


def test_settings_defaults() -> None:
    s = Settings.from_env(GOOD_ENV)
    assert s.base_url == "https://example.atlassian.net"
    assert (s.major_label, s.week_start, s.output_dir, s.story_points_field) == (
        "Major",
        0,
        "reports",
        None,
    )


def test_settings_overrides() -> None:
    env = GOOD_ENV | {
        "JIRA_STORY_POINTS_FIELD": "customfield_1",
        "JIRA_REPORT_MAJOR_LABEL": "Big",
        "JIRA_REPORT_WEEK_START": "Saturday",
        "JIRA_REPORT_OUTPUT_DIR": "out",
    }
    s = Settings.from_env(env)
    assert (s.story_points_field, s.major_label, s.week_start, s.output_dir) == (
        "customfield_1",
        "Big",
        5,
        "out",
    )


def test_settings_missing_auth() -> None:
    with pytest.raises(ConfigError, match="JIRA_EMAIL, JIRA_API_TOKEN"):
        Settings.from_env({"JIRA_BASE_URL": "https://x.atlassian.net"})


def test_settings_auth_not_needed() -> None:
    assert Settings.from_env({}, need_auth=False).base_url == ""


def test_settings_needs_https() -> None:
    with pytest.raises(ConfigError, match="https"):
        Settings.from_env(GOOD_ENV | {"JIRA_BASE_URL": "http://jira.local"})


def test_settings_bad_week_start() -> None:
    with pytest.raises(ConfigError, match="WEEK_START"):
        Settings.from_env(GOOD_ENV | {"JIRA_REPORT_WEEK_START": "funday"})


def test_week_monday_start() -> None:
    p = periods.week(date(2015, 12, 16))
    assert (p.start, p.end, p.label) == (date(2015, 12, 14), date(2015, 12, 20), "2015-W51")


def test_week_saturday_start() -> None:
    p = periods.week(date(2015, 12, 16), week_start=5)
    assert (p.start, p.end) == (date(2015, 12, 12), date(2015, 12, 18))


def test_month_and_day() -> None:
    m = periods.month(date(2015, 12, 16))
    assert (m.start, m.end, m.label, m.text) == (
        date(2015, 12, 1),
        date(2015, 12, 31),
        "2015-12",
        "2015-12-01 to 2015-12-31",
    )
    d = periods.day(date(2015, 2, 3))
    assert (d.label, d.text) == ("2015-02-03", "2015-02-03")


def test_range_label_and_bad_order() -> None:
    r = periods.date_range(date(2015, 1, 1), date(2015, 1, 10))
    assert r.label == "2015-01-01_2015-01-10"
    with pytest.raises(ValueError, match="before start"):
        Period(PeriodKind.RANGE, date(2015, 1, 2), date(2015, 1, 1))


@pytest.mark.parametrize(
    ("period", "expected"),
    [
        (periods.day(date(2015, 3, 1)), (date(2015, 2, 28), date(2015, 2, 28))),
        (periods.week(date(2015, 1, 1)), (date(2014, 12, 22), date(2014, 12, 28))),
        (periods.month(date(2015, 1, 15)), (date(2014, 12, 1), date(2014, 12, 31))),
        (
            periods.date_range(date(2015, 1, 11), date(2015, 1, 20)),
            (date(2015, 1, 1), date(2015, 1, 10)),
        ),
    ],
)
def test_previous(period: Period, expected: tuple[date, date]) -> None:
    prev = periods.previous(period)
    assert (prev.start, prev.end) == expected
    assert prev.kind == period.kind


def test_jql_activity_window() -> None:
    q = jql.build("OPS", periods.week(date(2015, 12, 16)))
    assert q.startswith('project = "OPS" AND ((created >= "2015-12-14" AND created < "2015-12-21")')
    assert 'OR (updated >= "2015-12-14" AND updated < "2015-12-21" AND resolution IS EMPTY))' in q
    assert q.endswith(" ORDER BY key ASC")


def test_jql_resolved_only_and_people() -> None:
    q = jql.build(
        "OPS",
        periods.day(date(2015, 12, 16)),
        assignees=["a@example.com", 'x" OR 1=1'],
        reporters=["r@example.com"],
        resolved_only=True,
    )
    assert '(resolved >= "2015-12-16" AND resolved < "2015-12-17")' in q
    assert 'assignee in ("a@example.com", "x\\" OR 1=1")' in q
    assert 'OR reporter in ("r@example.com"))' in q
    assert "created" not in q


@pytest.mark.parametrize("key", ["ops", "OPS-1", "1OPS", "OPS; DROP", ""])
def test_jql_rejects_bad_project_key(key: str) -> None:
    with pytest.raises(ValueError, match="project key"):
        jql.check_project_key(key)


def test_quote_escapes_backslash() -> None:
    assert jql.quote("a\\b") == '"a\\\\b"'


def test_adf_rich_document() -> None:
    doc = {
        "type": "doc",
        "content": [
            {"type": "heading", "content": [{"type": "text", "text": "Plan"}]},
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": "Ping "},
                    {"type": "mention", "attrs": {"text": "@Ana"}},
                    {"type": "hardBreak"},
                    {"type": "emoji", "attrs": {"shortName": ":ok:"}},
                    {"type": "text", "text": " see "},
                    {"type": "inlineCard", "attrs": {"url": "https://example.com"}},
                    {"type": "status", "attrs": {"text": "DONE"}},
                    {"type": "date", "attrs": {"timestamp": "1700000000000"}},
                ],
            },
            {
                "type": "table",
                "content": [
                    {
                        "type": "tableRow",
                        "content": [
                            {"type": "tableHeader", "content": [{"type": "text", "text": "a"}]},
                            {"type": "tableCell", "content": [{"type": "text", "text": "b"}]},
                        ],
                    }
                ],
            },
            "not a node",
        ],
    }
    assert adf.to_text(doc) == (
        "Plan\nPing @Ana\n:ok: see https://example.com[DONE]1700000000000\na | b |"
    )


def test_adf_plain_and_empty() -> None:
    assert adf.to_text(None) == ""
    assert adf.to_text("  plain v2 text ") == "plain v2 text"


def test_from_api_full_issue() -> None:
    raw = load("search_page1.json")["issues"][0]
    issue = from_api(raw, "customfield_10016")
    assert issue.key == "OPS-12"
    assert (issue.type, issue.status, issue.status_category) == ("Story", "In Review", IN_PROGRESS)
    assert (issue.assignee, issue.reporter, issue.priority) == ("Sam Lee", "Kim Park", "High")
    assert issue.parent_key == "OPS-3"
    assert issue.created == date(2015, 12, 8)
    assert issue.due == date(2015, 12, 10)
    assert issue.resolved is None
    assert issue.labels == ("Major", "k8s")
    assert issue.links == ("OPS-9", "OPS-14")
    assert issue.story_points == 5.0
    assert issue.last_comment == (
        "[2015-12-11] Sam Lee: Canary is green. @Kim Park please review.\n"
        "- staging done\n- prod on Monday"
    )
    assert not issue.is_epic and not issue.is_done


def test_from_api_sparse_issue() -> None:
    issue = from_api({"key": "X-1", "fields": {}})
    assert (issue.summary, issue.type, issue.status_category) == ("", "Issue", TODO)
    assert issue.assignee is None and issue.last_comment is None and issue.story_points is None


def test_from_api_without_hierarchy_level() -> None:
    epic = from_api({"key": "X-1", "fields": {"issuetype": {"name": "Epic"}}})
    sub = from_api({"key": "X-2", "fields": {"issuetype": {"name": "Sub-task", "subtask": True}}})
    assert epic.is_epic and sub.hierarchy_level == -1


def test_from_api_done_and_odd_values() -> None:
    raw = {
        "key": "X-3",
        "fields": {
            "status": {"name": "Closed", "statusCategory": {"key": "done"}},
            "customfield_1": True,
            "assignee": {"emailAddress": "a@example.com"},
            "comment": {"comments": [{"body": {"type": "doc", "content": []}}]},
            "issuelinks": [{"type": {}}, "junk"],
        },
    }
    issue = from_api(raw, "customfield_1")
    assert issue.status_category == DONE and issue.is_done
    assert issue.story_points is None
    assert issue.assignee == "a@example.com"
    assert issue.last_comment == "unknown: "
    assert issue.links == ()


def test_long_comment_is_cut() -> None:
    body = {
        "type": "doc",
        "content": [{"type": "paragraph", "content": [{"type": "text", "text": "x" * 900}]}],
    }
    raw = {
        "key": "X-4",
        "fields": {"comment": {"comments": [{"author": {"displayName": "A"}, "body": body}]}},
    }
    text = from_api(raw).last_comment
    assert text is not None and len(text) == len("A: ") + 500 and text.endswith("…")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2015-12-10", date(2015, 12, 10)),
        ("2015-12-10T23:30:00.000+0800", date(2015, 12, 10)),
        ("2015-12-10T01:00:00.000-0500", date(2015, 12, 10)),
        ("garbage", None),
        ("", None),
        (None, None),
        (5, None),
    ],
)
def test_parse_date(value: object, expected: date | None) -> None:
    assert parse_date(value) == expected


def test_key_order() -> None:
    keys = ["OPS-10", "OPS-9", "ABC-2", "weird"]
    assert sorted(keys, key=key_order) == ["ABC-2", "OPS-9", "OPS-10", "weird"]
