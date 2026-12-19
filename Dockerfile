FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    FLET_WEB_APP_PATH="/timezone" \
    DEFAULT_TIMEZONE="UTC" \
    FORWARDED_ALLOW_IPS="*" \
    PORT="8000"

WORKDIR /app

# Create an isolated virtual environment owned by root (read-only for appuser).
RUN python -m venv /opt/venv \
    && pip install --no-cache-dir --upgrade pip

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/

# Run as an unprivileged system user without duplicating /opt/venv in an extra chown layer.
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin appuser
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; path = os.getenv('FLET_WEB_APP_PATH', '').strip('/'); port = os.getenv('PORT', '8000'); url = f'http://127.0.0.1:{port}/{path}/' if path else f'http://127.0.0.1:{port}/'; resp = urllib.request.urlopen(url, timeout=3); assert resp.status < 400; resp.close()"

# Keep a single Uvicorn worker: Flet 1.x stores live WebSocket sessions in-memory per process.
CMD ["sh", "-c", "exec uvicorn server:app --app-dir src --host 0.0.0.0 --port \"${PORT:-8000}\" --proxy-headers \"--forwarded-allow-ips=${FORWARDED_ALLOW_IPS:-*}\" --timeout-graceful-shutdown 5"]
