#!/usr/bin/env bash
set -euo pipefail

VERSION="2.0.0"
PKG_DIR="$(mktemp -d)/sanad_${VERSION}_all"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

mkdir -p "$PKG_DIR/DEBIAN" "$PKG_DIR/opt/sanad" "$PKG_DIR/etc/systemd/system"

cat > "$PKG_DIR/DEBIAN/control" <<EOF
Package: sanad
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: all
Depends: python3 (>= 3.12), openssl
Maintainer: Sanad Project <delonest@users.noreply.github.com>
Description: Sanad Self-Hosted AI Personal Assistant (Core + PWA)
EOF

cat > "$PKG_DIR/DEBIAN/postinst" <<'EOF'
#!/usr/bin/env bash
set -e
useradd --system --home /opt/sanad --shell /usr/sbin/nologin sanad 2>/dev/null || true
mkdir -p /var/lib/sanad/data /var/lib/sanad/exports
chown -R sanad:sanad /opt/sanad /var/lib/sanad
systemctl daemon-reload || true
systemctl enable sanad.service || true
EOF
chmod 755 "$PKG_DIR/DEBIAN/postinst"

cp -r "$REPO_ROOT/server" "$PKG_DIR/opt/sanad/"
rm -rf "$PKG_DIR/opt/sanad/server/.venv" "$PKG_DIR/opt/sanad/server/data"
if [ -d "$REPO_ROOT/web/dist" ]; then
  mkdir -p "$PKG_DIR/opt/sanad/web"
  cp -r "$REPO_ROOT/web/dist" "$PKG_DIR/opt/sanad/web/"
fi
cp "$SCRIPT_DIR/sanad.service" "$PKG_DIR/etc/systemd/system/sanad.service"

dpkg-deb --build "$PKG_DIR" "$REPO_ROOT/sanad_${VERSION}_all.deb"
echo "Built: $REPO_ROOT/sanad_${VERSION}_all.deb"
