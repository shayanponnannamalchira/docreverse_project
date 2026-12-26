"""What a whole document tells us that a single sentence does not.

Two things need more than one sentence:

* **Names outside the vocabulary.** No word list contains "Grants Convenor" or "GitHub Actions", but the way a document
  uses a name gives its kind away: the subject of "approves" is a person, what follows "deployed using" is a tool.
  `learn_names` collects such clues over the document and lets the majority decide.
* **References back.** "The request", "it" and "them" stand for something named earlier. `resolve_references` adds a
  span for them, so the relation extractor sees the thing itself.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Dict, Iterable, List, Optional

from ..models import Relation
from ..textutil import strip_leading
from .entities import ARTIFACT_HEAD_RE, CAP_STOP, TEAM_HEAD_RE, TOKEN_STOP, Gazetteer, Span, depluralize, find_spans

_CAP_NAME = r"[A-Z][A-Za-z0-9&]*(?:[ \-][A-Z][A-Za-z0-9&]*){0,4}"
_DET = r"(?:[Tt]he|[Aa]n?|[Ee]ach|[Ee]very|[Oo]ur|[Yy]our)"
_ADV = r"(?:(?:both|either|in\s+turn|must|shall|will|should|can|may|then|also|always|first|only|\w+ly)\s+)*"
# things people do in procedures; the subject of one of these is a person, not a form or a tool
_HUMAN_VERB = (
    r"(?:approve|review|check|verif(?:y|ie)|sign|submit|complete|fill|prepare|draft|write|raise|decide|assess|examine|"
    r"inspect|confirm|schedule|contact|notif(?:y|ie)|inform|escalate|request|reject|investigate|assign|record|"
    r"enter|update|upload|open|close|pay|order|collect|scan|deliver|perform|conduct|ask|agree|report|send|email|"
    r"create|deploy|screen|present|negotiate|calculate|reconcile|monitor|follow|attach|own|manage|maintain|"
    r"acknowledge|authori[sz]e|issue|archive|test|validate|return|receive|coordinate|provide|share|publish|distribute|circulate|supply|supplie|evaluate|assess|score|read|compile|endorse|"
    r"cancel|reject|tell|remind|visit|repair|install|register|release|revoke|grant|appoint|chair|arrange|book|log|file)(?:s|es|d|ed)?")

_CLUES = [
    ("role", re.compile(rf"\b{_DET}\s+({_CAP_NAME})\s+{_ADV}{_HUMAN_VERB}\b")),
    ("role", re.compile(rf"\b(?:approved|reviewed|signed|prepared|checked|raised|issued|owned|written|completed|submitted|"
                        rf"authori[sz]ed|confirmed|notified|drafted)(?:\s+off)?\s+by\s+(?:the|an?)\s+({_CAP_NAME})\b")),
    ("role", re.compile(rf"\breports?\s+(?:directly\s+)?to\s+the\s+({_CAP_NAME})\b")),
    ("role", re.compile(rf"\b{_DET}\s+({_CAP_NAME})\s+(?:(?:must|shall|will|should|is|are)\s+)(?:be\s+)?(?:\w+ly\s+)?(?:notified|informed|told|alerted)\b")),
    ("recipient", re.compile(rf"\b(?:send|forward|return|submit|escalate|present|hand|refer|report|pass)(?:e?s|ed)?\b[^.;,]*?\bto\s+the\s+({_CAP_NAME})\b")),
    ("system", re.compile(rf"(?:^|\.\s)({_CAP_NAME})\s+(?:pulls?|gets?|obtains?|receives?|imports?|fetch(?:es)?)\s+(?:\w+\s+){{1,5}}from\s+[A-Z]")),
    ("system", re.compile(rf"\bfeeds\s+({_CAP_NAME})\b")),
    ("system", re.compile(rf"\b(?:deploys?|builds?|tests?|works?|scans?|manages?)\s+with\s+({_CAP_NAME})\b")),
    ("system", re.compile(rf"(?:pull|get|obtain|receive|import|fetch|read|take)(?:e?s)?\s+(?:\w+\s+){{1,5}}from\s+({_CAP_NAME})\b")),
    ("system", re.compile(rf"\b(?:using|via|through|log(?:s|ged)?\s+in(?:to)?|stored\s+in|recorded\s+in|integrates?\s+with|"
                          rf"sync(?:s|ed)?\s+(?:with|to)|connect(?:s|ed)?\s+to|exported\s+from|(?:data|logs?|records?|reports?|"
                          rf"extracts?)\s+from)\s+({_CAP_NAME})\b")),
    ("system", re.compile(rf"(?:^|\.\s)({_CAP_NAME})\s+(?:integrates?\s+with|syncs?\s+(?:with|to)|feeds)\b")),
]
_PAIRED = re.compile(r"\s+(?:and|or)\s+([A-Z][A-Za-z0-9]{2,})\b(?!\s+[A-Z])")      # "PagerDuty and Jira"
_NAMED_THING = re.compile(rf"\b{_DET}\s+((?:[A-Z][A-Za-z0-9&]*[ \-]){{1,4}}[A-Z][A-Za-z0-9&]*)\b")
_NOT_NAMES = CAP_STOP | TOKEN_STOP | {"I", "If", "It", "When", "Once", "After", "Before", "Severity", "Priority"}
_PERSON_SUFFIX = re.compile(r"(?:er|or|ist|ian|ee|ant|ent|ar)$")


def _usable(name: str) -> bool:
    words = name.split()
    return bool(words) and not (len(words) == 1 and (words[0] in _NOT_NAMES or len(name) < 3)) and not re.search(r"[A-Z]{2,}-\d", name)


def learn_names(sentences: Iterable[str], gaz: Optional[Gazetteer] = None) -> Dict[str, str]:
    """Names this document introduces that the vocabulary does not know, with the kind its usage suggests."""
    votes: Dict[str, Counter] = defaultdict(Counter)
    for sent in sentences:
        spans = find_spans(sent, gaz)
        known = {(s.start, s.end) for s in spans}
        for s in spans:
            if s.kind == "system":              # found by a cue word here, so recognise it without one elsewhere
                votes[s.name]["system"] += 1
                pair = _PAIRED.match(sent, s.end)
                if pair and _usable(pair.group(1)) and not any(a <= pair.start(1) < b for a, b in known):
                    votes[pair.group(1)]["system"] += 1

        def vote(m: "re.Match", kind: str, weight: int) -> None:
            if any(a <= m.start(1) and m.end(1) <= b for a, b in known):
                return
            name = strip_leading(m.group(1))
            if not _usable(name):
                return
            if kind == "recipient":             # what is sent somewhere goes to people, or to a department
                if len(name.split()) < 2 or ARTIFACT_HEAD_RE.search(name):
                    return
                kind = "role" if _PERSON_SUFFIX.search(name) else "team"
            if kind == "role":
                if ARTIFACT_HEAD_RE.search(name):
                    kind = "artifact"
                elif TEAM_HEAD_RE.search(name):
                    kind = "team"
                elif len(name.split()) == 1 and not _PERSON_SUFFIX.search(name):
                    return                      # "The Portal reports ..." is not evidence of a person
            votes[name if kind == "system" else depluralize(name)][kind] += weight

        for kind, rx in _CLUES:
            for m in rx.finditer(sent):
                vote(m, kind, 2)
        for m in _NAMED_THING.finditer(sent):
            vote(m, "artifact", 1)
    return {name: c.most_common(1)[0][0] for name, c in votes.items()}


_BACK_NOUN = (r"request|report|form|ticket|invoice|order|claim|contract|agreement|proposal|requisition|application|record|"
              r"checklist|statement|certificate|document|letter|note|plan|assessment|notice")
_BACK_RE = re.compile(rf"\b(?:the|this|that|each|every)\s+({_BACK_NOUN})\b(?!\s+(?-i:[A-Z]))|^({_BACK_NOUN})s\b", re.I)
_IT_RE = re.compile(r"(?<=[a-z]\s)(it|them)\b(?!\s+(?:is|are|was|were|has|have|must|should|can|will|may)\b)")


_HE_RE = re.compile(r"(?:^|[,;:]\s+|\b(?:and|if|when|once|then|but|before|after)\s+)(she|he|they)\b(?!\s+(?:are|were|must be|have been)\b)", re.I)


def resolve_references(sentence: str, spans: List[Span], recent: List[str], actor: Optional[Relation] = None) -> List[Span]:
    """Add spans for "the request", "it" and "she". `recent` holds the artifacts named so far in the document, newest
    last; `actor` is the last relation of the previous sentence, whose subject "she" stands for."""
    taken = [(s.start, s.end) for s in spans]

    def free(a: int, b: int) -> bool:
        return all(b <= x or a >= y for x, y in taken)

    out = list(spans)
    for m in _BACK_RE.finditer(sentence):
        g = 1 if m.group(1) else 2
        noun = m.group(g).lower()
        if not free(m.start(g), m.end(g)):
            continue
        name = next((n for n in reversed(recent) if n.lower().split()[-1] == noun and " " in n), None)
        if name:
            out.append(Span(m.start(g), m.end(g), name, "artifact", True))
    for m in _HE_RE.finditer(sentence):
        people = [(s.name, s.kind) for s in out if s.kind in ("role", "team") and s.end <= m.start(1)]
        if not people and actor and actor.subject_kind in ("role", "team"):
            people = [(actor.subject, actor.subject_kind)]
        if people and free(m.start(1), m.end(1)):
            out.append(Span(m.start(1), m.end(1), *people[0], True))
    for m in _IT_RE.finditer(sentence):
        before = [s for s in out if s.kind == "artifact" and s.end <= m.start()]
        name = max(before, key=lambda s: s.start).name if before else recent[-1] if actor and recent else None
        if name and free(m.start(), m.end()):
            out.append(Span(m.start(), m.end(), name, "artifact", True))
    return sorted(out, key=lambda s: s.start)
