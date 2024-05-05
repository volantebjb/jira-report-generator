"""Settings, periods, JQL, ADF text and the issue model."""

from __future__ import annotations

import pytest
from jira_report.config import ConfigError, Settings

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
