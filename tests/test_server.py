import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

from docreverse.server import ApiError, make_server, safe_name

DOC = (b"# Refund Procedure\n\nOwner: Finance Manager\n\n## Steps\n"
       b"1. Employee opens a ticket in Jira.\n2. Finance Manager approves the refund.\n")


class ServerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.httpd = make_server(str(self.dir / "index.db"), port=0)
        self.addCleanup(self.httpd.RequestHandlerClass.app.store.close)
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        threading.Thread(target=self.httpd.serve_forever, args=(0.02,), daemon=True).start()

    def call(self, method, path, body=None, headers=None):
        con = HTTPConnection("127.0.0.1", self.httpd.server_port, timeout=10)
        try:
            con.request(method, path, body, {"X-DocReverse": "1"} if headers is None else headers)
            res = con.getresponse()
            data = res.read()
            return res.status, json.loads(data) if "json" in res.getheader("Content-Type") else data.decode()
        finally:
            con.close()

    def add(self, name="refund.md", body=DOC):
        return self.call("POST", f"/api/documents?name={name}", body)

    def test_static_files_are_served(self):
        for path in ("/", "/app.js", "/app.css"):
            status, text = self.call("GET", path)
            self.assertEqual(status, 200)
            self.assertTrue(text)
        self.assertEqual(self.call("GET", "/../server.py")[0], 404)

    def test_empty_index_answers_every_read(self):
        for path in ("summary", "processes", "raci", "graph", "issues", "report"):
            self.assertEqual(self.call("GET", f"/api/{path}")[0], 200, path)

    def test_upload_query_and_remove(self):
        self.assertEqual(self.add()[1]["added"], 1)
        self.assertEqual(self.call("GET", "/api/processes")[1][0]["owner"], "Finance Manager")
        status, topic = self.call("GET", "/api/topic?q=Jira")
        self.assertEqual((status, topic["kind"]), (200, "system"))
        self.assertIn("Refund Procedure", {n["label"] for n in topic["affects"]})
        self.assertEqual(self.call("GET", "/api/topic?q=system:jira")[1]["label"], "Jira")
        status, answer = self.call("POST", "/api/ask", json.dumps({"question": "who approves the refund"}))
        self.assertEqual(status, 200)
        self.assertTrue(answer["passages"])
        self.assertIn("Refund Procedure", self.call("GET", "/api/report")[1])

        doc_id = self.call("GET", "/api/summary")[1]["documents"][0]["id"]
        self.assertEqual(self.call("DELETE", f"/api/documents?id={doc_id}")[0], 200)
        self.assertEqual(self.call("GET", "/api/processes")[1], [])
        self.assertEqual(list((self.dir / "uploads").iterdir()), [])

    def test_same_name_replaces_and_a_bad_file_changes_nothing(self):
        self.add()
        self.assertEqual(self.add(body=DOC.replace(b"Refund", b"Credit"))[1]["updated"], 1)
        self.assertEqual(self.add("bad.docx", b"not a zip")[0], 422)
        self.assertEqual([d["title"] for d in self.call("GET", "/api/summary")[1]["documents"]], ["Credit Procedure"])
        self.assertEqual([p.name for p in (self.dir / "uploads").iterdir()], ["refund.md"])

    def test_other_sites_cannot_use_the_api(self):
        self.assertEqual(self.call("POST", "/api/samples", "", headers={})[0], 403)
        self.assertEqual(self.call("GET", "/api/summary", headers={"Host": "evil.example"})[0], 403)

    def test_bad_requests(self):
        self.assertEqual(self.call("GET", "/api/topic?q=")[0], 404)
        self.assertEqual(self.call("POST", "/api/ask", "nope")[0], 400)
        self.assertEqual(self.call("POST", "/api/ask", '{"question": " "}')[0], 400)
        self.assertEqual(self.call("DELETE", "/api/documents?id=x")[0], 400)
        self.assertEqual(self.call("DELETE", "/api/documents?id=99")[0], 404)
        self.assertEqual(self.call("GET", "/api/nope")[0], 404)

    def test_upload_names_cannot_escape_the_folder(self):
        self.assertEqual(safe_name("..\\..\\etc/evil.md"), "evil.md")
        self.assertEqual(safe_name("a:b?.txt"), "a_b_.txt")
        for bad in ("x.exe", "", "..", ".md"):
            with self.assertRaises(ApiError):
                safe_name(bad)


if __name__ == "__main__":
    unittest.main()
