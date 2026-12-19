# Timezone Converter

> [!CAUTION]
> **Disclaimer:** This shit is vibecoded and provided completely **AS IS**, without warranty of any kind whatsoever. If it breaks, makes you miss a meeting, or sets your VPS on fire, that's on you.
>
> **License:** **NO LICENSE.** All rights reserved. There is intentionally no `LICENSE` file in this repository.

A lightweight, bidirectional timezone converter built with Python and [Flet](https://flet.dev/), packaged in Docker and designed to run as an auto-updating subpage (e.g. `https://yourdomain.com/timezone/`) behind Nginx on a VPS.

## Table of Contents

- [Features](#features)
- [How Hosting & Auto-Updates Work (100% Free Stack)](#how-hosting--auto-updates-work-100-free-stack)
- [VPS Setup Guide (Copy-Paste)](#vps-setup-guide-copy-paste)
  - [1. First Push & GHCR Package Visibility](#1-first-push--ghcr-package-visibility)
  - [2. Start the Auto-Updating Docker Stack on Your VPS](#2-start-the-auto-updating-docker-stack-on-your-vps)
  - [3. Configure Nginx (Main Site + `/timezone/` Subpage)](#3-configure-nginx-main-site--timezone-subpage)
  - [4. Enable Free HTTPS with Certbot](#4-enable-free-https-with-certbot)
  - [Adding More Subpage Apps Later](#adding-more-subpage-apps-later)
- [Configuration Reference (`.env`)](#configuration-reference-env)
- [Local Development (`venv` & Local Docker)](#local-development-venv--local-docker)
- [Project Structure](#project-structure)
- [Troubleshooting](#troubleshooting)

---

## Features

- **Left panel ("Specified Timezone"):** Type a time (`14:30`, `14.30`, `2:30 PM`, `1430`, `9am`), pick via the clock dialog, or nudge by `±15m` / `±1h`, and pick any IANA timezone from the searchable dropdown.
- **Right panel ("Your Timezone"):** Updates instantly with the converted time, UTC offset difference, and `+1 day` / `-1 day` badge—and you can **edit either the time or timezone on the right** to convert back to the left in real time.
- **Extras:** Swap (`⇄`) button, DST-aware date picker, `Now` button, `24h` / `12h` toggle, and light/dark theme toggle.

---

## How Hosting & Auto-Updates Work (100% Free Stack)

Everything in this deployment pipeline uses **100% free** tools with **zero SSH keys stored in GitHub Secrets** and **zero extra open ports on your VPS**:

```mermaid
flowchart LR
    Dev["git push to master"] --> GHA["GitHub Actions (Test + Build)"]
    GHA --> GHCR["GitHub Container Registry (ghcr.io)"]
    Watchtower["Watchtower (polls every 5m)"] -. "checks & pulls new image" .-> GHCR
    Watchtower -. "recreates container & cleans old images" .-> App["Docker: timezone-app (127.0.0.1:8080)"]
    Browser["Browser (HTTPS :443)"] --> Nginx["Host Nginx + Certbot"]
    Nginx -- "/" --> MainSite["Your Future Main Website"]
    Nginx -- "/timezone/ + WebSocket" --> App
```

1. **GitHub Actions** (`.github/workflows/docker-publish.yml`) runs the unit + ASGI tests on every push to `master`/`main` (or `v*` tag), then builds and pushes the Docker image to **GitHub Container Registry (`ghcr.io/ryume0/timezone-app-flet:latest`)**.
2. **Watchtower** (`ghcr.io/nicholas-fedor/watchtower:latest`, the actively maintained fork compatible with Docker Engine 29+) runs alongside your app in `docker-compose.prod.yml`. Every 5 minutes it checks GHCR for a new image digest, pulls it, cleanly recreates **only** labeled containers (`com.centurylinklabs.watchtower.enable=true`), and deletes old images so disk space doesn't grow.
3. **Nginx on the VPS host** handles HTTPS (via free Let's Encrypt / Certbot), serves your future main website at `/`, and reverse-proxies `/timezone/` (HTTP + WebSocket `/timezone/ws`) to `127.0.0.1:8080`. Nginx never needs to restart when `timezone-app` auto-updates.

---

## VPS Setup Guide (Copy-Paste)

**Prerequisites on your VPS:** Docker (`docker compose` v2), Nginx, and Certbot (`sudo apt install nginx certbot python3-certbot-nginx` on Ubuntu/Debian).

### 1. First Push & GHCR Package Visibility

Push `master` (or run the **Test & Publish Docker Image** workflow manually from the GitHub **Actions** tab).

> [!IMPORTANT]
> The first time GitHub Actions pushes a new container image to `ghcr.io`, GitHub creates the package as **private** by default—even on a public repository.

Choose **one** of these two options:

- **Option A — Public package (recommended, zero login on VPS):**
  1. On GitHub, open your profile/repo → **Packages** → `timezone-app-flet` → **Package settings**.
  2. Under **Danger Zone**, click **Change visibility** → **Public**.

- **Option B — Keep package private (one-time login on VPS):**
  1. Create a **Classic** Personal Access Token (`GitHub Settings → Developer settings → Personal access tokens → Tokens (classic)`) with only the **`read:packages`** scope. *(Fine-grained PATs are not supported by `ghcr.io`.)*
  2. Log in once on your VPS:
     ```bash
     echo "YOUR_CLASSIC_PAT" | docker login ghcr.io -u Ryume0 --password-stdin
     ```
  3. Uncomment the `DOCKER_CONFIG` and `${HOME}/.docker:/docker-config:ro` lines in `docker-compose.prod.yml`.

### 2. Start the Auto-Updating Docker Stack on Your VPS

```bash
# Clone the repo onto your VPS
sudo mkdir -p /opt/timezone-app && sudo chown "$USER":"$USER" /opt/timezone-app
git clone https://github.com/Ryume0/timezone-app-flet.git /opt/timezone-app
cd /opt/timezone-app

# Optional: customize timezone, port, or subpath without modifying tracked files
cp .env.example .env
# nano .env

# Pull & start timezone-app + Watchtower auto-updater
docker compose -f docker-compose.prod.yml up -d
```

Verify the container is healthy and serving locally on the VPS:

```bash
docker compose -f docker-compose.prod.yml ps
curl -I http://127.0.0.1:8080/timezone/
```

You should see `HTTP/1.1 200 OK` and container status `healthy`. From this point on, any push to `master` that passes tests will automatically deploy to your VPS within ~5 minutes.

### 3. Configure Nginx (Main Site + `/timezone/` Subpage)

Using a shared WebSocket map plus a `/etc/nginx/snippets/subapps/` folder keeps your main site clean and makes adding more Docker subpage apps effortless later:

```bash
# 1. Install the shared WebSocket header map (one-time setup on VPS)
sudo cp /opt/timezone-app/deploy/nginx-websocket-map.conf /etc/nginx/conf.d/websocket-map.conf

# 2. Install the /timezone/ subpage snippet
sudo mkdir -p /etc/nginx/snippets/subapps
sudo cp /opt/timezone-app/deploy/nginx-timezone-snippet.conf /etc/nginx/snippets/subapps/timezone.conf

# 3. Copy the example site config (or add `include /etc/nginx/snippets/subapps/*.conf;` to your existing site)
sudo cp /opt/timezone-app/deploy/nginx-subpath.conf /etc/nginx/sites-available/yourdomain.com
sudo sed -i 's/yourdomain.com/YOUR_REAL_DOMAIN/g' /etc/nginx/sites-available/yourdomain.com
sudo ln -sf /etc/nginx/sites-available/yourdomain.com /etc/nginx/sites-enabled/yourdomain.com

# 4. Validate and reload Nginx
sudo nginx -t && sudo systemctl reload nginx
```

### 4. Enable Free HTTPS with Certbot

```bash
sudo certbot --nginx -d yourdomain.com -d www.yourdomain.com
```

Certbot automatically adds TLS (`443 ssl`), HTTP→HTTPS redirects, and automatic renewal while keeping `include /etc/nginx/snippets/subapps/*.conf;` untouched.

### Adding More Subpage Apps Later

Whenever you build another Dockerized app (e.g. `/notes/`):

1. Bind that app to a different localhost port (e.g. `127.0.0.1:8081:...`) and add the label `com.centurylinklabs.watchtower.enable=true`—your single Watchtower container will auto-update it too!
2. Drop a new snippet at `/etc/nginx/snippets/subapps/notes.conf` with `location ^~ /notes/ { proxy_pass http://127.0.0.1:8081; ... }`.
3. Run `sudo nginx -t && sudo systemctl reload nginx`.

---

## Configuration Reference (`.env`)

Copy `.env.example` to `.env` to override defaults without creating `git pull` conflicts:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `IMAGE_NAME` | `ghcr.io/ryume0/timezone-app-flet:latest` | Image pulled by `docker-compose.prod.yml` |
| `HOST_PORT` | `8080` | Localhost port on the VPS (`127.0.0.1:<HOST_PORT> -> 8000`) |
| `FLET_WEB_APP_PATH` | `/timezone` | URL subpath mounted by Flet (set to `""` for subdomain root) |
| `DEFAULT_TIMEZONE` | `Europe/Warsaw` | Default IANA timezone pre-selected on the right panel |
| `WATCHTOWER_POLL_INTERVAL` | `300` | How often Watchtower checks GHCR for updates (seconds) |

---

## Local Development (`venv` & Local Docker)

### Using Python `venv`

```bash
# 1. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 2. Install runtime dependencies
pip install --upgrade pip
pip install -r requirements.txt

# 3. Run the ASGI web server locally at http://127.0.0.1:8000/timezone/
FLET_WEB_APP_PATH=/timezone uvicorn server:app --app-dir src --host 127.0.0.1 --port 8000

# Or run as a desktop app (requires flet-desktop)
python src/main.py
```

### Running Tests

```bash
.venv/bin/python -m unittest discover -s tests -v
```

### Building & Testing Docker Locally

```bash
# Build from local source and run on http://127.0.0.1:8080/timezone/
docker compose up -d --build

# Check health & logs
docker compose ps
docker compose logs -f

# Stop and remove container
docker compose down
```

---

## Project Structure

```text
timezone-app/
├── .github/workflows/
│   └── docker-publish.yml          # CI: runs tests, builds & pushes image to GHCR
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
│   └── test_timezone_service.py    # Unit tests + ASGI subpath HTTP/WebSocket tests
├── Dockerfile
├── docker-compose.yml              # Local build-from-source Compose file
├── docker-compose.prod.yml         # VPS stack (GHCR image + Watchtower auto-updater)
├── .env.example
├── requirements.txt
└── pyproject.toml
```

---

## Troubleshooting

<details>
<summary><strong>Page loads forever or buttons don't respond</strong></summary>

Flet talks to the browser over a WebSocket at `/timezone/ws`. Check:
1. `/etc/nginx/conf.d/websocket-map.conf` is installed and Nginx was reloaded.
2. `proxy_http_version 1.1`, `Upgrade $http_upgrade`, and `Connection $connection_upgrade` are present in the location block.
3. Open DevTools (`F12`) → **Network → WS** and confirm `/timezone/ws` returns `101 Switching Protocols`.

</details>

<details>
<summary><strong>404 on <code>/timezone/flutter.js</code> or assets after adding a main website</strong></summary>

Make sure your Nginx block uses **`location ^~ /timezone/`** (not plain `location /timezone/`). Without `^~`, regex asset caching rules on your main site (such as `location ~* \.(js|css|wasm)$`) will intercept Flet's files and look for them in your main site's `root`.

</details>

<details>
<summary><strong>404 on <code>/timezone/</code> right after setup</strong></summary>

Check that `proxy_pass http://127.0.0.1:8080;` has **NO trailing slash**. When `FLET_WEB_APP_PATH=/timezone` is set, Flet mounts itself at `/timezone` and expects Nginx to forward the `/timezone/` prefix intact.

</details>

<details>
<summary><strong>Watchtower logs "unauthorized" when checking GHCR</strong></summary>

New GHCR packages default to **private**. Either switch the package visibility to **Public** on GitHub (recommended), or log in on the VPS with a **Classic PAT** (`read:packages` scope) and uncomment the `DOCKER_CONFIG` mount in `docker-compose.prod.yml`.

</details>

<details>
<summary><strong>Can I host on a subdomain (<code>timezone.yourdomain.com</code>) instead?</strong></summary>

Yes! Set `FLET_WEB_APP_PATH=` (empty string) in `.env`, restart `docker compose -f docker-compose.prod.yml up -d`, and proxy `location /` to `http://127.0.0.1:8080` in a dedicated Nginx `server` block.

</details>
