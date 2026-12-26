"""What changed between two versions of a set of documents: in the way of working, not in the wording."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Dict, List, Tuple

from .model import Model
from .textutil import norm_key


@dataclass
class Change:
    kind: str           # added | removed | changed
    what: str           # document | process | owner | step | relation | rule
    where: str
    text: str
    detail: List[str] = field(default_factory=list)


def _doc_key(d: dict) -> str:
    return d["doc_code"] or norm_key(d["title"])


def _by_key(model: Model) -> Dict[str, dict]:
    """Documents by code or title. Two that share it are told apart by file name, so neither is lost."""
    count = Counter(_doc_key(d) for d in model.docs.values())
    return {_doc_key(d) + (f" {Path(d['path']).name}" if count[_doc_key(d)] > 1 else ""): d for d in model.docs.values()}


def _steps(old: List[str], new: List[str], where: str) -> List[Change]:
    out: List[Change] = []
    a, b = [norm_key(s) for s in old], [norm_key(s) for s in new]
    for op, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        gone, come = old[i1:i2], new[j1:j2]
        # a reworded step reads better as one change than as a removal and an addition
        while gone and come and SequenceMatcher(None, gone[0].lower(), come[0].lower()).ratio() >= 0.6:
            out.append(Change("changed", "step", where, come[0], [f"was: {gone[0]}"]))
            gone, come = gone[1:], come[1:]
        out += [Change("removed", "step", where, s) for s in gone]
        out += [Change("added", "step", where, s) for s in come]
    return out


def compare(old: Model, new: Model) -> List[Change]:
    out: List[Change] = []
    old_docs, new_docs = _by_key(old), _by_key(new)
    out += [Change("removed", "document", old.doc_label(old_docs[k]["id"]), "") for k in sorted(old_docs.keys() - new_docs.keys())]
    out += [Change("added", "document", new.doc_label(new_docs[k]["id"]), "") for k in sorted(new_docs.keys() - old_docs.keys())]

    for key in sorted(old_docs.keys() & new_docs.keys()):
        a, b = old_docs[key]["id"], new_docs[key]["id"]
        where = new.doc_label(b)
        pa = {norm_key(p["name"]): p for p in old.processes if p["doc_id"] == a}
        pb = {norm_key(p["name"]): p for p in new.processes if p["doc_id"] == b}
        out += [Change("removed", "process", where, pa[n]["name"]) for n in sorted(pa.keys() - pb.keys())]
        out += [Change("added", "process", where, pb[n]["name"]) for n in sorted(pb.keys() - pa.keys())]
        for n in sorted(pa.keys() & pb.keys()):
            p, q = pa[n], pb[n]
            if norm_key(p["owner"] or "") != norm_key(q["owner"] or ""):
                out.append(Change("changed", "owner", q["name"], q["owner"] or "nobody", [f"was: {p['owner'] or 'nobody'}"]))
            out += _steps([s["text"] for s in p["steps"]], [s["text"] for s in q["steps"]], q["name"])

        def triples(m: Model, doc: int) -> Dict[Tuple[str, str, str], str]:
            return {(norm_key(r["subject"]), r["predicate"], norm_key(r["object"])):
                    f"{r['subject']} {r['predicate'].replace('_', ' ')} {r['object']}" for r in m.relations if r["doc_id"] == doc}

        ra, rb = triples(old, a), triples(new, b)
        out += [Change("removed", "relation", where, ra[t]) for t in ra if t not in rb]
        out += [Change("added", "relation", where, rb[t]) for t in rb if t not in ra]

        def rules(m: Model, doc: int) -> Dict[str, str]:
            step_texts = {norm_key(s["text"]) for p in m.processes if p["doc_id"] == doc for s in p["steps"]}
            return {norm_key(r["text"]): r["text"] for r in m.rules if r["doc_id"] == doc and norm_key(r["text"]) not in step_texts}

        ua, ub = rules(old, a), rules(new, b)
        out += _steps_as_rules([ua[k] for k in ua if k not in ub], [ub[k] for k in ub if k not in ua], where)
    return out


def _steps_as_rules(gone: List[str], come: List[str], where: str) -> List[Change]:
    out: List[Change] = []
    for g in gone:
        best = max(come, key=lambda c: SequenceMatcher(None, g.lower(), c.lower()).ratio(), default=None)
        if best is not None and SequenceMatcher(None, g.lower(), best.lower()).ratio() >= 0.6:
            come.remove(best)
            out.append(Change("changed", "rule", where, best, [f"was: {g}"]))
        else:
            out.append(Change("removed", "rule", where, g))
    return out + [Change("added", "rule", where, c) for c in come]
