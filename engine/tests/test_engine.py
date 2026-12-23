"""Reproducible tests with synthetic, non-identifying PDF/PNG assets."""
import hashlib
import os
from pathlib import Path
import tempfile
import unittest

from PIL import Image, ImageChops, ImageDraw
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, NumberObject
from reportlab.pdfgen import canvas
import pypdfium2
import engine


def font_path():
    for path in [os.getenv("PDF_ASSISTANT_TEST_FONT"), "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                 r"C:\Windows\Fonts\arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf"]:
        if path and Path(path).exists():
            return Path(path)
    return None


def make_template(path):
    staging = path.with_suffix(".source.pdf")
    cv = canvas.Canvas(str(staging), pagesize=(300, 210))
    cv.setTitle("Synthetic PDF Engine Test")
    cv.setFillColorRGB(.86,.91,.96)
    cv.rect(0,0,300,210,fill=1,stroke=0)
    cv.setFillColorRGB(0,0,0)
    cv.drawString(18,187,"SYNTHETIC TEST FORM")
    cv.drawString(18,160,"Centered field")
    cv.acroForm.textfield(name="name", x=18, y=113, width=260, height=28, borderWidth=1,
                           value="", fontName="Helvetica", fontSize=12)
    cv.showPage()
    cv.save()
    rd = PdfReader(staging)
    wr = PdfWriter()
    wr.clone_document_from_reader(rd)
    ref = wr.pages[0]["/Annots"][0].get_object()
    # Mimic the source order's centered text field and missing default font dictionary.
    ref[NameObject("/Q")] = NumberObject(1)
    ref.pop(NameObject("/DA"), None)
    form = wr.root_object["/AcroForm"]
    form.pop(NameObject("/DA"), None)
    form.pop(NameObject("/DR"), None)
    wr.write(path)
    staging.unlink()


def get_text(path, page_index=0):
    doc = pypdfium2.PdfDocument(path)
    pg=doc[page_index]
    try:
        text=pg.get_textpage()
        try:
            return text.get_text_bounded()
        finally:
            text.close()
    finally:
        pg.close();doc.close()


@unittest.skipUnless(font_path(), "Set PDF_ASSISTANT_TEST_FONT to a Unicode TrueType font")
class EngineTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name)
        self.template = self.path / "template.pdf"
        make_template(self.template)
        self.digest = hashlib.sha256(self.template.read_bytes()).hexdigest()
    def tearDown(self):
        self.assertEqual(self.digest, hashlib.sha256(self.template.read_bytes()).hexdigest())
        self.temp.cleanup()
    def fill(self, name, value):
        out=self.path/name
        engine.fill_text_fields(self.template, out, {"name":value},font_path())
        return out
    def test_fill_unicode_center(self):
        out=self.fill("a.pdf","Тест ІіЇїЄєҐґ")
        r=PdfReader(out)
        self.assertEqual(r.get_fields()["name"]["/V"],"Тест ІіЇїЄєҐґ")
        widget=r.pages[0]["/Annots"][0].get_object()
        self.assertEqual(widget["/Q"],1)
        ap=widget["/AP"]["/N"]
        self.assertIn(b"TJ", ap.get_data())
        imageA=engine.render_page(self.template,0).convert("RGB")
        imageB=engine.render_page(out,0).convert("RGB")
        self.assertIsNotNone(ImageChops.difference(imageA,imageB).getbbox())
        flat=self.path/"flat.pdf"
        engine.flatten_text_forms(out,flat)
        self.assertIn("Тест ІіЇїЄєҐґ",get_text(flat))
        self.assertFalse(PdfReader(flat).get_fields())
    def test_merge_and_delete_preserve_unique_forms(self):
        a=self.fill("a.pdf","Перший")
        b=self.fill("b.pdf","Другий")
        m=self.path/"merged.pdf"
        engine.merge_pdfs([a,b],m)
        r=PdfReader(m)
        self.assertEqual(len(r.pages),2)
        fields=r.get_fields()
        self.assertEqual(fields["document_1.name"]["/V"],"Перший")
        self.assertEqual(fields["document_2.name"]["/V"],"Другий")
        for idx,source in enumerate([a,b]):
            self.assertIsNone(ImageChops.difference(engine.render_page(source,0).convert("RGB"),
                                                   engine.render_page(m,idx).convert("RGB")).getbbox())
        # Re-edit a field after merge without touching the other document's values.
        updated=self.path/"updated.pdf"
        engine.fill_text_fields(m,updated,{"document_1.name":"Оновлено"},font_path())
        fields=PdfReader(updated).get_fields()
        self.assertEqual(fields["document_1.name"]["/V"],"Оновлено")
        self.assertEqual(fields["document_2.name"]["/V"],"Другий")
        dest=self.path/"one.pdf"
        engine.delete_pages(updated,dest,[0])
        self.assertEqual(len(PdfReader(dest).pages),1)
        self.assertNotIn("document_1.name",PdfReader(dest).get_fields())
        self.assertEqual(PdfReader(dest).get_fields()["document_2.name"]["/V"],"Другий")
    def test_image_alpha_and_new_text(self):
        a=self.fill("a.pdf","Тест")
        asset=self.path/"overlay.png"
        img=Image.new("RGBA",(100,100),(0,0,0,0))
        ImageDraw.Draw(img).rectangle((35,35,65,65),fill=(234,0,0,160))
        img.save(asset)
        out=self.path/"overlay.pdf"
        engine.overlay_image(a,out,0,asset,(120,20,60,60))
        before=engine.render_page(a,0,2).convert("RGB")
        after=engine.render_page(out,0,2).convert("RGB")
        # A transparent corner must leave the page background unchanged.
        self.assertEqual(before.getpixel((244,265)),after.getpixel((244,265)))
        self.assertIsNotNone(ImageChops.difference(before,after).getbbox())
        self.assertEqual(PdfReader(out).get_fields()["name"]["/V"],"Тест")
        text=self.path/"text.pdf"
        engine.overlay_text(out,text,0,"Додано: Їжак",font_path(),18,90,11)
        self.assertIn("Додано: Їжак",get_text(text))
        self.assertEqual(PdfReader(text).get_fields()["name"]["/V"],"Тест")
    def test_reject_overwrite_and_invalid_field(self):
        with self.assertRaises(ValueError):
            engine.fill_text_fields(self.template,self.template,{"name":"new"},font_path())
        with self.assertRaises(ValueError):
            engine.fill_text_fields(self.template,self.path/"x.pdf",{"unknown":"text"},font_path())


if __name__ == "__main__":
    unittest.main()
