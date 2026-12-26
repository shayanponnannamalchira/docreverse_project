"""Write the web interface as a folder of static files: a read-only copy to share, no server or Python needed."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from .server import WEB, ApiError, App

QUESTIONS = ("Who approves expense claims over $2,500?", "How does a vendor get approved?", "What happens in a Severity 1 incident?")


def write_snapshot(app: App, out: Path, questions: Iterable[str] = QUESTIONS) -> int:
    """Returns the number of topics written."""
    out.mkdir(parents=True, exist_ok=True)
    app.llm.client = None                       # a snapshot never calls the AI layer
    graph = app.graph()
    topics = {}
    for n in graph["nodes"]:
        try:
            topics[n["id"]] = app.topic(n["id"])
        except ApiError:
            continue
    data = {"summary": {**app.summary(), "samples": False}, "issues": app.issues(), "processes": app.processes(),
            "raci": app.raci(), "graph": graph, "topics": topics, "answers": {q: app.ask(q) for q in questions}}
    # "<" is escaped so that no document text can close the script element or open a comment
    body = "window.SNAPSHOT = " + json.dumps(data).replace("<", "\\u003c") + ";\n"
    (out / "snapshot.js").write_text(body, encoding="utf-8")
    page = (WEB / "index.html").read_text(encoding="utf-8")
    page = page.replace('<script src="app.js">', '<script src="snapshot.js"></script>\n<script src="app.js">')
    page = page.replace("Runs on this computer", "Read-only snapshot")
    (out / "index.html").write_text(page, encoding="utf-8")
    for name in ("app.js", "app.css"):
        (out / name).write_bytes((WEB / name).read_bytes())
    (out / "docreverse-report.md").write_text(app.report(), encoding="utf-8")
    return len(topics)
