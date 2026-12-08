#!/bin/sh
# Construit dist/siyuan-obsidian-bridge_<version>_all.deb avec dpkg-deb (aucune dépendance Ruby).
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
VERSION=${VERSION:-1.1.0}
PKG=$ROOT/pkg_root
sh "$ROOT/packaging/stage.sh" "$PKG"

mkdir -p "$PKG/DEBIAN" "$ROOT/dist"
SIZE=$(du -sk "$PKG/usr" | cut -f1)
cat > "$PKG/DEBIAN/control" <<CONTROL
Package: siyuan-obsidian-bridge
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Depends: python3 (>= 3.8), python3-watchdog, zenity
Installed-Size: $SIZE
Maintainer: Edem Wilfried AMOUZOU <noreply@users.noreply.github.com>
Homepage: https://github.com/edem-wilfried-amouzou/yuan-bridge
Description: Passerelle de synchronisation locale entre un dossier Linux et SiYuan
 Lie n'importe quel dossier local à un carnet SiYuan, importe son arborescence
 (PDF inclus) et synchronise en temps réel les ajouts, modifications et
 suppressions grâce à inotify.
CONTROL

dpkg-deb --root-owner-group --build "$PKG" "$ROOT/dist/siyuan-obsidian-bridge_${VERSION}_all.deb"
