"""Every query command, run on the sample documents."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from docreverse.cli import main

SAMPLES = Path(__file__).resolve().parents[1] / "sample_docs"


class CliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.dir = Path(tmp.name)
        cls.run_cli("ingest", str(SAMPLES))

    @classmethod
    def run_cli(cls, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["--db", str(cls.dir / "t.db"), *argv])
        return code, out.getvalue()

    def check(self, *argv, expect, code=0):
        got, out = self.run_cli(*argv)
        self.assertEqual(got, code)
        self.assertIn(expect, out)

    def test_status(self):
        self.check("status", expect="documents: 9")

    def test_processes(self):
        self.check("processes", expect="Vendor Onboarding Process")
        self.check("processes", "--show", "Expense", "--mermaid", expect="flowchart TD")
        self.check("processes", "--show", "nope", expect="No such process", code=1)

    def test_explain(self):
        self.check("explain", "Line Manager", expect="approves -> Expense Claim")
        self.check("explain", "zzz", expect="Nothing found", code=1)

    def test_impact(self):
        self.check("impact", "Concur", expect="Expense Reimbursement SOP [process]")
        self.check("impact", "Expense Reimbursement SOP", "--direction", "up", expect="Concur [system]")
        self.check("impact", "zzz", expect="not found", code=1)

    def test_ask_and_search(self):
        self.check("ask", "--no-llm", "who", "approves", "expense", "claims", expect="Sources:")
        self.check("search", "postmortem", expect="Incident Response Runbook")

    def test_graph_exports(self):
        self.check("graph", expect="flowchart LR")
        self.check("graph", "--format", "dot", expect="digraph G")
        g = json.loads(self.run_cli("graph", "--format", "json")[1])
        ids = {n["id"] for n in g["nodes"]}
        self.assertTrue(all(e["source"] in ids and e["target"] in ids for e in g["edges"]))

    def test_report_file(self):
        out = self.dir / "sub" / "r.md"
        self.check("report", "--out", str(out), expect="Wrote")
        self.assertIn("Responsibility matrix", out.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
