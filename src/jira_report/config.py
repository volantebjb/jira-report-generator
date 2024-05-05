"""Settings from environment variables. Secrets never come from the command line."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


class ConfigError(Exception):
    """A setting is missing or has a bad value."""


@dataclass(frozen=True)
class Settings:
    base_url: str
    email: str
    api_token: str
    story_points_field: str | None = None
    major_label: str = "Major"
    week_start: int = 0
    output_dir: str = "reports"

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None, *, need_auth: bool = True) -> Settings:
        env = os.environ if env is None else env
        base_url = env.get("JIRA_BASE_URL", "").strip().rstrip("/")
        email = env.get("JIRA_EMAIL", "").strip()
        token = env.get("JIRA_API_TOKEN", "").strip()
        if need_auth:
            missing = [
                name
                for name, value in (
                    ("JIRA_BASE_URL", base_url),
                    ("JIRA_EMAIL", email),
                    ("JIRA_API_TOKEN", token),
                )
                if not value
            ]
            if missing:
                raise ConfigError(f"missing env vars: {', '.join(missing)}")
            if not re.match(r"^https://[^/\s]+", base_url):
                raise ConfigError("JIRA_BASE_URL must start with https://")

        week_start_name = env.get("JIRA_REPORT_WEEK_START", "monday").strip().lower()
        if week_start_name not in WEEKDAYS:
            raise ConfigError(f"JIRA_REPORT_WEEK_START must be one of: {', '.join(WEEKDAYS)}")

        return cls(
            base_url=base_url,
            email=email,
            api_token=token,
            story_points_field=env.get("JIRA_STORY_POINTS_FIELD", "").strip() or None,
            major_label=env.get("JIRA_REPORT_MAJOR_LABEL", "").strip() or "Major",
            week_start=WEEKDAYS.index(week_start_name),
            output_dir=env.get("JIRA_REPORT_OUTPUT_DIR", "").strip() or "reports",
        )
