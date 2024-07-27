# jira-report

Builds a Jira Cloud status report for a day, week, month or date range, as Excel, CSV or Markdown.
It reads from Jira and changes nothing there.

## Commands

| Command | Result |
|---|---|
| `jira-report --project OPS` | Report on this week |
| `jira-report --project OPS --previous` | Report on last week |
| `jira-report --project OPS --period month --previous --resolved-only` | Work finished last month |
| `jira-report --project OPS --print-jql` | Print the query and call nothing |
| `jira-report --demo --format xlsx,md` | Made-up data, no Jira needed |

`jira-report --help` lists the options.

## Run

Set the variables in [.env.example](.env.example) in your shell, then install:

```sh
uv venv --python 3.12.3
uv pip sync requirements.txt
uv pip install --no-deps .
source .venv/bin/activate            # Windows: .venv\Scripts\activate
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
uv venv --python 3.12.3
uv pip sync requirements-dev.txt
uv pip install --no-deps -e .
source .venv/bin/activate
lefthook install
pytest
ruff check
ruff format --check
mypy
```
