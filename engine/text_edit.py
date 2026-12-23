"""Conservative editing of individual, top-level horizontal PDF text runs.
No raster replacement and no white-box masking of the old text.
"""
from dataclasses import dataclass
from pathlib import Path
import ctypes as C
import math
import pypdfium2 as pdfium
from pypdfium2 import raw
from pypdf import PdfReader
from PIL import Image, ImageChops
from drafts import Box
import engine

@dataclass(frozen=True)
class TextRun:
    index: int
    value: str
    box: Box
    size: float
    font: str
    color: str
    bold: bool
    italic: bool
    baseline: tuple

def _rgba(obj):
    values=[C.c_uint() for _ in range(4)]
    if not raw.FPDFPageObj_GetFillColor(obj,*(C.byref(v) for v in values)):return (0,0,0,255)
    return tuple(v.value for v in values)

def runs(path,index):
    reader=PdfReader(path);p=reader.pages[index]
    if p.rotation%360 or list(map(float,p.mediabox.lower_left))!=[0.,0.]:return []
    l,b,r,t=map(float,p.cropbox)
    doc=pdfium.PdfDocument(path);pg=doc[index];tp=pg.get_textpage()
    result=[]
    try:
        for i,obj in enumerate(pg.get_objects(max_depth=1,textpage=tp)):
            if obj.type!=raw.FPDF_PAGEOBJ_TEXT:continue
            try:
                value=obj.extract().strip()
                a,bb,c,d,e,f=obj.get_matrix().get()
                x0,y0,x1,y1=obj.get_bounds()
                rgba=_rgba(obj)
                if (not value or "\n" in value or "\r" in value or abs(bb)>1e-4 or abs(c)>1e-4
                    or a<=0 or d<=0 or abs(a-d)>1e-3 or rgba[3]!=255
                    or raw.FPDFTextObj_GetTextRenderMode(obj)!=raw.FPDF_TEXTRENDERMODE_FILL):continue
                if x0<l-.1 or x1>r+.1 or y0<b-.1 or y1>t+.1:continue
                font=obj.get_font();name=font.get_base_name()
                result.append(TextRun(i,obj.extract(),Box(x0-l,t-y1,max(1,x1-x0),max(1,y1-y0)),obj.get_font_size()*d,name,
                                      "#%02x%02x%02x"%rgba[:3],font.get_weight()>=600,"italic" in name.lower() or "oblique" in name.lower(),
                                      (e,f)))
            except (RuntimeError,ValueError,TypeError):continue
        return result
    finally:tp.close();pg.close();doc.close()

def _widgets_fingerprint(path):
    reader=PdfReader(path);out=[]
    for page in reader.pages:
        for ref in page.get("/Annots",[]):
            obj=engine._resolve(ref)
            if obj.get("/Subtype")!="/Widget":continue
            ap=engine._resolve(obj.get("/AP"))
            n=engine._resolve(ap.get("/N")) if ap else None
            # A normal appearance can be a stream or a state dictionary.
            if hasattr(n,"get_data"):appearance=n.get_data()
            elif n:appearance=tuple(sorted((str(k),engine._resolve(v).get_data()) for k,v in n.items() if hasattr(engine._resolve(v),"get_data")))
            else:appearance=None
            out.append((engine._full_name(obj),str(engine._inherit(obj,"/V",engine._form(reader),"")),str(engine._inherit(obj,"/Q",engine._form(reader),0)),str(engine._inherit(obj,"/FT",engine._form(reader),"")),appearance))
    return out

