"""Responsibility matrix (RACI): who does each process, who answers for it, who is consulted and who is told.

    R  responsible   carries out a step
    A  accountable   the owner of the process
    C  consulted     only approves or reviews
    I  informed      only receives something
"""
from __future__ import annotations

import csv
import io
from typing import Dict, List

from .model import Model
from .textutil import norm_key

JUDGES = {"approves", "reviews"}


def raci(model: Model) -> dict:
    """{"people": [...], "rows": [{"process", "id", "document", "cells": {person: "A/R"}, "inferred_owner", "problems"}]}"""
    rows: List[dict] = []
    totals: Dict[str, int] = {}
    for p in sorted(model.processes, key=lambda p: p["name"].lower()):
        names: Dict[str, str] = {}                  # normalised -> as written
        letters: Dict[str, set] = {}

        def give(name: str, letter: str) -> None:
            key = norm_key(name)
            names.setdefault(key, name)
            letters.setdefault(key, set()).add(letter)

        verbs: Dict[str, set] = {}
        steps = {norm_key(s["text"]).rstrip("…") for s in p["steps"]}
        for r in model.relations:
            if r["doc_id"] != p["doc_id"] or r["section"] != p["section"]:
                continue
            if not any(norm_key(r["evidence"]).rstrip("…") in s or s in norm_key(r["evidence"]) for s in steps):
                continue
            # "approves it in Concur" is still only an approval; "reviews it and grants access in Okta" is more
            only_place = r["predicate"] == "uses" and " and " not in r["evidence"]
            if r["subject_kind"] in ("role", "team") and not only_place:
                verbs.setdefault(norm_key(r["subject"]), set()).add(r["predicate"])
            if r["predicate"] == "sends_to" and r["object_kind"] in ("role", "team"):
                give(r["object"], "I")
        for s in p["steps"]:
            if s.get("actor"):
                give(s["actor"], "R")
        for key, preds in verbs.items():
            if key in letters and preds <= JUDGES:
                letters[key] = (letters[key] - {"R"}) | {"C"}
        if p["owner"]:
            give(p["owner"], "A")

        cells = {}
        for key, got in letters.items():
            if "R" in got or "C" in got:
                got.discard("I")                    # someone who acts is not merely informed
            cells[names[key]] = "/".join(x for x in "ARCI" if x in got)
            totals[names[key]] = totals.get(names[key], 0) + 1
        problems = []
        if not p["owner"]:
            problems.append("nobody accountable")
        if not any("R" in v for v in cells.values()):
            problems.append("nobody responsible")
        rows.append({"process": p["name"], "id": p["id"], "document": model.doc_label(p["doc_id"]), "cells": cells,
                     "inferred_owner": p["owner_source"] == "inferred", "problems": problems})
    return {"people": sorted(totals, key=lambda n: (-totals[n], n)), "rows": rows}


def to_markdown(matrix: dict) -> str:
    if not matrix["rows"]:
        return "_No processes were detected._"
    rows = matrix["rows"]
    lines = ["| | " + " | ".join(r["process"].replace("|", "\\|") for r in rows) + " |", "|---|" + "---|" * len(rows)]
    for person in matrix["people"]:
        lines.append(f"| {person} | " + " | ".join(r["cells"].get(person, "") for r in rows) + " |")
    lines += ["", "R = carries out steps, A = owns the process, C = approves or reviews, I = is informed."]
    lines += [f"- **{r['process']}**: {', '.join(r['problems'])}." for r in matrix["rows"] if r["problems"]]
    return "\n".join(lines)


def to_csv(matrix: dict) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")

    def cell(text: str) -> str:                     # a spreadsheet would run a name that starts like a formula
        return "'" + text if text[:1] in "=+-@" else text

    w.writerow(["Role or team", *(cell(r["process"]) for r in matrix["rows"])])
    for person in matrix["people"]:
        w.writerow([cell(person), *(r["cells"].get(person, "") for r in matrix["rows"])])
    return out.getvalue()
