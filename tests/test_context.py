"""Relations that need the whole sentence or the whole document."""
import unittest
from pathlib import Path

from docreverse.extract.context import learn_names, resolve_references
from docreverse.extract.entities import Gazetteer, find_spans
from docreverse.extract.relations import extract_relations
from docreverse.models import Block, Document
from docreverse.pipeline import analyse_document
from docreverse.structure import build_sections


def rels(sentence, recent=()):
    spans = resolve_references(sentence, find_spans(sentence), list(recent))
    return {(r.subject, r.predicate, r.object) for r in extract_relations(sentence, spans, "s")}


def analyse(*sentences, owner=None):
    blocks = ([Block("field", f"Owner: {owner}")] if owner else []) + [Block("paragraph", s) for s in sentences]
    doc = Document(str(Path("t.md")), "T", "sop", None, "", 0.0, blocks, build_sections(blocks))
    return analyse_document(doc)


class SentenceTests(unittest.TestCase):
    def test_coordinated_subjects_and_objects(self):
        r = rels("The Project Manager and the Finance Manager review the Project Plan and the Budget Report.")
        self.assertEqual(r, {(who, "reviews", what) for who in ("Project Manager", "Finance Manager")
                             for what in ("Project Plan", "Budget Report")})

    def test_negated_statements_are_not_relations(self):
        self.assertEqual(rels("The Expense Report must not be approved by the Employee."), set())
        self.assertEqual(rels("The Line Manager does not approve the Travel Request."), set())

    def test_relative_clause_and_pronoun(self):
        r = rels("The Customer sends the Change Request to the Account Manager, who reviews it and forwards it to the Engineering Team.")
        self.assertIn(("Account Manager", "reviews", "Change Request"), r)
        self.assertIn(("Account Manager", "sends_to", "Engineering Team"), r)
        self.assertNotIn(("Customer", "reviews", "Change Request"), r)

    def test_passive_with_place_and_agent(self):
        self.assertEqual(rels("The Purchase Order is created in SAP by the Procurement Officer."),
                         {("Procurement Officer", "creates", "Purchase Order"), ("Procurement Officer", "uses", "SAP")})

    def test_passive_with_text_between_noun_and_verb(self):
        self.assertIn(("Legal Team", "reviews", "Purchase Order"), rels("Purchase Orders above $25,000 are reviewed by the Legal Team."))

    def test_person_asked_to_act_is_the_subject(self):
        self.assertEqual(rels("The Sales Manager asks the Legal Counsel to approve the Supplier Contract."),
                         {("Legal Counsel", "approves", "Supplier Contract")})

    def test_nouns_and_adjectives_are_not_verbs(self):
        self.assertEqual(rels("The Payroll Team pays approved claims in the next payroll run."), set())

    def test_the_fed_system_depends_on_the_feeding_one(self):
        gaz = Gazetteer(systems={"Workday", "Okta"})
        s = "Workday feeds Okta."
        r = extract_relations(s, find_spans(s, gaz), "s")
        self.assertEqual([(x.subject, x.predicate, x.object) for x in r], [("Okta", "depends_on", "Workday")])


class DocumentTests(unittest.TestCase):
    def test_names_outside_the_vocabulary_are_learned_from_use(self):
        names = learn_names(["The Grants Convenor approves the Research Budget.", "Files are deployed using Azure Pipelines."])
        self.assertEqual(names["Grants Convenor"], "role")
        self.assertEqual(names["Azure Pipelines"], "system")

    def test_learned_names_are_recognised_everywhere_in_the_document(self):
        ex = analyse("The team exports data using Tableau.", "Tableau is down on Sundays.")
        self.assertEqual(sum(m.name == "Tableau" for m in ex.mentions), 2)

    def test_back_reference_across_sentences(self):
        ex = analyse("The Employee submits a Leave Request.", "The Line Manager approves the request.")
        self.assertIn(("Line Manager", "approves", "Leave Request"), {(r.subject, r.predicate, r.object) for r in ex.relations})

    def test_owner_field_names_a_team_not_the_word_owner(self):
        self.assertEqual({(m.name, m.kind) for m in analyse(owner="Platform Reliability").mentions}, {("Platform Reliability", "team")})
        self.assertEqual({(m.name, m.kind) for m in analyse(owner="Finance Manager").mentions}, {("Finance Manager", "role")})


if __name__ == "__main__":
    unittest.main()
