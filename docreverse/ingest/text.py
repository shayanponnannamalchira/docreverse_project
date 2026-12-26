"""Plain-text / Markdown / reStructuredText parsing into blocks (also reused by PDF, EML)."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Set, Tuple

from ..models import Block
from .encoding import decode

MD_HEAD = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
NUM_HEAD = re.compile(r"^(\d+(?:\.\d+)+)\.?\s+(\S.{1,100})$")             # "2.1 Scope"  (needs an inner dot)
SECTION_HEAD = re.compile(r"^(?:section|article|chapter|part|appendix)\s+[\w.]+[:.\-]?\s*.*$", re.I)
LIST_ITEM = re.compile(r"^(\s*)([-*•–]|\d+[.)]|[a-z]\))\s+(.*)$")
RULE_LINE = re.compile(r"^(?:-{3,}|\*{3,}|_{3,}|={3,})$")
TABLE_SEP = re.compile(r"^\|?[\s:\-|]+\|?$")
FIELD_LINE = re.compile(
    r"^(owner|process owner|document owner|version|effective date|last reviewed|review date|next review|approved by|"
    r"department|author|status|document id|document code|doc id|revision|date|classification)\s*:\s*(.+)$", re.I)


NUM_LINE = re.compile(r"^(\d{1,2})[.)]\s+(\S.*)$")
FRONT_MATTER = re.compile(r"\A---[ \t]*\n(.*?\n)---[ \t]*(?:\n|\Z)", re.S)
KEEP_UPPER = re.compile(r"\b(?:[A-Z]{2,6}-\d{2,5}|HR|IT|QA|SOP|SLA|API|VPN|CEO|CFO|CTO|COO|USA|UK|EU|GDPR|ISO)\b")
_MARKUP = [
    (re.compile(r"!\[([^\]]*)\](?:\([^)]*\)|\[[^\]]*\])"), r"\1"),                   # images
    (re.compile(r"\[([^\]]+)\](?:\([^)]*\)|\[[^\]]*\])"), r"\1"),                    # links
    (re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1"), r"\2"),                            # bold
    (re.compile(r"(?<![\w*])\*(?=\S)([^*]+?)(?<=\S)\*(?![\w*])"), r"\1"),              # italic
    (re.compile(r"(?<!\w)_(?=\S)([^_]+?)(?<=\S)_(?!\w)"), r"\1"),
    (re.compile(r"`([^`]+)`"), r"\1"),
]


def strip_markup(line: str) -> str:
    """Markdown emphasis, links and code marks hide names: "the **Expense Report**" must read as plain text."""
    line = re.sub(r"^(\s*)>\s?", r"\1", line)
    line = re.sub(r"^(\s*[-*+]\s+)\[[ xX]\]\s+", r"\1", line)
    for rx, repl in _MARKUP:
        line = rx.sub(repl, line)
    return line


def _title_case(s: str) -> str:
    out = s.title()
    for m in KEEP_UPPER.finditer(s):            # "HR-330 LEAVE POLICY" -> "HR-330 Leave Policy"
        out = out[:m.start()] + m.group(0) + out[m.end():]
    return out


def _numbered_headings(lines: List[str]) -> Set[int]:
    """Lines such as "2. Approval limits" that title a section. They look like list items, but stand alone, count up
    1, 2, 3 through the file and have text, not the next number, below them."""
    found, expected = [], 1
    for i, line in enumerate(lines):
        m = NUM_LINE.match(line)
        if not m or int(m.group(1)) != expected or (i and lines[i - 1].strip()):
            continue
        text = m.group(2).strip()
        if len(text.split()) > 8 or text.endswith((".", ";", ",", "?", "!")):
            continue
        below = next((x for x in lines[i + 1:] if x.strip()), "")
        nxt = NUM_LINE.match(below)
        if not below or nxt and int(nxt.group(1)) == expected + 1:
            continue
        found.append(i)
        expected += 1
    return set(found) if len(found) >= 2 else set()


def _cells(line: str) -> List[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse_plaintext(text: str, markdown: bool = False) -> List[Block]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if markdown:
        fenced = False
        for n, line in enumerate(lines):
            if line.strip().startswith("```"):
                fenced = not fenced
            elif not fenced:
                lines[n] = strip_markup(line)
    numbered = _numbered_headings(lines)
    blocks: List[Block] = []
    para: List[str] = []

    def flush() -> None:
        if para:
            blocks.append(Block("paragraph", " ".join(s.strip() for s in para)))
            para.clear()

    i, in_code = 0, False
    while i < len(lines):
        line = lines[i].rstrip()
        s = line.strip()

        if s.startswith("```"):
            flush()
            in_code = not in_code
            i += 1
            continue
        if in_code:
            blocks.append(Block("code", line))
            i += 1
            continue
        if not s:
            flush()
            i += 1
            continue
        if RULE_LINE.match(s):
            flush()
            i += 1
            continue

        m = MD_HEAD.match(s)
        if m:
            flush()
            blocks.append(Block("heading", m.group(2).strip(), len(m.group(1))))
            i += 1
            continue

        if i in numbered:
            flush()
            blocks.append(Block("heading", s, 2))
            i += 1
            continue

        # setext headings:  Title\n=====   /  Title\n-----
        if not para and i + 1 < len(lines) and len(s) < 100 and not LIST_ITEM.match(line) \
                and re.fullmatch(r"=+|-{3,}", lines[i + 1].strip() or "x"):
            blocks.append(Block("heading", s, 1 if lines[i + 1].strip().startswith("=") else 2))
            i += 2
            continue

        # markdown tables
        if s.startswith("|") and s.count("|") >= 2:
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                if not TABLE_SEP.match(lines[i].strip()):
                    rows.append(_cells(lines[i]))
                i += 1
            if rows:
                header, body = rows[0], rows[1:]
                for r in body:
                    if len(r) == len(header):
                        blocks.append(Block("table_row", "; ".join(f"{h}: {v}" for h, v in zip(header, r) if v)))
                    else:
                        blocks.append(Block("table_row", " | ".join(r)))
                if not body:
                    blocks.append(Block("table_row", " | ".join(header)))
            continue

        m = NUM_HEAD.match(s)
        if m and not s.endswith(".") and len(m.group(2).split()) <= 10:
            flush()
            blocks.append(Block("heading", f"{m.group(1)} {m.group(2)}", m.group(1).count(".") + 1))
            i += 1
            continue
        if SECTION_HEAD.match(s) and len(s) < 80:
            flush()
            blocks.append(Block("heading", s, 1))
            i += 1
            continue
        if s.isupper() and 3 <= len(s) <= 80 and re.search(r"[A-Z]{3}", s) and not LIST_ITEM.match(line) \
                and not s.endswith((".", ":")):
            flush()
            blocks.append(Block("heading", _title_case(s), 1))
            i += 1
            continue

        m = LIST_ITEM.match(line)
        if m:
            flush()
            indent = len(m.group(1).replace("\t", "    "))
            marker = m.group(2)
            item = [m.group(3).strip()]
            i += 1
            # continuation lines: indented deeper than the marker, not themselves list items / headings
            while i < len(lines):
                nxt = lines[i]
                if not nxt.strip():
                    break
                nindent = len(nxt) - len(nxt.lstrip())
                # text wrapped at the margin continues the item as long as its sentence is unfinished
                unfinished = not item[-1].endswith((".", "!", "?", ":", ";")) and not FIELD_LINE.match(nxt.strip()) and nxt.strip()[0] not in "|`"
                if (nindent > indent or unfinished) and not LIST_ITEM.match(nxt) and not MD_HEAD.match(nxt.strip()):
                    item.append(nxt.strip())
                    i += 1
                else:
                    break
            blocks.append(Block("list_item", " ".join(item), indent // 2, marker[0].isdigit() or marker.endswith(")") and marker[0].isalpha()))
            continue

        m = FIELD_LINE.match(s)
        if m and not para:
            blocks.append(Block("field", f"{m.group(1).strip().title()}: {m.group(2).strip()}"))
            i += 1
            continue

        para.append(s)
        i += 1
    flush()
    return blocks


def load_text(path: Path) -> Tuple[List[Block], Dict[str, str]]:
    text = decode(path.read_bytes()).replace("\r\n", "\n")
    markdown = path.suffix.lower() in (".md", ".markdown")
    meta: Dict[str, str] = {}
    front = FRONT_MATTER.match(text) if markdown else None
    if front:
        for line in front.group(1).splitlines():
            key, sep, value = line.partition(":")
            if sep and value.strip() and re.fullmatch(r"[A-Za-z][\w \-]*", key):
                meta[re.sub(r"[_\-]", " ", key).strip().lower()] = value.strip().strip("\"'")
        text = text[front.end():]
    blocks = parse_plaintext(text, markdown)
    fields = [Block("field", f"{k.title()}: {v}") for k, v in meta.items() if FIELD_LINE.match(f"{k}: {v}")]
    return fields + blocks, meta
