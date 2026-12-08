#!/bin/sh
# Construit dist/siyuan-obsidian-bridge-<version>.noarch.rpm avec fpm (gem install fpm ; rpm requis).
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
VERSION=${VERSION:-1.1.0}
sh "$ROOT/packaging/stage.sh" "$ROOT/pkg_root"
mkdir -p "$ROOT/dist"
cd "$ROOT/dist"
fpm -s dir -t rpm -n siyuan-obsidian-bridge -v "$VERSION" --architecture noarch \
    --license MIT --url https://github.com/edem-wilfried-amouzou/yuan-bridge \
    --description "Passerelle de synchronisation locale entre un dossier Linux et SiYuan" \
    -d python3 -d python3-watchdog -d zenity -C "$ROOT/pkg_root" .
