# Timezone Converter

> **Disclaimer:** This shit is vibecoded and provided completely **AS IS**, without warranty of any kind whatsoever. If it breaks, gives you the wrong meeting time, or sets your VPS on fire, that's on you.
>
> **License:** **NO LICENSE.** All rights reserved. There is intentionally no license file in this repository.

A simple [Flet](https://flet.dev/) Python web/desktop app for instant, bidirectional timezone conversion:

- **Left panel:** Enter a time (type `14:30`, `2:30 PM`, `1430`, use the clock picker, or nudge by `±15m` / `±1h`) and pick any IANA timezone from the searchable dropdown.
- **Right panel:** Instantly displays the converted time in your timezone (with `+1 day` / `-1 day` shift indicator and UTC offset difference), and lets you **adjust the time or timezone directly on the right** to convert back to the left in real time.
- **Extras:** Swap (`⇄`) button, DST-aware date selector, `Now` reset, `24h` / `12h` toggle, and light/dark theme toggle.

---

## Project Structure

```text
timezone-app/
├── src/
│   ├── timezone_service.py   # Pure-Python zoneinfo parsing, conversion & formatting
│   ├── components.py         # Reusable Flet TimezonePanel component
│   ├── app.py                # Flet page layout and bidirectional state controller
│   ├── main.py               # Local desktop/web entry point
│   └── server.py             # Production ASGI entry point (Uvicorn + Flet web)
├── tests/
│   └── test_timezone_service.py
├── deploy/
│   └── nginx-subpath.conf    # Drop-in Nginx reverse proxy config for /timezone/
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── pyproject.toml
```

---

## Local Development (`venv`)

```bash
# 1. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 2. Install dependencies
pip install --upgrade pip
pip install -r requirements.txt

# 3. Run locally as a web app (opens in your browser)
FLET_FORCE_WEB_SERVER=true FLET_SERVER_PORT=8000 python src/main.py

# Or run as a desktop app (if flet-desktop is installed)
python src/main.py
```

### Running Tests

```bash
.venv/bin/python -m unittest discover -s tests -v
```

---

## Hosting on a VPS with Docker + Nginx (as a Subpage)

This app is designed to live at a subpath on your domain (for example `https://yourdomain.com/timezone/`) while your future main site lives at `https://yourdomain.com/`.

### How the pieces fit together

```text
Browser -> HTTPS (443) -> Nginx on VPS
                            ├── /           -> your future main website
                            └── /timezone/  -> proxy_pass http://127.0.0.1:8080
                                                 └── Docker container (uvicorn -> Flet ASGI on :8000)
                                                     with FLET_WEB_APP_PATH=/timezone
```

### Step 1: Clone on your VPS and configure env vars

```bash
git clone <your-repo-url> /opt/timezone-app
cd /opt/timezone-app
```

Edit `docker-compose.yml` if you want to customize:
- `FLET_WEB_APP_PATH`: URL subpath where the app is served (default: `/timezone`).
- `DEFAULT_TIMEZONE`: Default timezone pre-selected on the right panel (default: `Europe/Warsaw`).
- `ports`: Bound to `127.0.0.1:8080:8000` so the container is **not** exposed directly to the public internet—only local Nginx can reach it.

### Step 2: Build and start the Docker container

```bash
docker compose up -d --build
```

Verify the container is healthy and responding locally on the VPS:

```bash
docker compose ps
curl -I http://127.0.0.1:8080/timezone/
```

You should get an HTTP `200 OK`.

### Step 3: Configure Nginx on the VPS

Copy or merge `deploy/nginx-subpath.conf` into `/etc/nginx/sites-available/yourdomain.com`:

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name yourdomain.com www.yourdomain.com;

    # Your future main site goes here
    location / {
        root /var/www/yourdomain.com/html;
        index index.html;
        try_files $uri $uri/ =404;
    }

    # Redirect /timezone -> /timezone/
    location = /timezone {
        return 301 $scheme://$http_host/timezone/;
    }

    # Forward /timezone/ (HTTP + WebSocket) to the Docker container
    location /timezone/ {
        proxy_pass http://127.0.0.1:8080;

        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";

        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        proxy_read_timeout 3600s;
        proxy_send_timeout 3600s;
        proxy_buffering off;
        proxy_cache_bypass $http_upgrade;
    }
}
```

Enable the site, test, and reload Nginx:

```bash
sudo ln -s /etc/nginx/sites-available/yourdomain.com /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

### Step 4: Enable HTTPS with Let's Encrypt (Certbot)

```bash
sudo certbot --nginx -d yourdomain.com -d www.yourdomain.com
```

Certbot will automatically add TLS (`443 ssl`) and HTTP-to-HTTPS redirects to your Nginx config while keeping the `/timezone/` location block intact.

### Important Gotchas to Keep in Mind

1. **No trailing slash on `proxy_pass`:** Because `FLET_WEB_APP_PATH=/timezone` tells Flet to mount itself at `/timezone`, Nginx must forward the `/timezone/` prefix intact (`proxy_pass http://127.0.0.1:8080;` — **not** `http://127.0.0.1:8080/`).
2. **WebSocket headers are mandatory:** Flet communicates with the browser over a WebSocket at `/timezone/ws`. If `Upgrade` / `Connection` headers or `proxy_http_version 1.1` are missing, the page will load forever or fail to interact.
3. **Changing the subpath later:** Change `FLET_WEB_APP_PATH` in `docker-compose.yml` and the matching `location` paths in Nginx to the same value, then run `docker compose up -d` and `sudo systemctl reload nginx`.
4. **Hosting on a subdomain instead (optional):** If you ever prefer `https://timezone.yourdomain.com/`, set `FLET_WEB_APP_PATH: ""` in `docker-compose.yml` and proxy `location /` in a dedicated Nginx `server` block.

### Updating Later

```bash
cd /opt/timezone-app
git pull
docker compose up -d --build
```
