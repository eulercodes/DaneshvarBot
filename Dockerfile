FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

RUN useradd --create-home --uid 10001 daneshvar
WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY bot ./bot
RUN mkdir -p /app/data && chown -R daneshvar:daneshvar /app
USER daneshvar

VOLUME ["/app/data"]
CMD ["python", "-m", "bot"]
