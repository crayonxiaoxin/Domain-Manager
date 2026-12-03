<div align="center">

<img src="static/logo.svg" alt="Domain Manager logo" width="96" height="96">

# Domain Manager · Domain Asset Desk

[简体中文](README.md) · English

**A self-hosted-first, zero-dependency ledger for managing domain assets.**

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-green.svg)](#8-technology-stack)
[![Docker](https://img.shields.io/badge/Docker-ready-blue.svg)](#2-docker-deployment-recommended)
[![Docker Publish](https://github.com/crayonxiaoxin/Domain-Manager/actions/workflows/docker-publish.yml/badge.svg)](https://github.com/crayonxiaoxin/Domain-Manager/actions/workflows/docker-publish.yml)
[![i18n](https://img.shields.io/badge/i18n-Simplified%20Chinese%20%2F%20Traditional%20Chinese%20%2F%20EN-purple.svg)](#features)

</div>

Keep domains scattered across registrars and hosting providers in one place. Domain Manager automatically collects expiration dates, SSL certificate status, and DNS health, sends renewal reminders at configurable milestones, and records a history of changes to key fields. **Your data always stays on your own machine or server and never passes through any third-party service.**

The backend is an HTTP server written with the Python standard library plus SQLite, and the frontend is plain HTML / CSS / JS. **There is nothing to `pip install`** — Python 3.10+ is all you need.

---

## 📸 Screenshots

> The screenshots below use **entirely fictional, sanitized data** (IANA-reserved `example.*` domains and example registrars). No real domain information is included.

| Dashboard (light) | Domain list (dual-currency pricing) |
| :---: | :---: |
| ![Dashboard](docs/screenshots/dashboard.png) | ![Domain list](docs/screenshots/domains.png) |

| Settings · FX conversion | Dashboard (dark) |
| :---: | :---: |
| ![FX settings](docs/screenshots/settings-fx.png) | ![Dark theme](docs/screenshots/dashboard-dark.png) |

---

## ✨ Why This Project

- **Zero dependencies, auditable**: the backend uses only the Python standard library. TOTP, QR codes, currency conversion, and WebAuthn/Passkey signature verification are all implemented in-house. The codebase stays small and the security boundary stays clear, with no supply-chain risk.
- **Your data really belongs to you**: domains and credentials live in local SQLite and JSON files. Networking is off by default; collection, exchange rates, and notifications are all opt-in.
- **Precise reminders, no noise**: expiration is reminded once at each of 30/15/7/3/1 days, and only once after expiry. Abandoned domains and SSL-only monitored domains are silenced automatically, so you are not bombarded every day.
- **Security that does not rely on a "username"**: PBKDF2 password hashing, login rate limiting, HttpOnly cookies, and Origin checks come standard, with optional TOTP two-factor authentication and passwordless Passkey login (implemented purely with the standard library).
- **Operator-friendly out of the box**: responsive layout, three languages, light and dark themes, UTC+8 by default, full JSON backup and restore, and one-command Docker deployment.

---

## 📑 Table of Contents

- [Features](#features)
- [1. Quick Start Locally](#1-quick-start-locally)
- [2. Docker Deployment (Recommended)](#2-docker-deployment-recommended)
- [3. Public Deployment (HTTPS Reverse Proxy)](#3-public-deployment-https-reverse-proxy)
- [4. Configuration](#4-configuration)
- [5. Backup and Restore](#5-backup-and-restore)
- [6. FAQ](#6-faq)
- [7. Data Sources and Copyright](#7-data-sources-and-copyright)
- [8. Technology Stack](#8-technology-stack)
- [9. Project Structure](#9-project-structure)
- [10. Contributing](#10-contributing)
- [11. License](#11-license)

---

## Features

| Module | Capability |
| --- | --- |
| Dashboard | Total domains, expiring soon, expired, SSL alerts, annual cost (optionally estimated in a base currency while retaining original-currency details), grouping / registrar distribution, expiring-soon list, recent changes, and notifications |
| Domain list | Multi-condition filters, advanced filters, custom views, bulk edit / delete, sorting by expiration / SSL expiration / price / domain, click a domain name to copy it, click the icon to open in a new tab |
| Collection | RDAP → WHOIS automatic fallback, SSL certificate inspection, DNS / HTTP health checks; dedicated RDAP for doma.in (ccTLD) and dedicated WHOIS for FurryBox |
| Reminders | Expiration reminders at 30/15/7/3/1 days, SSL on the same milestones, only once after expiry; per-domain custom reminder days; email / Telegram / Webhook |
| Import & export | CSV import (Chinese or English headers, UTF-8/GBK, currency symbols supported), full-field export; Cloudflare / DNSHE registrar API sync |
| Cost | CNY / USD / EUR / GBP / HKD / JPY and more; original-currency prices are stored as the contract price; optionally set a base currency and show "original + estimate" side by side |
| Data | Registration date converted to "held for X years X months", snapshot comparison, change history, audit log; 16-column CSV export (including currency, reminder days, and monitoring scope) |
| Security | Password login (PBKDF2), optional TOTP two-factor authentication with one-time recovery codes, optional passwordless Passkey login (WebAuthn), HttpOnly/SameSite cookies, login rate limiting, Origin checks, security headers |
| Experience | Simplified Chinese / Traditional Chinese / English, light and dark themes, responsive layout, configurable timezone (UTC+8 by default), fixed header on mobile |
| Operations | Full backup / restore (configuration plus all data tables), Docker and health checks |

---

## 1. Quick Start Locally

### Prerequisites

- Python 3.10 or newer (standard library only, no `pip install` needed)
- Internet access (for WHOIS / RDAP / SSL collection; you can still use the ledger offline, just without collected data)

### Start

```bash
git clone <your-repository-url> domain-manager
cd domain-manager
python3 server.py
```

It listens on `127.0.0.1:8765` by default. Open:

```
http://127.0.0.1:8765
```

Press `Ctrl+C` to stop. Data lives in the `data/` directory and survives restarts.

To change the bind address or port:

```bash
HOST=0.0.0.0 PORT=9000 python3 server.py
```

### First Login

On first start, the terminal prints a **one-time setup token**:

```
首次设置密码需要令牌：xxxxxxxxxxxx
```

Enter that token on the login page to set your password. The token is also written to `data/setup_token` with permissions `600`, and is deleted automatically once the password is set.

To use your own token, set the environment variable before starting:

```bash
export SETUP_TOKEN="your-one-time-token"
python3 server.py
```

---

## 2. Docker Deployment (Recommended)

The project ships a `Dockerfile` and `docker-compose.yml`. The image is based on `python:3.13-slim`, fixes permissions on the mounted data directory at startup, and then drops to a non-root user. A GitHub Actions workflow also builds and publishes multi-architecture images (`linux/amd64` and `linux/arm64`) to GitHub Container Registry (GHCR).

### Use the published image (fastest, no clone needed)

Image: `ghcr.io/crayonxiaoxin/domain-manager:latest`

```bash
mkdir domain-manager && cd domain-manager
docker run -d --name domain-manager \
  -p 8765:8765 \
  -v "$(pwd)/data:/app/data" \
  -e HOST=0.0.0.0 \
  --restart unless-stopped \
  ghcr.io/crayonxiaoxin/domain-manager:latest
```

Or use the Compose file from the repository:

```bash
curl -O https://raw.githubusercontent.com/crayonxiaoxin/Domain-Manager/main/docker-compose.ghcr.yml
docker compose -f docker-compose.ghcr.yml up -d
```

Find the first-setup token with `docker logs domain-manager`. If the GHCR package still shows as private, go to the package page and choose `Settings → Change visibility → Public` (packages published from public repositories are public by default).

### Build locally / Docker Compose

```bash
cd domain-manager
docker compose up -d --build
```

Visit `http://<server-ip>:8765`. Find the first-setup token with `docker logs domain-manager`.

View logs / stop:

```bash
docker logs -f domain-manager
docker compose down
```

### Data Persistence

`docker-compose.yml` mounts the host's `./data` to `/app/data` in the container. The database, configuration, and login state all live there. Upgrading or recreating the container will not lose data; back up that directory before rebuilding.

### Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `HOST` | `127.0.0.1` | Bind address. Must be `0.0.0.0` inside Docker (Compose already sets this) |
| `PORT` | `8765` | Listen port |
| `SETUP_TOKEN` | Auto-generated | Custom first-setup token, useful for automated deployment |
| `COOKIE_SECURE` | Off | Set to `1` behind HTTPS, otherwise the login cookie will not be sent |
| `TRUST_PROXY` | Off | Set to `1` behind a reverse proxy to take the real IP from `X-Forwarded-For` (used for rate limiting) |
| `ALLOWED_ORIGINS` | Same-origin only | Extra Origin allowlist, comma-separated, e.g. `https://dm.example.com` |

### Plain `docker run` (local build)

```bash
docker build -t domain-manager:latest .
docker run -d --name domain-manager \
  -p 8765:8765 \
  -v "$(pwd)/data:/app/data" \
  -e HOST=0.0.0.0 \
  --restart unless-stopped \
  domain-manager:latest
```

---

## 3. Public Deployment (HTTPS Reverse Proxy)

The system is designed for local use by default. Exposing it to the public internet **requires** an HTTPS reverse proxy and the corresponding environment variables; otherwise login cookies and rate limiting will not work correctly.

Example: Nginx + Let's Encrypt, proxying `https://dm.example.com` to local port 8765:

```nginx
server {
    listen 443 ssl http2;
    server_name dm.example.com;

    ssl_certificate     /etc/letsencrypt/live/dm.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/dm.example.com/privkey.pem;

    location / {
        proxy_pass http://127.0.0.1:8765;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Also enable the following in `docker-compose.yml` under `environment`:

```yaml
COOKIE_SECURE: "1"
TRUST_PROXY: "1"
ALLOWED_ORIGINS: "https://dm.example.com"
```

Then recreate the container with `docker compose up -d`.

> **BT Panel (宝塔) users**: under **Site → Settings → Reverse Proxy**, make sure the target URL is `http://127.0.0.1:8765`. The default BT template often hardcodes `proxy_set_header Host 127.0.0.1;` — change that line to `proxy_set_header Host $host;` and add `proxy_set_header X-Forwarded-Host $host;` plus `proxy_set_header X-Forwarded-Proto $scheme;`. Otherwise the backend sees `127.0.0.1` as the Host and the first setup will fail with "request origin not allowed (CSRF check failed)". If you cannot change the proxy yet, set `ALLOWED_ORIGINS: "https://your-domain.com"` as a temporary workaround.

**Security notes**

- Do not expose port 8765 directly to the internet. Only let the reverse proxy reach it (bind to `127.0.0.1` or restrict with a firewall).
- The first-setup token is only for setting the password. Once set, use a strong password and store it carefully.
- `data/` contains password hashes, sessions, TOTP secrets, and notification credentials. Make it readable only by the running user, and never commit it to Git.
- For public deployment, enable TOTP under **Settings → Two-Factor Authentication**. This is the only measure that actually stops brute-force attempts beyond a password alone; adding a username does not provide equivalent protection.

### Enable Two-Factor Authentication (TOTP)

Under **Settings → Two-Factor Authentication → Start Setup**, generate a secret, then **scan the QR code on the page** with an authenticator app (Google Authenticator, Microsoft Authenticator, 1Password, Authy, etc.). If you cannot scan it, copy the `otpauth://` link or enter the secret manually, then enter the 6-digit code to finish enabling it.

- The QR code is generated by the built-in `qrcode.py` using only the standard library (byte mode / error correction level M / versions 1–10). No third-party service is involved and the secret never leaves your instance.
- Standard RFC 6238: HMAC-SHA1 / 30-second step / 6 digits, with one time window of clock skew allowed in each direction.
- Once enabled, login requires both your password and the 6-digit code. `data/auth.json` stores only the TOTP secret; recovery codes are stored only as hashes.
- Enabling generates **8 one-time recovery codes**, shown on screen only once. Save them offline. If you lose your phone, a recovery code lets you log in; each code is invalidated after use.
- Regenerating recovery codes or disabling 2FA requires **your access password plus a current code or recovery code**, and the action is written to the audit log.
- Secrets and recovery codes are stored in `data/auth.json` and are **not included in JSON backups** (backups contain only configuration and business data). When migrating servers, back up the entire `data/` directory and re-verify TOTP in the new environment; if you filled in recovery codes you can regenerate them after logging in.

### Enable Passkey (Passwordless Login)

Under **Settings → Passkey**, enter an optional name and your access password, then click **Add Passkey** and confirm with your fingerprint, face, or device PIN when prompted. After registration, the login page will show a **Sign in with Passkey** button that verifies your identity without a password.

- Standard WebAuthn flow: the server derives the RP ID and Origin from the current Host and issues a one-time challenge valid for 5 minutes. The challenge, origin, and RP ID hash returned by the client must all validate.
- Supports ES256 (P-256 elliptic curve) and RS256. Signature verification is done in the built-in `webauthn.py` using only the standard library (including a minimal CBOR decoder), with **no third-party dependency, no network call, and no external service**.
- The private key stays only on your device or hardware key. The server stores only the **public key** in `data/auth.json`, so a leak cannot be reversed into the private key.
- Registering and deleting a Passkey both require **re-entering your access password**, so a logged-in-but-unattended session cannot be abused. These actions are written to the audit log.
- Signature counters are checked: if an authenticator returns a decreasing counter, it is treated as a possible key clone and login is rejected.
- Passkey credentials, like TOTP secrets, live in `data/auth.json` and are **not included in JSON backups**. Migrating servers requires backing up the whole `data/` directory. Changing the domain / RP ID invalidates existing Passkeys and requires re-registration.
- **Compatibility**: requires a browser and device with WebAuthn support (recent Chrome / Edge / Safari / Firefox, macOS Touch ID, Windows Hello, Android biometrics, YubiKey, etc.). If unsupported, the button hides automatically and password login still works.
- **Recommendation**: Passkey and TOTP serve different purposes — Passkey is convenient and phishing-resistant, while TOTP works across devices. You can enable both; at login you choose one (Passkey or password + TOTP) and do not need to enter both. It is still wise to keep a strong password as the ultimate fallback.

---

## 4. Configuration

All settings are changed on the **Settings** page and stored in `data/config.json` with permissions `600`. Main options:

| Setting | Default | Description |
| --- | --- | --- |
| `timezone` | `+08:00` | Display timezone. Stored in UTC, displayed per this setting. Fixed offsets such as `+08:00` / `-05:00` are supported (no DST) |
| `warning_days` | `30,15,7,3,1` | Expiration reminder milestones, reminded once on the day only |
| `ssl_warning_days` | `30` | SSL certificate alert window |
| `check_interval_hours` | `6` | Background automatic check interval |
| `notify_on_check` | On | **Master switch for sending reminders after a check.** When off, checks still run and data still updates, but no expiration / SSL / anomaly notifications are pushed |
| `change_alerts_enabled` | On | Alert when key fields change (independent of the master switch above) |
| `email` / `telegram` / `webhook` | Off | Notification channels; enable at least one to receive reminders |
| `registrars` | Off | Cloudflare (API Token) and DNSHE (API Key/Secret) sync |
| `advanced` | All on | WHOIS / SSL / DNS collection switches |
| `fx` | CNY / off | Currency conversion: `base_currency`, `auto_convert` for daily online fetch, and `manual_rates` |

**Reminder rules at a glance**

- Expiration reminders fire once each at 30/15/7/3/1 days — not every day.
- SSL uses the same milestones; both expired domains and expired SSL certificates are reminded only once.
- An individual domain can override global reminder days with its own **Reminder Days** (e.g. `180` means remind half a year ahead).
- Domains marked **Abandoned** or with monitoring scope **SSL Only** do not participate in expiration reminders. Domains whose expiration date has passed stop being collected automatically (manual **Check** still forces a lookup).

**Currency conversion boundaries**

- Original-currency prices and `currency` are always the source of truth. Converted values are display-only for comparison and are **never written back to the ledger**.
- Off by default. When **Auto-update exchange rates daily** is on, the first use of each day fetches rates once and caches them in `data/fx.json`. A failed fetch falls back to the previous cache and never blocks any feature.
- Manual rates are written as "1 unit of foreign currency = X base currency" and take priority over the automatic cache. In a fully offline setup, just fill in manual rates.
- The list price column shows the original currency and an `≈ base currency` estimate side by side (the estimate is visually de-emphasized). The dashboard shows the converted total and labels the rate date in a tooltip; original-currency breakdowns are always retained.

---

## 5. Backup and Restore

The **Import / Export** page provides full backup and restore. A backup is a JSON file containing:

- All data tables: domains, notification logs, check logs, snapshots, change events, one-time reminder markers
- Full configuration (including notification channels and registrar credentials)
- Export time and format version

**Recommendation**: export a backup before upgrading, migrating, or rebuilding a container. Restore overwrites current data, so verify the backup file first.

CSV export is pure data (domain, group, registrar, hosting, dates, price, currency, monitoring scope, etc.) and is suited for moving to another system or working in a spreadsheet. Only the JSON backup includes configuration and full state.

Note: login credentials (password hashes, TOTP secrets, recovery codes, sessions) are security data and are **not** in the JSON backup. Back up the entire `data/` directory when migrating.

---

## 6. FAQ

**Q: A check finishes quickly but the list has no data?**
First confirm that WHOIS / SSL / DNS are all enabled under **Settings → Advanced Collection**, and that the machine can reach the internet. Falling back from RDAP to WHOIS is normal.

**Q: I am not receiving reminders?**
Check in order: ① **Send reminders after check** is enabled; ② at least one notification channel is enabled and correctly configured — use **Test Notification** on the Settings page to verify; ③ reminders trigger on exact milestones (e.g. day 30), not daily.

**Q: Dates are off by one day?**
The system stores everything in UTC and displays in the configured timezone. Confirm **Settings → Timezone** is `+08:00`. Fixed offsets do not observe DST; adjust the offset manually if you need to follow daylight saving time.

**Q: Is it still "local" if deployed to a server?**
Yes. "Self-hosted / local-first" means you control your own data and do not depend on a third-party SaaS — it has nothing to do with where the process runs. Running on your own computer is local running; running on your own VPS is self-hosting; both are in the same category. Only handing your data to someone else's platform takes it out of that category. The "Quick Start Locally" chapter is simply the shortest path to get started; public deployment in chapter 3 is another way to run the same system.

**Q: No verification code field appears on the login page after enabling 2FA?**
Refresh the page (the backend `/api/auth/status` returns `totp_enabled`) and the field will appear. Enter the 6-digit code; if your phone is unavailable, enter any unused recovery code (`XXXXX-XXXXX`).

**Q: The authenticator code is always wrong?**
Make sure the authenticator is set to TOTP / time-based, SHA1, 6 digits, 30 seconds, and that the server and phone clocks are in sync (about 30 seconds of skew is allowed). If it still fails, log in with a recovery code and regenerate the secret on the Settings page.

**Q: There is no "Sign in with Passkey" button on the login page?**
The button appears only when **at least one Passkey is registered** and **the browser supports WebAuthn**. If none is registered, add one under **Settings → Passkey** first. If it is registered but still hidden, check browser support (recent Chrome / Edge / Safari / Firefox).

**Q: Passkey registration reports an RP ID / origin error?**
WebAuthn requires a stable access domain: the RP ID is derived from the Host you are visiting. Always use the **same domain or IP** and do not switch between `127.0.0.1`, `localhost`, and a LAN IP — changing the access address invalidates existing Passkeys and requires re-registration at the new address.

**Q: Can Passkey and TOTP be used together?**
Yes. They are independent: Passkey is for passwordless login, TOTP is a second factor on top of your password. After enabling Passkey, login is either/or (Passkey or password + TOTP); you do not need both.

**Q: Does currency conversion write online data into domain prices?**
No. It only generates display-layer estimates; original-currency prices and their currency codes are unchanged. Networking is off by default; when enabled, the cache is written locally to `data/fx.json` and falls back to the last cache on failure. For fully offline use, just fill in manual rates.

**Q: Why are there two numbers for the same price?**
The first is the contract price in its original currency, and the second is a base-currency estimate prefixed with `≈`, styled more subtly. Rate fluctuations affect only the estimate; the ledger is never modified and history is never recalculated with today's rate.

**Q: I log in inside Docker and get signed out immediately?**
When using an HTTPS reverse proxy without `COOKIE_SECURE=1`, the cookie will not be sent. Also confirm `TRUST_PROXY=1` is enabled.

**Q: After enabling the reverse proxy, first setup says "request origin not allowed (CSRF check failed)"?**
The browser sends `Origin: https://your-domain.com`, but the proxy rewrites the `Host` seen by the backend to `127.0.0.1:8765`, so the server treats them as different origins. Pass through `Host $host`, `X-Forwarded-Host $host`, and `X-Forwarded-Proto $scheme` in the proxy config. Newer images read `X-Forwarded-Host` when `TRUST_PROXY=1`. As a temporary workaround, set `ALLOWED_ORIGINS: "https://your-domain.com"`. On rejection, the container log prints the received `Origin` and the public `Host` for comparison.

**Q: Is there a prebuilt Docker image?**
Yes. GitHub Actions automatically builds `linux/amd64` / `linux/arm64` images and publishes them to GHCR on every push to `main` or `v*` tag: `ghcr.io/crayonxiaoxin/domain-manager:latest`. Use the `docker-compose.ghcr.yml` above or the `docker run` command to start instantly without cloning the repository. If the package shows as private, change its visibility to Public in the GHCR package settings.

**Q: The container exits with `sqlite3.OperationalError: unable to open database file`?**
The mounted `./data` directory on the host has the wrong owner, so the non-root user inside the container cannot write to it. The new image tries to `chown` `/app/data` to UID/GID `10001` at startup. If your host filesystem (some NAS / control-panel mounts) does not allow `chown` from inside the container, run this on the host first:

```bash
mkdir -p data
chown -R 10001:10001 data
```

Then restart the container. Do not put `data` on a read-only mount or a filesystem that does not support permissions.

**Q: After a few days the page shows "first visit / set password" again and `/api/health` returns 500 / `PermissionError`?**
Almost always the `data/` directory or one of its files was changed back to root ownership (common with BT panel file manager, host scheduled tasks, or recreating the container from an older image). **Do not set a new password yet** — that may overwrite the original `auth.json`. On the host, run:

```bash
cd <your compose directory>
chown -R 10001:10001 data
chmod -R u+rwX data
docker pull ghcr.io/crayonxiaoxin/domain-manager:latest
docker compose -f docker-compose.ghcr.yml up -d --force-recreate
```

Then verify as the app user:

```bash
docker exec -u 10001 domain-manager sh -c 'id; ls -lan /app/data'
docker exec -u 10001 domain-manager python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8765/api/health').read().decode())"
```

Newer images make the health check independent of `data/config.json`, so it no longer returns 500 on permission errors. When `auth.json` cannot be read, the log now prints the exact reason and the login page shows a permission warning instead of silently falling back to the first-setup screen.

**Q: I updated the code but nothing changed?**
Backend `.py` changes require a service / container restart. Frontend `style.css`, `i18n.js`, and `app.js` are versioned by content hash: the server rewrites their URLs to `/static/app.js?v=<content-hash>`. When a file changes the hash changes, so the URL changes and browsers and proxies fetch it again — **a normal refresh is enough; no hard refresh or cache clearing is needed**. Assets with `?v=` can be cached for a long time; assets without a version are still served with caching disabled.

**Q: Which domain suffixes can be queried?**
Generic RDAP via rdap.org / IANA bootstrap; suffixes operated by doma.in use the dedicated `rdap.cctld.com`; FurryBox domains use `whois.furry.box`. When RDAP returns 404 for a suffix, the program automatically falls back to legacy WHOIS.

---

## 7. Data Sources and Copyright

This project does not bundle or distribute any third-party domain database or paid data. All information is queried on demand in your own instance and only query results are stored. The external sources actually accessed by the program are listed below so you can assess terms of use and data reliability.

### 7.1 Domain Registration Information (WHOIS / RDAP)

| Source | Purpose | Notes |
| --- | --- | --- |
| `rdap.org` | RDAP entry point for generic suffixes | RDAP is the IETF-standardized replacement for WHOIS; rdap.org provides public bootstrap services; returned content is provided by the respective registry / registrar |
| `rdap.cctld.com` | Dedicated RDAP for suffixes operated by doma.in | These suffixes are not in the generic RDAP bootstrap, so the program connects directly to the RDAP service provided by their operator |
| `whois.iana.org` | Bootstrap for legacy WHOIS servers | First asks IANA for the authoritative WHOIS server of a suffix, then queries that server on port 43; used only as a fallback when RDAP fails |
| WHOIS servers of registries / registrars | Fallback for registrant, expiration date, and other fields | Determined by the IANA bootstrap result; not data owned by this project |
| `whois.furry.box` | FurryBox domain queries | Connects directly to the WHOIS service provided by FurryBox itself (HTML page parsing) |

- Registration information returned by these interfaces (including registrant, registrar, dates, etc.) is **owned by the respective registry / registrar**. This project only reads and displays it locally; it does not resell, redistribute, or claim any rights over it.
- Query frequency is subject to each service's rate limits. The program only makes requests when you manually click **Check** or a scheduled task triggers, and does not bulk crawl. If a provider restricts access, the corresponding fields are left empty or marked "Unknown".
- Accuracy and timeliness are governed by the **registrar / registry control panel**. This system shows a snapshot at query time for management reference only and is not legal or transaction evidence.

### 7.2 SSL Certificate Information

Certificate validity and issuer do not come from a third-party API. The program performs a TLS handshake directly against your domain on port `443` and reads the certificate fields. The data comes from the target site itself and passes through no intermediate data vendor.

### 7.3 DNS Resolution Status

Determines whether a domain resolves using the local system's DNS resolver (`getaddrinfo`), without relying on an external DNS query service.

### 7.4 Registrar Platform Sync (Requires Your Own Credentials)

| Platform | Endpoint | Notes |
| --- | --- | --- |
| Cloudflare | `api.cloudflare.com/client/v4/zones` | Uses your API Token to fetch the account's zone list |
| DNSHE | `api005.dnshe.com` (`domain_hub` endpoint) | Uses your API Key / Secret to fetch the free-domain list |

- These credentials are stored only in your own `data/config.json` and are used solely to make authorized requests to the corresponding platform. This project does not upload or relay your credentials.
- Endpoint availability, returned fields, and call quotas are determined by the respective platform. This project is not affiliated with those platforms.

### 7.5 Exchange Rate Data

| Source | Purpose | License / Notes |
| --- | --- | --- |
| `api.frankfurter.app` | Primary source | Open-source project; rates are based on reference rates published by the European Central Bank (ECB); updated daily |
| `open.er-api.com` | Fallback source | Used when the primary source fails |

- Networking is off by default. When enabled, rates are fetched once on first use each day and cached in `data/fx.json`; a failed fetch reuses the last cache.
- Rates are a **display-layer estimate** only. Contract prices in original currencies are never rewritten, and historical data is never recalculated with today's rates.
- Rates are for reference only and do not constitute a financial quote or settlement basis.

### 7.6 Notification Channels

Email goes through the SMTP server you configure; Telegram uses the Bot API at `api.telegram.org`; Webhook posts to the custom URL you provide. Message content is generated by yourself. This project does not send your domain data to third parties unless you actively configure a channel.

### 7.7 Fonts and Icons

- **Font**: the interface uses [Space Grotesk](https://fonts.google.com/specimen/Space+Grotesk), loaded via the Google Fonts CDN and licensed under the **SIL Open Font License 1.1**. It may be freely used and redistributed. If Google Fonts is unreachable, the page automatically falls back to system fonts without losing functionality.
- **Brand icon**: `static/logo.svg` and the geometric "D" mark embedded in the interface are original designs for this project and are used with the project.
- **Icon drawing**: all functional icons are hand-drawn inline SVG paths. No third-party icon library or icon font is included, so no additional license applies.

### 7.8 Scope of Use

- This system is a personal / self-hosted domain asset management tool. Query results are stored only in your own instance.
- Please comply with the terms of service and rate limits of each data source. Do not use it for large-scale commercial data resale or to bypass access restrictions.
- This project is not responsible for the availability, accuracy, or term changes of these external services. If a service changes, the corresponding feature may stop working and you will need to follow up yourself.

---

## 8. Technology Stack

- **Backend**: Python 3.10+ standard library (`http.server`, `sqlite3`, `urllib`, `ssl`, `socket`, `smtplib`, `hashlib`, `hmac`), no third-party dependencies. TOTP, QR codes (`qrcode.py`), currency conversion (`fx.py`), and WebAuthn/Passkey (`webauthn.py`, including P-256 verification and a minimal CBOR decoder) are all implemented in-house.
- **Frontend**: plain HTML / CSS / JS, no build step. Hash routing, localStorage, and CSS-variable theming.
- **Storage**: SQLite (`data/domains.db`); configuration and sessions in JSON (`data/config.json`, `data/auth.json`).
- **Deployment**: Docker / Docker Compose, `python:3.13-slim` base image, non-root runtime, with health checks.

---

## 9. Project Structure

```
domain-manager/
├── server.py          # HTTP server and API routes
├── storage.py         # SQLite schema, CRUD, backup/restore, audit
├── scheduler.py       # Scheduled tasks, check flow, reminder evaluation
├── collectors.py      # RDAP/WHOIS, SSL, DNS collection
├── notifiers.py       # Email / Telegram / Webhook
├── registrars.py      # Cloudflare / DNSHE sync adapters
├── importer.py        # CSV parsing
├── config.py          # Configuration I/O and timezone utilities
├── fx.py              # Rate fetching, local cache, manual override, conversion
├── auth.py            # Login, sessions, setup token, TOTP recovery codes, Passkey credentials and challenges
├── webauthn.py        # Pure-stdlib WebAuthn: CBOR decoding, ES256/RS256 verification, structure checks
├── qrcode.py          # Pure-stdlib QR generation (scanning TOTP secrets)
├── static/            # Frontend pages, styles, scripts, i18n, brand icon logo.svg
├── docs/screenshots/  # Sanitized screenshots for the README
├── data/              # Runtime data (database / config / sessions / FX cache), must be persisted, gitignored
├── docker-entrypoint.sh      # Fix data permissions at startup, then drop to appuser
├── Dockerfile
├── docker-compose.yml        # Local build deployment
├── docker-compose.ghcr.yml    # Deploy with the published GHCR image
├── .github/workflows/
│   └── docker-publish.yml     # Build and push multi-arch image to GHCR
├── LICENSE            # MIT License
├── README.md
└── README.en.md
```

---

## 10. Contributing

Issues and Pull Requests are welcome. Before submitting:

- **Keep it dependency-free**: prefer the Python standard library for new backend capabilities. If a third-party library is truly needed, explain why in an Issue first.
- **Security-related changes**: include tests or a verification method for authentication, sessions, WebAuthn, and cryptographic code to avoid regressions.
- **Frontend changes**: add new copy to all three languages in `static/i18n.js` (Simplified Chinese / Traditional Chinese / English).
- **Validate locally**: run `python3 -m py_compile *.py` and `node --check static/app.js`, and confirm `/api/health` is healthy.
- **Never commit sensitive data**: `data/` is already in `.gitignore`. Do not commit real domains, passwords, tokens, or screenshots. Use sanitized data for README screenshots.

Feature suggestions, bug reports, and documentation improvements are equally welcome.

---

## 11. License

This project is open source under the [MIT License](LICENSE). You may freely use, modify, and distribute it as long as the copyright notice is retained.

The Space Grotesk font is licensed under the SIL Open Font License 1.1. The brand icon and inline functional icons are original to this project. Copyright and terms for external data sources are described in [Chapter 7](#7-data-sources-and-copyright).

---

<div align="center">

**If this project helps you, please give it a Star ⭐.**

</div>
