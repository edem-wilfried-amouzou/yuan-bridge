"""Moteur de synchronisation : dossier local -> carnet SiYuan."""
from __future__ import annotations

import logging
import os
import posixpath
import re
import threading
import time
from collections import Counter
from urllib.parse import unquote

from .api import SiYuanClient, SiYuanError, SiYuanUnavailable
from .config import Config
from .state import State, file_md5

log = logging.getLogger("siyuan_bridge")

MARKDOWN_EXT = {".md", ".markdown"}
TEXT_EXT = {".txt"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp"}
IGNORED_NAMES = {"node_modules", "__pycache__", "Thumbs.db", "desktop.ini"}
IGNORED_SUFFIXES = (".tmp", ".part", ".crdownload", ".swp", ".swx", ".swo", "~", ".lock")

FRONT_MATTER = re.compile(r"\A---\r?\n.*?\r?\n---\r?\n?", re.S)
MD_LINK = re.compile(r'(!?\[[^\]]*\]\()(<[^>]+>|[^)\s]+)((?:\s+"[^"]*")?\))')
URL_SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


def is_ignored(rel: str) -> bool:
    """Fichiers/dossiers cachés, temporaires ou techniques : jamais synchronisés."""
    parts = rel.split("/")
    for part in parts:
        if part.startswith(".") or part in IGNORED_NAMES:
            return True
    name = parts[-1]
    return name.endswith(IGNORED_SUFFIXES) or name.startswith("~$")


def _title(name: str, is_dir: bool) -> str:
    stem, ext = os.path.splitext(name)
    # Les notes Markdown prennent le nom sans extension ; les autres fichiers
    # gardent leur extension pour éviter les collisions (cours.md / cours.pdf).
    title = name if is_dir or ext.lower() not in MARKDOWN_EXT else stem
    return title.replace("/", "-").strip() or "sans-titre"


def _wrap(asset: str) -> str:
    return f"<{asset}>" if " " in asset else asset


class Syncer:
    def __init__(self, client: SiYuanClient, cfg: Config, state: State):
        self.client = client
        self.cfg = cfg
        self.state = state
        self.root = os.path.abspath(os.path.expanduser(cfg.folder))
        self.stats: Counter = Counter()
        self._dirty: dict = {}
        self._lock = threading.Lock()

    # -- chemins ------------------------------------------------------------
    def to_rel(self, abs_path: str):
        rel = os.path.relpath(os.path.abspath(abs_path), self.root)
        if rel == "." or rel.startswith(".."):
            return None
        return rel.replace(os.sep, "/")

    def _hpath(self, rel: str, is_dir: bool) -> str:
        parts = rel.split("/")
        titles = [_title(p, True) for p in parts[:-1]] + [_title(parts[-1], is_dir)]
        return "/" + "/".join(titles)

    # -- carnet -------------------------------------------------------------
    def ensure_notebook(self) -> None:
        found = next((n for n in self.client.list_notebooks() if n["id"] == self.cfg.notebook_id), None)
        if found is None:
            name = self.cfg.notebook_name or os.path.basename(self.root) or "Bridge"
            log.warning("Carnet introuvable, recréation de « %s »", name)
            created = self.client.create_notebook(name)
            self.cfg.notebook_id, self.cfg.notebook_name = created["id"], created.get("name", name)
            self.cfg.save()
            self.state.reset(self.cfg.notebook_id)
        elif found.get("closed"):
            self.client.open_notebook(found["id"])
        if self.state.notebook_id != self.cfg.notebook_id:
            self.state.reset(self.cfg.notebook_id)

    # -- opérations unitaires -----------------------------------------------
    def _remove_doc(self, doc_id: str) -> None:
        try:
            self.client.remove_doc(doc_id)
        except SiYuanUnavailable:
            raise
        except SiYuanError as exc:  # déjà supprimé côté SiYuan, par exemple
            log.debug("Suppression ignorée (%s)", exc)

    def ensure_dir(self, rel: str) -> None:
        if not rel or rel in self.state.dirs:
            return
        self.ensure_dir(posixpath.dirname(rel))
        doc_id = self.client.create_doc(self.cfg.notebook_id, self._hpath(rel, True), "")
        self.state.dirs[rel] = doc_id

    def get_asset(self, rel: str, abs_path: str, md5: str = None) -> str:
        md5 = md5 or file_md5(abs_path)
        known = self.state.assets.get(rel)
        if known and known["md5"] == md5:
            return known["asset"]
        asset = self.client.upload_asset(abs_path)
        self.state.assets[rel] = {"md5": md5, "asset": asset}
        return asset

    def _read_text(self, path: str) -> str:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()

    def _rewrite_links(self, text: str, base_dir: str) -> str:
        """Images et pièces jointes référencées en relatif -> assets SiYuan."""

        def repl(match):
            raw = match.group(2)
            raw = raw[1:-1] if raw.startswith("<") else raw
            if URL_SCHEME.match(raw) or raw.startswith(("#", "/")):
                return match.group(0)
            target = unquote(raw.split("#", 1)[0])
            if not target or os.path.splitext(target)[1].lower() in MARKDOWN_EXT:
                return match.group(0)
            local = os.path.normpath(os.path.join(base_dir, target))
            rel = self.to_rel(local)
            if rel is None or is_ignored(rel) or not os.path.isfile(local):
                return match.group(0)
            asset = self.get_asset(rel, local)
            return f"{match.group(1)}{_wrap(asset)}{match.group(3)}"

        return MD_LINK.sub(repl, text)

    def _build_markdown(self, rel: str, path: str, md5: str) -> str:
        ext = os.path.splitext(path)[1].lower()
        if ext in MARKDOWN_EXT:
            text = FRONT_MATTER.sub("", self._read_text(path), count=1)
            return self._rewrite_links(text, os.path.dirname(path))
        if ext in TEXT_EXT:
            return "~~~text\n" + self._read_text(path).rstrip("\n") + "\n~~~\n"
        asset = self.get_asset(rel, path, md5)
        name = os.path.basename(path)
        prefix = "!" if ext in IMAGE_EXT else ""
        return f"{prefix}[{name}]({_wrap(asset)})\n"

    def sync_file(self, rel: str) -> None:
        path = os.path.join(self.root, rel)
        try:
            st = os.stat(path)
        except FileNotFoundError:
            return self.remove(rel)
        entry = self.state.files.get(rel)
        if entry and entry["mtime_ns"] == st.st_mtime_ns and entry["size"] == st.st_size:
            return
        md5 = file_md5(path)
        if entry and entry["md5"] == md5:  # simplement « touché » : rien à renvoyer
            entry.update(mtime_ns=st.st_mtime_ns, size=st.st_size)
            return
        self.ensure_dir(posixpath.dirname(rel))
        markdown = self._build_markdown(rel, path, md5)
        doc_id = self.client.create_doc(self.cfg.notebook_id, self._hpath(rel, False), markdown)
        if entry:
            self._remove_doc(entry["doc_id"])
            self.stats["modifiés"] += 1
            log.info("~ %s", rel)
        else:
            self.stats["ajoutés"] += 1
            log.info("+ %s", rel)
        self.state.files[rel] = {"md5": md5, "size": st.st_size, "mtime_ns": st.st_mtime_ns, "doc_id": doc_id}

    def remove(self, rel: str) -> None:
        if rel in self.state.dirs:
            self._remove_doc(self.state.dirs.pop(rel))  # SiYuan supprime aussi les sous-documents
            prefix = rel + "/"
            for table in (self.state.dirs, self.state.files, self.state.assets):
                for key in [k for k in table if k.startswith(prefix)]:
                    del table[key]
            self.stats["supprimés"] += 1
            log.info("- %s/", rel)
        elif rel in self.state.files:
            self._remove_doc(self.state.files.pop(rel)["doc_id"])
            self.state.assets.pop(rel, None)
            self.stats["supprimés"] += 1
            log.info("- %s", rel)

    def sync_tree(self, abs_dir: str) -> None:
        rel_dir = self.to_rel(abs_dir)
        if rel_dir is None or is_ignored(rel_dir):
            return
        for dirpath, dirnames, filenames in os.walk(abs_dir):
            base = self.to_rel(dirpath)
            dirnames[:] = sorted(d for d in dirnames if not is_ignored(f"{base}/{d}"))
            self.ensure_dir(base)
            for name in sorted(filenames):
                rel = f"{base}/{name}"
                if not is_ignored(rel):
                    self.sync_file(rel)

    # -- passes globales ----------------------------------------------------
    def full_scan(self) -> Counter:
        """Import initial / rattrapage : synchronise tout et supprime ce qui a disparu."""
        self.stats = Counter()
        self.ensure_notebook()
        seen_files, seen_dirs = set(), set()
        done = 0
        for dirpath, dirnames, filenames in os.walk(self.root):
            base = self.to_rel(dirpath) if dirpath != self.root else ""
            dirnames[:] = sorted(d for d in dirnames if not is_ignored(f"{base}/{d}".lstrip("/")))
            if base:
                self.ensure_dir(base)
                seen_dirs.add(base)
            for name in sorted(filenames):
                rel = f"{base}/{name}".lstrip("/")
                if is_ignored(rel):
                    continue
                seen_files.add(rel)
                try:
                    self.sync_file(rel)
                except SiYuanUnavailable:
                    raise
                except Exception:
                    log.exception("Échec de synchronisation de %s", rel)
                done += 1
                if done % 25 == 0:
                    self.state.save()
        for rel in sorted(self.state.dirs, key=len):
            if rel not in seen_dirs and rel in self.state.dirs:
                self.remove(rel)
        for rel in list(self.state.files):
            if rel not in seen_files and rel in self.state.files:
                self.remove(rel)
        self.state.save()
        log.info("Synchronisation initiale terminée : %s", dict(self.stats) or "rien à faire")
        return self.stats

    # -- file d'événements --------------------------------------------------
    def mark(self, abs_path: str) -> None:
        with self._lock:
            self._dirty[str(abs_path)] = time.monotonic()

    def reconcile(self, abs_path: str) -> None:
        rel = self.to_rel(abs_path)
        if rel is None or is_ignored(rel):
            return
        full = os.path.join(self.root, rel)
        if os.path.isdir(full):
            self.sync_tree(full)
        elif os.path.isfile(full):
            self.sync_file(rel)
        else:
            self.remove(rel)

    def process_dirty(self, settle: float = 1.0) -> None:
        """Traite les chemins modifiés depuis au moins `settle` secondes (copie terminée)."""
        now = time.monotonic()
        with self._lock:
            ready = [(p, t) for p, t in self._dirty.items() if now - t >= settle]
        ready.sort(key=lambda item: item[0].count(os.sep))
        for path, stamp in ready:
            try:
                self.reconcile(path)
            except SiYuanUnavailable:
                raise
            except Exception:
                log.exception("Échec de traitement de %s", path)
            with self._lock:
                if self._dirty.get(path) == stamp:
                    del self._dirty[path]
        if ready:
            self.state.save()
