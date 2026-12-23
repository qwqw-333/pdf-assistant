import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from test_engine import make_template
from pypdf import PdfReader

class WorkerTest(unittest.TestCase):
    def test_native_protocol(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            a, b = root/"один.pdf", root/"два.pdf"
            make_template(a)
            make_template(b)
            with subprocess.Popen(
                [os.environ["PDF_TEST_WORKER"]] if "PDF_TEST_WORKER" in os.environ else
                [sys.executable, "-X", "utf8", "-u", "worker.py"],
                env=dict(os.environ, HOME=folder, LOCALAPPDATA=folder, XDG_DATA_HOME=folder),
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8"
            ) as child:
                def exchange(message):
                    child.stdin.write(json.dumps(message)+"\n")
                    child.stdin.flush()
                    return json.loads(child.stdout.readline())
                try:
                    self.assertEqual(exchange(dict(action="open",payload={}))["request"],"pdf")
                    doc=exchange(dict(value=[str(a),str(b)]))["data"]["active"]
                    page=exchange(dict(action="page",payload=dict(doc=doc,page=0,scale=1)))
                    self.assertTrue(page["data"]["image"].startswith("data:image/png;base64,"))
                    request=exchange(dict(action="extract",payload=dict(doc=doc,indices=[1])))
                    self.assertEqual(request,dict(request="subset",args=[2,[1],True]))
                    result=exchange(dict(value=[1]))["data"]
                    self.assertEqual([d["count"] for d in result["state"]["docs"]],[2,1])
                    self.assertEqual(exchange(dict(action="save",payload=dict(doc=result["active"])))["request"],"save")
                    self.assertTrue(exchange(dict(value=[]))["data"]["cancelled"])
                    def action(name, target=doc, **kw):
                        return exchange(dict(action=name, payload=dict(doc=target, **kw)))
                    output = root/"Витяг №1.pdf"
                    self.assertEqual(action("save", result["active"])["request"], "save")
                    self.assertTrue(exchange(dict(value=[str(output)]))["ok"])
                    self.assertEqual(len(PdfReader(output).pages), 1)
                    self.assertTrue(action("close", result["active"])["ok"])
                    self.assertEqual(action("open")["request"], "pdf")
                    reopened = exchange(dict(value=[str(output)]))["data"]["active"]
                    self.assertTrue(action("page", reopened, page=0, scale=1)["ok"])
                    self.assertEqual(action("delete_pages", indices=[1])["args"], [2,[1],False])
                    deleted = exchange(dict(value=[0]))
                    for response, count in [(deleted, 1), (action("undo"), 2), (action("redo"), 1)]:
                        docs = response["data"]["state"]["docs"]
                        self.assertEqual(next(d["count"] for d in docs if d["id"] == doc), count)
                    self.assertTrue(action("close")["data"]["needs_save"])
                finally:
                    child.stdin.close()
                    self.assertEqual(child.wait(timeout=10),0)
