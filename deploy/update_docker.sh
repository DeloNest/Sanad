#!/usr/bin/env bash
# تحديث حاويات سند عبر Docker Compose (من ghcr.io/delonest/sanad-core:latest) مع نسخ احتياطي
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== تحديث سند عبر Docker (ghcr.io/delonest/sanad-core:latest) ==="
docker compose pull
docker compose up -d --remove-orphans

sleep 4
if curl -fsS http://127.0.0.1:8000/readyz >/dev/null; then
  echo "=== تم التحديث بنجاح! الخادم يعمل بحالة Healthy ==="
else
  echo "تحذير: الخادم لا يستجيب بعد، افحص السجلات عبر: docker compose logs -f core"
  exit 1
fi
