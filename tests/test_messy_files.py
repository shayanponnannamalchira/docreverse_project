"""Files as people really write them: other encodings, Markdown markup, wrapped lines, tables, damaged files."""
import random
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from docreverse.analyze import Analyzer, similar_pairs
from docreverse.compare import compare
from docreverse.config import Config
from docreverse.ingest import LoaderError, load_document
from docreverse.model import Model
from docreverse.pipeline import analyse_document, ingest
from docreverse.report import build_report
from docreverse.store import Store
from docreverse.textutil import jaccard, split_sentences
from tests.office_fixtures import make_pptx, make_xlsx

APPROVES = ("Finance Manager", "approves", "Expense Report")
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
MC = 'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def load(self, name, content):
        p = self.dir / name
        p.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        return load_document(p)

    def model(self, folder, files):
        (self.dir / folder).mkdir()
        for name, text in files.items():
            (self.dir / folder / name).write_text(text, encoding="utf-8")
        store = Store(":memory:")
        self.addCleanup(store.close)
        ingest([str(self.dir / folder)], store, Config(), log=lambda *_: None)
        return Model(store)

    def rels(self, name, content):
        return {(r.subject, r.predicate, r.object) for r in analyse_document(self.load(name, content)).relations}

    def docx(self, body):
        p = self.dir / "a.docx"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("word/document.xml", f"<w:document {W} {MC}><w:body>{body}</w:body></w:document>")
        return load_document(p)


