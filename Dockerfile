FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY munshi ./munshi

# Cloud Run sets PORT. Pings keep the voice socket alive through idle moments at the counter.
CMD exec uvicorn munshi.server:app --host 0.0.0.0 --port ${PORT:-8080} \
    --proxy-headers --forwarded-allow-ips="*" --ws-ping-interval 20
