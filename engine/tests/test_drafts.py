"""Geometry and PDF round-trip checks for direct manipulation in v0.3."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from PIL import Image,ImageDraw,ImageChops
from pypdf import PdfReader,PdfWriter
from pypdf.generic import RectangleObject
from reportlab.pdfgen import canvas

import engine
from drafts import Box,Item,Drafts
from session import Document,fingerprint
from test_engine import font_path,make_template,get_text


class GeometryTest(unittest.TestCase):
    def assertBoxInside(self,b,w,h):
        self.assertGreaterEqual(b.x,-1e-8);self.assertGreaterEqual(b.y,-1e-8)
        self.assertLessEqual(b.x+b.w,w+1e-8);self.assertLessEqual(b.y+b.h,h+1e-8)
    def test_insert_and_move(self):
        image=Item.image(0,200,100,"test.png",(300,100),300,200)
        self.assertAlmostEqual(image.box.x+image.box.w/2,200)
        self.assertAlmostEqual(image.box.y+image.box.h/2,100)
        self.assertBoxInside(image.moved(-500,1000,300,200).box,300,200)
        self.assertEqual(image.box.w,image.moved(12,13,300,200).box.w)
    def test_resize_four_corners_anchor_and_aspect(self):
        box=Box(100,70,80,40)
        opp={"nw":"se","ne":"sw","sw":"ne","se":"nw"}
        for corner in opp:
            with self.subTest(corner=corner):
                px,py=box.handles()[corner];ax,ay=box.handles()[opp[corner]]
                b=box.resize(corner,ax+(px-ax)*1.5,ay+(py-ay)*1.5,400,300)
                self.assertAlmostEqual(b.w,120)
                self.assertAlmostEqual(b.h,60)
                self.assertEqual(b.handles()[opp[corner]],(ax,ay))
                edge=box.resize(corner,ax+(px-ax)*50,ay+(py-ay)*50,400,300)
                self.assertBoxInside(edge,400,300)
                self.assertAlmostEqual(edge.w/edge.h,2)
    def test_zoom_invariance_and_resize_text(self):
        if not font_path():self.skipTest("Unicode font unavailable")
        t=Item.label(0,50,60,"Тест Їжак",font_path(),12,300,210)
        r=t.resized("se",t.box.x+t.box.w*2,t.box.y+t.box.h*2,300,210)
        self.assertAlmostEqual(r.size,24)
        self.assertAlmostEqual(r.box.w,t.box.w*2)
        self.assertGreater(t.retext("Довший текст Їжак",300,210).box.w,t.box.w)
    def test_draft_history(self):
        d=Drafts();i=Item.image(0,140,130,"a.png",(100,40),300,210)
        d.put(i);i2=i.moved(15,9,300,210);d.put(i2)
        self.assertEqual(d.get(i.id),i2);self.assertTrue(d.undo());self.assertEqual(d.get(i.id),i)
        self.assertTrue(d.redo());self.assertEqual(d.get(i.id),i2)
        d.remove(i.id);self.assertFalse(d.items);d.undo();self.assertEqual(d.items,(i2,))
    def test_draft_branch(self):
        d=Drafts();i=Item.image(0,60,60,"a.png",(100,40),300,210)
        d.put(i);d.put(i.moved(10,10,300,210));d.undo()
        d.put(i.moved(-10,-10,300,210));self.assertFalse(d.redo())


@unittest.skipUnless(font_path(),"Unicode font required")
class OverlayRoundTrip(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.src=self.root/"form.pdf";make_template(self.src)
        self.before=fingerprint(self.src)
        self.asset=self.root/"signature.png"
        im=Image.new("RGBA",(120,50));ImageDraw.Draw(im).line((10,25,48,5,55,42,110,15),fill=(0,25,110,200),width=5)
        im.save(self.asset)
    def tearDown(self):
        self.assertEqual(fingerprint(self.src),self.before)
        self.temp.cleanup()
    def test_batch_add_move_resize_save_and_form_preservation(self):
        filled=self.root/"filled.pdf";engine.fill_text_fields(self.src,filled,{"name":"Тест Їжак"},font_path())
        image=Item.image(0,210,168,self.asset,(120,50),300,210)
        image=image.moved(10,-10,300,210)
        b=image.box;image=image.resized("nw",b.x-15,b.y-8,300,210)
        text=Item.label(0,18,140,"Новий текст",font_path(),11,300,210).retext("Додано: Їжак",300,210)
        doc=Document(filled)
        try:
            out=doc.output();engine.overlay_drafts(doc.current,out,[image,text]);doc.commit(out)
            dest=self.root/"edited.pdf";doc.save(dest)
            r=PdfReader(dest);self.assertEqual(r.get_fields()["name"]["/V"],"Тест Їжак")
            self.assertEqual(r.pages[0]["/Annots"][0].get_object()["/Q"],1)
            self.assertIn("Додано: Їжак",get_text(dest))
            a=engine.render_page(filled,0,2).convert("RGB");z=engine.render_page(dest,0,2).convert("RGB")
            self.assertIsNotNone(ImageChops.difference(a,z).getbbox())
            # The transparent top-left of the placed image keeps the original pixel.
            self.assertEqual(a.getpixel((int(image.box.x*2)+1,int(image.box.y*2)+1)),
                             z.getpixel((int(image.box.x*2)+1,int(image.box.y*2)+1)))
            doc.checkout(doc.initial);self.assertTrue(doc.dirty)
            doc.checkout(out);self.assertFalse(doc.dirty)
        finally:doc.close()
    def test_crop_origin_and_page_order(self):
        crop=self.root/"crop.pdf"
        writer=PdfWriter();writer.clone_document_from_reader(PdfReader(self.src))
        writer.pages[0].cropbox=RectangleObject((10,20,280,200));writer.write(crop)
        t=Item.label(0,40,120,"Crop test",font_path(),12,270,180)
        out=self.root/"cropped-edited.pdf";engine.overlay_drafts(crop,out,[t])
        self.assertIn("Crop test",get_text(out))
        before=engine.render_page(crop,0,1.5).convert("RGB");after=engine.render_page(out,0,1.5).convert("RGB")
        difference=ImageChops.difference(before,after).getbbox()
        self.assertIsNotNone(difference);self.assertLess(abs(difference[0]-60),6)
        self.assertGreaterEqual(difference[1],int(t.box.y*1.5)-3)
    def test_invalid_operation_never_writes_output(self):
        out=self.root/"bad.pdf"
        item=Item.image(8,50,50,self.asset,(120,50),300,210)
        with self.assertRaises(ValueError):engine.overlay_drafts(self.src,out,[item])
        self.assertFalse(out.exists())
    def test_history_branch_restore(self):
        doc=Document(self.src)
        try:
            a=doc.output();engine.fill_text_fields(doc.current,a,{"name":"First"},font_path());doc.commit(a)
            doc.checkout(doc.initial)
            b=doc.output();engine.fill_text_fields(doc.current,b,{"name":"Second"},font_path());doc.commit(b)
            doc.checkout(a);self.assertEqual(PdfReader(doc.current).get_fields()["name"]["/V"],"First")
            doc.checkout(b);self.assertEqual(PdfReader(doc.current).get_fields()["name"]["/V"],"Second")
        finally:doc.close()


if __name__=="__main__":unittest.main()
