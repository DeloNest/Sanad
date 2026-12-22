# Sanad

[![Release](https://img.shields.io/github/v/release/DeloNest/Sanad?style=flat-square&color=18181b)](https://github.com/DeloNest/Sanad/releases)
[![Obtainium](https://img.shields.io/badge/Android-Obtainium-18181b?style=flat-square)](obtainium://add/https://github.com/DeloNest/Sanad)
[![Docker](https://img.shields.io/badge/Docker-amd64%20%7C%20arm64-18181b?style=flat-square)](https://github.com/DeloNest/Sanad/pkgs/container/sanad-core)

A self-hosted personal assistant platform built around privacy, explicit user approval, and full control over models, integrations, and connected devices.

---

## Architecture

Sanad is split into two components:

- **Host:** Runs on your own machine or server, manages model connections, encrypted secrets, tasks, memory, integrations, and approval policies, and launches a guided 4-step **Setup Wizard** on first run.
- **Client:** Connects to your Host to chat, review approvals, and sync notifications. Currently available as an **Android Client** (with automatic updates via Obtainium) and a **Web Client** (served directly from the Host when Web Client sharing is enabled in Host settings).

---

## Installation & Setup

### 1. Host — Windows Desktop App (Native Window)
Best for personal use on Windows without opening a browser.

1. Download `SanadDesktopSetup-v*.exe` from [Releases](https://github.com/DeloNest/Sanad/releases/latest).
2. Run the installer. Sanad opens in its own frameless native window with built-in Host core.
3. Complete the 4-step Setup Wizard (administrator account, model provider, preferences / Web Client sharing, and Android QR pairing).
4. **Updates:** Download and run the newer `SanadDesktopSetup-v*.exe` over your existing installation — all data in `%LOCALAPPDATA%\Sanad` is preserved.

---

### 2. Host — Windows Server (Background Service + Web UI)
Best for running Sanad in the background on a Windows machine and accessing it from any browser.

1. Download `SanadServerSetup-v*.exe` from [Releases](https://github.com/DeloNest/Sanad/releases/latest).
2. Run the installer. Sanad Server starts in the system tray and opens `http://127.0.0.1:8000` in your browser for initial setup.
3. Enable **Web Client Sharing** in the Setup Wizard or Security settings to access it from other devices on your network or via a tunnel.
4. **Updates:** Install the newer `SanadServerSetup-v*.exe` directly; your `.env` and database remain intact.

---

### 3. Host — Linux Server (Web Only, `.deb` + `systemd`)
Headless web server edition for Debian / Ubuntu servers.

1. Download and install the `.deb` package from [Releases](https://github.com/DeloNest/Sanad/releases/latest):
   ```bash
   curl -LO https://github.com/DeloNest/Sanad/releases/latest/download/sanad_2.2.0_all.deb
   sudo dpkg -i sanad_2.2.0_all.deb
   ```
   The package automatically creates the `sanad` service user, sets up `/opt/sanad/.venv`, generates random encryption keys in `/opt/sanad/.env`, and starts `sanad.service`.
2. Open `http://<server-ip>:8000` in your browser to complete the Setup Wizard.
3. **Service management & updates:**
   ```bash
   sudo systemctl status sanad.service
   # To update: download the new .deb and run sudo dpkg -i sanad_<version>_all.deb
   ```

---

### 4. Host — Docker / Docker Compose (`amd64` & `arm64`)
Multi-architecture image published automatically to GitHub Container Registry (`ghcr.io/delonest/sanad-core:latest`).

1. Create a folder and generate your `.env` secrets:
   ```bash
   mkdir sanad && cd sanad
   cat <<EOF > .env
   ENC_KEY=$(openssl rand -hex 32)
   JWT_SECRET=$(openssl rand -hex 32)
   PEPPER=$(openssl rand -hex 32)
   SANAD_PORT=8000
   EOF
   ```
2. Save the following as `docker-compose.yml` (or extract `Sanad-docker-v*.zip` from [Releases](https://github.com/DeloNest/Sanad/releases/latest)):
   ```yaml
   name: sanad

   services:
     core:
       image: ghcr.io/delonest/sanad-core:latest
       labels:
         - "com.centurylinklabs.watchtower.enable=true"
       command: ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
       environment:
         APP_ENV: "prod"
         DATABASE_URL: "sqlite+aiosqlite:////data/sanad.db"
         ENC_KEY: "${ENC_KEY}"
         JWT_SECRET: "${JWT_SECRET}"
         PEPPER: "${PEPPER}"
         EMBEDDED_WORKER: "true"
         AUTO_INIT_DB: "true"
         BROWSER_WS_ENDPOINT: "ws://browser:3000"
       ports:
         - "${SANAD_PORT:-8000}:8000"
       volumes:
         - data:/data
         - exports:/exports
       user: "10001:10001"
       read_only: true
       tmpfs: ["/tmp"]
       cap_drop: [ALL]
       security_opt: ["no-new-privileges:true"]
       healthcheck:
         test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/readyz')"]
         interval: 30s
         timeout: 5s
         retries: 3
       restart: unless-stopped
       networks: [internal]

     browser:
       image: mcr.microsoft.com/playwright/python:v1.51.0-noble
       command: ["npx", "-y", "playwright@1.51.0", "run-server", "--port", "3000", "--host", "0.0.0.0"]
       volumes:
         - browser_profile:/profile
       cap_drop: [ALL]
       security_opt: ["no-new-privileges:true"]
       shm_size: "1gb"
       restart: unless-stopped
       networks: [internal]

   volumes:
     data:
     exports:
     browser_profile:

   networks:
     internal:
       internal: false

   x-casaos:
     architectures: [amd64, arm64]
     main: core
     title:
       en_us: Sanad
     tagline:
       en_us: Self-hosted personal assistant
     icon: https://raw.githubusercontent.com/DeloNest/Sanad/main/web/public/icon-512.png
     category: Utilities
     port_map: "8000"
     scheme: http
     index: /
   ```
3. Start the containers:
   ```bash
   docker compose up -d
   ```
4. Open `http://<server-ip>:8000` in your browser and finish the Setup Wizard.
5. **Updating Docker:**
   ```bash
   docker compose pull && docker compose up -d
   ```
   Automatic updates are also supported out of the box if you run [Watchtower](https://containrrr.dev/watchtower/) (`com.centurylinklabs.watchtower.enable=true`).

---

### 5. Client — Android (Obtainium)
1. Install [Obtainium](https://github.com/ImranR98/Obtainium/releases) on your Android phone.
2. Tap **Add App** and enter:
   ```text
   https://github.com/DeloNest/Sanad
   ```
3. Obtainium downloads the signed `Sanad.apk` release and updates it automatically whenever a new version is published.
4. Open Sanad on Android, grant Notification Access, and scan the pairing QR code displayed in the Host Setup Wizard (or under **Security -> Pair New Device**).

---

### 6. Client — Web Client (Browser)
When **Web Client Sharing** is enabled in the Host settings, open your Host's LAN URL (`http://<host-ip>:8000`) or your custom HTTPS domain / Cloudflare Tunnel URL from any browser and sign in with your administrator credentials or Passkey.

---

## Core Capabilities

- **Human-in-the-Loop Approvals:** External actions require explicit approval bound to the exact recipient and SHA-256 payload hash, with automatic DLP redaction before hashing.
- **Multi-Provider Models:** Configure DeepSeek, Claude, OpenAI, Gemini, OpenRouter, Groq, or local Ollama, fetch live available models directly from the provider, and track daily token usage.
- **Integrations:** Connect external services with AES-256-GCM encrypted credential storage.
- **Isolated Browser:** Dedicated Playwright Chromium profile with domain allowlist, DNS-resolved SSRF protection, live frame viewer, and manual takeover for login/QR/CAPTCHA.
- **Persistent Memory & Scheduling:** View, edit, and delete preferences and schedule tasks in natural language.
- **Profile & Security Controls:** Administrator profile and password management, Passkey (WebAuthn) login, QR device pairing, instant device revocation, emergency kill switch, and hash-chained audit logs.

---

## Repository Structure

```text
├── server/       # Host core (FastAPI, async task queue, approvals, security, integrations)
├── web/          # Setup Wizard and Web Client (React, TypeScript, Vite)
├── android/      # Android Client (Kotlin, Jetpack Compose, Obtainium)
├── installers/   # Windows Desktop & Server installers (.exe / Inno Setup) and Linux .deb
├── deploy/       # Docker Compose configuration and update script
├── scripts/      # Backup, restore, and safe update with automatic rollback
└── shared/       # Shared design tokens and schemas
```
