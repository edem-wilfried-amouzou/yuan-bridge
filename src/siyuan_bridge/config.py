"""Configuration utilisateur (~/.config/siyuan-bridge/config.json)."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Optional

DEFAULT_URL = "http://127.0.0.1:6806"


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "siyuan-bridge"


@dataclass
class Config:
    token: str = ""
    folder: str = ""
    notebook_id: str = ""
    notebook_name: str = ""
    url: str = DEFAULT_URL

    @staticmethod
    def path() -> Path:
        return config_dir() / "config.json"

    @classmethod
    def load(cls) -> Optional["Config"]:
        try:
            data = json.loads(cls.path().read_text("utf-8"))
        except (FileNotFoundError, ValueError):
            return None
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in names})

    def save(self) -> None:
        directory = config_dir()
        directory.mkdir(parents=True, exist_ok=True)
        target = self.path()
        tmp = target.with_suffix(".tmp")
        # Le fichier contient le jeton API : lecture réservée à l'utilisateur.
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(asdict(self), fh, indent=2, ensure_ascii=False)
        os.replace(tmp, target)

    def is_complete(self) -> bool:
        return bool(self.token and self.folder and self.notebook_id)
