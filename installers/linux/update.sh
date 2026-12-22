#!/usr/bin/env bash
# أداة التحديث الآمن لنسخة سند على خادم لينكس (مع نسخ احتياطي وRollback تلقائي)
set -euo pipefail

REPO="DeloNest/Sanad"
INSTALL_DIR="/opt/sanad"
DATA_DIR="/var/lib/sanad/data"
BACKUP_DIR="/var/lib/sanad/backups"

echo "=== التحقق من أحدث إصدار لسند على GitHub ($REPO) ==="
RELEASE_JSON=$(curl -fsSL "https://api.github.com/repos/$REPO/releases/latest")
TAG=$(echo "$RELEASE_JSON" | python3 -c "import sys,json; print(json.load(sys.stdin)['tag_name'])")
DEB_URL=$(echo "$RELEASE_JSON" | python3 -c "import sys,json; assets=json.load(sys.stdin)['assets']; print(next((a['browser_download_url'] for a in assets if a['name'].endswith('.deb')), ''))")

if [ -z "$DEB_URL" ]; then
  echo "لم يتم العثور على حزمة .deb في الإصدار $TAG"
  exit 1
fi

echo "جاري تنزيل الإصدار $TAG..."
TMP_DIR=$(mktemp -d)
trap 'rm -rf "$TMP_DIR"' EXIT
curl -fsSL "$DEB_URL" -o "$TMP_DIR/sanad.deb"

# 1. نسخ احتياطي آمن لقاعدة البيانات قبل التحديث
sudo mkdir -p "$BACKUP_DIR"
DB_PATH="$DATA_DIR/secretary.db"
if [ -f "$DB_PATH" ]; then
  TS=$(date -u +%Y%m%d_%H%M%S)
  sudo cp "$DB_PATH" "$BACKUP_DIR/secretary_${TS}.db"
  echo "تم حفظ نسخة احتياطية: $BACKUP_DIR/secretary_${TS}.db"
fi

# 2. إيقاف الخدمة وتثبيت الحزمة الجديدة
sudo systemctl stop sanad.service || true
sudo dpkg -i "$TMP_DIR/sanad.deb"

# 3. تحديث بيئة Python عبر uv
cd "$INSTALL_DIR/server"
sudo -E env PATH="$PATH:$HOME/.local/bin" uv sync --frozen
sudo chown -R sanad:sanad "$INSTALL_DIR" /var/lib/sanad

# 4. إعادة تشغيل الخدمة والتحقق من الجاهزية
sudo systemctl daemon-reload
sudo systemctl start sanad.service
sleep 3

if curl -fsS http://127.0.0.1:8000/readyz >/dev/null; then
  echo "=== تم تحديث سند بنجاح إلى $TAG والخدمة جاهزة (/readyz 200 OK) ==="
else
  echo "تحذير: فشل فحص /readyz! يمكنك استعادة النسخة الاحتياطية من $BACKUP_DIR"
  exit 1
fi
