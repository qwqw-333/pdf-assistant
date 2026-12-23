import tempfile,unittest
from pathlib import Path
from pypdf import PdfReader
from PIL import Image,ImageChops
from backend import LocalBackend
from test_engine import make_template,font_path,get_text
from session import fingerprint
import engine,text_edit

class BackendTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.service=LocalBackend(self.root/"settings")
        self.a=self.root/"a.pdf";self.b=self.root/"b.pdf";make_template(self.a);make_template(self.b)
        self.hashes=[fingerprint(self.a),fingerprint(self.b)]
        self.service.dialog=lambda kind,multiple,name:[self.a,self.b] if kind=="pdf" else [self.root/"result.pdf"] if kind=="save" else []
    def tearDown(self):
        self.service.close()
        self.assertEqual(self.hashes,[fingerprint(self.a),fingerprint(self.b)])
        self.temp.cleanup()
    def call(self,action,**p):
        out=self.service.invoke(action,p);self.assertTrue(out["ok"],out);return out["data"]
    def open(self):
        return self.service.open_paths([self.a])["active"]
    def test_multi_open_single_unsaved_tab_with_originals_protected(self):
        r=self.call("open");self.assertEqual(len(r["state"]["docs"]),1)
        d=r["state"]["docs"][0];self.assertTrue(d["dirty"]);self.assertEqual(d["count"],2)
        original=self.service.docs[d["id"]].doc.current
        for i,src in enumerate([self.a,self.b]):
            a=engine.render_page(src,0,1.3).convert("RGB");b=engine.render_page(original,i,1.3).convert("RGB")
            self.assertIsNone(ImageChops.difference(a,b).getbbox())
        self.service.dialog=lambda *args:[self.a]
        self.assertFalse(self.service.invoke("save",{"doc":d["id"]})["ok"])
        self.service.dialog=lambda *args:[self.root/"merged.pdf"]
        self.call("save",doc=d["id"]);self.assertFalse(self.service.docs[d["id"]].dirty)
    def test_page_delete_multi_select_undo_redo_save(self):
        id=self.call("open")["active"];d=self.service.docs[id]
        self.call("delete_pages",doc=id,indices=[0]);self.assertEqual(d.summary()["count"],1)
        self.call("undo",doc=id);self.assertEqual(d.summary()["count"],2)
        self.call("redo",doc=id);self.assertEqual(d.summary()["count"],1)
        self.call("save",doc=id);self.assertFalse(d.dirty)
        self.call("undo",doc=id);self.assertTrue(d.dirty)
        self.call("redo",doc=id);self.assertFalse(d.dirty)
    def test_sidebar_metadata_and_centered_form_value(self):
        id=self.open();data=self.call("page",doc=id,page=0,scale=1)
        self.assertTrue(data["image"].startswith("data:image/png;base64,"))
        field=data["fields"][0];self.assertEqual(field["align"],"center")
        self.call("field",doc=id,page=0,name=field["id"],value="Тест Їжак")
        value=engine.inspect_fields(self.service.docs[id].doc.current)[0]
        self.assertEqual(value["alignment"],1);self.assertEqual(value["value"],"Тест Їжак")
        self.call("undo",doc=id);self.assertFalse(self.service.docs[id].dirty)
    def test_text_fallback_and_signature_and_save_as(self):
        id=self.open();d=self.service.docs[id];runs=self.call("page",doc=id,page=0)["runs"];run=runs[0]
        self.call("pdf_text",doc=id,page=0,id=run["id"],value="НОВИЙ ТЕКСТ",format={"family":list(self.service.fonts)[0]})
        self.assertIn("НОВИЙ ТЕКСТ",get_text(d.doc.current))
        asset=self.service.assets/"test.png";im=Image.new("RGBA",(100,30),(10,60,130,100));im.save(asset)
        r=self.call("place_image",doc=id,page=0,x=170,y=185,asset=asset.name);item=r["selected"]
        self.call("rotate",doc=id,page=0,id=item,rotation=90);self.call("tint",doc=id,page=0,id=item,color="#111111")
        self.assertEqual(len(d.items),1)
        self.call("save_as",doc=id);self.assertFalse(d.dirty);self.assertTrue((self.root/"result.pdf").is_file())
    def test_automatic_retry_after_encoding_error(self):
        from unittest.mock import patch
        id=self.open();d=self.service.docs[id];run=self.call("page",doc=id,page=0)["runs"][0]
        real=text_edit.replace_run
        seen=[]
        def simulate(src,out,i,r,value,font=None,**kw):
            seen.append(font)
            if font is None:raise ValueError("PDF text encoding verification failed; choose another font")
            return real(src,out,i,r,value,font,**kw)
        with patch("text_edit.replace_run",side_effect=simulate):
            self.call("pdf_text",doc=id,page=0,id=run["id"],value="НОВИЙ ТЕКСТ",format={})
        self.assertEqual(len(seen),2);self.assertIsNone(seen[0]);self.assertTrue(seen[1])
        self.assertIn("НОВИЙ ТЕКСТ",get_text(d.doc.current))

    def test_close_dirty_needs_confirmation(self):
        id=self.call("open")["active"];r=self.call("close",doc=id);self.assertTrue(r["needs_save"])
        self.call("close",doc=id,discard=True);self.assertFalse(self.service.docs)
    def test_reorder_group_preserves_form_widgets(self):
        id=self.call("open")["active"];d=self.service.docs[id]
        before=sorted((x["name"],x["alignment"],x["value"]) for x in engine.inspect_fields(d.doc.current))
        self.call("reorder",doc=id,source=0,target=1,selected=[0])
        after=sorted((x["name"],x["alignment"],x["value"]) for x in engine.inspect_fields(d.doc.current))
        self.assertEqual(before,after)

class SidebarTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.service = LocalBackend(self.root/"prefs")
        self.addCleanup(self.service.close)
        self.form = self.root/"form.pdf"
        make_template(self.form)
        self.doc = self.service.open_paths([self.form])["active"]
        self.ws = self.service.docs[self.doc]

    def test_insert_blank_and_form(self):
        def run(action, **kw):
            return self.service.dispatch(action,dict(doc=self.doc, **kw))
        run("blank",page=0)
        pages=PdfReader(self.ws.doc.current).pages
        self.assertEqual(pages[1].mediabox,pages[0].mediabox)
        self.assertFalse(pages[1].extract_text())
        self.service.dialog=lambda *args:[self.form]
        run("insert_pdf",position=1)
        pdf=PdfReader(self.ws.doc.current)
        self.assertEqual(len(pdf.pages),3)
        self.assertFalse(pdf.pages[2].extract_text())
        self.assertEqual(len([v for v in pdf.get_fields().values() if v.get("/FT")=="/Tx"]),2)
        run("undo")
        self.assertEqual(self.ws.summary()["count"],2)
        run("undo")
        self.assertFalse(self.ws.dirty)

    def test_width_persists(self):
        self.service.dispatch("signature_width",dict(width=215))
        other=LocalBackend(self.root/"prefs")
        self.addCleanup(other.close)
        self.assertEqual(other.state()["signature_width"],215)
        with self.assertRaises(ValueError):
            other.dispatch("signature_width",dict(width=-5))
