# syntax=docker/dockerfile:1
# Two stages: uv builds the virtual env, the final image holds only Python and that env.
# Both images are pinned by tag and digest.
FROM ghcr.io/astral-sh/uv:0.2.5@sha256:b8ff3fa6e979b164163aa4e0fc0f3803f097ddb04b38f2c3a73fe5746c02a670 AS uv

FROM python:3.12.3-slim-bookworm@sha256:afc139a0a640942491ec481ad8dda10f2c5b753f5c969393b12480155fe15a63 AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    VIRTUAL_ENV=/app/.venv
WORKDIR /app
COPY pyproject.toml requirements.txt README.md ./
RUN uv venv /app/.venv && uv pip sync requirements.txt
COPY src ./src
RUN uv pip install --no-deps .

FROM python:3.12.3-slim-bookworm@sha256:afc139a0a640942491ec481ad8dda10f2c5b753f5c969393b12480155fe15a63
RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin report \
    && mkdir /reports \
    && chown report /reports
COPY --from=build /app/.venv /app/.venv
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
