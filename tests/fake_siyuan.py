"""Faux serveur SiYuan (API locale) pour les tests, sans dépendre de l'application."""
import email.parser
import email.policy
import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = "testtoken"


class FakeSiYuan:
    def __init__(self):
        self.notebooks = []
        self.docs = {}      # id -> {"hpath", "md", "nb"}
        self.assets = {}    # chemin -> octets
        self.server = None
        self.thread = None
        self.port = 0

    # -- cycle de vie -------------------------------------------------------
    def start(self, port=0):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(length)
                if self.headers.get("Authorization") != f"Token {TOKEN}":
                    self.send_response(401)
                    self.end_headers()
                    return
                try:
                    data = fake.handle(self.path, self.headers.get("Content-Type", ""), body)
                    out = {"code": 0, "msg": "", "data": data}
                except KeyError as exc:
                    out = {"code": -1, "msg": f"introuvable {exc}", "data": None}
                raw = json.dumps(out).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def stop(self):
        self.server.shutdown()
        self.server.server_close()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}"

    # -- API ----------------------------------------------------------------
    def handle(self, path, ctype, body):
        if path == "/api/system/version":
            return "3.0.0"
        if path == "/api/asset/upload":
            return self.upload(ctype, body)
        req = json.loads(body or b"{}")
        if path == "/api/notebook/lsNotebooks":
            return {"notebooks": self.notebooks}
        if path == "/api/notebook/createNotebook":
            nb = {"id": uuid.uuid4().hex[:12], "name": req["name"], "closed": False}
            self.notebooks.append(nb)
            return {"notebook": nb}
        if path == "/api/notebook/openNotebook":
            next(n for n in self.notebooks if n["id"] == req["notebook"])["closed"] = False
            return None
        if path == "/api/filetree/createDocWithMd":
            doc_id = uuid.uuid4().hex[:12]
            self.docs[doc_id] = {"hpath": req["path"], "md": req["markdown"], "nb": req["notebook"]}
            return doc_id
        if path == "/api/filetree/removeDocByID":
            hpath = self.docs[req["id"]]["hpath"]
            # Comme SiYuan : on supprime le document désigné par son id et ses sous-documents.
            for key in [k for k, d in self.docs.items() if d["hpath"].startswith(hpath + "/")]:
                del self.docs[key]
            del self.docs[req["id"]]
            return None
        raise KeyError(path)

    def upload(self, ctype, body):
        msg = email.parser.BytesParser(policy=email.policy.default).parsebytes(
            b"Content-Type: " + ctype.encode() + b"\r\n\r\n" + body)
        succ = {}
        for part in msg.iter_parts():
            filename = part.get_filename()
            if filename:
                path = f"assets/{filename.rsplit('.', 1)[0]}-{uuid.uuid4().hex[:6]}.{filename.rsplit('.', 1)[-1]}"
                self.assets[path] = part.get_payload(decode=True)
                succ[filename] = path
        return {"errFiles": [], "succMap": succ}

    # -- aides de test ------------------------------------------------------
    def hpaths(self):
        return sorted(d["hpath"] for d in self.docs.values())

    def doc(self, hpath):
        return next(d for d in self.docs.values() if d["hpath"] == hpath)
