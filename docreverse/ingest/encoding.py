"""Decode text files, which rarely say how they were written."""
from __future__ import annotations

import codecs
import re

_BOMS = [(codecs.BOM_UTF8, "utf-8-sig"), (codecs.BOM_UTF16_LE, "utf-16"), (codecs.BOM_UTF16_BE, "utf-16")]


def decode(raw: bytes, declared: str = "") -> str:
    """Byte-order mark, then the declared charset, then UTF-8, then Windows-1252, which older Office tools write."""
    for bom, enc in _BOMS:
        if raw.startswith(bom):
            return raw.decode(enc, errors="replace")
    for enc in filter(None, (declared, "utf-8", "cp1252")):
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("latin-1")


def html_charset(raw: bytes) -> str:
    m = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", raw[:2048], re.I)
    return m.group(1).decode("ascii") if m else ""
