"""Client minimal de l'API HTTP locale de SiYuan (bibliothèque standard uniquement)."""
from __future__ import annotations

import json
import mimetypes
import uuid
import urllib.error
import urllib.request
from pathlib import Path
from typing import List


class SiYuanError(Exception):
    """Erreur renvoyée par SiYuan."""


class SiYuanUnavailable(SiYuanError):
    """SiYuan est fermé ou injoignable."""


class SiYuanAuthError(SiYuanError):
    """Jeton API refusé."""


class SiYuanClient:
    def __init__(self, token: str, base_url: str = "http://127.0.0.1:6806", timeout: float = 60.0):
        self.token = token
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    # -- bas niveau ---------------------------------------------------------
    def _request(self, endpoint: str, body: bytes, content_type: str):
        req = urllib.request.Request(
            self.base_url + endpoint,
            data=body,
            method="POST",
            headers={"Content-Type": content_type, "Authorization": f"Token {self.token}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise SiYuanAuthError("Jeton API SiYuan refusé") from exc
            raise SiYuanError(f"HTTP {exc.code} sur {endpoint}") from exc
        except OSError as exc:  # URLError, connexion refusée, délai dépassé...
            raise SiYuanUnavailable(f"SiYuan injoignable ({exc})") from exc
        try:
            payload = json.loads(raw)
        except ValueError as exc:
            raise SiYuanError(f"Réponse non JSON sur {endpoint}") from exc
        if payload.get("code", 0) != 0:
            raise SiYuanError(payload.get("msg") or f"code {payload.get('code')} sur {endpoint}")
        return payload.get("data")

    def _post(self, endpoint: str, data: dict = None):
        return self._request(endpoint, json.dumps(data or {}).encode("utf-8"), "application/json")

    # -- état ---------------------------------------------------------------
    def is_up(self) -> bool:
        """Vrai si le serveur répond (même par un refus d'authentification)."""
        req = urllib.request.Request(
            self.base_url + "/api/system/version", data=b"{}", method="POST",
            headers={"Content-Type": "application/json", "Authorization": f"Token {self.token}"},
        )
        try:
            urllib.request.urlopen(req, timeout=3).close()
            return True
        except urllib.error.HTTPError:
            return True
        except OSError:
            return False

    # -- carnets ------------------------------------------------------------
    def list_notebooks(self) -> List[dict]:
        return (self._post("/api/notebook/lsNotebooks") or {}).get("notebooks", [])

    def create_notebook(self, name: str) -> dict:
        return self._post("/api/notebook/createNotebook", {"name": name})["notebook"]

    def open_notebook(self, notebook_id: str) -> None:
        self._post("/api/notebook/openNotebook", {"notebook": notebook_id})

    # -- documents ----------------------------------------------------------
    def create_doc(self, notebook_id: str, hpath: str, markdown: str) -> str:
        return self._post(
            "/api/filetree/createDocWithMd",
            {"notebook": notebook_id, "path": hpath, "markdown": markdown},
        )

    def remove_doc(self, doc_id: str) -> None:
        self._post("/api/filetree/removeDocByID", {"id": doc_id})

    # -- pièces jointes -----------------------------------------------------
    def upload_asset(self, path) -> str:
        """Téléverse un fichier dans /assets/ et renvoie son chemin SiYuan (assets/...)."""
        path = Path(path)
        name = path.name
        ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
        boundary = uuid.uuid4().hex
        safe_name = name.replace('"', "%22")
        head = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="assetsDirPath"\r\n\r\n/assets/\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="file[]"; filename="{safe_name}"\r\n'
            f"Content-Type: {ctype}\r\n\r\n"
        ).encode("utf-8")
        tail = f"\r\n--{boundary}--\r\n".encode("utf-8")
        body = head + path.read_bytes() + tail
        data = self._request("/api/asset/upload", body, f"multipart/form-data; boundary={boundary}") or {}
        if name in (data.get("errFiles") or []):
            raise SiYuanError(f"Échec du téléversement de {name}")
        succ = data.get("succMap") or {}
        asset = succ.get(name) or next(iter(succ.values()), None)
        if not asset:
            raise SiYuanError(f"Aucun chemin renvoyé pour {name}")
        return asset