def replace_run(src,dest,page_index,run,value,font_path=None,size=None,color=None,underline=False,alignment="left"):
    """Replace one simple text object. Other text runs and AcroForm streams must survive.
    Refuse unsafe edits instead of pretending arbitrary PDF text is editable.
    """
    src,dest=Path(src).resolve(),Path(dest).resolve()
    if src==dest or dest.exists():raise ValueError("Use a new output PDF")
    reader=PdfReader(src)
    if reader.is_encrypted:raise ValueError("Encrypted PDF")
    engine._require_unsigned(reader)
    if not value.strip() or "\n" in value or "\r" in value:raise ValueError("Use a nonempty single line of text")
    if run not in runs(src,page_index):raise ValueError("Text selection is stale")
    pginfo=reader.pages[page_index];l,b,r,t=map(float,pginfo.cropbox)
    original_widgets=_widgets_fingerprint(src)
    doc=pdfium.PdfDocument(src);pg=doc[page_index];tp=pg.get_textpage()
    loaded_font=None;new_obj=None
    try:
        objects=list(pg.get_objects(max_depth=1,textpage=tp))
        obj=objects[run.index]
        other=[o.extract() for j,o in enumerate(objects) if o.type==raw.FPDF_PAGEOBJ_TEXT and j!=run.index]
        insertion=sum(1 for o in objects[:run.index] if o.type==raw.FPDF_PAGEOBJ_TEXT)
        a,bb,c,d,e,f=obj.get_matrix().get()
        base_font=raw.FPDFTextObj_GetFont(obj)
        point_size=size or run.size
        rgba=_rgba(obj) if color is None else tuple(bytes.fromhex(color.lstrip("#")))+(255,)
        if font_path:
            data=Path(font_path).read_bytes();buf=(C.c_ubyte*len(data)).from_buffer_copy(data)
            loaded_font=raw.FPDFText_LoadFont(doc,buf,len(data),raw.FPDF_FONT_TRUETYPE,True)
            if not loaded_font:raise ValueError("Font could not be loaded")
            base_font=loaded_font
        new_obj=raw.FPDFPageObj_CreateTextObj(doc,base_font,point_size/d)
        if not new_obj or not raw.FPDFText_SetText(new_obj,engine._wide(value)):
            raise ValueError("Original PDF font cannot encode this text; choose a different font")
        if not raw.FPDFPageObj_SetFillColor(new_obj,*rgba):raise ValueError("Cannot set text color")
        raw.FPDFPageObj_Transform(new_obj,a,bb,c,d,e,f)
        x0,y0,x1,y1=engine._bounds(new_obj)
        shift=(run.box.w-(x1-x0))/2 if alignment=="center" else run.box.w-(x1-x0) if alignment=="right" else 0
        # Natural left alignment preserves the original baseline. Optional alignment uses original bounds.
        if shift:raw.FPDFPageObj_Transform(new_obj,1,0,0,1,shift,0);x0,y0,x1,y1=engine._bounds(new_obj)
        if not (l-.5<=x0<=x1<=r+.5 and b-.5<=y0<=y1<=t+.5):raise ValueError("Replacement text would extend beyond the page")
        # A longer replacement must not overlap another text object or form widget.
        for other_run in runs(src,page_index):
            if other_run.index==run.index:continue
            ob=other_run.box
            if (max(x0-l,ob.x)<min(x1-l,ob.x+ob.w)-.5 and max(t-y1,ob.y)<min(t-y0,ob.y+ob.h)-.5):
                if not (max(run.box.x,ob.x)<min(run.box.x+run.box.w,ob.x+ob.w)-.5 and max(run.box.y,ob.y)<min(run.box.y+run.box.h,ob.y+ob.h)-.5):
                    raise ValueError("Replacement would overlap another text run")
        for ref in pginfo.get("/Annots",[]):
            w=engine._resolve(ref)
            if w.get("/Subtype")!="/Widget":continue
            wx0,wy0,wx1,wy1=map(float,w["/Rect"])
            if max(x0,wx0)<min(x1,wx1) and max(y0,wy0)<min(y1,wy1):raise ValueError("Replacement would overlap a form field")
        tp.close();tp=None
        if not raw.FPDFPage_RemoveObject(pg,obj):raise ValueError("Cannot remove original text")
        # Preserve its original drawing order, not an overlay on top of unrelated content.
        if not raw.FPDFPage_InsertObjectAtIndex(pg,new_obj,run.index):
            raw.FPDFPageObj_Destroy(obj);raise ValueError("Cannot insert replacement")
        new_obj=None
        raw.FPDFPageObj_Destroy(obj)
        if underline:
            path=raw.FPDFPageObj_CreateNewPath(x0,f-point_size*.13)
            raw.FPDFPath_LineTo(path,x1,f-point_size*.13)
            raw.FPDFPageObj_SetStrokeColor(path,*rgba);raw.FPDFPageObj_SetStrokeWidth(path,max(.4,point_size*.06))
            raw.FPDFPath_SetDrawMode(path,0,True);raw.FPDFPage_InsertObject(pg,path)
        pg.gen_content()
        doc.save(dest)
    finally:
        if new_obj:raw.FPDFPageObj_Destroy(new_obj)
        if tp:tp.close()
        pg.close()
        if loaded_font:raw.FPDFFont_Close(loaded_font)
        doc.close()
    try:
        output=PdfReader(dest)
        if len(output.pages)!=len(reader.pages) or original_widgets!=_widgets_fingerprint(dest):
            raise ValueError("PDF form integrity check failed; original was not modified")
        # Reopen and verify the replacement has been encoded as real text.
        check=pdfium.PdfDocument(dest);p=check[page_index];tp=p.get_textpage()
        try:
            extracted=[o.extract() for o in p.get_objects(filter=[raw.FPDF_PAGEOBJ_TEXT],max_depth=1,textpage=tp)]
            expected=other.copy();expected.insert(insertion,value)
            if extracted!=expected:raise ValueError("PDF text encoding verification failed; choose another font")
        finally:tp.close();p.close();check.close()
        # Outside the edited line, the rendered page must stay visually identical.
        # This also catches damage to a widget appearance or background caused by page regeneration.
        if (r-l)*(t-b)<=3_000_000:
            before=engine.render_page(src,page_index,1.3).convert("RGB")
            after=engine.render_page(dest,page_index,1.3).convert("RGB")
            if before.size!=after.size:raise ValueError("Page geometry changed unexpectedly")
            sx,sy=before.width/(r-l),before.height/(t-b)
            left=max(0,math.floor(min(run.box.x,x0-l)*sx)-4)
            top=max(0,math.floor(min(run.box.y,t-y1)*sy)-4)
            right=min(before.width,math.ceil(max(run.box.x+run.box.w,x1-l)*sx)+4)
            bottom=min(before.height,math.ceil(max(run.box.y+run.box.h,t-y0,t-f+point_size*.2)*sy)+4)
            diff=ImageChops.difference(before,after)
            for box in ((0,0,before.width,top),(0,bottom,before.width,before.height),(0,top,left,bottom),(right,top,before.width,bottom)):
                if box[2]>box[0] and box[3]>box[1] and diff.crop(box).getbbox():raise ValueError("Other page content changed during text editing; edit rejected")
        return Path(dest)
    except Exception:
        Path(dest).unlink(missing_ok=True);raise
