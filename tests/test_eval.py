import importlib.util
import unittest
from pathlib import Path

EVAL = Path(__file__).resolve().parents[1] / "eval" / "evaluate.py"
_spec = importlib.util.spec_from_file_location("docreverse_eval", EVAL)
ev = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ev)


class ScorerTests(unittest.TestCase):
    def test_normalisation_folds_case_articles_and_plurals(self):
        self.assertEqual(ev.norm("The Purchase Orders"), "purchase order")
        self.assertEqual(ev.norm("Accounts Payable"), "accounts payable")
        self.assertEqual(ev.variants("Legal Team|Legal"), {"legal team", "legal"})

    def test_matching_is_one_to_one(self):
        gold = [({"a"}, "uses", {"s"})]
        tp, extra, missed = ev.match([("a", "uses", "s"), ("a", "uses", "s"), ("b", "uses", "s")], gold)
        self.assertEqual((tp, extra, missed), (1, [("b", "uses", "s")], []))

    def test_prf(self):
        s = ev.prf(3, 4, 6)
        self.assertAlmostEqual(s["precision"], 0.75)
        self.assertAlmostEqual(s["recall"], 0.5)
        self.assertAlmostEqual(s["f1"], 0.6)


class HeldOutRegressionTests(unittest.TestCase):
    """Guards against regressions. The floors sit a little under the scores in eval/RESULTS.md."""

    def test_scores_stay_above_floor(self):
        o = ev.evaluate()["overall"]
        self.assertGreaterEqual(o["relations"]["precision"], 0.90)
        self.assertGreaterEqual(o["relations"]["recall"], 0.78)
        self.assertGreaterEqual(o["entities"]["f1"], 0.90)

    def test_development_set_has_no_errors(self):
        o = ev.evaluate("dev")["overall"]
        self.assertEqual((o["relations"]["f1"], o["entities"]["f1"]), (1.0, 1.0))


if __name__ == "__main__":
    unittest.main()
