<p align="right"><strong>English</strong> | <a href="README.ar.md">العربية</a></p>

# Sanad

A self-hosted personal assistant platform built around privacy, explicit user approval, and full control over models, integrations, and connected devices.

[Latest Release](https://github.com/DeloNest/Sanad/releases/latest) · [Container Image (GHCR)](https://github.com/DeloNest/Sanad/pkgs/container/sanad-core)

## Architecture

Sanad is split into two components:

- **Host:** Runs on your own machine or server, manages model connections, encrypted secrets, tasks, memory, integrations, and approval policies, and launches a guided 4-step **Setup Wizard** on first run.
- **Client:** Connects to your Host to chat, review approvals, and sync notifications. Available as an **Android Client** (with automatic updates via Obtainium) and a **Web Client** (served directly from the Host when Web Client sharing is enabled in Host settings).

## Installation and Setup

### 1. Host — Windows Desktop App (Native Window)
Best for personal use on Windows without opening a browser.

1. Download `SanadDesktopSetup-v*.exe` from [Releases](https://github.com/DeloNest/Sanad/releases/latest).
2. Run the installer. Sanad opens in its own native window with the built-in Host core.
3. Complete the 4-step Setup Wizard (administrator account, model provider, preferences / Web Client sharing, and Android QR pairing).
4. **Updates:** Download and run the newer `SanadDesktopSetup-v*.exe` over your existing installation; all data in `%LOCALAPPDATA%\Sanad` is preserved.

### 2. Host — Windows Server (Background Service + Web UI)
Best for running Sanad in the background on a Windows machine and accessing it from any browser.

1. Download `SanadServerSetup-v*.exe` from [Releases](https://github.com/DeloNest/Sanad/releases/latest).
2. Run the installer. Sanad Server starts in the system tray and opens `http://127.0.0.1:8000` in your browser for initial setup.
3. Enable **Web Client Sharing** in the Setup Wizard or Security settings to access it from other devices on your network or via a tunnel.
4. **Updates:** Install the newer `SanadServerSetup-v*.exe` directly; your `.env` and database remain intact.

### 3. Host — Linux Server (Web Only, `.deb` + `systemd`)
Headless web server edition for Debian / Ubuntu servers.

1. Download and install the `.deb` package from [Releases](https://github.com/DeloNest/Sanad/releases/latest):
   ```bash
   curl -LO https://github.com/DeloNest/Sanad/releases/latest/download/sanad_5.0.0_all.deb
   sudo dpkg -i sanad_5.0.0_all.deb
   ```
   The package creates the `sanad` service user, sets up `/opt/sanad/.venv`, generates encryption keys in `/opt/sanad/.env`, and starts `sanad.service`.
2. Open `http://<server-ip>:8000` in your browser to complete the Setup Wizard.
3. **Service management and updates:**
   ```bash
   sudo systemctl status sanad.service
   # To update: download the new .deb and run sudo dpkg -i sanad_<version>_all.deb
   ```

### 4. Host — Docker / Docker Compose (`amd64` and `arm64`)
Multi-architecture image published to GitHub Container Registry (`ghcr.io/delonest/sanad-core:latest`).

1. Create a folder and generate your `.env` secrets:
   ```bash
   mkdir sanad && cd sanad
   cat <<EOF > .env
   ENC_KEY=$(openssl rand -hex 32)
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
       command: ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--loop", "asyncio"]
       environment:
         APP_ENV: "prod"
         DATABASE_URL: "sqlite+aiosqlite:////data/sanad.db"
         ENC_KEY: "${ENC_KEY}"
         JWT_SIGNING_KEY: "${JWT_SIGNING_KEY:-}"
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
       image: mcr.microsoft.com/playwright:v1.66.0-noble
       init: true
       user: "pwuser"
       working_dir: /home/pwuser
       command: ["/bin/sh", "-c", "npx -y playwright@1.66.0 run-server --port 3000 --host 0.0.0.0"]
       volumes:
         - browser_profile:/profile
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
   Automatic updates are supported if you run [Watchtower](https://containrrr.dev/watchtower/) (`com.centurylinklabs.watchtower.enable=true`).

### 5. Client — Android (Obtainium)
1. Install [Obtainium](https://github.com/ImranR98/Obtainium/releases) on your Android device.
2. Tap **Add App** and enter:
   ```text
   https://github.com/DeloNest/Sanad
   ```
3. Obtainium downloads the signed `Sanad.apk` release and updates it automatically.
4. Open Sanad on Android, grant Notification Access, and scan the pairing QR code displayed in the Host Setup Wizard (or under **Security -> Pair New Device**).

### 6. Client — Web Client (Browser)
When **Web Client Sharing** is enabled in Host settings, open your Host's LAN URL (`http://<host-ip>:8000`) or your custom HTTPS domain / Cloudflare Tunnel URL from any browser and sign in with your administrator credentials or Passkey.

## Core Capabilities (v5.0.0)

- **Bidirectional Telegram HITL & Automated Evals:** Receive Tier-2 approval cards directly in Telegram with inline Approve/Reject buttons (strictly owner-verified & hash-bound; Tier-3 stays biometric-only in the Sanad app), plus an offline evaluation suite (`make eval` -> `server/eval/run_eval.py`) integrated into CI.

- **Secure MCP Client (Model Context Protocol):** Connect HTTP/SSE or local Stdio MCP servers (Notion, GitHub, Obsidian, Home Assistant) with automatic risk tier classification — read-only (Tier 1) runs directly with `<untrusted>` isolation, while mutating/destructive tools (Tier 2/3) pass through mandatory HITL approval cards.
- **Hybrid Semantic RAG Knowledge Base:** Uploaded PDFs, Office files, and notes are automatically chunked and indexed inside SQLite (`knowledge_chunks` + `knowledge_fts` + dense vectors fused via Reciprocal Rank Fusion) with workspace scoping and citations.
- **Multimodal Vision, Parallel Tools & Multi-Engine Search:** Native image attachment analysis (Vision) on normal-sensitivity chats, concurrent `asyncio.gather` execution for read-only Tier-0 tool batches, and prioritized web search via self-hosted **SearXNG**, Tavily, Brave, or DuckDuckGo/Google News RSS.
- **Human-in-the-Loop Approvals:** External actions (replies, email sending, WhatsApp sends, calendar invites with attendees, LinkedIn apply assists, MCP mutations) require explicit approval bound to the exact recipient and SHA-256 payload hash, with automatic DLP redaction, atomic SQLite locking, and biometric enforcement for Tier-3 actions.
- **Multi-Provider Models & Local CLI:** Configure 22+ cloud providers (DeepSeek, Claude with Prompt Caching, OpenAI, Gemini, OpenRouter, Groq, xAI, Mistral, Qwen, etc.), local gateways (OmniRoute, Ollama, LM Studio, LiteLLM, vLLM), and local CLI subscriptions (`claude`, `opencode`, `gemini`, `codex`), with smart lazy tool routing and live token/cost tracking.
- **Messaging & Productivity Channels:** Bundled direct-protocol WhatsApp bridge (`bridge/whatsapp` via Baileys v7 + official Cloud API), Telegram Business Bot API, official Google & Microsoft OAuth2 (Gmail, Outlook, Calendar), and multi-account IMAP/SMTP email.
- **Isolated Browser & Live Takeover:** Dedicated Playwright Chromium profile with domain allowlist, async DNS-resolved SSRF protection, live frame viewer, inline sign-in cards, and manual takeover for login, QR, or CAPTCHA.
- **Unified Zen Inspired Theme & Clients:** Shared Light / Dark / System theme (`IBM Plex Sans Arabic` / `Cairo` / `Inter` / `JetBrains Mono`) across Web PWA (`Ctrl+K` Command Palette, Artifact Preview Drawer, built-in TTS), Windows Desktop, and native Android (Share Target for text/images/PDF, built-in TTS, Passkey/WebAuthn, single-use WebSocket tickets, instant device revocation, kill switch, and hash-chained audit logs).

## Repository Structure

```text
├── server/       # Host core (FastAPI, async task queue, HITL, security, integrations, PDF/Office)
├── web/          # Setup Wizard and Web Client PWA (React, TypeScript, Vite, Tailwind v4, shadcn/ui)
├── android/      # Android Client (Kotlin, Jetpack Compose Material 3, Share Target, Obtainium)
├── bridge/       # Lightweight direct-protocol WhatsApp bridge (Node.js, Baileys v7)
├── installers/   # Windows Desktop & Server installers (.exe / Inno Setup) and Linux .deb
├── deploy/       # Docker Compose configuration and update script
├── scripts/      # Backup, restore, and safe update with automatic rollback
└── shared/       # Shared Zen Inspired design tokens and protocol schemas
```

## License

All rights reserved. See [LICENSE](LICENSE).