class MessyFileTests(Base):
    def test_encodings(self):
        text = "The Finance Manager approves the Expense Report."
        for enc in ("utf-16", "utf-8-sig", "cp1252"):
            self.assertIn(APPROVES, self.rels("a.txt", text.encode(enc)), enc)
        self.assertIn("Café", self.load("a.csv", "Role,Site\nClerk,Café\n".encode("cp1252")).text)
        self.assertIn("Łódź", self.load("a.html", '<meta charset="cp1250"><p>Łódź</p>'.encode("cp1250")).text)

    def test_markdown_markup_does_not_hide_names(self):
        self.assertIn(APPROVES, self.rels("a.md", "The [Finance Manager](http://x.y/z) approves the **Expense Report** in `SAP`.\n"))
        self.assertEqual(self.load("b.md", "**Owner:** Finance Manager\n\nText.\n").metadata["owner"], "Finance Manager")
        self.assertIn("a_b_c * 2 * 3", self.load("c.md", "Set a_b_c * 2 * 3 here.\n").text)
        self.assertIn("**kept**", self.load("d.md", "```\n**kept**\n```\n").text)

    def test_front_matter(self):
        d = self.load("a.md", "---\ntitle: Refund Policy\nowner: Finance Manager\n---\n\nText.\n")
        self.assertEqual((d.title, d.metadata["owner"]), ("Refund Policy", "Finance Manager"))
        self.assertNotIn("title:", d.text)

    def test_numbered_section_titles_are_not_a_process(self):
        d = self.load("a.txt", "HR-330 LEAVE POLICY\n\n1. Scope\n\nAll staff.\n\n2. How to request\n\nAsk early.\n\n3. Contacts\n\nThe HR Team.\n")
        self.assertEqual([s.heading for s in d.sections], ["HR-330 Leave Policy", "1. Scope", "2. How to request", "3. Contacts"])
        self.assertEqual(analyse_document(d).processes, [])

    def test_loosely_spaced_steps_stay_steps(self):
        d = self.load("a.txt", "STEPS\n\n1. Open the form\n\n2. Fill it in\n\n3. Send it\n\nThen wait.\n")
        self.assertEqual(sum(b.kind == "list_item" for b in d.blocks), 3)

    def test_wrapped_list_item_is_one_step(self):
        d = self.load("a.txt", "STEPS\n\n1. The Finance Manager approves the Expense\nReport within 3 days.\n2. Done.\nA note.\n")
        self.assertEqual([b.text for b in d.blocks if b.kind == "list_item"],
                         ["The Finance Manager approves the Expense Report within 3 days.", "Done."])

    def test_responsibility_table(self):
        ex = analyse_document(self.load("a.md", "| Role | Duty |\n|---|---|\n| Finance Manager | Approves the Expense Report |\n"))
        self.assertEqual([(r.subject, r.predicate, r.object, r.evidence) for r in ex.relations],
                         [(*APPROVES, "Role: Finance Manager; Duty: Approves the Expense Report")])

    def test_alternative_actors(self):
        self.assertEqual(self.rels("a.txt", "The Finance Manager (or the Controller) approves the Travel Request."),
                         {("Finance Manager", "approves", "Travel Request"), ("Controller", "approves", "Travel Request")})

    def test_unusable_files_say_why(self):
        for name, content, why in (("a.md", b"", "no text"), ("b.txt", b"a\x00b", "not a text"), ("c.docx", b"x", "valid Office file")):
            with self.assertRaisesRegex(LoaderError, why):
                self.load(name, content)

    def test_word_content_controls_and_text_boxes(self):
        p = "<w:p><w:r><w:t>{}</w:t></w:r></w:p>".format
        box = f"<w:p><w:r><mc:AlternateContent><mc:Choice>{p('Box')}</mc:Choice><mc:Fallback>{p('Box')}</mc:Fallback></mc:AlternateContent></w:r></w:p>"
        self.assertEqual([b.text for b in self.docx(f"<w:sdt><w:sdtContent>{p('Inside')}</w:sdtContent></w:sdt>{box}").blocks], ["Inside", "Box"])

    def test_powerpoint_slides_follow_the_presentation_order(self):
        p = self.dir / "a.pptx"
        make_pptx(p, [("Made first", ["x"]), ("Shown first", ["y"])])
        ns = ('xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
              'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
        with zipfile.ZipFile(p, "a") as z:
            z.writestr("ppt/presentation.xml", f'<p:presentation {ns}><p:sldIdLst><p:sldId r:id="b"/><p:sldId r:id="a"/></p:sldIdLst></p:presentation>')
            z.writestr("ppt/_rels/presentation.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       '<Relationship Id="a" Target="slides/slide1.xml"/><Relationship Id="b" Target="/ppt/slides/slide2.xml"/></Relationships>')
        self.assertEqual([b.text for b in load_document(p).blocks if b.kind == "heading"], ["Shown first", "Made first"])

    def test_office_file_that_unpacks_to_a_huge_size_is_refused(self):
        with mock.patch("docreverse.ingest.office.MAX_UNPACKED", 10), self.assertRaisesRegex(LoaderError, "too large"):
            self.docx("<w:p/>")

    def test_long_spreadsheet_says_how_much_was_read(self):
        d = self.load("a.csv", "Item,Qty\n" + "".join(f"Bolt {i},{i}\n" for i in range(5100)))
        self.assertEqual(d.metadata["partly read"], "5,000 of 5,100 rows")
        (self.dir / "m").mkdir()
        (self.dir / "a.csv").rename(self.dir / "m" / "a.csv")
        store = Store(":memory:")
        self.addCleanup(store.close)
        ingest([str(self.dir / "m")], store, Config(), log=lambda *_: None)
        self.assertIn("partly_read", {f.kind for f in Analyzer(Model(store)).gaps()})

    def test_excel_dates_are_dates(self):
        p = self.dir / "a.xlsx"
        make_xlsx(p, "Reviews", [["Policy", "Reviewed", "Pages"], ["Travel", 46083, 46083]], {})
        ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
        with zipfile.ZipFile(p) as z:
            parts = {n: z.read(n) for n in z.namelist()}
        parts["xl/styles.xml"] = (f'<styleSheet {ns}><numFmts><numFmt numFmtId="170" formatCode="dd/mm/yyyy"/></numFmts>'
                                  '<cellXfs><xf numFmtId="0"/><xf numFmtId="170"/></cellXfs></styleSheet>').encode()
        with zipfile.ZipFile(p, "w") as z:
            for n, raw in parts.items():
                z.writestr(n, raw.replace(b'<c r="B2">', b'<c r="B2" s="1">'))
        self.assertIn("Policy: Travel; Reviewed: 2026-03-02; Pages: 46083", load_document(p).text)

    def test_text_without_full_stops_is_cut_without_losing_words(self):
        text = "The Finance Manager approves the Travel Request and " * 200
        parts = split_sentences(text)
        self.assertTrue(all(len(p) <= 1500 for p in parts))
        self.assertEqual(" ".join(parts).split(), text.split())

    def test_compare_keeps_documents_that_share_a_title(self):
        a, b = "# Notes\n\nStaff must wait two days.\n", "# Notes\n\nStaff must sign the form.\n"
        changes = compare(self.model("old", {"a.md": a, "b.md": b}), self.model("new", {"a.md": a.replace("two", "six"), "b.md": b}))
        self.assertEqual([(c.kind, c.what) for c in changes], [("changed", "rule")])

    def test_report_shows_document_markup_as_text(self):
        report = build_report(self.model("r", {"a.md": "# T <img src=x onerror=alert(1)>\n\nStaff must wait <b>now</b>.\n"}))
        self.assertNotIn("<img", report)
        self.assertNotIn("<b>", report)


class ConflictTests(Base):
    def test_many_versions_of_one_deadline_do_not_flood_the_list(self):
        files = {f"{n}.md": f"# D{n}\n\nThe Line Manager approves the claim within {n} business days.\n" for n in range(2, 12)}
        found = Analyzer(self.model("c", files)).conflicts()
        self.assertTrue(1 <= len(found) <= len(files))
        quoted = {e.partition(": ")[2] for f in found for e in f.evidence}
        self.assertEqual(len(quoted), len(files))       # but every version is mentioned

    def test_conflict_is_found_in_a_large_set(self):
        def word(n):
            return "".join("bdfgklmnpr"[int(d)] + "a" for d in f"{n:04}")
        filler = "\n\n".join(f"Machine {word(i)} cools {word(i * 7 + 1)} for {i + 40} days." for i in range(1000))
        found = Analyzer(self.model("big", {
            "a.md": f"# A\n\n{filler}\n\nThe Line Manager approves the travel claim within 3 days.\n",
            "b.md": "# B\n\nThe Line Manager approves the travel claim within 5 days.\n"})).conflicts()
        self.assertTrue(any("3 days vs 5 days" in f.message for f in found))


class SimilarPairsTests(unittest.TestCase):
    def test_finds_every_pair_a_full_comparison_finds(self):
        rng = random.Random(7)
        words = [set(rng.sample("abcdefghijklmnop", rng.randint(0, 9))) for _ in range(150)]
        found = similar_pairs(words, 0.4)
        for i in range(len(words)):
            for j in range(i + 1, len(words)):
                if jaccard(words[i], words[j]) >= 0.4:
                    self.assertIn(j, found[i])


if __name__ == "__main__":
    unittest.main()
