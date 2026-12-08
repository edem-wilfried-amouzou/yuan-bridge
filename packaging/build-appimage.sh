#!/bin/sh
# Construit dist/Yuan-Bridge-x86_64.AppImage.
# L'AppImage embarque le code et watchdog ; elle utilise le python3 et zenity du système.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
APPDIR=$ROOT/build/Yuan-Bridge.AppDir
TOOL=$ROOT/build/appimagetool.AppImage

sh "$ROOT/packaging/stage.sh" "$APPDIR"
rm -rf "$APPDIR/usr/lib/systemd" "$APPDIR/usr/share/applications"
python3 -m pip install --quiet --no-compile --target "$APPDIR/usr/lib/yuan-bridge" watchdog

cat > "$APPDIR/AppRun" <<'APPRUN'
#!/bin/sh
HERE=$(dirname "$(readlink -f "$0")")
export PYTHONPATH="$HERE/usr/lib/yuan-bridge${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m siyuan_bridge "$@"
APPRUN
chmod 755 "$APPDIR/AppRun"

cat > "$APPDIR/yuan-bridge.desktop" <<'DESKTOP'
[Desktop Entry]
Name=SiYuan Obsidian Bridge
Comment=Ouvrir et synchroniser un dossier local comme carnet SiYuan
Exec=AppRun --setup
Icon=yuan-bridge
Terminal=false
Type=Application
Categories=Utility;Office;
DESKTOP
cat > "$APPDIR/yuan-bridge.svg" <<'SVG'
<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 256 256"><rect width="256" height="256" rx="48" fill="#3b6fd4"/><path d="M64 96h52l16 20h60v76H64z" fill="#fff"/><path d="M96 168l32-28 32 28" stroke="#3b6fd4" stroke-width="12" fill="none"/></svg>
SVG

mkdir -p "$ROOT/build" "$ROOT/dist"
if [ ! -x "$TOOL" ]; then
  curl -fsSL -o "$TOOL" https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
  chmod +x "$TOOL"
fi
ARCH=x86_64 "$TOOL" --appimage-extract-and-run "$APPDIR" "$ROOT/dist/Yuan-Bridge-x86_64.AppImage"
