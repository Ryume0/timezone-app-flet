# Timezone Converter

> [!CAUTION]
> **Disclaimer:** This shit is vibecoded and provided completely **AS IS**, without warranty of any kind whatsoever. If it breaks, makes you miss a meeting, or sets your VPS on fire, that's on you.
>
> **License:** **NO LICENSE.** All rights reserved. There is intentionally no `LICENSE` file in this repository.

A simple, bidirectional timezone converter built with Python and [Flet](https://flet.dev/), packaged with Docker Compose and ready to host as a subpage (e.g. `https://yourdomain.com/timezone/`) behind Nginx on a VPS.

## Table of Contents

- [Features](#features)
- [Architecture](#architecture)
- [VPS Setup Guide (Docker Compose + Nginx)](#vps-setup-guide-docker-compose--nginx)
  - [1. Clone & Start with Docker Compose](#1-clone--start-with-docker-compose)
  - [2. Configure Nginx (Main Site + `/timezone/` Subpage)](#2-configure-nginx-main-site--timezone-subpage)
  - [3. Enable Free HTTPS with Certbot](#3-enable-free-https-with-certbot)
  - [Updating Later](#updating-later)
  - [Adding More Subpage Apps Later](#adding-more-subpage-apps-later)
- [Configuration Reference (`.env`)](#configuration-reference-env)
- [Local Development (`venv` & Docker)](#local-development-venv--docker)
- [Project Structure](#project-structure)
- [Troubleshooting](#troubleshooting)

---

## Features

- **Left panel ("Specified Timezone"):** Type a time (`14:30`, `14.30`, `2:30 PM`, `1430`, `9am`), use the clock dialog, or nudge by `±15m` / `±1h`, and pick any IANA timezone from the searchable dropdown.
- **Right panel ("Your Timezone"):** Updates instantly with the converted time, UTC offset difference, and `+1 day` / `-1 day` shift badge—and you can **adjust either the time or timezone on the right** to convert back to the left in real time.
- **Extras:** Swap (`⇄`) button, DST-aware date picker, `Now` reset, `24h` / `12h` toggle, and light/dark theme toggle.

---

## Architecture

```mermaid
flowchart LR
    Browser["Browser (HTTPS :443)"] --> Nginx["Host Nginx + Certbot"]
    Nginx -- "/" --> MainSite["Your Future Main Website"]
    Nginx -- "/timezone/ + WebSocket (/timezone/ws)" --> App["Docker Compose: timezone-app (127.0.0.1:8080 -> :8000)"]
```

- The Docker container runs as an unprivileged user (`appuser`) with a **read-only root filesystem**, dropped Linux capabilities, memory/PID limits, a built-in `HEALTHCHECK`, and a localhost-only port binding (`127.0.0.1:8080`) so external traffic can only enter through Nginx + HTTPS.
- Nginx serves your main site at `/` and includes modular subpage snippets from `/etc/nginx/snippets/subapps/*.conf`, so adding more independent Docker apps on the same domain later takes one snippet file.

---

## VPS Setup Guide (Docker Compose + Nginx)

**Prerequisites on your VPS:** Docker with Compose v2 (`docker compose version`), Nginx, and Certbot (`sudo apt install nginx certbot python3-certbot-nginx` on Ubuntu/Debian).

### 1. Clone & Start with Docker Compose

```bash
sudo mkdir -p /opt/timezone-app && sudo chown "$USER":"$USER" /opt/timezone-app
git clone https://github.com/Ryume0/timezone-app-flet.git /opt/timezone-app
cd /opt/timezone-app

# Optional: override defaults without modifying tracked files
cp .env.example .env
# nano .env

# Build and start in the background
docker compose up -d --build
```

Verify the container is healthy and serving locally on the VPS:

```bash
docker compose ps
curl -I http://127.0.0.1:8080/timezone/
```

You should see status `Up ... (healthy)` and `HTTP/1.1 200 OK`.

### 2. Configure Nginx (Main Site + `/timezone/` Subpage)

```bash
# 1. Install the shared WebSocket header map (one-time VPS setup)
sudo cp /opt/timezone-app/deploy/nginx-websocket-map.conf /etc/nginx/conf.d/websocket-map.conf

# 2. Install this app's subpage snippet
sudo mkdir -p /etc/nginx/snippets/subapps
sudo cp /opt/timezone-app/deploy/nginx-timezone-snippet.conf /etc/nginx/snippets/subapps/timezone.conf

# 3. Install the example site config (or add `include /etc/nginx/snippets/subapps/*.conf;` to your existing site)
sudo cp /opt/timezone-app/deploy/nginx-subpath.conf /etc/nginx/sites-available/yourdomain.com
sudo sed -i 's/yourdomain.com/YOUR_REAL_DOMAIN/g' /etc/nginx/sites-available/yourdomain.com
sudo ln -sf /etc/nginx/sites-available/yourdomain.com /etc/nginx/sites-enabled/yourdomain.com

# 4. Validate and reload Nginx
sudo nginx -t && sudo systemctl reload nginx
```

### 3. Enable Free HTTPS with Certbot

```bash
sudo certbot --nginx -d yourdomain.com -d www.yourdomain.com
```

Certbot configures TLS (`443 ssl`), HTTP→HTTPS redirects, and automatic renewal while preserving `include /etc/nginx/snippets/subapps/*.conf;`.

### Updating Later

```bash
cd /opt/timezone-app
git pull
docker compose up -d --build
```

Nginx doesn't need to be restarted when you rebuild or restart the container.

### Adding More Subpage Apps Later

Whenever you deploy another Dockerized app on the same domain (for example `/notes/`):

1. Bind it to a different localhost port (e.g. `127.0.0.1:8081:...`).
2. Drop a new snippet at `/etc/nginx/snippets/subapps/notes.conf` using `location ^~ /notes/ { proxy_pass http://127.0.0.1:8081; ... }`.
3. Run `sudo nginx -t && sudo systemctl reload nginx`.

---

## Configuration Reference (`.env`)

Copy `.env.example` to `.env` so local overrides never conflict with `git pull`:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `HOST_PORT` | `8080` | Localhost port on the VPS (`127.0.0.1:<HOST_PORT> -> 8000`) |
| `FLET_WEB_APP_PATH` | `/timezone` | URL subpath mounted by Flet (set to `""` for subdomain root) |
| `DEFAULT_TIMEZONE` | `Europe/Warsaw` | Default IANA timezone pre-selected on the right panel |
| `FORWARDED_ALLOW_IPS` | `*` | Trusted proxy IPs for Uvicorn `X-Forwarded-*` headers (safe when bound to `127.0.0.1`) |

---

## Local Development (`venv` & Docker)

### Using Python `venv`

```bash
# 1. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 2. Install runtime dependencies
pip install --upgrade pip
pip install -r requirements.txt

# 3. Run the web server locally at http://127.0.0.1:8000/timezone/
FLET_WEB_APP_PATH=/timezone uvicorn server:app --app-dir src --host 127.0.0.1 --port 8000

# Or run as a desktop app (requires flet-desktop)
python src/main.py
```

### Running Tests

```bash
.venv/bin/python -m unittest discover -s tests -v
```

### Running with Docker Compose Locally

```bash
docker compose up -d --build
# Open http://127.0.0.1:8080/timezone/

docker compose logs -f
docker compose down
```

---

## Project Structure

```text
timezone-app/
├── deploy/
│   ├── nginx-websocket-map.conf    # /etc/nginx/conf.d/websocket-map.conf
│   ├── nginx-timezone-snippet.conf # /etc/nginx/snippets/subapps/timezone.conf
│   └── nginx-subpath.conf          # Example main site + subapps include block
├── src/
│   ├── timezone_service.py         # Pure-Python zoneinfo parsing, conversion & caching
│   ├── components.py               # Reusable Flet TimezonePanel component
│   ├── app.py                      # Flet page layout & bidirectional state controller
│   ├── main.py                     # Local desktop/web entry point
│   └── server.py                   # Production ASGI entry point (Uvicorn + Flet web)
├── tests/
│   └── test_timezone_service.py    # Unit, UI controller, ASGI subpath & healthcheck tests
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── requirements.txt
└── pyproject.toml
```

---

## Troubleshooting

<details>
<summary><strong>Page loads forever or buttons don't respond</strong></summary>

Flet communicates over a WebSocket at `/timezone/ws`. Verify:
1. `/etc/nginx/conf.d/websocket-map.conf` is installed and Nginx was reloaded.
2. `proxy_http_version 1.1`, `Upgrade $http_upgrade`, and `Connection $connection_upgrade` are present in the location block.
3. Open DevTools (`F12`) → **Network → WS** and confirm `/timezone/ws` returns `101 Switching Protocols`.

</details>

<details>
<summary><strong>404 on <code>/timezone/flutter.js</code> or assets after adding a main website</strong></summary>

Make sure your Nginx block uses **`location ^~ /timezone/`** (not plain `location /timezone/`). Without `^~`, regex asset caching rules on your main site (such as `location ~* \.(js|css|wasm)$`) will hijack Flet's files and look for them under your main site's `root`.

</details>

<details>
<summary><strong>404 on <code>/timezone/</code> right after setup</strong></summary>

Check that `proxy_pass http://127.0.0.1:8080;` has **no trailing slash**. When `FLET_WEB_APP_PATH=/timezone` is set, Flet mounts itself at `/timezone` and expects Nginx to forward the `/timezone/` prefix intact.

</details>

<details>
<summary><strong>Hosting on a subdomain (<code>timezone.yourdomain.com</code>) instead of a subpath</strong></summary>

Set `FLET_WEB_APP_PATH=""` in `.env`, run `docker compose up -d`, and proxy `location /` to `http://127.0.0.1:8080` in a dedicated Nginx `server` block.

</details>
