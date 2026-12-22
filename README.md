# Sanad

[![Release](https://img.shields.io/github/v/release/DeloNest/Sanad?style=flat-square&color=18181b)](https://github.com/DeloNest/Sanad/releases)
[![License](https://img.shields.io/badge/Self--Hosted-Private-18181b?style=flat-square)](#)
[![Obtainium](https://img.shields.io/badge/Android-Obtainium-18181b?style=flat-square)](obtainium://add/https://github.com/DeloNest/Sanad)

A self-hosted personal assistant platform built around privacy, explicit user approval, and full control over models, integrations, and connected devices.

---

## Architecture

Sanad is divided into two distinct components:

### 1. Host
The core engine that runs on your own machine or server, manages model connections, encrypted secrets, tasks, memory, integrations, and approval policies, and provides a guided **Setup Wizard** on first launch.

- **Windows Desktop App:** Native desktop application (`SanadDesktopSetup.exe`) with its own window (Edge WebView2) and built-in Host core.
- **Windows Server:** Background Host service (`SanadServerSetup.exe`) with system tray controls and browser-based dashboard / Setup Wizard.
- **Linux Server:** Headless web service installed via `.deb` (`systemd`) or Docker (`amd64` / `arm64`).
- **Web Client Sharing:** From the Host settings, you can enable sharing the Web Client interface over your local network or a custom domain / tunnel so it can be accessed from any browser.

### 2. Client
The interface used to interact with your Host, review approvals, and sync notifications.

- **Android Client:** Native Kotlin / Jetpack Compose app supporting QR code pairing, RemoteInput message replies, biometric confirmation for sensitive actions, and automatic updates via Obtainium.
- **Web Client:** Responsive browser interface served directly from the Host when Web Client sharing is enabled.

---

## Installation

### Host — Windows
1. Download `SanadSetup-v*.exe` from the [Releases](https://github.com/DeloNest/Sanad/releases) page.
2. Run the installer. Sanad Host starts in the system tray and opens the Setup Wizard automatically.
3. Follow the 4-step Setup Wizard:
   - Create the administrator username and password.
   - Connect one or more model providers (DeepSeek, Claude, OpenAI, Gemini, OpenRouter, Groq, or local Ollama).
   - Choose language, preferences, and Web Client sharing options.
   - Scan the pairing QR code from the Android Client.

### Host — Linux Server (Web)
Install the `.deb` package on Debian / Ubuntu:

```bash
curl -LO https://github.com/DeloNest/Sanad/releases/latest/download/sanad_2.0.2_all.deb
sudo dpkg -i sanad_2.0.2_all.deb
```

Or deploy via Docker Compose (`amd64` / `arm64`):

```bash
cd deploy
cp .env.example .env
docker compose up -d
```

Open `http://<server-ip>:8000` in your browser to complete the Setup Wizard.

### Client — Android (Obtainium)
1. Install [Obtainium](https://github.com/ImranR98/Obtainium/releases) on your Android device.
2. Tap **Add App** and enter:
   ```text
   https://github.com/DeloNest/Sanad
   ```
3. Obtainium automatically downloads `Sanad.apk` and keeps the app updated on every release.
4. Open Sanad on Android and scan the QR code shown in the Host Setup Wizard or Security settings.

---

## Core Capabilities

- **Human-in-the-Loop Approvals:** External actions (sending messages, emails, or executing high-risk tools) require explicit approval bound to the exact recipient and payload hash.
- **Multi-Provider Models:** Configure and test DeepSeek, Claude, OpenAI, Gemini, OpenRouter, Groq, and Ollama with fallback chains and daily usage tracking.
- **Integrations:** Connect external services (Google Workspace, Microsoft 365, WhatsApp, Telegram Business Bot, IMAP/SMTP Email, LinkedIn, Notion, GitHub, and custom MCP endpoints) with AES-256-GCM encrypted credential storage.
- **Isolated Browser:** Dedicated headless Chromium profile separate from your personal browser, with live frame viewing, manual takeover for login/QR/CAPTCHA, domain allowlist, and SSRF protection.
- **Persistent Memory & Scheduling:** View, edit, and delete stored preferences and schedule recurring tasks in natural language.
- **Security Controls:** Administrator login and Passkey (WebAuthn) support, QR device pairing, instant device revocation, emergency kill switch, and hash-chained audit logs.

---

## Repository Structure

```text
├── server/       # Host core (FastAPI, async task queue, approvals, security, integrations)
├── web/          # Setup Wizard and Web Client (React, TypeScript, Vite)
├── android/      # Android Client (Kotlin, Jetpack Compose, Obtainium)
├── installers/   # Windows native installer (.exe / Inno Setup) and Linux server package (.deb)
├── deploy/       # Docker Compose configuration and update script
├── scripts/      # Backup, restore, and safe update with automatic rollback
└── shared/       # Shared design tokens and schemas
```
