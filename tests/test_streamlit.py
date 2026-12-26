import importlib.util
import json
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1] / "streamlit_app.py"
HAS_STREAMLIT = importlib.util.find_spec("streamlit") is not None

NASTY = (b"# Refund Procedure\n\nOwner: Finance Manager\n\n## Steps\n"
         b"1. Employee opens a ticket in Jira ![x](http://evil.example/x.png) for $5 or $6.\n"
         b"2. Finance Manager approves the Refund Request <script>alert(1)</script>.\n")


@unittest.skipUnless(HAS_STREAMLIT, "Streamlit is not installed")
class StreamlitTests(unittest.TestCase):
    def start(self, page=None):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(APP), default_timeout=60).run()
        self.addCleanup(lambda: self.engine(at).store.close())
        return self.open(at, page) if page else at

    def open(self, at, page):
        at.sidebar.radio[0].set_value(page).run()
        self.assertFalse(at.exception, page)
        return at

    @staticmethod
    def engine(at):
        return at.session_state["app"]

    @staticmethod
    def text(at):
        return "\n".join(m.value for m in at.main.markdown).replace("\\", "")

    @staticmethod
    def click(at, label):
        next(b for b in at.main.button if b.label.replace("\\", "") == label).click().run()

    def test_every_page_opens_with_the_samples(self):
        at = self.start()
        self.assertFalse(at.exception)
        self.assertEqual(at.metric[0].value, "9")
        self.assertIn("3 business days vs 5 business days", self.text(at))
        for page in at.sidebar.radio[0].options[1:]:
            self.open(at, page)
            self.assertTrue(at.title[0].value, page)

    def test_every_page_opens_without_documents(self):
        at = self.start("Documents")
        self.click(at, "Remove all")
        self.assertFalse(at.exception)
        for page in at.sidebar.radio[0].options:
            self.open(at, page)
        self.click(at, "Add the sample company")
        self.assertEqual(len(self.engine(at).model.docs), 9)

    def test_overview_leads_to_a_topic(self):
        at = self.start()
        for button in [b for b in at.main.button if b.key and b.key.startswith("critical-")]:
            at.sidebar.radio[0].set_value("Overview").run()
            at.button(key=button.key).click().run()
            self.assertFalse(at.exception)
            self.assertEqual(at.title[0].value, "Explore")
            self.assertEqual(at.selectbox[0].value.replace(":", "-"), button.key.lower().removeprefix("critical-"))

    def test_explore_shows_what_depends_on_sap(self):
        at = self.start("Explore")
        self.assertEqual(at.selectbox[0].value, "system:sap")
        self.assertIn("Accounts Payable (role, directly)", self.text(at).replace("(team", "(role"))

    def test_ask(self):
        at = self.start("Ask")
        self.click(at, "Who approves expense claims over $2,500?")
        self.assertIn("Finance Manager approves claims over $2,500", self.text(at))
        at.text_input[0].set_value("zzzz qqqq").run()
        self.assertFalse(at.exception)
        self.assertTrue(at.info)

    def test_document_text_is_never_interpreted(self):
        at = self.start()
        self.engine(at).upload("refund.txt", NASTY)
        for page in ("Overview", "Processes", "Explore", "Issues", "Ask"):
            self.open(at, page)
            if page == "Processes":
                box = at.selectbox[0]
                box.set_value(next(p["id"] for p in self.engine(at).processes() if p["name"] == "Refund Procedure")).run()
                self.assertIn("evil", self.text(at))
            if page == "Ask":
                at.text_input[0].set_value("refund ticket").run()
                self.assertIn("evil", self.text(at))
            for m in at.main.markdown:
                self.assertNotRegex(m.value, r"(?<!\\)[$<]|(?<!\\)\]\(")
                self.assertFalse(m.allow_html)

    def test_adding_files(self):
        at = self.start("Documents")
        at.file_uploader[0].set_value([("refund.txt", NASTY, "text/plain"), ("broken.docx", b"not a zip", "application/zip")])
        self.click(at, "Add documents")
        self.assertFalse(at.exception)
        self.assertEqual(at.success[0].value, "1 document read.")
        self.assertIn("broken", at.error[0].value)
        self.assertEqual(len(self.engine(at).model.docs), 10)

    def test_number_of_documents_is_limited(self):
        at = self.start("Documents")
        at.file_uploader[0].set_value([(f"note{i}.txt", b"Employee uses Jira %d." % i, "text/plain") for i in range(45)])
        self.click(at, "Add documents")
        self.assertEqual(len(self.engine(at).model.docs), 50)
        self.assertIn("50 documents at most", at.error[0].value)

    def test_visitors_do_not_share_documents(self):
        one, two = self.start(), self.start()
        self.engine(one).upload("refund.txt", NASTY)
        self.assertEqual(len(self.engine(one).model.docs), 10)
        self.assertEqual(len(self.engine(two).model.docs), 9)
        self.assertNotEqual(self.engine(one).uploads, self.engine(two).uploads)

    def test_ai_stays_off_even_with_a_key(self):
        with mock.patch("docreverse.llm.LLM.complete", side_effect=AssertionError("AI was called")), \
                mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test"}):
            at = self.start("Ask")
            self.assertFalse(self.engine(at).llm.available)
            at.text_input[0].set_value("Who approves claims?").run()
            self.assertFalse(at.exception)

    def test_diagram_source_is_escaped(self):
        at = self.start("Explore")
        spec = at.main.get("graphviz_chart")[0].proto.spec
        self.assertTrue(spec.startswith("digraph {"))
        self.assertIn(json.dumps("SAP"), spec)


if __name__ == "__main__":
    unittest.main()
