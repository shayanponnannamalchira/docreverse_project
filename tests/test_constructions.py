"""Ways of saying who does what that ordinary documents use, one sentence each. None is taken from eval/."""
import tempfile
import unittest
from pathlib import Path

from docreverse.models import Block
from docreverse.pipeline import analyse_document
from docreverse.structure import build_document

# (kind of construction, text, relations expected: all of them and no others)
CASES = [
    ("clause number", "2.1 Any Forklift Driver who sees damage stops and fills in a Damage Report.", ["Forklift Driver creates Damage Report"]),
    ("duty with a gerund", "The Treasury Manager is accountable for approving each Payment Request.", ["Treasury Manager approves Payment Request"]),
    ("passive without is", "Work starts only against a Site Permit issued by the Safety Officer.", ["Safety Officer creates Site Permit"]),
    ("have it done", "The Bid Manager will draft a Cost Proposal and have it approved by the Commercial Director.",
     ["Bid Manager creates Cost Proposal", "Commercial Director approves Cost Proposal"]),
    ("she", "The Trainer drafts the Course Plan. She sends it to the Training Manager.",
     ["Trainer creates Course Plan", "Trainer submits Course Plan", "Trainer sends_to Training Manager"]),
    ("they", "Site Engineers must check the Lift Plan. They report defects to the Site Manager.",
     ["Site Engineer reviews Lift Plan", "Site Engineer sends_to Site Manager"]),
    ("which is", "The Clinical Lead writes the Care Plan, which is reviewed by the Head Nurse and signed by the Medical Director.",
     ["Clinical Lead creates Care Plan", "Head Nurse reviews Care Plan", "Medical Director approves Care Plan"]),
    ("written and shared", "The Tax Report is prepared by the Tax Accountant and shared with the Audit Committee.",
     ["Tax Accountant creates Tax Report", "Tax Accountant submits Tax Report", "Tax Accountant sends_to Audit Committee"]),
    ("approved and sent: the approver may not be the sender", "The Offer Letter is approved by the Medical Director and sent to the candidate.",
     ["Medical Director approves Offer Letter", "Offer Letter sends_to Candidate"]),
    ("system reads from system", "Tableau pulls sales figures from Snowflake. NetSuite gets order data from Shopify.",
     ["Tableau depends_on Snowflake", "NetSuite depends_on Shopify"]),
    ("not the other person", "The Branch Manager, not the Cashier, approves the Refund Request.", ["Branch Manager approves Refund Request"]),
    ("may not", "The Buyer may not approve the Purchase Order.", []),
    ("no one may", "No Contractor may sign the Site Permit.", []),
    ("must not be", "The Site Permit must not be signed by the Contractor.", []),
    ("both", "The Driver and the Porter both report to the Yard Manager, who in turn reports to the Site Director.",
     ["Driver reports_to Yard Manager", "Porter reports_to Yard Manager", "Yard Manager reports_to Site Director"]),
    ("approval as a noun", "Each Business Case requires sign-off by the Investment Committee.", ["Investment Committee approves Business Case"]),
    ("responsibility as a noun", "It is the responsibility of the Fire Warden to complete the Evacuation Log.", ["Fire Warden creates Evacuation Log"]),
    ("responsibility of", "The Evacuation Log is the responsibility of the Fire Warden.", ["Fire Warden responsible_for Evacuation Log"]),
    ("a system named on the way is not the actor", "The Case Worker opens a Case Record in Mosaic, then alerts the Duty Manager.",
     ["Case Worker creates Case Record", "Case Worker sends_to Duty Manager", "Case Worker uses Mosaic"]),
    ("a new clause has its own actor", "When a customer reports a leak, the Service Desk opens a Repair Ticket and the customer signs it.",
     ["Service Desk creates Repair Ticket", "Customer approves Repair Ticket"]),
    ("filed with", "The Fraud Analyst files a Suspicious Activity Report with the Regulator.",
     ["Fraud Analyst creates Suspicious Activity Report", "Fraud Analyst sends_to Regulator"]),
]


def relations(kind, text):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "a.txt"
        path.write_text(text, encoding="utf-8")
        doc = build_document(path, [Block("heading", "Test", 1), Block(kind, text)], {})
    return {f"{r.subject} {r.predicate} {r.object}" for r in analyse_document(doc).relations}


class ConstructionTests(unittest.TestCase):
    def test_constructions(self):
        for name, text, expected in CASES:
            with self.subTest(name):
                self.assertEqual(relations("paragraph", text), set(expected))

    def test_register_columns(self):
        self.assertEqual(relations("table_row", "System: Oracle; Purpose: Ledger; Owner: Finance Manager; Used by: Payroll Team"),
                         {"Finance Manager responsible_for Oracle", "Payroll Team uses Oracle"})


if __name__ == "__main__":
    unittest.main()
