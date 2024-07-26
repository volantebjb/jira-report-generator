"""Command line: pick the period, fetch the issues, write the report files."""

from __future__ import annotations

import argparse
import logging
import re
import sys
from collections.abc import Callable, Iterator, Sequence
from datetime import date
from pathlib import Path
from typing import Any

from jira_report import __version__, demo, jql, periods
from jira_report.collect import collect
from jira_report.config import ConfigError, Settings
from jira_report.excel import write_xlsx
from jira_report.jira_api import JiraClient, JiraError
from jira_report.periods import Period
from jira_report.report import Report, build_report
from jira_report.text import write_csv, write_markdown

log = logging.getLogger("jira_report")

FORMATS: dict[str, tuple[str, Callable[[Report, Path], Path]]] = {
    "xlsx": (".xlsx", write_xlsx),
    "csv": (".csv", write_csv),
    "md": (".md", write_markdown),
}


def _date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"not a date (use YYYY-MM-DD): {value}") from exc


def _formats(value: str) -> list[str]:
    names = [v.strip().lower() for v in value.split(",") if v.strip()]
    bad = [n for n in names if n not in FORMATS]
    if bad or not names:
        raise argparse.ArgumentTypeError(f"formats are {', '.join(FORMATS)}; got {value!r}")
    return names


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="jira-report",
        description="Build a Jira Cloud issue report for a day, week, month or date range.",
        epilog="Login comes from env vars: JIRA_BASE_URL, JIRA_EMAIL, JIRA_API_TOKEN. See README.",
    )
    p.add_argument("--project", "-p", help="Jira project key, for example OPS")
    p.add_argument(
        "--period",
        choices=["day", "week", "month"],
        default="week",
        help="report period (default: week)",
    )
    p.add_argument(
        "--date",
        type=_date,
        help="any day inside the period, YYYY-MM-DD (default: today)",
    )
    p.add_argument(
        "--previous",
        action="store_true",
        help="use the period before the one that holds --date (for example last week)",
    )
    p.add_argument("--start", type=_date, help="custom range start, YYYY-MM-DD (needs --end)")
    p.add_argument("--end", type=_date, help="custom range end, YYYY-MM-DD, included")
    p.add_argument(
        "--assignee",
        action="append",
        default=[],
        help="only issues of this assignee (account ID or email); repeat for more",
    )
    p.add_argument(
        "--reporter",
        action="append",
        default=[],
        help="also issues reported by this person (account ID or email); repeat for more",
    )
    p.add_argument(
        "--resolved-only",
        action="store_true",
        help="only issues resolved in the period (for a monthly 'what we finished' report)",
    )
    p.add_argument("--jql", help="use this JQL instead of building one (the period is the label)")
    p.add_argument("--title", help="report title (default: the Jira project name)")
    p.add_argument(
        "--format",
        type=_formats,
        default=["xlsx"],
        help="comma-separated: xlsx, csv, md (default: xlsx)",
    )
    p.add_argument("--output-dir", "-o", type=Path, help="folder for the files (default: reports)")
    p.add_argument("--print-jql", action="store_true", help="print the JQL and stop")
    p.add_argument("--demo", action="store_true", help="build a report from made-up data, offline")
    p.add_argument("--verbose", "-v", action="store_true", help="show progress")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = p.parse_args(argv)

    if (args.start is None) != (args.end is None):
        p.error("--start and --end go together")
    if not args.demo and not args.project and not args.jql:
        p.error("give --project (or --jql, or --demo)")
    if args.project:
        try:
            jql.check_project_key(args.project)
        except ValueError as exc:
            p.error(str(exc))
    return args


def pick_period(args: argparse.Namespace, week_start: int, today: date) -> Period:
    if args.start and args.end:
        if args.end < args.start:
            raise ConfigError("--end is before --start")
        return periods.date_range(args.start, args.end)
    on = args.date or today
    match args.period:
        case "day":
            period = periods.day(on)
        case "month":
            period = periods.month(on)
        case _:
            period = periods.week(on, week_start)
    return periods.previous(period, week_start) if args.previous else period


def file_stem(title: str, period: Period) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", title).strip("-.") or "report"
    return f"{safe}_{period.label}"


class _DemoSource:
    def __init__(self, period: Period) -> None:
        self._issues = demo.sample(period.start)
        self._parents = demo.sample_parents()

    def search(self, query: str, fields: list[str]) -> Iterator[dict[str, Any]]:
        return iter(self._issues)

    def search_keys(self, keys: list[str], fields: list[str]) -> list[dict[str, Any]]:
        return [i for i in self._parents if i["key"] in keys]


def run(
    args: argparse.Namespace,
    settings: Settings,
    *,
    today: date | None = None,
    client_factory: Callable[[Settings], JiraClient] = JiraClient,
) -> list[Path]:
    today = today or date.today()
    period = pick_period(args, settings.week_start, today)
    out_dir = args.output_dir or Path(settings.output_dir)

    if args.demo:
        issues = collect(_DemoSource(period), "", demo.STORY_POINTS_FIELD)
        title = args.title or demo.DEMO_TITLE
        base_url = "https://example.atlassian.net"
    else:
        query = args.jql or jql.build(
            args.project,
            period,
            assignees=args.assignee,
            reporters=args.reporter,
            resolved_only=args.resolved_only,
        )
        if args.print_jql:
            print(query)
            return []
        log.info("JQL: %s", query)
        with client_factory(settings) as client:
            points_field = settings.story_points_field or client.story_points_field()
            if not points_field:
                log.warning("no story points field found; set JIRA_STORY_POINTS_FIELD")
            title = args.title or (client.project_name(args.project) if args.project else "Jira")
            issues = collect(client, query, points_field)
        base_url = settings.base_url

    report = build_report(
        title, period, base_url, issues, major_label=settings.major_label, today=today
    )
    stem = file_stem(title, period)
    written = []
    for name in args.format:
        suffix, writer = FORMATS[name]
        written.append(writer(report, out_dir / f"{stem}{suffix}"))
    return written


def main(
    argv: Sequence[str] | None = None,
    client_factory: Callable[[Settings], JiraClient] = JiraClient,
) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s %(message)s",
        stream=sys.stderr,
    )
    try:
        settings = Settings.from_env(need_auth=not (args.demo or args.print_jql))
        paths = run(args, settings, client_factory=client_factory)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except JiraError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for path in paths:
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
