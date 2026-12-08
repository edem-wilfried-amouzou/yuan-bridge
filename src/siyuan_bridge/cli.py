"""Point d'entrée en ligne de commande : yuan-bridge --setup | --run | --once | --status."""
from __future__ import annotations

import argparse
import logging
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .api import SiYuanAuthError, SiYuanClient, SiYuanError
from .config import DEFAULT_URL, Config, config_dir
from .gui import get_ui
from .state import State

log = logging.getLogger("siyuan_bridge")
UNIT = "yuan-bridge.service"
NEW_NOTEBOOK = "➕ Créer un nouveau carnet"
TITLE = "SiYuan Obsidian Bridge"


def launcher_command() -> List[str]:
    appimage = os.environ.get("APPIMAGE")
    if appimage:
        return [appimage]
    exe = shutil.which("yuan-bridge")
    return [exe] if exe else [sys.executable, "-m", "siyuan_bridge"]


def _packaged_unit_exists() -> bool:
    return any(Path(base, "systemd/user", UNIT).exists() for base in ("/usr/lib", "/lib", "/etc"))


def _write_user_unit() -> None:
    cmd = launcher_command()
    env = ""
    if cmd[0] == sys.executable:
        env = f"Environment=PYTHONPATH={Path(__file__).resolve().parent.parent}\n"
    unit_dir = Path.home() / ".config/systemd/user"
    unit_dir.mkdir(parents=True, exist_ok=True)
    (unit_dir / UNIT).write_text(
        "[Unit]\nDescription=SiYuan Obsidian Bridge\n\n[Service]\nType=simple\n"
        f"{env}ExecStart={' '.join(shlex.quote(c) for c in cmd)} --run\n"
        "Restart=on-failure\nRestartSec=10\n\n[Install]\nWantedBy=default.target\n",
        encoding="utf-8",
    )


def start_background() -> str:
    """Active la synchronisation en arrière-plan. Renvoie « systemd » ou « processus »."""
    systemctl = shutil.which("systemctl")
    if systemctl:
        if not _packaged_unit_exists():
            _write_user_unit()
        subprocess.run([systemctl, "--user", "daemon-reload"], capture_output=True)
        enabled = subprocess.run([systemctl, "--user", "enable", UNIT], capture_output=True)
        restarted = subprocess.run([systemctl, "--user", "restart", UNIT], capture_output=True)
        if enabled.returncode == 0 and restarted.returncode == 0:
            return "systemd"
    config_dir().mkdir(parents=True, exist_ok=True)
    logfile = open(config_dir() / "bridge.log", "a")
    subprocess.Popen(launcher_command() + ["--run"], stdout=logfile, stderr=logfile,
                     start_new_session=True, stdin=subprocess.DEVNULL)
    return "processus"


def do_setup(args) -> int:
    ui = get_ui(force_terminal=bool(args.token and args.folder))
    current = Config.load() or Config()
    url = args.url or current.url or DEFAULT_URL

    token = args.token or ui.ask_text(
        TITLE, "Jeton API SiYuan (Paramètres > À propos)", current.token, secret=True)
    if not token:
        return _cancel(ui)
    client = SiYuanClient(token, url)
    if not client.is_up():
        ui.error(TITLE, "SiYuan n'est pas lancé. Ouvrez SiYuan puis relancez la configuration.")
        return 1
    try:
        notebooks = client.list_notebooks()
    except SiYuanAuthError:
        ui.error(TITLE, "Jeton API refusé par SiYuan. Vérifiez-le dans Paramètres > À propos.")
        return 1
    except SiYuanError as exc:
        ui.error(TITLE, f"Erreur SiYuan : {exc}")
        return 1

    folder = args.folder or ui.ask_folder(TITLE, "Dossier local à lier")
    if not folder:
        return _cancel(ui)
    folder = os.path.abspath(os.path.expanduser(folder))
    if not os.path.isdir(folder):
        ui.error(TITLE, f"Dossier introuvable : {folder}")
        return 1

    names = {n["name"]: n for n in notebooks}
    choice = args.notebook
    if not choice:
        choice = ui.ask_choice(TITLE, "Carnet SiYuan à utiliser", [NEW_NOTEBOOK, *names])
        if not choice:
            return _cancel(ui)
        if choice == NEW_NOTEBOOK:
            choice = ui.ask_text(TITLE, "Nom du nouveau carnet", os.path.basename(folder))
            if not choice:
                return _cancel(ui)
    notebook = names.get(choice) or client.create_notebook(choice)
    if notebook.get("closed"):
        client.open_notebook(notebook["id"])

    cfg = Config(token=token, folder=folder, notebook_id=notebook["id"],
                 notebook_name=notebook["name"], url=url)
    cfg.save()
    if cfg.notebook_id != current.notebook_id or cfg.folder != current.folder:
        state = State.load()
        state.reset(cfg.notebook_id)
        state.save()

    mode = "non démarrés (--no-service)"
    if not args.no_service:
        mode = f"actif en arrière-plan ({start_background()})"
    ui.info(TITLE, f"Dossier « {folder} » lié au carnet « {cfg.notebook_name} ».\n"
                   f"Import initial et surveillance : {mode}.")
    return 0


