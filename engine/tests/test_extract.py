import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from backend import LocalBackend
from test_engine import make_template
from session import fingerprint
from pypdf import PdfReader

class Extraction(unittest.TestCase):
    def test_extract_and_save(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            a,b=root/"a.pdf",root/"b.pdf"
            make_template(a)
            make_template(b)
            before=fingerprint(a)
            service=LocalBackend(root/"prefs")
            self.addCleanup(service.close)
            src=service.open_paths([a,b])["active"]
            original=service.docs[src]
            snapshot=original.snapshot()
            result=service.dispatch("extract",{"doc":src,"indices":[0,0]})
            tab=service.docs[result["active"]]
            self.assertTrue(tab.dirty)
            self.assertEqual(tab.summary()["count"],1)
            self.assertEqual(original.snapshot(),snapshot)
            service.dialog=lambda *args:[a]
            with self.assertRaises(ValueError):
                service.dispatch("save",{"doc":tab.id})
            output=root/"витяг.pdf"
            service.dialog=lambda *args:[output]
            service.dispatch("save",{"doc":tab.id})
            fields=PdfReader(output).get_fields()
            self.assertEqual(set(fields),{"document_1","document_1.name"})
            self.assertEqual(fields["document_1.name"]["/FT"],"/Tx")
            self.assertEqual(fingerprint(a),before)
            self.assertFalse(tab.dirty)
