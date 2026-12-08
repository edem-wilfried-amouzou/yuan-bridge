# SiYuan Obsidian Bridge

Passerelle de synchronisation locale pour Linux : **lie n'importe quel dossier existant à un carnet SiYuan**, comme Obsidian ouvre un dossier, et le garde synchronisé en temps réel.

SiYuan stocke ses notes dans une base interne et ignore les fichiers copiés à la main dans son répertoire. Ce service importe l'arborescence (PDF, images, Markdown…) via l'API locale de SiYuan, puis surveille le dossier avec **inotify** (watchdog).

## Fonctionnalités

- **Fenêtre de configuration** (Zenity/GTK) : jeton API, dossier à lier, carnet existant ou nouveau. Repli en terminal si aucun affichage.
- **Détection automatique de SiYuan** : un ping local toutes les 10 s ; le service dort tant que SiYuan est fermé, et rattrape tout à son ouverture.
- **Import initial complet** : chaque dossier devient un document parent, chaque fichier un document.
  - `.md` / `.markdown` : contenu importé (front matter retiré, images et pièces jointes en lien relatif téléversées dans `assets/`).
  - `.txt` : contenu importé dans un bloc de texte.
  - tout le reste (PDF, images, archives…) : téléversé via `/api/asset/upload`, avec une note qui le référence (`cours.pdf`).
- **Temps réel** : ajout, modification, déplacement et suppression sont répercutés (délai de stabilisation d'1 s pour les copies en cours).
- **Anti-doublons** : `~/.config/yuan-bridge/state.json` mémorise l'empreinte MD5 (et taille/date) de chaque fichier ; rien n'est renvoyé s'il n'a pas changé.
- **Service systemd utilisateur** : démarrage automatique à l'ouverture de session.

Fichiers ignorés : cachés (`.git`, `.obsidian`…), temporaires (`.tmp`, `.part`, `.crdownload`, `.swp`, `~`), `node_modules`.

## Installation

**Automatique (toutes distributions)** : détecte votre système, installe tout, puis lance la configuration.

```
curl -fsSL https://raw.githubusercontent.com/edem-wilfried-amouzou/yuan-bridge/main/install.sh | sh
```

Ou manuellement :

| Distribution | Commande |
| --- | --- |
| Arch / Manjaro / EndeavourOS | `makepkg -si` dans `packaging/arch/` (ou AUR : `yay -S yuan-bridge`) |
| Debian / Ubuntu / Mint | `sudo apt install ./yuan-bridge_1.1.0_all.deb` |
| Fedora / RHEL / openSUSE | `sudo dnf install ./yuan-bridge-1.1.0.noarch.rpm` |
| Toutes distributions | `chmod +x Yuan-Bridge-x86_64.AppImage && ./Yuan-Bridge-x86_64.AppImage` |
| Depuis les sources | `pip install .` |

Dépendances : `python3` (≥ 3.8), `python3-watchdog`, `zenity`.

## Utilisation

1. Lancez SiYuan et copiez le jeton API (Paramètres > À propos).
2. Ouvrez « SiYuan Obsidian Bridge » depuis le menu des applications (ou `yuan-bridge --setup`).
3. Saisissez le jeton, choisissez le dossier et le carnet.
4. L'import démarre et la surveillance continue en arrière-plan.

En ligne de commande :

```
yuan-bridge --setup                  # configuration graphique
yuan-bridge --setup --token T --folder ~/Cours --notebook Cours   # sans interface
yuan-bridge --once                   # synchroniser une fois
yuan-bridge --run                    # service au premier plan
yuan-bridge --status                 # état
journalctl --user -u yuan-bridge -f  # journaux du service
```

Le jeton est stocké dans `~/.config/yuan-bridge/config.json` (permissions `600`).

## Construire les paquets

```
make test        # tests (faux serveur SiYuan + inotify réel)
make deb         # dist/*.deb   (dpkg-deb)
make rpm         # dist/*.rpm   (rpmbuild)
make appimage    # dist/*.AppImage (appimagetool, python3 et zenity du système)
```

## Limites connues

- Synchronisation **unidirectionnelle** (dossier → SiYuan). Les modifications faites dans SiYuan ne sont pas renvoyées aux fichiers.
- Une modification de fichier recrée son document SiYuan (identifiant de bloc et références entrantes non conservés).
- Si `state.json` est supprimé, un nouvel import peut dupliquer les documents : supprimez alors le carnet côté SiYuan.
- Un dossier et une note Markdown de même nom au même niveau (`a/` et `a.md`) donnent deux documents au titre identique.

## Évolutions prévues

Multi-carnets, synchronisation bidirectionnelle des notes Markdown, icône dans la zone de notification.

## Licence

MIT