def _cancel(ui) -> int:
    ui.error(TITLE, "Configuration annulée.")
    return 1


def _load_or_fail() -> Optional[Config]:
    cfg = Config.load()
    if not cfg or not cfg.is_complete():
        print("Aucune configuration. Lancez d'abord : yuan-bridge --setup", file=sys.stderr)
        return None
    return cfg


def do_status() -> int:
    cfg = _load_or_fail()
    if not cfg:
        return 1
    state = State.load()
    up = SiYuanClient(cfg.token, cfg.url).is_up()
    print(f"Dossier       : {cfg.folder}")
    print(f"Carnet        : {cfg.notebook_name} ({cfg.notebook_id})")
    print(f"SiYuan        : {'en ligne' if up else 'fermé'} ({cfg.url})")
    print(f"Suivi         : {len(state.files)} fichiers, {len(state.dirs)} dossiers")
    if shutil.which("systemctl"):
        active = subprocess.run(["systemctl", "--user", "is-active", UNIT], capture_output=True, text=True)
        print(f"Service       : {active.stdout.strip() or 'inconnu'}")
    return 0


def do_once() -> int:
    from .syncer import Syncer

    cfg = _load_or_fail()
    if not cfg:
        return 1
    client = SiYuanClient(cfg.token, cfg.url)
    if not client.is_up():
        print("SiYuan n'est pas lancé.", file=sys.stderr)
        return 1
    state = State.load()
    stats = Syncer(client, cfg, state).full_scan()
    print(dict(stats) or "Déjà à jour.")
    return 0


def do_run() -> int:
    from .daemon import run

    cfg = _load_or_fail()
    if not cfg:
        return 1
    run(cfg)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="yuan-bridge",
        description="Lie un dossier local à un carnet SiYuan et le synchronise en temps réel.")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--setup", action="store_true", help="configurer (fenêtre graphique)")
    mode.add_argument("--run", action="store_true", help="lancer le service au premier plan")
    mode.add_argument("--once", action="store_true", help="synchroniser une fois puis quitter")
    mode.add_argument("--status", action="store_true", help="afficher l'état")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("--token", help="jeton API SiYuan (setup sans interface)")
    p.add_argument("--folder", help="dossier local à lier (setup sans interface)")
    p.add_argument("--notebook", help="nom du carnet, créé s'il n'existe pas")
    p.add_argument("--url", help=f"adresse de SiYuan (défaut {DEFAULT_URL})")
    p.add_argument("--no-service", action="store_true", help="setup sans démarrer le service")
    p.add_argument("-v", "--verbose", action="store_true")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(levelname)s %(message)s")
    if args.setup:
        return do_setup(args)
    if args.run:
        return do_run()
    if args.once:
        return do_once()
    if args.status:
        return do_status()
    # Sans option (double-clic sur l'AppImage, lancement depuis le menu) :
    # première utilisation -> configuration ; ensuite -> état.
    cfg = Config.load()
    if not cfg or not cfg.is_complete():
        return do_setup(args)
    do_status()
    print("\nOptions : yuan-bridge --help")
    return 0


if __name__ == "__main__":
    sys.exit(main())
