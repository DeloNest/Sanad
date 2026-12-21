#!/usr/bin/env bash
set -euo pipefail

echo "=== تثبيت سند (Sanad v2.0) على لينكس (systemd) ==="
INSTALL_DIR="/opt/sanad"
DATA_DIR="/var/lib/sanad/data"
EXPORTS_DIR="/var/lib/sanad/exports"

sudo useradd --system --home "$INSTALL_DIR" --shell /usr/sbin/nologin sanad 2>/dev/null || true
sudo mkdir -p "$INSTALL_DIR" "$DATA_DIR" "$EXPORTS_DIR"

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

sudo cp -r "$REPO_ROOT/server" "$INSTALL_DIR/"
if [ -d "$REPO_ROOT/web/dist" ]; then
  sudo mkdir -p "$INSTALL_DIR/web"
  sudo cp -r "$REPO_ROOT/web/dist" "$INSTALL_DIR/web/"
fi

if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

cd "$INSTALL_DIR/server"
sudo -E env PATH="$PATH" uv sync --frozen

ENV_FILE="$INSTALL_DIR/server/.env"
if [ ! -f "$ENV_FILE" ]; then
  ENC_KEY=$(openssl rand -hex 32)
  PEPPER=$(openssl rand -hex 32)
  sudo tee "$ENV_FILE" >/dev/null <<EOF
APP_ENV=production
EMBEDDED_WORKER=true
AUTO_INIT_DB=true
DATABASE_URL=sqlite+aiosqlite:///$DATA_DIR/secretary.db
EXPORTS_DIR=$EXPORTS_DIR
ENC_KEY=$ENC_KEY
PEPPER=$PEPPER
TIMEZONE=Asia/Riyadh
EOF
  sudo chmod 600 "$ENV_FILE"
fi

sudo chown -R sanad:sanad "$INSTALL_DIR" /var/lib/sanad
sudo cp "$SCRIPT_DIR/sanad.service" /etc/systemd/system/sanad.service
sudo systemctl daemon-reload
sudo systemctl enable --now sanad.service

echo "تم التثبيت بنجاح! سند يعمل الآن على http://127.0.0.1:8000"
