"""Registre local (state.json) : empreintes MD5 et identifiants des documents SiYuan."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Dict, Optional

from .config import config_dir

STATE_VERSION = 1


def _new_md5():
    try:
        return hashlib.md5(usedforsecurity=False)
    except TypeError:  # Python < 3.9
        return hashlib.md5()


def file_md5(path, chunk: int = 1024 * 1024) -> str:
    digest = _new_md5()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(chunk)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


class State:
    """files  : chemin relatif -> {md5, size, mtime_ns, doc_id}
    dirs   : chemin relatif -> doc_id du document « dossier »
    assets : chemin relatif -> {md5, asset} (fichiers déjà téléversés)
    """

    def __init__(self, path: Optional[os.PathLike] = None, notebook_id: str = ""):
        self.path = Path(path) if path else config_dir() / "state.json"
        self.notebook_id = notebook_id
        self.files: Dict[str, dict] = {}
        self.dirs: Dict[str, str] = {}
        self.assets: Dict[str, dict] = {}

    @classmethod
    def load(cls, path: Optional[os.PathLike] = None) -> "State":
        state = cls(path)
        try:
            data = json.loads(state.path.read_text("utf-8"))
        except (FileNotFoundError, ValueError):
            return state
        if data.get("version") != STATE_VERSION:
            return state
        state.notebook_id = data.get("notebook_id", "")
        state.files = data.get("files", {})
        state.dirs = data.get("dirs", {})
        state.assets = data.get("assets", {})
        return state

    def reset(self, notebook_id: str = "") -> None:
        self.notebook_id = notebook_id
        self.files, self.dirs, self.assets = {}, {}, {}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        payload = {
            "version": STATE_VERSION,
            "notebook_id": self.notebook_id,
            "files": self.files,
            "dirs": self.dirs,
            "assets": self.assets,
        }
        tmp.write_text(json.dumps(payload, indent=1, ensure_ascii=False), "utf-8")
        os.replace(tmp, self.path)
