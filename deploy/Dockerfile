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

ENTRYPOINT ["eclip"]
CMD ["serve"]
