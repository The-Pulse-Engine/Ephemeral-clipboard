FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN groupadd --system eclip \
    && useradd --system --gid eclip --create-home --home-dir /home/eclip eclip

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src/ ./src/

RUN python -m pip install --no-cache-dir .

USER eclip

EXPOSE 8765

# The image is python:3.11-slim, which has no curl, so the probe uses the
# interpreter that is already there. A relay that hangs stops answering
# /healthz, and Docker marks the container unhealthy. Plain Docker does not
# restart an unhealthy container, so an orchestrator or uptime check must act on it.
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/healthz', timeout=2)"]

# Python ignores SIGTERM when it is the first process in a container, so docker stop would hang.
STOPSIGNAL SIGINT

ENTRYPOINT ["eclip"]
CMD ["serve"]
