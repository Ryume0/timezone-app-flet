FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    FLET_WEB_APP_PATH="/timezone" \
    DEFAULT_TIMEZONE="UTC" \
    PORT="8000"

WORKDIR /app

# Create an isolated virtual environment inside the image.
RUN python -m venv /opt/venv \
    && pip install --no-cache-dir --upgrade pip

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/

# Run as a non-root user.
RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && chown -R appuser:appuser /app /opt/venv
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; path = os.getenv('FLET_WEB_APP_PATH', '').rstrip('/'); urllib.request.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\", \"8000\")}{path}/', timeout=3)"

CMD ["sh", "-c", "exec uvicorn server:app --app-dir src --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
