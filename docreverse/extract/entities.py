"""Find roles, teams, systems and artifacts (forms, reports...) inside a sentence.

Entirely rule-based: capitalised phrases ending in a role/team head noun, lowercase phrases after a
determiner ("the line manager"), tool names after cue words ("using Concur"), plus an optional
user-supplied gazetteer for names the heuristics cannot guess.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Dict, List, Optional, Set

from ..textutil import strip_leading


@dataclass
class Span:
    start: int
    end: int
    name: str
    kind: str     # role | team | system | artifact
    back_reference: bool = False    # "it", "the request": stands for something named earlier


class GazetteerError(Exception):
    pass


@dataclass
class Gazetteer:
    """Optional company vocabulary: {"systems": [...], "roles": [...], "teams": [...], "aliases": {"SAP ERP": "SAP"}}"""
    systems: Set[str] = field(default_factory=set)
    roles: Set[str] = field(default_factory=set)
    teams: Set[str] = field(default_factory=set)
    aliases: Dict[str, str] = field(default_factory=dict)
    learned: Dict[str, str] = field(default_factory=dict)      # name -> kind, found by context.learn_names() in one document

    @classmethod
    def load(cls, path: Optional[str]) -> "Gazetteer":
        if not path:
            return cls()
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as e:
            raise GazetteerError(f"Cannot read vocabulary file {path}: {e}") from e
        if not isinstance(data, dict) or not all(isinstance(data.get(k, []), list) for k in ("systems", "roles", "teams")) \
                or not isinstance(data.get("aliases", {}), dict):
            raise GazetteerError(f'{path}: expected {{"systems": [...], "roles": [...], "teams": [...], "aliases": {{...}}}}')
        return cls(set(data.get("systems", [])), set(data.get("roles", [])), set(data.get("teams", [])),
                   dict(data.get("aliases", {})))

    def signature(self) -> str:
        """Changes whenever the vocabulary does, so documents get re-analysed. Empty for an empty vocabulary."""
        parts = [sorted(self.systems), sorted(self.roles), sorted(self.teams), sorted(self.aliases.items())]
        return hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:12] if any(parts) else ""

    def with_learned(self, names: Dict[str, str]) -> "Gazetteer":
        return replace(self, learned=names)

    def canonical(self, name: str) -> str:
        return self.aliases.get(name) or self.aliases.get(name.lower()) or name


_ROLE_HEADS = (
    "Manager|Director|Analyst|Engineer|Officer|Coordinator|Administrator|Supervisor|Lead|Specialist|Controller|"
    "Executive|Assistant|President|Owner|Approver|Reviewer|Auditor|Recruiter|Accountant|Architect|Developer|"
    "Technician|Representative|Advisor|Counsel|Agent|Commander|Employee|Customer|Vendor|Supplier|Requester|"
    "Requestor|Applicant|Contractor|Candidate|Staff|Partner|Holder|Operator|Clerk|Planner|Buyer|Consultant|Secretary|"
    "Treasurer|Chair|Trainer|Tester|Designer|Inspector|Sponsor|Champion|"
    "Adviser|Nurse|Physician|Doctor|Surgeon|Pharmacist|Therapist|Teacher|Tutor|Lecturer|Student|Parent|Tenant|Landlord|"
    "Member|Patient|Citizen|Resident|Visitor|Driver|Dispatcher|Courier|Carrier|Broker|Underwriter|Adjuster|Regulator|"
    "Scientist|Chemist|Lawyer|Solicitor|Paralegal|Editor|Writer|Leader|Chef|Host|Receptionist|Cashier|Mechanic|"
    "Electrician|Installer|Surveyor|Bookkeeper|Investigator|Volunteer|Donor|Trustee|Cardholder|Signatory|Superintendent|Steward|Worker|Handler|"
    "Warden|Registrar|Bursar|Porter|Cleaner|Librarian|Archivist|Operative"
)
_TEAM_HEADS = "Team|Department|Committee|Board|Desk|Group|Office|Division|Council|Unit|Function|Centre|Center|Helpdesk|Squad|Branch"
_ARTIFACT_HEADS = (
    "Form|Report|Request|Ticket|Invoice|Order|Receipt|Notice|Checklist|Template|Agreement|Contract|Statement|"
    "Record|Log|Memo|Claim|Voucher|Certificate|Proposal|Plan|Policy|Procedure|Runbook|Standard|Guideline|"
    "Handbook|Manual|Playbook|Charter|Scorecard|Questionnaire|Assessment|Requisition|List|Calendar|Register|Letter|"
    "Note|Schedule|Summary|Specification|Certificate"
)
_CAP = r"(?:[A-Z][A-Za-z&]*[ \-]){0,3}"
_CAP1 = r"(?:[A-Z][A-Za-z&]*[ \-]){1,3}"

ROLE_RE = re.compile(rf"\b({_CAP}(?:{_ROLE_HEADS})s?)\b")
SPECIAL_ROLE_RE = re.compile(r"\b(VP(?: of [A-Z][A-Za-z]+)?|Head of [A-Z][A-Za-z]+|Chief [A-Z][a-z]+ Officer)\b")
TEAM_RE = re.compile(rf"\b({_CAP}(?:{_TEAM_HEADS})s?)\b")
DEPT_RE = re.compile(
    r"\b(Accounts Payable|Accounts Receivable|Human Resources|HR|IT|QA|PMO|SOC|NOC|R&D|Finance|Legal|Procurement|Payroll|Compliance|Facilities|Engineering|"
    r"Marketing|Sales|Operations)\b(?![ ]+[A-Z][a-z]|-\d)")
# "Customer Operations", "Platform Engineering": a department named after what it serves
NAMED_DEPT_RE = re.compile(r"(?<!: )\b((?:[A-Z][A-Za-z&]*[ ]){1,2}(?:Operations|Engineering|Support|Services|Accounting|Security))\b(?![ ]+[A-Z][a-z])")
ARTIFACT_HEAD_RE = re.compile(rf"\b(?:{_ARTIFACT_HEADS})s?$")
TEAM_HEAD_RE = re.compile(rf"\b(?:{_TEAM_HEADS})s?$")
AFTER_DET_RE = re.compile(r"\b(?:the|an?|each|every|this)\s$", re.I)
# one capitalised word is enough for documents that go by a single name: "sends the Invoice"
LONE_ARTIFACT_RE = re.compile(r"\b(?:[Tt]he|[Aa]n?|[Ee]ach|[Ee]very|[Tt]his)\s+((?:Invoice|Contract|Receipt|Voucher|Scorecard|Quote)s?)\b(?!\s+[A-Z])")
LOW_LONE_ARTIFACT_RE = re.compile(r"\b(?:the|an?|each|every|this)\s+((?:invoice|contract|voucher|quote)s?)\b")
ARTIFACT_RE = re.compile(rf"\b({_CAP1}(?:{_ARTIFACT_HEADS})s?)\b")

_LOW_ROLE = ("manager|director|analyst|engineer|officer|coordinator|administrator|supervisor|lead|specialist|controller|"
             "approver|reviewer|auditor|recruiter|accountant|architect|developer|technician|representative|advisor|"
             "employee|customer|vendor|supplier|requester|requestor|applicant|contractor|candidate|commander|"
             "adviser|nurse|physician|doctor|surgeon|pharmacist|therapist|teacher|tutor|lecturer|student|parent|tenant|landlord|"
             "member|patient|citizen|resident|visitor|driver|dispatcher|courier|carrier|broker|underwriter|adjuster|regulator|"
             "scientist|chemist|lawyer|solicitor|paralegal|editor|writer|receptionist|cashier|mechanic|electrician|installer|"
             "surveyor|bookkeeper|investigator|volunteer|donor|trustee|cardholder|signatory|superintendent")
_LOW_TEAM = "team|department|committee|board|desk|group|division|council"
_LOW_ARTIFACT = ("form|report|request|ticket|invoice|order|receipt|notice|checklist|template|agreement|contract|"
                 "statement|memo|claim|voucher|certificate|proposal|scorecard|questionnaire|record|requisition|letter")
LOW_ROLE_RE = re.compile(rf"\b(?:[Tt]he|[Aa]n?|[Yy]our|their|[Ee]ach|[Ee]very|[Aa]ny|[Oo]ur|to|by)\s+((?:[a-z]+\s){{0,2}}(?:{_LOW_ROLE})s?)\b")
# without an article, only where a person must stand: "informs affected customers"
LOW_PLURAL_ROLE_RE = re.compile(rf"\b(?:inform|notify|tell|contact|remind|email|alert|ask|advise)(?:s|ies)?\s+((?:[a-z]+\s)?(?:{_LOW_ROLE})s)\b", re.I)
LOW_PLURAL_ARTIFACT_RE = re.compile(r"\b((?:invoice|contract|voucher|quote)s)\b")
# capitals inside a word are how product names are written: NetSuite, SharePoint, BambooHR
CAMEL_RE = re.compile(r"\b(?!Mc|Mac)([A-Z][a-z]+[A-Z][A-Za-z]*)\b")
_VERB_AFTER_PERSON = re.compile(rf"(?:{_LOW_ROLE})\s+(?:{_LOW_ARTIFACT})s$")
LOW_TEAM_RE = re.compile(rf"\b(?:the|our|your|to|by|with|from|a|an)\s+((?:[a-z]+\s){{1,2}}(?:{_LOW_TEAM}))\b")
LOW_ARTIFACT_RE = re.compile(
    rf"\b(?:the|a|an|your|their|each|every|any|this|that|completed|signed)\s+((?:[a-z]+\s){{1,2}}(?:{_LOW_ARTIFACT}))s?\b")
_NOISE_PREFIX = {"submitted", "the", "a", "an", "our", "your", "their", "to", "by", "following", "attached", "relevant", "approved", "same", "original", "new", "other", "applicable",
                 "responsible", "assigned", "designated", "such", "above", "below", "required", "necessary",
                 "completed", "signed", "this", "that", "next", "previous", "first", "second", "final",
                 "initial", "separate", "single", "its", "his", "her", "own", "only", "whole", "entire", "main"}

SYS_NOUN_RE = re.compile(
    r"\b((?:[A-Z][A-Za-z0-9&.]*\s){0,2}[A-Z][A-Za-z0-9&.]*)\s+"
    r"(?:system|platform|tool|database|portal|application|software|module|dashboard|API|server|repository|"
    r"tracker|workspace|app|service)\b")
_CUES = (r"(?:using|use|uses|via|through|in|into|on|within|inside|open|opens|log(?:s|ged)? (?:in|into|on)|enter|enters|entered|"
         r"record|records|recorded|store|stores|stored|update|updates|updated|sync(?:s|ed)? (?:to|with)|"
         r"integrat(?:es|ed)? with|access|accesses|accessed)")
CUE_TOKEN_RE = re.compile(rf"\b{_CUES}\s+(?:the\s+)?([A-Z]{{2,}}[A-Za-z0-9]*|[A-Z][a-z0-9]+(?:[A-Z][a-z0-9]+)+)\b")
CAP_CUE_RE = re.compile(
    r"\b(?:using|via|into|in|on|through|log(?:s|ged)? (?:in|into|on)|access(?:es)?)\s+(?:the\s+)?([A-Z][a-z0-9]{2,})\b(?!\s+[A-Z])")

TOKEN_STOP = set(
    """PDF USD EUR GBP CSV FAQ AM PM UTC OK ID US UK EU SLA KPI FYI CEO CFO CTO COO SOP NA TBD ASAP PO HTML URL JSON
    XML SMS RACI MFA NDA ROI OKR""".split())
CAP_STOP = set(
    """January February March April May June July August September October November December Monday Tuesday Wednesday
    Thursday Friday Saturday Sunday The This That Email Phone Mail Paper Hand Writing Person Default Writing
    Finance Legal Procurement Payroll Compliance Facilities Engineering Marketing Sales Operations Security
    Section Appendix Chapter Phase Step Table Figure Europe Asia America Africa Annex Schedule Exhibit Article
    Page Part Level Tier Stage Group Team Office Board Policy Procedure Project Program Process Case Cases
    Writing Order Line Total Draft Full Part""".split())

_PRIORITY = {"role": 0, "team": 1, "artifact": 2, "system": 3}


def _title(name: str) -> str:
    return " ".join(w.capitalize() if w.islower() else w for w in name.split())


def _clean_low(name: str, head_alone_ok: bool) -> str:
    words = [w for w in name.split() if w not in _NOISE_PREFIX]
    if len(words) == 1 and not head_alone_ok:
        return ""
    return _title(" ".join(words))


_LEADING_DET = re.compile(r"(?:The|An?|Each|Every|Any|All|Our|Your|This|That|Both|No)\s+")


def _full_name(m: "re.Match") -> str:
    """After a determiner every word belongs to the name ("the Review Board", "The Contact Centre"). Without one the
    first word may be a verb ("Notify Line Manager")."""
    name = m.group(1)
    det = _LEADING_DET.match(name)
    if det:
        return name[det.end():]
    return name if AFTER_DET_RE.search(m.string[:m.start()]) else strip_leading(name)


def depluralize(name: str) -> str:
    if name.endswith("ies"):
        return name
    if name.endswith("s") and not name.endswith("ss"):
        return name[:-1]
    return name


def find_spans(text: str, gaz: Optional[Gazetteer] = None) -> List[Span]:
    gaz = gaz or Gazetteer()
    cands: List[Span] = []

    def add(m: "re.Match", group: int, kind: str, name: str) -> None:
        name = " ".join(name.split())
        if name:
            cands.append(Span(m.start(group), m.end(group), gaz.canonical(name), kind))

    for m in ROLE_RE.finditer(text):
        name = _full_name(m)
        if name:
            add(m, 1, "role", depluralize(name))
    for m in SPECIAL_ROLE_RE.finditer(text):
        add(m, 1, "role", m.group(1))
    for m in TEAM_RE.finditer(text):
        name = _full_name(m)
        if len(name.split()) >= 2 or name.split()[-1:] and depluralize(name.lower()) not in {"team", "group", "board", "office", "unit"}:
            if name:
                add(m, 1, "team", depluralize(name))
    for m in DEPT_RE.finditer(text):
        add(m, 1, "team", m.group(1))
    for m in NAMED_DEPT_RE.finditer(text):
        name = strip_leading(m.group(1))
        if " " in name and name.split()[0] not in CAP_STOP:
            add(m, 1, "team", name)
    for rx in (LONE_ARTIFACT_RE, LOW_LONE_ARTIFACT_RE, LOW_PLURAL_ARTIFACT_RE):
        for m in rx.finditer(text):
            add(m, 1, "artifact", depluralize(_title(m.group(1))))
    for m in ARTIFACT_RE.finditer(text):
        # after a determiner the words are all part of the name: "an Access Request", but "Submit Expense Report"
        name = _full_name(m)
        if len(name.split()) >= 2:
            add(m, 1, "artifact", depluralize(name))
    for m in LOW_ROLE_RE.finditer(text):
        name = _clean_low(m.group(1), head_alone_ok=True)
        if name:
            add(m, 1, "role", depluralize(name))
    for m in LOW_PLURAL_ROLE_RE.finditer(text):
        add(m, 1, "role", depluralize(_title(m.group(1).split()[-1])))
    for m in CAMEL_RE.finditer(text):
        add(m, 1, "system", m.group(1))
    for m in LOW_TEAM_RE.finditer(text):
        name = _clean_low(m.group(1), head_alone_ok=False)
        if name:
            add(m, 1, "team", name)
    for m in LOW_ARTIFACT_RE.finditer(text):
        name = _clean_low(m.group(1), head_alone_ok=False)
        if name and not _VERB_AFTER_PERSON.search(text[m.start(1):m.end()]):        # "when a customer reports a fault"
            add(m, 1, "artifact", name)
    for m in SYS_NOUN_RE.finditer(text):
        name = strip_leading(m.group(1))
        if name and name.split()[-1] not in CAP_STOP and name not in TOKEN_STOP:
            add(m, 1, "system", name)
    for m in CUE_TOKEN_RE.finditer(text):
        tok = m.group(1)
        if tok not in TOKEN_STOP and not re.fullmatch(r"P\d|SEV\d?|HR|IT|QA", tok):
            add(m, 1, "system", tok)
    for m in CAP_CUE_RE.finditer(text):
        if m.group(1) not in CAP_STOP and m.group(1) not in TOKEN_STOP:
            add(m, 1, "system", m.group(1))

    for name in gaz.systems:
        for m in re.finditer(rf"\b{re.escape(name)}\b", text):
            cands.append(Span(m.start(), m.end(), gaz.canonical(name), "system"))
    for names, kind in ((gaz.roles, "role"), (gaz.teams, "team")):
        for name in names:
            for m in re.finditer(rf"\b{re.escape(name)}\b", text, re.I):
                cands.append(Span(m.start(), m.end(), gaz.canonical(_title(name)), kind))

    for name, kind in gaz.learned.items():
        for m in re.finditer(rf"\b{re.escape(name)}s?\b", text):
            cands.append(Span(m.start(), m.end(), gaz.canonical(name), kind))

    # resolve overlaps: earliest start wins, then longest, then kind priority
    cands.sort(key=lambda s: (s.start, -(s.end - s.start), _PRIORITY[s.kind]))
    out: List[Span] = []
    last_end = -1
    for s in cands:
        if s.start >= last_end:
            out.append(s)
            last_end = s.end
    return out
