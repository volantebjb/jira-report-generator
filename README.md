# jira-report

Builds a Jira Cloud status report for a day, week, month or date range, as Excel, CSV or Markdown.
It reads from Jira and changes nothing there.

## Commands

| Command | Result |
|---|---|
| `uv run jira-report --project OPS` | Report on this week |
| `uv run jira-report --project OPS --previous` | Report on last week |
| `uv run jira-report --project OPS --period month --previous --resolved-only` | Work finished last month |
| `uv run jira-report --project OPS --print-jql` | Print the query and call nothing |
| `uv run jira-report --demo --format xlsx,md` | Made-up data, no Jira needed |

`uv run jira-report --help` lists the options.

## Run

Set the variables in [.env.example](.env.example) in your shell, then install:

```sh
uv sync --no-dev
```

With Docker:

```sh
docker build -t jira-report .
docker run --rm --env-file .env -v "$PWD/reports:/reports" jira-report --previous --project OPS
```

## Develop

You need uv, [lefthook](https://github.com/evilmartians/lefthook) and
[gitleaks](https://github.com/gitleaks/gitleaks).

```sh
uv sync
lefthook install
uv run pytest
uv run ruff check
uv run ruff format --check
uv run mypy
```
