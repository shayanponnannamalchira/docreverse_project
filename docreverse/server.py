"""Local web interface: a small JSON API plus the static page in `web/`. Standard library only.

It listens on 127.0.0.1 only. Two checks stop other websites open in the same browser from reaching it:
the Host header must be local (blocks DNS rebinding), and every change needs a custom header, which a
cross-site page cannot send without a CORS permission this server never gives.
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import List, Optional
from urllib.parse import parse_qs, urlsplit

from .analyze import Analyzer
from .config import SUPPORTED_EXTENSIONS, Config
from .extract.entities import Gazetteer
from .llm import LLM
from .model import Model
from .pipeline import ingest
from .qa import ask
from .raci import raci
from .report import build_report
from .store import Store

WEB = Path(__file__).with_name("web")
SAMPLES = Path(__file__).resolve().parents[1] / "sample_docs"
STATIC = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/app.css": ("app.css", "text/css")}
MAX_UPLOAD = 50 * 1024 * 1024
MAX_JSON = 64 * 1024


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def safe_name(name: str) -> str:
    """A plain file name: no folders, no characters that mean something to the file system."""
    name = re.sub(r"[^\w.\-()& ]", "_", re.split(r"[\\/]", name)[-1]).strip(" .")
    if Path(name).suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ApiError(415, f"{name or 'This file'} is not a supported type. Use {', '.join(sorted(SUPPORTED_EXTENSIONS))}.")
    return name


class App:
    """Everything the API can do, independent of HTTP. One lock: this serves one person on one machine."""

    def __init__(self, db: str, gaz: Optional[Gazetteer] = None):
        self.cfg = Config(db_path=db)
        self.gaz = gaz
        self.store = Store(db, check_same_thread=False)
        self.uploads = Path(db).resolve().parent / "uploads"
        self.llm = LLM(self.cfg)
        self.lock = threading.RLock()
        self._model: Optional[Model] = None
        self._version = None

    @property
    def model(self) -> Model:
        # data_version changes when another process (the CLI) writes to the index
        version = self.store.con.execute("PRAGMA data_version").fetchone()[0]
        if self._model is None or version != self._version:
            self._model, self._version = Model(self.store), version
        return self._model

    # ------------------------------------------------------------------ reads
    def summary(self) -> dict:
        m = self.model
        an = Analyzer(m)
        return {"overview": an.overview(), "critical": an.critical_nodes(6), "ai": self.llm.available,
                "samples": SAMPLES.is_dir(), "extensions": sorted(SUPPORTED_EXTENSIONS),
                "documents": [{"id": d["id"], "title": d["title"], "code": d["doc_code"], "type": d["doc_type"],
                               "file": Path(d["path"]).name, "sections": d["n_sections"],
                               "owner": d["metadata"].get("process owner") or d["metadata"].get("owner")}
                              for d in sorted(m.docs.values(), key=lambda d: d["title"].lower())]}

    def processes(self) -> List[dict]:
        m = self.model
        keys = ("id", "name", "owner", "owner_source", "trigger", "steps", "systems", "roles", "source")
        return [{**{k: p[k] for k in keys}, "document": m.doc_label(p["doc_id"])}
                for p in sorted(m.processes, key=lambda p: p["name"].lower())]

    def raci(self) -> dict:
        return raci(self.model)

    def graph(self) -> dict:
        return json.loads(self.model.graph.to_json())

    def issues(self) -> List[dict]:
        return [vars(f) for f in Analyzer(self.model).gaps(stale_days=self.cfg.stale_after_days)]

    def topic(self, topic: str) -> dict:
        an = Analyzer(self.model)
        info = an.explain(topic)
        if not info:
            raise ApiError(404, f"Nothing in the documents matches “{topic}”.")
        node = info["node"]

        def reach(direction: str) -> List[dict]:
            res = an.impact(node.id, direction) if node else None
            return [{"id": n.id, "label": n.label, "kind": n.kind, "depth": d, "via": e.rel}
                    for n, d, e in (res["affected"] if res else [])]

        label = node.label if node else topic
        relations = [(label, rel, obj, ev) for rel, obj, ev in info["outgoing"]]
        relations += [(subj, rel, label, ev) for subj, rel, ev in info["incoming"]]
        return {"id": node.id if node else None, "label": label, "kind": node.kind if node else None,
                "relations": [{"subject": s, "relation": r, "object": o, "evidence": ev} for s, r, o, ev in relations],
                "processes": [{"id": p["id"], "name": p["name"]} for p in info["processes"]],
                "rules": [r["text"] for r in info["rules"]],
                "terms": [{"term": t["term"], "definition": t["definition"]} for t in info["terms"]],
                "documents": info["documents"], "affects": reach("down"), "depends_on": reach("up")}

    def ask(self, question: str) -> dict:
        question = question.strip()
        if not question:
            raise ApiError(400, "Type a question first.")
        a = ask(self.model, question, self.llm)
        return {"mode": a.mode, "text": a.text, "facts": a.facts,
                "passages": [{"title": p["title"], "section": p["section"], "text": p["text"]} for p in a.passages]}

    def report(self) -> str:
        return build_report(self.model)

    # ------------------------------------------------------------------ writes
    def _ingest(self, paths: List[str]) -> dict:
        log: List[str] = []
        stats = ingest(paths, self.store, self.cfg, self.gaz, log=log.append)
        self._model = None
        return {**stats, "errors": [line.strip(" !") for line in log if line.startswith("  !")]}

    def add_samples(self) -> dict:
        if not SAMPLES.is_dir():
            raise ApiError(404, "The sample documents are not part of this installation.")
        return self._ingest([str(SAMPLES)])

    def upload(self, name: str, body: bytes) -> dict:
        name = safe_name(name)
        self.uploads.mkdir(parents=True, exist_ok=True)
        path = self.uploads / name
        previous = path.read_bytes() if path.exists() else None
        path.write_bytes(body)
        stats = self._ingest([str(path)])
        if stats["failed"]:
            # leave nothing half-added: put the earlier version back, or remove the unreadable file
            if previous is None:
                path.unlink()
            else:
                path.write_bytes(previous)
            reason = stats["errors"][0].replace(str(path), "").strip(": ")
            raise ApiError(422, f"Could not read {name}: {reason}")
        return stats

    def remove(self, doc_id: int) -> dict:
        doc = self.model.docs.get(doc_id)
        if not doc:
            raise ApiError(404, "That document is no longer in the index.")
        self.store.remove_document(doc["path"])
        path = Path(doc["path"])
        if path.parent == self.uploads and path.exists():     # our own copy; files elsewhere belong to the user
            path.unlink()
        self._model = None
        return {"removed": doc["title"]}


class Handler(BaseHTTPRequestHandler):
    app: App
    server_version = "DocReverse"
    timeout = 60

    def log_message(self, *args) -> None:
        pass

    # ------------------------------------------------------------------ plumbing
    def _send(self, status: int, body: bytes, ctype: str, filename: str = "") -> None:
        self.send_response(status)
        self.send_header("Content-Type", f"{ctype}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, status: int = 200) -> None:
        self._send(status, json.dumps(data).encode(), "application/json")

    def _body(self, limit: int) -> bytes:
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            raise ApiError(411, "Missing content length.") from None
        if not 0 <= length <= limit:
            raise ApiError(413, "That file is too large. The limit is 50 MB." if limit == MAX_UPLOAD else "That request is too long.")
        return self.rfile.read(length)

    def _handle(self) -> None:
        try:
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            if host not in ("127.0.0.1", "localhost"):
                raise ApiError(403, "This server only answers local requests.")
            if self.command != "GET" and self.headers.get("X-DocReverse") != "1":
                raise ApiError(403, "Missing X-DocReverse header.")
            url = urlsplit(self.path)
            self._route(url.path, {k: v[0] for k, v in parse_qs(url.query).items()})
        except ApiError as e:
            self._json({"error": str(e)}, e.status)
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception as e:
            print(f"{self.command} {self.path}: {e!r}", file=sys.stderr)
            self._json({"error": "Something went wrong. The terminal running DocReverse has the details."}, 500)

    do_GET = do_POST = do_DELETE = _handle

    def _route(self, path: str, q: dict) -> None:
        app, route = self.app, (self.command, path)
        if self.command == "GET" and path in STATIC:
            name, ctype = STATIC[path]
            return self._send(200, (WEB / name).read_bytes(), ctype)
        # read the body before taking the lock, so a slow upload does not block the page
        body = self._body(MAX_UPLOAD if path == "/api/documents" else MAX_JSON) if self.command == "POST" else b""
        with app.lock:
            if route == ("GET", "/api/summary"):
                return self._json(app.summary())
            if route == ("GET", "/api/processes"):
                return self._json(app.processes())
            if route == ("GET", "/api/raci"):
                return self._json(app.raci())
            if route == ("GET", "/api/graph"):
                return self._json(app.graph())
            if route == ("GET", "/api/issues"):
                return self._json(app.issues())
            if route == ("GET", "/api/topic"):
                return self._json(app.topic(q.get("q", "")))
            if route == ("GET", "/api/report"):
                return self._send(200, app.report().encode(), "text/markdown", "docreverse-report.md")
            if route == ("POST", "/api/ask"):
                try:
                    question = json.loads(body)["question"]
                except (ValueError, KeyError, TypeError):
                    raise ApiError(400, "Expected JSON with a question.") from None
                return self._json(app.ask(str(question)))
            if route == ("POST", "/api/samples"):
                return self._json(app.add_samples())
            if route == ("POST", "/api/documents"):
                return self._json(app.upload(q.get("name", ""), body))
            if route == ("DELETE", "/api/documents"):
                if not re.fullmatch(r"[0-9]{1,15}", q.get("id", "")):
                    raise ApiError(400, "Expected a document id.")
                return self._json(app.remove(int(q["id"])))
        raise ApiError(404, "Not found.")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"       # on Windows this would let two servers share one port


def make_server(db: str, port: int = 8000, gaz: Optional[Gazetteer] = None) -> Server:
    httpd = Server(("127.0.0.1", port), type("BoundHandler", (Handler,), {}))   # claim the port before opening the index
    httpd.RequestHandlerClass.app = App(db, gaz)
    return httpd


def serve(db: str, port: int = 8000, open_browser: bool = True, gaz: Optional[Gazetteer] = None) -> int:
    try:
        httpd = make_server(db, port, gaz)
    except OSError as e:
        print(f"error: cannot use port {port} ({e.strerror or e}). Try another, e.g. --port {port + 1}", file=sys.stderr)
        return 2
    url = f"http://127.0.0.1:{httpd.server_port}"
    print(f"DocReverse is running at {url}  (Ctrl+C to stop)", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.server_close()
    return 0
