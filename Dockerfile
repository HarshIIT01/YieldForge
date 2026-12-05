FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /build

COPY pyproject.toml requirements.lock README.md ./
RUN python -m venv /opt/venv && \
    /opt/venv/bin/pip install --require-hashes -r requirements.lock

COPY src ./src
RUN /opt/venv/bin/pip install --no-deps --no-build-isolation .


FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS runtime

ARG YF_GIT_SHA=unknown
ENV YF_GIT_SHA=${YF_GIT_SHA} \
    PATH="/opt/venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    RUFF_CACHE_DIR=/tmp/.ruff_cache \
    MYPY_CACHE_DIR=/tmp/.mypy_cache \
    COVERAGE_FILE=/tmp/.coverage

RUN groupadd --gid 10001 yieldforge && \
    useradd --uid 10001 --gid yieldforge --create-home --shell /sbin/nologin yieldforge

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY --chown=yieldforge:yieldforge src ./src
COPY --chown=yieldforge:yieldforge tests ./tests
COPY --chown=yieldforge:yieldforge data ./data
COPY --chown=yieldforge:yieldforge scripts ./scripts
COPY --chown=yieldforge:yieldforge pyproject.toml Makefile README.md ./

RUN mkdir -p /app/out && chown yieldforge:yieldforge /app/out

USER yieldforge

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"]

CMD ["python", "-m", "yieldforge.cli.main"]
