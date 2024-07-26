from __future__ import annotations

from collections.abc import Callable
from datetime import date
from pathlib import Path

import httpx
import pytest
from openpyxl import load_workbook

from jira_report import cli, periods
from jira_report.config import ConfigError, Settings
from jira_report.jira_api import JiraClient

from .conftest import FakeJira

TODAY = date(2015, 12, 16)


def factory(fake: FakeJira) -> Callable[[Settings], JiraClient]:
    return lambda s: JiraClient(s, transport=fake.transport, sleep=lambda _: None)


def test_demo_writes_all_formats(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = cli.main(
        ["--demo", "--date", "2015-12-10", "--format", "xlsx,csv,md", "-o", str(tmp_path)]
    )
    assert code == 0
    names = sorted(p.name for p in tmp_path.iterdir())
    assert names == [
        "Demo-Project_2015-W50.csv",
        "Demo-Project_2015-W50.md",
        "Demo-Project_2015-W50.xlsx",
    ]
    assert str(tmp_path / "Demo-Project_2015-W50.xlsx") in capsys.readouterr().out
    md = (tmp_path / "Demo-Project_2015-W50.md").read_text(encoding="utf-8")
    assert "## Major issues (6)" in md and "_Cut logging cost by half_" in md


def test_print_jql_needs_no_login(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for name in ("JIRA_BASE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    code = cli.main(
        ["-p", "OPS", "--period", "month", "--date", "2015-11-05", "--resolved-only", "--print-jql"]
    )
    assert code == 0
    assert capsys.readouterr().out.strip() == (
        'project = "OPS" AND (resolved >= "2015-11-01" AND resolved < "2015-12-01") '
        "ORDER BY key ASC"
    )


def test_missing_login_is_exit_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("JIRA_API_TOKEN", raising=False)
    assert cli.main(["-p", "OPS"]) == 2
    assert "missing env vars" in capsys.readouterr().err


def test_jira_error_is_exit_1(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.setenv("JIRA_BASE_URL", "https://example.atlassian.net")
    monkeypatch.setenv("JIRA_EMAIL", "bot@example.com")
    monkeypatch.setenv("JIRA_API_TOKEN", "t")

    def bad(settings: Settings) -> JiraClient:
        transport = httpx.MockTransport(lambda r: httpx.Response(401))
        return JiraClient(settings, transport=transport)

    assert cli.main(["-p", "OPS", "-o", str(tmp_path)], client_factory=bad) == 1
    assert "check JIRA_EMAIL" in capsys.readouterr().err


def test_run_against_fake_jira(fake_jira: FakeJira, settings: Settings, tmp_path: Path) -> None:
    args = cli.parse_args(
        [
            "-p",
            "OPS",
            "--previous",
            "--format",
            "xlsx,md",
            "-o",
            str(tmp_path),
            "--assignee",
            "sam@example.com",
            "--verbose",
        ]
    )
    paths = cli.run(args, settings, today=TODAY, client_factory=factory(fake_jira))
    assert [p.name for p in paths] == [
        "Platform-Operations_2015-W50.xlsx",
        "Platform-Operations_2015-W50.md",
    ]
    jql = fake_jira.bodies[0]["jql"]
    assert '"2015-12-07"' in jql and 'assignee in ("sam@example.com")' in jql
    assert "customfield_10016" in fake_jira.bodies[0]["fields"]
    ws = load_workbook(paths[0]).active
    assert ws is not None
    assert [ws.cell(row=r, column=1).value for r in range(7, 10)] == ["OPS-3", "OPS-12", "OPS-13"]


def test_run_with_jql_title_and_field_from_env(
    fake_jira: FakeJira, settings: Settings, tmp_path: Path
) -> None:
    settings = Settings(**(settings.__dict__ | {"story_points_field": "customfield_9"}))
    args = cli.parse_args(
        [
            "--jql",
            "filter = 123",
            "--title",
            "My Team",
            "--format",
            "csv",
            "--start",
            "2015-12-01",
            "--end",
            "2015-12-15",
            "-o",
            str(tmp_path),
        ]
    )
    paths = cli.run(args, settings, today=TODAY, client_factory=factory(fake_jira))
    assert [p.name for p in paths] == ["My-Team_2015-12-01_2015-12-15.csv"]
    assert fake_jira.bodies[0]["jql"] == "filter = 123"
    assert "customfield_9" in fake_jira.bodies[0]["fields"]
    assert all(r.url.path != "/rest/api/3/field" for r in fake_jira.requests)
    assert all("/project/" not in r.url.path for r in fake_jira.requests)


def test_run_jql_without_title_and_no_points_field(
    settings: Settings, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    fake = FakeJira(queued=[httpx.Response(200, json=[])])
    args = cli.parse_args(["--jql", "filter = 1", "--format", "md", "-o", str(tmp_path)])
    paths = cli.run(args, settings, today=TODAY, client_factory=factory(fake))
    assert paths[0].name == "Jira_2015-W51.md"
    assert "no story points field" in caplog.text


@pytest.mark.parametrize(
    ("argv", "start", "end"),
    [
        (["--period", "day", "--date", "2015-12-16"], date(2015, 12, 16), date(2015, 12, 16)),
        (["--period", "day", "--previous"], date(2015, 12, 15), date(2015, 12, 15)),
        (["--period", "week"], date(2015, 12, 14), date(2015, 12, 20)),
        (["--period", "month", "--previous"], date(2015, 11, 1), date(2015, 11, 30)),
        (["--start", "2015-01-01", "--end", "2015-01-31"], date(2015, 1, 1), date(2015, 1, 31)),
    ],
)
def test_pick_period(argv: list[str], start: date, end: date) -> None:
    period = cli.pick_period(cli.parse_args(["-p", "OPS", *argv]), 0, TODAY)
    assert (period.start, period.end) == (start, end)


def test_pick_period_end_before_start() -> None:
    args = cli.parse_args(["-p", "OPS", "--start", "2015-02-01", "--end", "2015-01-01"])
    with pytest.raises(ConfigError, match="before"):
        cli.pick_period(args, 0, TODAY)


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        ([], "give --project"),
        (["-p", "ops"], "project key"),
        (["-p", "OPS", "--start", "2015-01-01"], "go together"),
        (["-p", "OPS", "--date", "16/12/2015"], "not a date"),
        (["-p", "OPS", "--format", "pdf"], "formats are"),
        (["-p", "OPS", "--format", ","], "formats are"),
    ],
)
def test_bad_arguments(argv: list[str], message: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        cli.parse_args(argv)
    assert exc.value.code == 2
    assert message in capsys.readouterr().err


@pytest.mark.parametrize(
    ("title", "stem"),
    [("Platform / Ops: Team", "Platform-Ops-Team_2015-W51"), ("***", "report_2015-W51")],
)
def test_file_stem(title: str, stem: str) -> None:
    assert cli.file_stem(title, periods.week(TODAY)) == stem
