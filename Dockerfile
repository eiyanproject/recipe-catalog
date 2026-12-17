# Base images are pinned to tag + digest; Dependabot (.github/dependabot.yml)
# proposes the bumps. Postgres stays on major 16: a major needs a dump/restore.
# Two-stage: node builds the SPA, python serves it alongside the API.
# One runtime container instead of a separate nginx, because on a small LXC an
# extra container costs ~30 MB of RSS for no benefit at this traffic level.

FROM node:22.24.0-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400 AS web
WORKDIR /build
COPY web/package.json web/package-lock.json* ./
# npm ci needs a lockfile; fall back to install so a fresh clone still builds.
RUN npm ci 2>/dev/null || npm install
COPY web/ ./
RUN npm run build


FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY api/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY api/app ./app
# The pantry router imports the shared normaliser from the ingest package, and
# the migrations ship so the container can bootstrap an empty database.
COPY ingest ./ingest
COPY --from=web /build/dist ./static

RUN useradd --create-home --uid 10001 appuser && chown -R appuser /app
USER appuser

# The commit this image was built from, for /api/health's version
# (scripts/install.sh and update.sh pass it; a plain build says "unknown").
ARG GIT_COMMIT=unknown
ENV STATIC_DIR=/app/static \
    PORT=8000 \
    GIT_COMMIT=${GIT_COMMIT}

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=4).status==200 else 1)"

# Single worker by default: the workload is IO-bound against Postgres and a
# second worker doubles RSS for very little throughput on a 1-2 vCPU LXC.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --workers ${WORKERS:-1}"]
