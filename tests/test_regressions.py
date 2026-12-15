"""One test per defect found while hardening the project for release."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from docreverse.analyze import Analyzer
from docreverse.cli import main
from docreverse.config import Config
from docreverse.extract.entities import Gazetteer, GazetteerError, find_spans
from docreverse.extract.relations import extract_relations
from docreverse.ingest import load_document
from docreverse.llm import deep_enrich
from docreverse.model import Model
from docreverse.pipeline import analyse_document, ingest
from docreverse.qa import ask
from docreverse.store import Store

ROOT = Path(__file__).resolve().parents[1]


def quiet(*_):
    pass


class FakeLLM:
    available = True

    def __init__(self, reply):
        self.reply = reply

    def complete(self, system, user, max_tokens=0):
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


class RegressionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)

    def write(self, name, text):
        p = self.tmp / name
        p.write_text(text, encoding="utf-8")
        return p

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--db", str(self.tmp / "t.db"), *argv])
        return code, out.getvalue(), err.getvalue()

    # ---- ingest
    def test_gazetteer_change_reanalyses_unchanged_files(self):
        f = self.write("a.md", "# Calls\n\nLog every call. Zorp keeps the history.\n")
        ingest([str(f)], self.store, Config(), log=quiet)
        gaz = Gazetteer(systems={"Zorp"})
        self.assertEqual(ingest([str(f)], self.store, Config(), gaz, log=quiet)["updated"], 1)
        self.assertIn("Zorp", {m["name"] for m in self.store.rows("mentions")})
        self.assertEqual(ingest([str(f)], self.store, Config(), gaz, log=quiet)["unchanged"], 1)

    def test_relative_and_absolute_paths_are_the_same_document(self):
        f = self.write("a.md", "# Hello\n\nText.\n")
        old = os.getcwd()
        os.chdir(self.tmp)
        try:
            ingest(["a.md"], self.store, Config(), log=quiet)
        finally:
            os.chdir(old)
        ingest([str(f.resolve())], self.store, Config(), log=quiet)
        self.assertEqual(self.store.count("documents"), 1)

    def test_missing_path_is_an_error(self):
        code, _, err = self.run_cli("ingest", str(self.tmp / "nope"))
        self.assertEqual(code, 2)
        self.assertIn("nope", err)

    def test_bad_gazetteer_is_a_clear_error(self):
        for text in ("{bad", "[]", '{"systems": "SAP"}'):
            with self.assertRaises(GazetteerError):
                Gazetteer.load(str(self.write("g.json", text)))
        f = self.write("a.md", "# T\n")
        self.assertEqual(self.run_cli("ingest", str(f), "--gazetteer", str(self.tmp / "g.json"))[0], 2)

    def test_query_before_ingest_explains_what_to_do(self):
        code, _, err = self.run_cli("status")
        self.assertEqual(code, 2)
        self.assertIn("ingest", err)
        self.assertFalse((self.tmp / "t.db").exists())

    # ---- output
    def test_non_latin_text_prints_on_a_legacy_windows_console(self):
        f = self.write("u.md", "# 日本 → plan\n\n1. Employee opens it.\n2. Manager approves it.\n3. Done.\n")
        db = str(self.tmp / "t.db")
        env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
        for argv in (["ingest", str(f)], ["processes"]):
            r = subprocess.run([sys.executable, "-m", "docreverse", "--db", db, *argv], cwd=ROOT, env=env, capture_output=True)
            self.assertEqual(r.returncode, 0, r.stderr)

    # ---- matching
    def test_short_names_match_whole_words_only(self):
        self.write("a.md", "# Rules\n\nHR must approve all annual leave requests. Staff must wait three days.\n")
        ingest([str(self.tmp)], self.store, Config(), log=quiet)
        info = Analyzer(Model(self.store)).explain("HR")
        self.assertEqual([r["text"] for r in info["rules"]], ["HR must approve all annual leave requests."])

    def test_the_it_team_is_not_the_word_it(self):
        self.write("a.md", "# Rules\n\nIT must approve every new laptop. Keep it because it must stay safe.\n")
        ingest([str(self.tmp)], self.store, Config(), log=quiet)
        info = Analyzer(Model(self.store)).explain("it")
        self.assertEqual([r["text"] for r in info["rules"]], ["IT must approve every new laptop."])

    def test_empty_topic_matches_nothing(self):
        self.write("a.md", "# Rules\n\nHR must approve leave.\n")
        ingest([str(self.tmp)], self.store, Config(), log=quiet)
        an = Analyzer(Model(self.store))
        self.assertIsNone(an.explain("  "))
        self.assertIsNone(an.impact(""))

    def test_questions_are_not_facts(self):
        s = "Should the Security Manager also approve requests for finance systems?"
        self.assertEqual(extract_relations(s, find_spans(s), "x"), [])

    def test_numbers_about_different_things_do_not_conflict(self):
        self.write("a.md", "# A\n\nThe Line Manager approves the claim within 5 business days.\n")
        self.write("b.md", "# B\n\nThe Line Manager approves the request within 2 business days.\n")
        self.write("c.md", "# C\n\nThe Line Manager approves the claim within 3 business days.\n")
        ingest([str(self.tmp)], self.store, Config(), log=quiet)
        found = Analyzer(Model(self.store)).conflicts()
        self.assertEqual([f.message for f in found], ["Possible conflict: 5 business days vs 3 business days in similar statements."])

    # ---- html
    def test_html_div_text_and_paragraphs_inside_list_items(self):
        d = load_document(self.write("a.html", "<h1>Guide</h1><div>The Finance Manager approves it.</div>"
                                               "<ol><li><p>First step</p></li><li><p>Second step</p></li></ol>"))
        self.assertIn("Finance Manager approves it", d.text)
        self.assertEqual([(b.text, b.ordered) for b in d.blocks if b.kind == "list_item"], [("First step", True), ("Second step", True)])

    def test_html_row_headers_do_not_replace_column_headers(self):
        d = load_document(self.write("a.html", "<table><tr><th>System</th><th>Owner</th></tr><tr><th>SAP</th><td>Finance</td></tr></table>"))
        self.assertIn("System: SAP; Owner: Finance", d.text)

    # ---- optional AI layer
    def test_ask_falls_back_to_passages_when_the_api_fails(self):
        self.write("a.md", "# Rules\n\nThe Finance Manager approves every invoice.\n")
        ingest([str(self.tmp)], self.store, Config(), log=quiet)
        ans = ask(Model(self.store), "who approves an invoice", FakeLLM(RuntimeError("overloaded")))
        self.assertEqual(ans.mode, "extractive")
        self.assertIn("overloaded", ans.text)
        self.assertTrue(ans.passages)

    def test_deep_enrich_types_entities_and_ignores_junk(self):
        doc = load_document(self.write("a.md", "# Ops\n\n" + "The team does a lot of work here. " * 15))
        ex = analyse_document(doc)
        reply = json.dumps({"relations": [{"subject": "Finance Team", "predicate": "uses", "object": "SAP"},
                                          {"subject": "A", "predicate": "invented", "object": "B"}, "junk"],
                            "rules": [{"modality": "whatever", "text": "Do it."}], "processes": None})
        deep_enrich(doc, ex, FakeLLM(reply))
        llm = [r for r in ex.relations if r.source == "llm"]
        self.assertEqual([(r.subject_kind, r.predicate, r.object_kind) for r in llm], [("team", "uses", "system")])
        self.assertEqual([r.modality for r in ex.rules if r.source == "llm"], ["obligation"])
        self.assertEqual(deep_enrich(doc, ex, FakeLLM("[1, 2]")), 0)


if __name__ == "__main__":
    unittest.main()
