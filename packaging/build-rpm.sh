#!/bin/sh
# Construit dist/yuan-bridge-<version>-1.noarch.rpm avec rpmbuild (paquet « rpm » sous Debian/Ubuntu,
# « rpm-build » sous Fedora). Aucune dépendance Ruby/fpm.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
sh "$ROOT/packaging/stage.sh" "$ROOT/pkg_root"
mkdir -p "$ROOT/dist" "$ROOT/build/rpm"
rpmbuild -bb "$ROOT/packaging/yuan-bridge.spec" \
    --define "_topdir $ROOT/build/rpm" \
    --define "pkgroot $ROOT/pkg_root" \
    --define "_rpmdir $ROOT/dist"
mv "$ROOT"/dist/noarch/*.rpm "$ROOT/dist/" && rmdir "$ROOT/dist/noarch"
