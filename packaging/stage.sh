#!/bin/sh
# Prépare l'arborescence d'installation standard dans pkg_root/ (utilisée par .deb, .rpm, AppImage).
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
DEST=${1:-$ROOT/pkg_root}
LIB=$DEST/usr/lib/siyuan-obsidian-bridge

rm -rf "$DEST"
mkdir -p "$DEST/usr/bin" "$LIB" "$DEST/usr/lib/systemd/user" \
         "$DEST/usr/share/applications" "$DEST/usr/share/doc/siyuan-obsidian-bridge"
cp -r "$ROOT/src/siyuan_bridge" "$LIB/"
find "$LIB" -name __pycache__ -type d -prune -exec rm -rf {} +

cat > "$DEST/usr/bin/siyuan-bridge" <<'LAUNCHER'
#!/usr/bin/env python3
import sys
sys.path.insert(0, "/usr/lib/siyuan-obsidian-bridge")
from siyuan_bridge.cli import main
sys.exit(main())
LAUNCHER
chmod 755 "$DEST/usr/bin/siyuan-bridge"

install -m 644 "$ROOT/data/siyuan-bridge.service" "$DEST/usr/lib/systemd/user/siyuan-bridge.service"
install -m 644 "$ROOT/data/siyuan-bridge.desktop" "$DEST/usr/share/applications/siyuan-bridge.desktop"
install -m 644 "$ROOT/README.md" "$ROOT/LICENSE" "$DEST/usr/share/doc/siyuan-obsidian-bridge/"
