# syntax=docker/dockerfile:1
# Two stages: uv builds the virtual env, the final image holds only Python and that env.
# Both images are pinned by tag and digest.
FROM ghcr.io/astral-sh/uv:0.3.0@sha256:cde1531be41af67a1901547457ba2315f6e2dd9640e9b26609868c9b465b4020 AS uv

FROM python:3.12.3-slim-bookworm@sha256:afc139a0a640942491ec481ad8dda10f2c5b753f5c969393b12480155fe15a63 AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --locked --no-dev

FROM python:3.12.3-slim-bookworm@sha256:afc139a0a640942491ec481ad8dda10f2c5b753f5c969393b12480155fe15a63
RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin report \
    && mkdir /reports \
    && chown report /reports
COPY --from=build /app /app
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    JIRA_REPORT_OUTPUT_DIR=/reports
WORKDIR /reports
USER report
# A one-shot CLI, not a server: there is nothing to health-check.
HEALTHCHECK NONE
ENTRYPOINT ["jira-report"]
CMD ["--help"]
