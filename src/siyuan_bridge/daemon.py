"""Service d'arrière-plan : détecte SiYuan puis surveille le dossier (inotify via watchdog)."""
from __future__ import annotations

import logging
import signal
import threading
from typing import Optional

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from .api import SiYuanAuthError, SiYuanClient, SiYuanUnavailable
from .config import Config
from .state import State
from .syncer import Syncer

log = logging.getLogger("siyuan_bridge")


class _Handler(FileSystemEventHandler):
    def __init__(self, syncer: Syncer):
        self.syncer = syncer

    def on_any_event(self, event):
        kind = event.event_type
        if kind in ("opened", "closed_no_write"):
            return
        if event.is_directory and kind == "modified":
            return
        self.syncer.mark(event.src_path)
        dest = getattr(event, "dest_path", None)
        if dest:
            self.syncer.mark(dest)


def run(cfg: Config, stop: Optional[threading.Event] = None, *,
        poll_offline: float = 10.0, tick: float = 2.0, settle: float = 1.0) -> None:
    stop = stop or threading.Event()
    if threading.current_thread() is threading.main_thread():
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: stop.set())

    client = SiYuanClient(cfg.token, cfg.url)
    state = State.load()
    syncer = Syncer(client, cfg, state)

    observer = Observer()
    observer.schedule(_Handler(syncer), syncer.root, recursive=True)
    observer.start()
    log.info("Surveillance de %s démarrée (en attente de SiYuan)", syncer.root)

    online = False
    try:
        while not stop.is_set():
            try:
                if not online:
                    # Veille : un simple ping local, aucun scan du disque.
                    if client.is_up():
                        log.info("SiYuan détecté, synchronisation initiale…")
                        syncer.full_scan()
                        online = True
                else:
                    syncer.process_dirty(settle)
            except SiYuanUnavailable:
                if online:
                    log.info("SiYuan fermé, retour en veille")
                online = False
            except SiYuanAuthError:
                log.error("Jeton API refusé : relancez « siyuan-bridge --setup »")
                online = False
            except Exception:
                log.exception("Erreur inattendue")
                online = False
            stop.wait(tick if online else poll_offline)
    finally:
        observer.stop()
        observer.join(timeout=5)
        state.save()
        log.info("Service arrêté")
