#!/bin/sh
# Installation automatique de yuan-bridge (Arch, Debian/Ubuntu, Fedora/openSUSE, ou AppImage).
#   curl -fsSL https://raw.githubusercontent.com/edem-wilfried-amouzou/yuan-bridge/main/install.sh | sh
set -eu

REPO=edem-wilfried-amouzou/yuan-bridge
VERSION=${VERSION:-1.1.0}
BASE=https://github.com/$REPO/releases/download/v$VERSION

SUDO=""
[ "$(id -u)" -ne 0 ] && SUDO="sudo"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

say() { printf '\n==> %s\n' "$*"; }
fetch() { curl -fL --progress-bar -o "$TMP/$2" "$BASE/$1"; }

if command -v pacman >/dev/null 2>&1; then
    say "Arch Linux détecté : construction du paquet"
    [ "$(id -u)" -eq 0 ] && { echo "Lancez ce script en utilisateur normal (pas root) : makepkg l'exige." >&2; exit 1; }
    $SUDO pacman -S --needed --noconfirm base-devel git python python-watchdog zenity
    git clone --quiet --depth 1 --branch "v$VERSION" "https://github.com/$REPO.git" "$TMP/src"
    (cd "$TMP/src/packaging/arch" && makepkg -si --noconfirm)

elif command -v apt-get >/dev/null 2>&1; then
    say "Debian/Ubuntu détecté : installation du .deb"
    fetch "yuan-bridge_${VERSION}_all.deb" yuan-bridge.deb
    $SUDO apt-get update -q || true
    $SUDO apt-get install -y "$TMP/yuan-bridge.deb"

elif command -v dnf >/dev/null 2>&1; then
    say "Fedora/RHEL détecté : installation du .rpm"
    fetch "yuan-bridge-${VERSION}-1.noarch.rpm" yuan-bridge.rpm
    $SUDO dnf install -y "$TMP/yuan-bridge.rpm"

elif command -v zypper >/dev/null 2>&1; then
    say "openSUSE détecté : installation du .rpm"
    fetch "yuan-bridge-${VERSION}-1.noarch.rpm" yuan-bridge.rpm
    $SUDO zypper --non-interactive --no-gpg-checks install "$TMP/yuan-bridge.rpm"

else
    say "Distribution non reconnue : installation de l'AppImage dans ~/.local/bin"
    mkdir -p "$HOME/.local/bin"
    fetch "Yuan-Bridge-x86_64.AppImage" yuan-bridge
    install -m 755 "$TMP/yuan-bridge" "$HOME/.local/bin/yuan-bridge"
    echo "Installez aussi python3 et zenity avec votre gestionnaire de paquets."
    case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "Ajoutez ~/.local/bin à votre PATH." ;; esac
fi

say "yuan-bridge est installé."
if [ -r /dev/tty ]; then
    say "Configuration (lancez SiYuan avant, jeton dans Paramètres > À propos)"
    yuan-bridge --setup </dev/tty || echo "Plus tard : yuan-bridge --setup"
else
    echo "Ensuite, lancez : yuan-bridge --setup"
fi
