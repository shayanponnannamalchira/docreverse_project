"""Responsibility matrix, version comparison, static snapshot and the CI gate."""
import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from docreverse.cli import main
from docreverse.raci import to_csv

V1 = """# FIN-900 Refund Procedure

Owner: Finance Manager

## Steps

1. The Support Agent creates a Refund Request in Zendesk.
2. The Line Manager approves the Refund Request within 5 business days.
3. The Support Agent notifies the Customer.

## Rules

Refunds over $500 must be checked twice.
"""
V2 = (V1.replace("Owner: Finance Manager", "Owner: Finance Director").replace("5 business", "3 business")
      .replace("$500", "$900").replace("3. The Support Agent notifies the Customer.\n", ""))


class ToolTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        for name, text in (("v1", V1), ("v2", V2)):
            (self.dir / name).mkdir()
            (self.dir / name / "refund.md").write_text(text, encoding="utf-8")

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--db", str(self.dir / "t.db"), *map(str, argv)])
        return code, out.getvalue(), err.getvalue()

    def test_raci_letters(self):
        self.run_cli("ingest", self.dir / "v1")
        m = json.loads(self.run_cli("raci", "--format", "json")[1])
        self.assertEqual(m["rows"][0]["cells"], {"Support Agent": "R", "Line Manager": "C", "Customer": "I", "Finance Manager": "A"})
        self.assertIn("| Line Manager | C |", self.run_cli("raci")[1])

    def test_raci_reports_a_process_without_owner(self):
        (self.dir / "v1" / "refund.md").write_text(V1.replace("Owner: Finance Manager", ""), encoding="utf-8")
        self.run_cli("ingest", self.dir / "v1")
        row = json.loads(self.run_cli("raci", "--format", "json")[1])["rows"][0]
        self.assertTrue(row["inferred_owner"] or "nobody accountable" in row["problems"])

    def test_csv_cannot_start_a_formula(self):
        text = to_csv({"people": ["=HYPERLINK(1)"], "rows": [{"process": "P", "document": "D", "cells": {"=HYPERLINK(1)": "R"}}]})
        self.assertEqual(list(csv.reader(io.StringIO(text)))[1], ["'=HYPERLINK(1)", "R"])

    def test_compare_reports_changes_in_the_way_of_working(self):
        code, out, _ = self.run_cli("compare", self.dir / "v1", self.dir / "v2", "--format", "json")
        self.assertEqual(code, 0)
        found = {(c["kind"], c["what"], c["text"]) for c in json.loads(out)}
        self.assertIn(("changed", "owner", "Finance Director"), found)
        self.assertIn(("changed", "step", "The Line Manager approves the Refund Request within 3 business days."), found)
        self.assertIn(("removed", "step", "The Support Agent notifies the Customer."), found)
        self.assertIn(("changed", "rule", "Refunds over $900 must be checked twice."), found)

    def test_compare_same_and_missing(self):
        self.assertIn("No change", self.run_cli("compare", self.dir / "v1", self.dir / "v1")[1])
        self.assertEqual(self.run_cli("compare", self.dir / "v1", self.dir / "nope")[0], 2)

    def test_gaps_can_fail_a_build(self):
        (self.dir / "v1" / "refund.md").write_text(V1 + "\nSee HR-999 for details.\n", encoding="utf-8")
        self.run_cli("ingest", self.dir / "v1")
        self.assertEqual(self.run_cli("gaps")[0], 0)
        code, out, _ = self.run_cli("gaps", "--fail-on", "warn", "--format", "json")
        self.assertEqual(code, 1)
        self.assertIn("broken_reference", {f["kind"] for f in json.loads(out)})

    def test_snapshot_is_self_contained_and_safe(self):
        (self.dir / "v1" / "refund.md").write_text(V1 + "\nThe Line Manager must see </script><script>alert(1)</script>.\n", encoding="utf-8")
        self.run_cli("ingest", self.dir / "v1")
        out = self.dir / "site"
        self.assertEqual(self.run_cli("snapshot", "--out", out, "--question", "Who approves refunds?")[0], 0)
        data = (out / "snapshot.js").read_text(encoding="utf-8")
        self.assertNotIn("<", data)
        self.assertNotIn(self.dir.name, data)           # no local paths leak into something meant for sharing
        snap = json.loads(data[len("window.SNAPSHOT = "):-2])
        self.assertEqual(list(snap["answers"]), ["Who approves refunds?"])
        self.assertIn("role:line manager", snap["topics"])
        self.assertIn('src="snapshot.js"', (out / "index.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
