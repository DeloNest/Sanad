# Product

<!-- impeccable:product-schema 1 -->

## Platform

adaptive

## Users

Single self-hosted owner using Sanad daily on Windows desktop, web browser (desktop and mobile), and Android phone to manage email, messaging, job search, schedules, documents, and web tasks in Arabic (RTL) and English.

## Product Purpose

Sanad is a private, self-hosted personal AI assistant with human-in-the-loop (HITL) approvals before any external action, persistent isolated browser sessions, encrypted local credentials, and synchronized Web and Android clients backed by a single Python FastAPI core.

## Positioning

Full privacy and local ownership combined with calm, human-approved execution across email, messaging, files, and isolated browsing — without cloud lock-in or silent autonomous actions.

## Operating Context

- Host: Python FastAPI running on Windows (Desktop pywebview / Server) or Linux / Docker (CasaOS / ZimaOS).
- Clients: Web PWA (React 19 + Tailwind CSS v4 + shadcn/ui) and native Android app (Kotlin + Jetpack Compose Material 3).
- Primary language: Arabic (RTL) with mixed English technical terms and LTR code snippets.

## Capabilities and Constraints

- External actions require explicit inline approval (Approve / Edit / Reject) tied to recipient and payload.
- Secrets are encrypted at rest and never injected into LLM prompts.
- Visual theme is pinned to the "Zen Inspired" tweakcn palette (`cmlm03etv000204lh15608kec`) with `Cairo` (primary Arabic), `Inter`, `IBM Plex Sans Arabic` (optional), `JetBrains Mono`, and `Playfair Display`.
- Dark mode is default with a quiet Light/Dark switcher on both Web and Android.
- Official third-party brand mark colors (Google, Microsoft, WhatsApp, DeepSeek, etc.) stay inside their logos only; all app chrome strictly uses theme tokens.

## Product Principles

- Calm clarity over decorative AI effects (no gradients, glows, sparkles, emoji icons, or bouncy press states).
- Every state designed honestly: loading, streaming, long-running task, approval, empty, error with retry, and host offline.
- Unified token system across Web and Android with WCAG AA contrast and native RTL support.

## Accessibility & Inclusion

- WCAG AA contrast ratios across both Light and Dark themes.
- Full keyboard navigation, visible focus rings, screen-reader labels, and `prefers-reduced-motion` support.
- Zero letter-spacing on Arabic RTL text so Arabic glyphs never break.
