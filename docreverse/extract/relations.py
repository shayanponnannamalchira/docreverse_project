"""Turn sentences into (subject, predicate, object) triples.

Method: find the verbs from a small lexicon that lie outside the entity names. Each one is an *event* with a subject
(the actor before it, or the one carried over from earlier in the sentence: "logs into Concur **and approves** ...")
and a stretch of text after it, where prepositions tell the roles apart: direct object, recipient ("to the Line
Manager"), place ("in Concur"). The passive ("is approved by") swaps the two sides. Verbs outside the lexicon still
count for "who works in which system".
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

from ..models import Relation
from ..textutil import shorten, strip_leading
from .entities import Span

PEOPLE = ("role", "team")

# --- active voice: predicate -> finite verb forms. Order matters: the first match at a position wins.
_ACTIVE = [
    ("reports_to", r"reports?\s+(?:directly\s+)?to(?!\w)"),
    ("responsible_for", r"(?:is|are)\s+(?:responsible|accountable)\s+for|(?:is|are)\s+in\s+charge\s+of|takes?\s+ownership\s+of|"
                        r"owns?|manages?|maintains?|oversees?|handles?|administers?|runs?"),
    ("depends_on", r"depends?\s+(?:up)?on|rel(?:y|ies)\s+(?:up)?on|requires?|integrates?\s+with|syncs?\s+(?:with|to)|connects?\s+to"),
    ("feeds", r"feeds?(?:\s+into)?"),
    ("approves", r"approv(?:es?|ed)|signs?\s+off(?:\s+on)?|signed\s+off(?:\s+on)?|authori[sz](?:es?|ed)"),
    ("reviews", r"reviews?|reviewed|audits?|audited|verif(?:y|ies|ied)|validate[sd]?|inspect(?:s|ed)?|check(?:s|ed)?"),
    ("triggers", r"triggers?|triggered|initiate[sd]?|kicks?\s+off|starts?|started|causes?|caused|results?\s+in|leads?\s+to"),
    ("submits", r"sends?|sent|forward(?:s|ed)?|submit(?:s|ted)?|emails?|emailed|return(?:s|ed)?|deliver(?:s|ed)?|"
                r"hands?\s+over|handed\s+over|passes|shares?|shared"),
    ("sends_to", r"escalate[sd]?|routes?|routed|assign(?:s|ed)?|notif(?:y|ies|ied)|inform(?:s|ed)?|alert(?:s|ed)?|"
                 r"contact(?:s|ed)?|pages?|paged|presents?|presented|tells?|told|reports?|reported"),
    ("uses", r"uses?|used|logs?\s+(?:in|into|on|onto)(?:\s+to)?|logged\s+(?:in|into|on|onto)|access(?:es|ed)?|enters?|entered|"
             r"records?|recorded|stores?|stored|tracks?|tracked|updates?|updated|uploads?|uploaded|posts?|posted"),
    ("creates", r"creates?|created|opens?|opened|raises?|raised|files?|filed|generates?|generated|produces?|produced|issues?|"
                r"issued|prepares?|prepared|completes?|completed|fills?\s+(?:out|in)|filled\s+(?:out|in)|drafts?|drafted|"
                r"writes?|wrote|logs?|logged"),
]
# --- passive voice: predicate -> participles
_PASSIVE = [
    ("approves", r"approved|authori[sz]ed|signed\s+off"),
    ("reviews", r"reviewed|verified|validated|checked|audited|inspected"),
    ("responsible_for", r"owned|maintained|managed|handled|administered|overseen"),
    ("creates", r"created|opened|raised|filed|generated|issued|prepared|completed|drafted|written|produced"),
    ("triggers", r"triggered|initiated|started|caused"),
    ("notifies", r"notified|informed|alerted|contacted|paged"),
    ("sends_to", r"sent|forwarded|submitted|escalated|routed|assigned|delivered|reported|directed|returned|emailed"),
    ("stored_in", r"stored|recorded|logged|tracked|kept|saved|archived|filed|held"),
    ("other", r"done|made|paid|posted|entered|updated|processed|ordered|scheduled|tested"),
]
_ADV = (r"(?:(?:must|shall|will|should|can|may|could|would|needs?\s+to|has\s+to|have\s+to|is\s+to|are\s+to|also|then|first|"
        r"next|finally|always|usually|only|both|jointly|who|which|that|not|\w+ly)\s+)*")
_ACTIVE_RE = re.compile("|".join(rf"(?P<{p}>\b(?:{v})\b)" for p, v in _ACTIVE), re.I)
_PART = "|".join(rf"(?P<{p}>(?:{v}))" for p, v in _PASSIVE)
_PASSIVE_RE = re.compile(rf"(?P<aux>\b(?:is|are|was|were|be|been|being)\s+|(?P<conj>,\s*(?:and\s+|then\s+)?|\b(?:and|or|then)\s+))"
                         rf"(?:not\s+)?(?:\w+ly\s+|also\s+|then\s+|first\s+)*(?:{_PART})\b(?:\s+off)?", re.I)

_DET = r"(?:the|an?|each|every|all|any|our|your|their|its|this|that|these|those|both|both\s+the)"
_ONLY_DET = re.compile(rf"\s*(?:{_DET}\s+)?", re.I)
_LINK = re.compile(rf"\s*(?:,\s*|\(\s*)?(?:and/or|and|or|as\s+well\s+as)?\s*(?:{_DET}\s+)?", re.I)
_CLAUSE_START = re.compile(r"[;:]\s*|,\s+|\s-\s|\b(?:when|if|once|before|after|unless|until|because|while|where|so\s+that|so)\s+", re.I)
_LEAD_IN = re.compile(rf"\s*(?:(?:and|but|then|so|if|when|once|before|after|unless|until|because|while|finally|next|first|only)\s+)*(?:{_DET}\s+)?", re.I)
_STOP = re.compile(r";|\b(?:when|if|once|before|after|unless|until|because|while|so\s+that|who|which)\b|,\s*(?:and|but|then|so)\b", re.I)
_PREP = re.compile(r"\b(to|with|in|into|on|onto|via|using|through|within|from|by|for|against|of|at|over|above|under|about|during|without|between|as)\b", re.I)
_PLACE = {"in", "into", "on", "onto", "via", "using", "through", "within", "from"}
_NOUN_BEFORE = re.compile(rf"(?:\b{_DET}|\b(?:of|for|by|in|with|no|new|his|her|per|from|'s))\s+$", re.I)
_TO_BEFORE = re.compile(r"\bto\s+$", re.I)
_MODAL_TO = re.compile(r"\b(?:needs?|has|have|is|are|required|able|allowed|expected)\s+to\s+$", re.I)
_MODAL = re.compile(rf"\b(?:must|shall|will|should|can|may|could|would|needs?\s+to|has\s+to|have\s+to)\s+{_ADV}$", re.I)
_NEGATED = re.compile(r"\b(?:not|never|cannot|no\s+longer)\s+(?:\w+ly\s+)?(?:be\s+)?$", re.I)
# where a verb can stand: after an entity, a conjunction or a modal, or after "the Engineer on duty"
_VERB_SLOT = re.compile(rf"(?:^|\x01|[,;:)]|\b(?:and|or|then|but|who|which|that|to)\b)\s*{_ADV}$|\x01\s+(?:on|in|at|of|for|from|with)(?:\s+\w+){{1,4}}\s+$", re.I)
_CONTINUES = re.compile(rf"(?:^|,|\b(?:and|or|then|but|who|which)\b)\s*{_ADV}$", re.I)

_FREE_TEXT = {"approves", "responsible_for", "reviews", "triggers", "creates", "depends_on"}
_OBJ_CUT = re.compile(r"[;]|,(?!\d)|\.(?!\d)|\b(?:when|if|before|after|within|once|so that|because|unless|until|and then|and|or|which|that)\b", re.I)
_OBJECT_KINDS = {
    "approves": ("artifact", "system", "role", "team"), "reviews": ("artifact", "system", "role", "team"), "creates": ("artifact",), "submits": ("artifact",),
    "responsible_for": ("artifact", "system", "role", "team"), "triggers": ("artifact", "system", "role", "team"),
    "depends_on": ("artifact", "system", "role", "team"), "feeds": ("system",), "reports_to": PEOPLE,
    "sends_to": PEOPLE, "uses": ("system",),
}


@dataclass
class _Event:
    start: int
    end: int
    pred: str
    passive: bool = False
    carried: bool = False       # "... and approved by": the subject of the previous passive
    negated: bool = False       # "must not be approved by": the event is stated not to happen


def _events(text: str) -> List[_Event]:
    out: List[_Event] = []
    after_passive = False
    for m in _PASSIVE_RE.finditer(text):
        pred = next(p for p, _ in _PASSIVE if m.group(p))
        follow = re.match(r"\s+(by|to|in|on|with|from|through|via|using)\b", text[m.end():], re.I)
        if m.group("conj"):
            # "and approved by": only a passive if another passive came first and a preposition follows
            if not (after_passive and follow):
                continue
        after_passive = True
        negated = bool(_NEGATED.search(text[:m.start()][-25:]) or re.search(r"\bnot\b", m.group(0), re.I))
        out.append(_Event(m.start(), m.end(), pred, True, bool(m.group("conj")), negated))
    for m in _ACTIVE_RE.finditer(text):
        if any(e.start < m.end() and m.start() < e.end for e in out):
            continue
        before = text[:m.start()]
        if _NOUN_BEFORE.search(before) or not (_VERB_SLOT.search(before) or _MODAL.search(before)):
            continue
        if _TO_BEFORE.search(before) and not _MODAL_TO.search(before) and not re.search(r"\x01\s*to\s+$", before):
            continue                                                      # "to calculate pay" is a purpose, not an event
        out.append(_Event(m.start(), m.end(), m.lastgroup or "", negated=bool(_NEGATED.search(before[-25:]))))
    return sorted(out, key=lambda e: e.start)


def _mask(sentence: str, spans: List[Span]) -> str:
    """The sentence with every entity name blanked out, so verbs are not found inside "Expense Report"."""
    chars = list(sentence)
    for s in spans:
        chars[s.start:s.end] = "\x01" * (s.end - s.start)
    return "".join(chars)


class _Sentence:
    def __init__(self, sentence: str, spans: List[Span], section: str):
        self.raw = sentence
        self.text = _mask(sentence, spans)
        self.spans = [s for s in spans if not re.match(r"['’]s?\b", sentence[s.end:])]   # "the patient's card" is not the patient
        self.section = section
        self.evidence = shorten(sentence, 240)
        self.events = _events(self.text)
        self.rels: List[Relation] = []
        self.actors: List[Tuple[int, List[Span]]] = []       # subject of each active verb, by position
        self._seen = set()

    def emit(self, subj: Span, pred: str, obj: str, kind: str) -> None:
        key = (subj.name.lower(), pred, obj.lower())
        if subj.name.lower() == obj.lower() or key in self._seen:
            return
        self._seen.add(key)
        self.rels.append(Relation(subj.name, subj.kind, pred, obj, kind, self.section, self.evidence))

    # ------------------------------------------------------------------ who
    def group_before(self, span: Span, floor: int) -> List[Span]:
        """`span` with the actors joined to it: "the Manager and the Controller"."""
        group = [span]
        for prev in reversed([s for s in self.spans if floor <= s.start < span.start]):
            joint = self.text[prev.end:group[0].start]
            if prev.kind in PEOPLE and span.kind in PEOPLE and _LINK.fullmatch(joint) and joint.strip():
                group.insert(0, prev)
            else:
                break
        return group

    def clause_subject(self, start: int, end: int) -> Optional[List[Span]]:
        """The last actor in text[start:end] that opens a clause and is followed by more than a list."""
        starts = [start] * (start == 0) + [m.end() for m in _CLAUSE_START.finditer(self.text, start, end)]
        for pos in reversed(starts):
            lead = _LEAD_IN.match(self.text, pos)
            at = lead.end() if lead else pos
            span = next((s for s in self.spans if s.start == at and s.end <= end), None)
            if span and span.kind != "artifact" and not re.match(r"\s*(?:,|$)", self.text[span.end:]):
                last = span
                for nxt in (s for s in self.spans if s.start > span.start and s.end <= end):     # "A and B review"
                    joint = self.text[last.end:nxt.start]
                    if nxt.kind in PEOPLE and _LINK.fullmatch(joint) and joint.strip():
                        last = nxt
                    else:
                        break
                return self.group_before(last, pos)
        return None

    # ------------------------------------------------------------------ what
    def objects(self, start: int, end: int) -> List[Tuple[Optional[str], Span]]:
        """(preposition or None, span) for the entities in text[start:end]. Coordinated ones share the preposition."""
        stop = _STOP.search(self.text, start, end)
        end = stop.start() if stop else end
        out: List[Tuple[Optional[str], Span]] = []
        pos, prep = start, None
        for s in self.spans:
            if s.start < start or s.end > end:
                continue
            between = self.text[pos:s.start]
            preps = _PREP.findall(between)
            if preps:
                prep = preps[-1].lower()
            elif pos != start and not (_LINK.fullmatch(between) and between.strip()):
                prep = "?"                      # another noun phrase, related in a way we do not know
            elif len(between.split()) > 6:
                prep = "?"
            out.append((prep, s))
            pos = s.end
        return out

    def free_object(self, start: int, end: int) -> Optional[str]:
        """The words after the verb, when they name no entity: "approves **expenses over $5,000**"."""
        place = re.search(r"\s+(?:in|into|on|via|using|through)\s+(?:the\s+)?(?=\x01)", self.text[start:end])
        if place and self._system_at(start + place.end()):
            end = start + place.start()         # "logs the incident in ServiceNow": the system is not part of the object
        obj = _OBJ_CUT.split(self.raw[start:end], maxsplit=1)[0].strip()
        obj = strip_leading(obj).strip(" \"'“”‘’")
        if "(" not in obj:
            obj = obj.rstrip(")").rstrip(" \"'“”‘’")
        place = re.search(r"\s+(?:in|into|on|via|using|through)\s+(?:the\s+)?(?=\x01)", self.text[start:end])
        words = obj.split()
        if not words or len(obj) < 3 or not words[0][0].isalnum() and words[0][0] not in "$€£" or _PREP.fullmatch(words[0]) or words[0].lower() in ("it", "them"):
            return None
        return " ".join(words[:7])

    def _system_at(self, pos: int) -> bool:
        return any(s.start == pos and s.kind == "system" for s in self.spans)

    def _is_noun(self, ev: _Event, direct: Span) -> bool:
        """"The employee record": a bare verb form right after a singular person is a noun."""
        word = self.raw[ev.start:ev.end].lower().split()[0]
        return (direct.kind == "role" and not word.endswith(("s", "ed")) and self.raw[direct.end - 1] != "s"
                and not self.text[direct.end:ev.start].strip() and len(self.group_before(direct, 0)) == 1
                and word not in ("sent", "wrote", "told", "is", "are"))

    # ------------------------------------------------------------------ events
    def run(self) -> List[Relation]:
        subject: List[Span] = []
        patient: List[Span] = []
        patient_text: Optional[str] = None
        pos = 0
        for i, ev in enumerate(self.events):
            stop = self.events[i + 1].start if i + 1 < len(self.events) else len(self.text)
            before = [s for s in self.spans if pos <= s.start and s.end <= ev.start]
            opener = self.clause_subject(pos, ev.start)

            if ev.passive:
                if not ev.carried:
                    patient, patient_text = self._patient(pos, ev.start, before)
                if not ev.negated:
                    self._passive(ev, stop, patient, patient_text)
                subject = [s for p, s in self.objects(ev.end, stop) if p == "by" and s.kind in PEOPLE][:1]
                pos = ev.end
                continue

            direct = before[-1] if before and re.fullmatch(rf"\s*(?:\([^)]*\)|\))?\s*,?\s*(?:to\s+)?{_ADV}",
                                                           self.text[before[-1].end:ev.start], re.I) else None
            if direct and self._is_noun(ev, direct):
                continue
            gap = self.text[pos:ev.start]
            continues = bool(_CONTINUES.search(gap) or _MODAL.search(gap))
            if direct and (direct.kind != "artifact" or ev.pred in ("triggers", "depends_on")):
                floor = pos if not i else max(pos, direct.start)
                subject = opener if opener and opener[-1] is direct else self.group_before(direct, floor)
            elif opener and (continues or self._finite(ev, opener[-1])):
                subject = opener
            elif not continues:
                if opener or subject:
                    continue                    # an adjective or noun inside the clause: "pays approved claims"
                subject = []                    # a verb whose subject we cannot name
            if subject and not ev.negated:
                self._active(ev, stop, subject)
                self.actors.append((ev.start, subject))
            pos = ev.end
        self._places()
        return self.rels

    def _finite(self, ev: _Event, subj: Span) -> bool:
        """The verb belongs to `subj` across a short phrase: "the Engineer on duty reviews ..."."""
        between = self.text[subj.end:ev.start].split()
        return self.raw[ev.start:ev.end].lower().endswith("s") and 0 < len(between) <= 5 and bool(_PREP.fullmatch(between[0]))

    def _patient(self, start: int, end: int, before: List[Span]) -> Tuple[List[Span], Optional[str]]:
        begin = start
        for m in _CLAUSE_START.finditer(self.text, start, end):
            begin = m.end()
        lead = _LEAD_IN.match(self.text, begin)
        at = lead.end() if lead else begin
        spans = [s for s in before if s.start >= begin]
        first = next((s for s in spans if not _PREP.search(self.text[at:s.start]) and s.start - at < 40), None)
        if first:
            group = [first]
            for s in spans[spans.index(first) + 1:]:
                joint = self.text[group[-1].end:s.start]
                if _LINK.fullmatch(joint) and joint.strip():
                    group.append(s)
                else:
                    break
            return group, None
        words = re.sub(rf"\s+{_ADV}$", "", self.raw[at:end].rstrip() + " ").split()
        return [], " ".join(words) if 1 <= len(words) <= 7 and not spans and words[0].lower() not in ("it", "they", "this", "that") else None

    def _passive(self, ev: _Event, stop: int, patient: List[Span], patient_text: Optional[str]) -> None:
        objs = self.objects(ev.end, stop)
        agents = [s for p, s in objs if p == "by" and s.kind != "artifact"]
        if ev.pred == "notifies":
            for a in agents:
                for p in patient:
                    if p.kind in PEOPLE:
                        self.emit(a, "sends_to", p.name, p.kind)
        elif ev.pred not in ("sends_to", "stored_in", "other"):
            for a in agents:
                for p in patient:
                    self.emit(a, ev.pred, p.name, p.kind)
                if patient_text and not patient:
                    self.emit(a, ev.pred, patient_text, "artifact")
        if ev.pred in ("sends_to", "creates", "stored_in"):
            for prep, s in objs:
                if prep == "to" and s.kind in PEOPLE and ev.pred == "sends_to":
                    for p in patient:
                        self.emit(p, "sends_to", s.name, s.kind)
                if prep in ("in", "on") and s.kind == "system" and ev.pred == "stored_in":
                    for p in patient:
                        if p.kind == "artifact":
                            self.emit(p, "stored_in", s.name, s.kind)
        for prep, s in objs:
            if s.kind == "system" and prep in _PLACE:
                for a in agents:
                    if a.kind in PEOPLE:
                        self.emit(a, "uses", s.name, s.kind)

    def _active(self, ev: _Event, stop: int, subject: List[Span]) -> None:
        objs = self.objects(ev.end, stop)
        direct = [s for p, s in objs if p is None]
        to = [s for p, s in objs if p == "to" and s.kind in PEOPLE]
        wanted = _OBJECT_KINDS[ev.pred]
        found = False
        for subj in subject:
            person = subj.kind in PEOPLE
            if ev.pred in ("uses", "submits", "approves", "reviews", "reports_to") and not person and ev.pred != "submits":
                continue
            if ev.pred == "feeds":
                for s in direct:
                    if s.kind == "system" and subj.kind == "system":
                        self.emit(s, "depends_on", subj.name, subj.kind)
                continue
            if ev.pred in ("submits", "sends_to"):
                for s in direct:
                    if s.kind in PEOPLE:                                   # "notifies the Employee"
                        self.emit(subj, "sends_to", s.name, s.kind)
                    elif s.kind == "artifact" and ev.pred == "submits":
                        self.emit(subj, "submits", s.name, s.kind)
                for s in to:
                    self.emit(subj, "sends_to", s.name, s.kind)
                if not person:
                    for p, s in objs:
                        if p == "to" and s.kind == "system":               # one system passing data to another
                            self.emit(subj, "sends_to", s.name, s.kind)
                found = True
                continue
            if ev.pred == "reviews" and any(p == "against" for p, _ in objs):
                found = True                    # "checks the supplier against the list" is a comparison
                continue
            for s in direct:
                if s.kind in wanted:
                    self.emit(subj, ev.pred, s.name, s.kind)
                    found = True
        if not found and ev.pred in _FREE_TEXT and not (direct and direct[0].kind in wanted):
            obj = self.free_object(ev.end, stop)
            if obj:
                for subj in subject:
                    self.emit(subj, ev.pred, obj, "artifact")

    def _places(self) -> None:
        """People work in the systems named after "in", "using", "through"... whatever the verb is."""
        actor: List[Span] = []
        pos = 0
        for s in self.spans:
            if s.kind != "system":
                continue
            passive = [e for e in self.events if e.passive and e.end <= s.start]
            opener = self.clause_subject(pos, s.start)
            if opener and any(x is s for x in opener):
                opener = None
            if opener:
                actor = [x for x in opener if x.kind in PEOPLE]
            if passive and (not opener or opener[0].start < passive[-1].start) and passive[-1].start >= pos:
                actor = []                      # "claims are recorded in Concur": nobody is named
            verb_at, who = next(((at, w) for at, w in reversed(self.actors) if at < s.start), (-1, []))
            if verb_at >= pos and not (passive and passive[-1].start > verb_at) and not (opener and opener[0].start > verb_at):
                actor = [x for x in who if x.kind in PEOPLE]
            tail = re.search(r"\b(\w+)\s+(?:the\s+)?(?:\x01+\s+(?:and|or)\s+(?:the\s+)?)?$", self.text[:s.start])
            word = tail.group(1).lower() if tail else ""
            moved = word == "to" and re.search(r"\b(?:upload|post|save|export|publish|add|copy|move|log)\w*\b[^,;]*$", self.text[:s.start], re.I)
            if actor and (word in _PLACE or moved):
                for a in actor:
                    self.emit(a, "uses", s.name, s.kind)
            elif not actor and not self.events and word in ("in", "on"):
                near = next((x for x in reversed(self.spans) if x.end < s.start), None)
                if near and near.kind == "artifact" and re.fullmatch(r"\s+(?:in|on)\s+(?:the\s+)?", self.text[near.end:s.start]):
                    self.emit(near, "stored_in", s.name, s.kind)
            pos = s.end


def extract_relations(sentence: str, spans: List[Span], section: str) -> List[Relation]:
    if sentence.rstrip().endswith("?"):         # a question states nothing
        return []
    return _Sentence(sentence, spans, section).run()
