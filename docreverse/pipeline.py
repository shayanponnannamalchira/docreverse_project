"""Orchestration: load -> analyse -> store."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Callable, Iterable, List, Optional, Tuple

from .config import SUPPORTED_EXTENSIONS, Config
from .extract.context import learn_names, resolve_references
from .extract.entities import Gazetteer, Span, find_spans
from .extract.facts import extract_facts, extract_references, extract_terms
from .extract.processes import extract_processes
from .extract.relations import extract_relations
from .extract.rules import extract_rule
from .ingest import load_document
from .models import Document, Extraction, Mention, Relation
from .store import Store
from .textutil import shorten, split_sentences

CLAUSE_NUMBER = re.compile(r"^(?:\d{1,2}(?:\.\d{1,2})+|\([a-z0-9]{1,3}\))\.?\s+(?=[A-Z])")      # "3.1 The Owner ..." in policies
ANALYSED_KINDS = {"paragraph", "list_item", "table_row", "field", "comment"}


OWNER_FIELD = re.compile(r"^(?:process |document )?owner:\s*(.+)$", re.I)


def owner_span(text: str, gaz: Optional[Gazetteer]) -> Optional[Span]:
    """The value of an "Owner:" line. Anything named there is a person or a team, whatever it is called."""
    m = OWNER_FIELD.match(text)
    if not m:
        return None
    name = m.group(1).strip().rstrip(".")
    whole = next((s for s in find_spans(name, gaz) if s.end - s.start == len(name) and s.kind in ("role", "team")), None)
    if whole:
        return Span(m.start(1), m.end(1), whole.name, whole.kind)
    if not 1 <= len(name.split()) <= 5 or not name[0].isupper():
        return None
    return Span(m.start(1), m.end(1), name, "team")


def _row_relations(row: str, gaz: Gazetteer, recent: List[str], section: str) -> List[Relation]:
    """A responsibility table has the subject in one cell and the verb in another: "Role: Auditor; Task: Checks the ..."."""
    cells = [c.partition(": ")[2] or c for c in row.split("; ")]
    name = cells[0].strip()
    who = any(s.kind in ("role", "team") and s.end - s.start == len(name) for s in find_spans(name, gaz))
    if not who:
        return []
    out: List[Relation] = []
    for cell in (c.strip() for c in cells[1:]):
        if cell[:1].isupper() and " " in cell:
            sent = f"{name} {cell[0].lower()}{cell[1:]}"
            for r in extract_relations(sent, resolve_references(sent, find_spans(sent, gaz), recent), section):
                r.evidence = shorten(row, 240)          # quote the document, not the sentence made from it
                out.append(r)
    return out


# column titles that say how the first column relates to the people or systems in the cell
_COLUMNS = [("uses", re.compile(r"^(?:used by|users?)$", re.I)), ("approves", re.compile(r"^(?:approved by|approvers?|sign-?off)$", re.I)),
            ("reviews", re.compile(r"^(?:reviewed by|reviewers?|checked by)$", re.I)),
            ("creates", re.compile(r"^(?:prepared by|created by|authors?|written by|raised by)$", re.I)),
            ("responsible_for", re.compile(r"^(?:(?:\w+ )?owners?|owned by|maintained by|managed by|responsible|accountable)$", re.I))]


def _register_relations(row: str, gaz: Gazetteer, section: str) -> List[Relation]:
    """A register names a thing first and people under a column title: "System: Oracle; Used by: Payroll Team"."""
    cells = [(h.strip(), v.strip()) for h, sep, v in (c.partition(": ") for c in row.split("; ")) if sep]
    if len(cells) < 2:
        return []
    title, thing = cells[0]
    whole = next((s for s in find_spans(thing, gaz) if s.end - s.start == len(thing)), None)
    kind = whole.kind if whole else "system" if re.fullmatch(r"(?:system|tool|application|software|platform)(?: name)?", title, re.I) else None
    if kind not in ("system", "artifact"):
        return []
    out: List[Relation] = []
    for head, value in cells[1:]:
        pred = next((p for p, rx in _COLUMNS if rx.match(head)), None)
        if pred and not (pred == "uses" and kind != "system"):
            out += [Relation(s.name, s.kind, pred, whole.name if whole else thing, kind, section, shorten(row, 240))
                    for s in find_spans(value, gaz) if s.kind in ("role", "team")]
    return out


def analyse_document(doc: Document, gaz: Optional[Gazetteer] = None) -> Extraction:
    ex = Extraction()
    gaz = gaz or Gazetteer()
    parsed = [(sec, blk, split_sentences(CLAUSE_NUMBER.sub("", blk.text))) for sec in doc.sections for blk in sec.blocks if blk.kind in ANALYSED_KINDS]
    learned = learn_names((s for _, blk, sents in parsed if blk.kind != "field" for s in sents), gaz)
    gaz = gaz.with_learned(learned)

    recent: List[str] = []          # artifacts named so far, newest last: what "it" and "the request" can refer to
    for sec, blk, sents in parsed:
        last: Optional[Relation] = None     # what "she" in the next sentence of the same paragraph refers to
        for sent in sents:
            owner = owner_span(sent, gaz)
            spans = [owner] if owner else find_spans(sent, gaz)
            if blk.kind == "field":             # "Department: Finance" mentions Finance, not a department
                spans = [s for s in spans if s.start > sent.find(":")]
            for sp in spans:
                ex.mentions.append(Mention(sp.name, sp.kind, sec.heading, sent[:240]))
            found = extract_relations(sent, resolve_references(sent, spans, recent, last), sec.heading)
            ex.relations.extend(found)
            last = found[-1] if found else last
            if blk.kind == "table_row":
                ex.relations.extend(_row_relations(sent, gaz, recent, sec.heading))
                ex.relations.extend(_register_relations(sent, gaz, sec.heading))
            recent.extend(sp.name for sp in spans if sp.kind == "artifact")
            if blk.kind != "field":
                rule = extract_rule(sent, sec.heading)
                if rule:
                    ex.rules.append(rule)
            ex.facts.extend(extract_facts(sent, sec.heading))
            ex.references.extend(extract_references(sent, doc))
    ex.terms = extract_terms(doc)
    ex.processes = extract_processes(doc, gaz, ex.relations)
    return ex


def make_chunks(doc: Document, size: int, overlap: int) -> List[Tuple[str, str]]:
    """Split each section into search chunks of roughly `size` characters."""
    chunks: List[Tuple[str, str]] = []
    for sec in doc.sections:
        buf: List[str] = []
        length = 0
        for b in sec.blocks:
            if b.kind == "heading":
                continue
            text = ("- " if b.kind == "list_item" else "") + b.text
            if length + len(text) > size and buf:
                chunks.append((sec.heading, "\n".join(buf)))
                keep = buf[-1] if len(buf[-1]) <= overlap else None
                buf, length = ([keep] if keep else []), (len(keep) if keep else 0)
            buf.append(text)
            length += len(text)
        if buf:
            chunks.append((sec.heading, "\n".join(buf)))
    return chunks


def discover(paths: Iterable[str]) -> List[Path]:
    files: List[Path] = []
    for p in paths:
        path = Path(p)
        if path.is_file():
            files.append(path)
        else:
            for root, dirs, names in os.walk(path):
                dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("__pycache__", "node_modules")]
                for n in sorted(names):
                    if not n.startswith(".") and not n.startswith("~$") and Path(n).suffix.lower() in SUPPORTED_EXTENSIONS:
                        files.append(Path(root) / n)
    return sorted(files)


def ingest(paths: Iterable[str], store: Store, cfg: Config, gaz: Optional[Gazetteer] = None, force: bool = False,
           log: Callable[[str], None] = print,
           enrich: Optional[Callable[[Document, Extraction], int]] = None) -> dict:
    """Read, analyse and store every supported file. `enrich` may add to each extraction (used by `--deep`)."""
    signature = gaz.signature() if gaz else ""
    stats = {"added": 0, "updated": 0, "unchanged": 0, "failed": 0}
    for f in discover(paths):
        try:
            doc = load_document(f)
            if signature:
                doc.sha += f"+{signature}"      # a new vocabulary makes an unchanged file worth re-reading
            existing = store.document_sha(doc.path)
            if existing == doc.sha and not force and not enrich:
                stats["unchanged"] += 1
                continue
            ex = analyse_document(doc, gaz)
            extra = f" (+{enrich(doc, ex)} items from LLM)" if enrich else ""
        except Exception as e:                  # one bad file must never stop the batch
            stats["failed"] += 1
            log(f"  ! {f}: {e}")
            continue
        store.save_document(doc, ex, make_chunks(doc, cfg.chunk_chars, cfg.chunk_overlap))
        stats["updated" if existing else "added"] += 1
        log(f"  + {f}  [{doc.doc_type}] {len(doc.sections)} sections, {len(ex.processes)} processes, "
            f"{len(ex.relations)} relations, {len(ex.rules)} rules{extra}")
        if doc.metadata.get("partly read"):
            log(f"    only partly read: {doc.metadata['partly read']}")
    return stats
