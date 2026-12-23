"""PDF application state, independent of native browser shell. All files remain local."""
from __future__ import annotations
from pathlib import Path
from dataclasses import asdict,replace
from uuid import uuid4
from threading import RLock
import base64,io,json,os,sys,shutil,tempfile,math
from PIL import Image,ImageDraw
from pypdf import PdfReader
import engine,text_edit
import pypdfium2 as pdfium
from session import Document
from drafts import Box,Item
from fonts import family_paths,family_for,resolve_font
from images import transform
from page_ops import moved_order, page_subset

def data_image(im):
    stream=io.BytesIO();im.save(stream,format="PNG")
    return "data:image/png;base64,"+base64.b64encode(stream.getvalue()).decode("ascii")

def asset_preview(path,limit=900):
    with Image.open(path) as im:
        im=im.convert("RGBA");im.thumbnail((limit,limit));return data_image(im)

def storage_path():
    if sys.platform=="win32":return Path(os.environ.get("LOCALAPPDATA",Path.home()))/"PDF Assistant"
    if sys.platform=="darwin":return Path.home()/"Library/Application Support/PDF Assistant"
    return Path(os.environ.get("XDG_DATA_HOME",Path.home()/".local/share"))/"PDF Assistant"

class Workspace:
    """One tab, with immutable working revisions + overlay items; sources never modified implicitly."""
    def __init__(self,src,unsaved=False,name=None):
        self.doc=Document(src);self.id=uuid4().hex;self.name=name or Path(src).name
        self.unsaved=unsaved;self.source_paths={Path(src).resolve()} if not unsaved else set();self.items=();self.past=[];self.future=[];self.rev=0;self.base_rev=0
        self.saved=None if unsaved else (self.doc.current,())
        self.page=0
    @property
    def dirty(self):return self.saved!=self.snapshot()
    def snapshot(self):return (self.doc.current,self.items)
    def remember(self,before):
        if before!=self.snapshot():
            self.past.append(before);self.past=self.past[-100:];self.future.clear();self.rev+=1
            if before[0]!=self.doc.current:self.base_rev+=1
    def undo(self,redo=False):
        source,target=(self.future,self.past) if redo else (self.past,self.future)
        if not source:return
        before=self.snapshot();target.append(before)
        path,items=source.pop();self.doc.checkout(path);self.items=items;self.rev+=1
        if before[0]!=path:self.base_rev+=1
    def pdf_change(self,fn):
        before=self.snapshot();out=self.doc.output()
        try:fn(self.doc.current,out);self.doc.commit(out)
        except Exception:out.unlink(missing_ok=True);raise
        self.remember(before)
    def replace_item(self,i):
        before=self.snapshot()
        self.items=tuple(i if e.id==i.id else e for e in self.items) if any(e.id==i.id for e in self.items) else (*self.items,i)
        self.remember(before)
    def delete_items(self,id):
        before=self.snapshot();self.items=tuple(i for i in self.items if i.id!=id);self.remember(before)
    def structural(self,operation):
        # Bake drafts into an intermediate file, then apply structural change atomically as one undo.
        before=self.snapshot();base=self.doc.current;intermediate=None;out=self.doc.output()
        try:
            if self.items:
                intermediate=self.doc.output();engine.overlay_drafts(base,intermediate,self.items);base=intermediate
            operation(base,out);self.doc.commit(out);self.items=();self.remember(before)
        except Exception:out.unlink(missing_ok=True);raise
        finally:
            if intermediate:intermediate.unlink(missing_ok=True)
    def save(self,dest=None):
        if self.unsaved and not dest:raise ValueError("Для объединённого документа выберите имя файла.")
        before=self.snapshot()
        if self.items:
            out=self.doc.output()
            try:engine.overlay_drafts(self.doc.current,out,self.items);self.doc.commit(out);self.items=()
            except Exception:out.unlink(missing_ok=True);raise
        try:self.doc.save(dest)
        except Exception:
            self.doc.checkout(before[0]);self.items=before[1];raise
        self.saved=self.snapshot();self.unsaved=False;self.name=self.doc.source.name;self.rev+=1
        if before[0]!=self.doc.current:self.base_rev+=1
    def summary(self):
        reader=PdfReader(self.doc.current)
        return {"id":self.id,"name":self.name,"dirty":self.dirty,"undo":bool(self.past),"redo":bool(self.future),"rev":self.rev,"base_rev":self.base_rev,"count":len(reader.pages),"pages":[self.page_meta(p) for p in reader.pages],"unsaved":self.unsaved}
    @staticmethod
    def page_meta(p):
        w,h=float(p.cropbox.width),float(p.cropbox.height)
        if p.rotation%180:w,h=h,w
        return {"w":w,"h":h,"editable":not p.rotation%360 and list(map(float,p.mediabox.lower_left))==[0.,0.]}
    def close(self):self.doc.close()

class LocalBackend:
    """Application service; native shell supplies dialogs, test shell supplies synthetic paths."""
    def __init__(self,folder=None):
        self.root=Path(folder or storage_path());self.root.mkdir(parents=True,exist_ok=True)
        self.assets=self.root/"signatures";self.assets.mkdir(exist_ok=True)
        self.docs={};self.lock=RLock();self.dialog=None;self.last_error=None
        self.fonts=family_paths()
        self.tmp=tempfile.TemporaryDirectory(prefix="pdf-assistant-05-")
        self.config=self.root/"settings.json"
        try:self.cfg=json.loads(self.config.read_text(encoding="utf-8"))
        except (OSError,ValueError):self.cfg={}
        self.lang=self.cfg.get("language","ru")
    def close(self):
        for d in self.docs.values():d.close()
        self.docs.clear();self.tmp.cleanup()
    def state(self):return {"docs":[d.summary() for d in self.docs.values()],"fonts":list(self.fonts),"language":self.lang,"signature_width":self.cfg.get("signature_width",200)}
    def font(self,name=None,bold=False,italic=False):
        if name in self.fonts:
            f=resolve_font(name,bold,italic)
            if not f:raise ValueError("Этот вариант шрифта недоступен.")
            return f
        for n in self.fonts:
            f=resolve_font(n,bold,italic)
            if f:return f
        raise ValueError("Нет подходящего системного TTF-шрифта. Установите Arial или DejaVu Sans.")
    def closest_font(self,run):
        n=run.font.lower()
        order=["Times New Roman","DejaVu Serif","Arial","DejaVu Sans","Calibri"] if "times" in n or "serif" in n else ["Arial","Calibri","DejaVu Sans","Times New Roman","DejaVu Serif"]
        for family in order:
            f=resolve_font(family,run.bold,run.italic)
            if f:return f
        return self.font()
    def open_paths(self,paths):
        paths=[Path(p).resolve() for p in paths]
        if not paths:return {"state":self.state(),"cancelled":True}
        if len(paths)==1:
            for d in self.docs.values():
                if not d.unsaved and d.doc.source==paths[0]:return {"state":self.state(),"active":d.id}
            d=Workspace(paths[0])
        else:
            seed=Path(self.tmp.name)/(uuid4().hex+".pdf")
            engine.merge_pdfs(paths,seed)
            d=Workspace(seed,True,"Объединённый.pdf");d.source_paths=set(paths)
        self.docs[d.id]=d;return {"state":self.state(),"active":d.id}
    def asset_list(self):
        out=[]
        for path in sorted(self.assets.glob("*.png"),key=lambda x:x.name.casefold()):
            try:out.append({"id":path.name,"name":path.stem,"preview":asset_preview(path,200)})
            except (OSError,ValueError):continue
        return out
    def library_asset(self,id):
        p=self.assets/str(id)
        if p.parent!=self.assets or p.suffix.lower()!=".png" or not p.is_file():raise ValueError("Подпись не найдена.")
        return p
    def import_assets(self,paths):
        for path in paths:
            src=Path(path);name="".join(c for c in src.stem if c.isalnum() or c in " _-").strip()[:80] or "Подпись"
            dest=self.assets/(name+".png")
            if dest.exists():dest=self.assets/(name+"-"+uuid4().hex[:6]+".png")
            with Image.open(src) as f:
                if f.format!="PNG":raise ValueError("Выберите PNG.")
                img=f.convert("RGBA");bbox=img.getchannel("A").getbbox()
                if not bbox:raise ValueError("Изображение полностью прозрачное.")
                img.crop(bbox).save(dest)
        return self.asset_list()
    def get(self,p):
        d=self.docs.get(p.get("doc"))
        if not d:raise ValueError("Документ закрыт.")
        return d
    def page(self,d,i):
        reader=PdfReader(d.doc.current)
        if not isinstance(i,int) or not 0<=i<len(reader.pages):raise ValueError("Неверная страница.")
        return reader,reader.pages[i],Workspace.page_meta(reader.pages[i])
    def info(self,d,i,scale=1.5,thumb=False):
        reader,p,meta=self.page(d,i);w,h=meta["w"],meta["h"]
        scale=max(.08,min(3,float(scale),math.sqrt(13_000_000/max(1,w*h))))
        if thumb:scale=min(.5,160/max(w,1),210/max(h,1))
        im=engine.render_page(d.doc.current,i,scale)
        ret={"image":data_image(im),"page":i,"meta":meta,"base_rev":d.base_rev}
        if thumb:return ret
        fields=[];runs=[]
        if meta["editable"]:
            l,b,r,t=map(float,p.cropbox)
            form=engine._form(reader)
            for ref in p.get("/Annots",[]):
                x=engine._resolve(ref)
                if x.get("/Subtype")!="/Widget" or engine._inherit(x,"/FT",form)!="/Tx":continue
                if int(engine._inherit(x,"/Ff",form,0)) & (1|(1<<12)|(1<<13)|(1<<24)|(1<<25)):continue
                x0,y0,x1,y1=map(float,x["/Rect"]);name=engine._full_name(x)
                fields.append({"id":name,"kind":"field","value":str(engine._inherit(x,"/V",form,"")),"align":{0:"left",1:"center",2:"right"}.get(int(engine._inherit(x,"/Q",form,0)),"left"),"box":{"x":min(x0,x1)-l,"y":t-max(y0,y1),"w":abs(x1-x0),"h":abs(y1-y0)}})
            try:
                for run in text_edit.runs(d.doc.current,i):
                    # Prefer AcroForm overlay, never mistake field text for underlying content.
                    rd=asdict(run);rd.update(kind="pdf",id=str(run.index));runs.append(rd)
            except Exception:pass
        ret.update(fields=fields,runs=runs,items=[self.item_info(x) for x in d.items if x.page==i])
        return ret
    def item_info(self,item):
        record=asdict(item)
        record.pop("asset",None);record.pop("original_asset",None);record.pop("font",None)
        if item.kind=="image":record["preview"]=asset_preview(item.asset)
        else:record["family"]=family_for(item.font)
        return record
    def item(self,d,id):
        found=next((x for x in d.items if x.id==id),None)
        if not found:raise ValueError("Объект не найден.")
        return found
    def paths(self,kind,multiple=True,name=""):
        if not self.dialog:raise ValueError("Файловый диалог недоступен.")
        return self.dialog(kind,multiple,name) or []
    def result(self,d,**extra):return {"state":self.state(),"active":d.id,**extra}
    def invoke(self,action,p=None):
        # Strict action allowlist; do not expose arbitrary Python or filesystem methods.
        p=p or {}
        with self.lock:
            try:return {"ok":True,"data":self.dispatch(action,p)}
            except Exception as e:
                self.last_error=str(e);return {"ok":False,"error":str(e)}
    def dispatch(self,a,p):
        if a=="state":return self.state()
        if a=="open":return self.open_paths(self.paths("pdf"))
        if a=="library":return self.asset_list()
        if a=="import_signature":return self.import_assets(self.paths("png"))
        if a=="remove_signature":
            self.library_asset(p["id"]).unlink();return self.asset_list()
        if a=="rename_signature":
            src=self.library_asset(p["id"]);name="".join(c for c in str(p["name"]) if c.isalnum() or c in " _-").strip()[:80]
            if not name:raise ValueError("Введите имя подписи.")
            dst=self.assets/(name+".png")
            if dst!=src:
                if dst.exists():raise ValueError("Такая подпись уже существует.")
                src.rename(dst)
            return self.asset_list()
        if a=="pick_image":
            paths=self.paths("image",False)
            if not paths:return None
            # Copy the chosen image into a session-only folder and return opaque token, not a filepath.
            token=uuid4().hex;dest=Path(self.tmp.name)/(token+".png")
            with Image.open(paths[0]) as im:im.convert("RGBA").save(dest)
            return {"token":token,"preview":asset_preview(dest)}
        if a=="signature_width":
            width=int(p["width"])
            if not 40 <= width <= 500:
                raise ValueError("Invalid signature width")
            self.cfg["signature_width"]=width
            self.config.write_text(json.dumps(self.cfg,ensure_ascii=False),encoding="utf-8")
            return width
        if a=="settings":
            lang=p.get("language","ru")
            if lang not in ("ru","uk","en"):raise ValueError("Unknown language")
            self.lang=lang;self.cfg["language"]=lang;self.config.write_text(json.dumps(self.cfg,ensure_ascii=False),encoding="utf-8");return self.state()
        d=self.get(p)
        if a=="search":
            query=str(p.get("query","")).casefold().strip()
            if not query:return {"page":None}
            pdf=pdfium.PdfDocument(d.doc.current)
            try:
                start=int(p.get("start",0))%len(pdf)
                for off in range(len(pdf)):
                    idx=(start+off)%len(pdf);pg=pdf[idx];tp=pg.get_textpage()
                    try:value=tp.get_text_bounded()
                    finally:tp.close();pg.close()
                    value+="\n"+"\n".join(x.text for x in d.items if x.page==idx and x.kind=="text")
                    if query in value.casefold():return {"page":idx}
                return {"page":None}
            finally:pdf.close()
        if a=="page":return self.info(d,int(p["page"]),p.get("scale",1.5))
        if a=="thumb":return self.info(d,int(p["page"]),thumb=True)
        if a=="items":return [self.item_info(i) for i in d.items if i.page==int(p["page"])]
        if a=="undo" or a=="redo":d.undo(a=="redo");return self.result(d)
        if a=="close":
            if d.dirty and not p.get("discard"):return {"needs_save":True}
            d.close();del self.docs[d.id];return {"state":self.state()}
        if a in ("save","save_as"):
            if not d.dirty and a=="save":return self.result(d)
            dest=None
            if d.unsaved or a=="save_as":
                paths=self.paths("save",False,d.name)
                if not paths:return {"cancelled":True,"state":self.state()}
                dest=Path(paths[0]).resolve()
                if dest.suffix.lower()!=".pdf":dest=dest.with_suffix(".pdf")
                if dest in d.source_paths and d.unsaved:raise ValueError("Выберите новое имя; исходные PDF не перезаписываются.")
                if any(not x.unsaved and x.doc.source==dest for x in self.docs.values() if x is not d):raise ValueError("Этот PDF уже открыт в другой вкладке.")
            d.save(dest);return self.result(d)
        if a=="blank":
            after=int(p["page"])
            d.structural(lambda base,out:engine.insert_blank(base,out,after))
            return self.result(d,focus_page=after+1)
        if a in ("append","merge","insert_pdf"):
            paths=self.paths("pdf")
            if not paths:return self.result(d,cancelled=True)
            if a in ("append","insert_pdf"):
                pos=int(p["position"]) if a=="insert_pdf" else len(PdfReader(d.doc.current).pages)
                d.structural(lambda base,out:engine.merge_pdfs([base,*paths],out,position=pos))
                d.source_paths.update(Path(x).resolve() for x in paths)
                return self.result(d,focus_page=pos)
            # New unsaved tab. Existing document's state is not changed by merging.
            seed=Path(self.tmp.name)/(uuid4().hex+".pdf")
            base=d.doc.current
            if d.items:
                base=Path(self.tmp.name)/(uuid4().hex+".pdf");engine.overlay_drafts(d.doc.current,base,d.items)
            engine.merge_pdfs([base,*paths],seed)
            nd=Workspace(seed,True,"Объединённый.pdf");nd.source_paths=d.source_paths|{Path(x).resolve() for x in paths};self.docs[nd.id]=nd;return self.result(nd)
        if a in ("delete_pages", "extract"):
            count = len(PdfReader(d.doc.current).pages)
            indices = sorted(set(map(int,p["indices"])))
            if not indices:
                return self.result(d)
            order = page_subset(count, indices, a=="extract")
            if a=="delete_pages":
                d.structural(lambda base,out:engine.select_pages(base,out,order))
                return self.result(d)
            # Copy pending overlays without committing them to the source tab.
            with tempfile.TemporaryDirectory(dir=self.tmp.name) as folder:
                base = d.doc.current
                if d.items:
                    base = Path(folder)/"overlay.pdf"
                    engine.overlay_drafts(d.doc.current,base,d.items)
                seed = Path(folder)/"selection.pdf"
                engine.select_pages(base,seed,order)
                name = {"ru":"Страницы","uk":"Сторінки","en":"Pages"}[self.lang]
                nd = Workspace(seed,True,name+".pdf")
            nd.source_paths = d.source_paths | {d.doc.source}
            self.docs[nd.id] = nd
            return self.result(nd)
        if a=="reorder":
            count=len(PdfReader(d.doc.current).pages);order=moved_order(count,int(p["source"]),int(p["target"]),set(map(int,p.get("selected",[]))))
            if order!=list(range(count)):d.structural(lambda base,out:engine.select_pages(base,out,order))
            return self.result(d)
        if a=="flatten":
            d.structural(engine.flatten_text_forms);return self.result(d)
        i=int(p.get("page",0));reader,page,meta=self.page(d,i)
        if not meta["editable"]:raise ValueError("На повёрнутых страницах редактирование пока не поддерживается.")
        w,h=meta["w"],meta["h"]
        if a=="field":
            name=str(p["name"]);value=str(p["value"])
            # Ensure field is on this page and actually editable.
            fields=self.info(d,i,.15)["fields"]
            current=next((f for f in fields if f["id"]==name),None)
            if not current:raise ValueError("Поле не найдено.")
            if value!=current["value"]:d.pdf_change(lambda src,out:engine.fill_text_fields(src,out,{name:value},self.font()))
            return self.result(d)
        if a=="pdf_text":
            rid=int(p["id"]);run=next((r for r in text_edit.runs(d.doc.current,i) if r.index==rid),None)
            if not run:raise ValueError("Текст изменился. Выберите его заново.")
            value=str(p["value"]);fmt=p.get("format",{})
            if value==run.value and not fmt:return self.result(d)
            chosen=fmt.get("family")
            font=self.font(chosen,bool(fmt.get("bold",run.bold)),bool(fmt.get("italic",run.italic))) if chosen and chosen!="PDF" else None
            if font is None and (fmt.get("bold",run.bold)!=run.bold or fmt.get("italic",run.italic)!=run.italic):
                font=self.font(None,bool(fmt.get("bold")),bool(fmt.get("italic")))
            def do(src,out):
                kw=dict(size=fmt.get("size",run.size),color=fmt.get("color",run.color),underline=bool(fmt.get("underline",False)),alignment=fmt.get("align","left"))
                try:text_edit.replace_run(src,out,i,run,value,font,**kw)
                except (ValueError,RuntimeError) as e:
                    # For a subset font, retry with a real installed Unicode font. No bypass of output verification.
                    if font or not any(k in str(e).lower() for k in ("encod","font")):raise
                    out.unlink(missing_ok=True)
                    text_edit.replace_run(src,out,i,run,value,self.closest_font(run),**kw)
            d.pdf_change(do);return self.result(d)
        if a=="place_image":
            src=self.library_asset(p["asset"]) if p.get("asset") else Path(self.tmp.name)/(str(p["token"])+".png")
            if not p.get("asset") and (src.parent!=Path(self.tmp.name) or not src.is_file()):raise ValueError("Изображение не найдено.")
            dest=Path(d.doc.temp.name)/(uuid4().hex+".png")
            with Image.open(src) as im:
                im=im.convert("RGBA");bbox=im.getchannel("A").getbbox()
                if not bbox:raise ValueError("Пустое изображение.")
                im=im.crop(bbox);im.save(dest);wh=im.size
            item=Item.image(i,float(p["x"]),float(p["y"]),dest,wh,w,h,self.cfg.get("signature_width",200) if p.get("asset") else None);d.replace_item(item);return self.result(d,selected=item.id,item=self.item_info(item))
        if a=="place_text":
            value=str(p["value"])
            if not value.strip():return self.result(d)
            fmt=p.get("format",{});size=max(5,min(144,float(fmt.get("size",12))))
            bold,italic=bool(fmt.get("bold")),bool(fmt.get("italic"));font=self.font(fmt.get("family"),bold,italic)
            item=Item.label(i,float(p["x"]),float(p["y"]),value,font,size,w,h,fmt.get("color","#202124"))
            item=replace(item,bold=bold,italic=italic,underline=bool(fmt.get("underline")),align=fmt.get("align","left"))
            d.replace_item(item);return self.result(d,selected=item.id,item=self.item_info(item))
        item=self.item(d,p.get("id",""))
        if item.page!=i:raise ValueError("Объект находится на другой странице.")
        if a=="move":item=item.moved(float(p["dx"]),float(p["dy"]),w,h)
        elif a=="resize":item=item.resized(str(p["corner"]),float(p["x"]),float(p["y"]),w,h)
        elif a=="rotate":item=transform(item,d.doc.temp.name,w,h,int(p["rotation"]))
        elif a=="tint":item=transform(item,d.doc.temp.name,w,h,tint=str(p["color"]))
        elif a=="delete_item":d.delete_items(item.id);return self.result(d)
        elif a=="edit_item":
            if item.kind!="text":raise ValueError("Не текстовый объект.")
            fmt=p.get("format",{});value=str(p["value"])
            if not value.strip():d.delete_items(item.id);return self.result(d)
            bold,italic=bool(fmt.get("bold",item.bold)),bool(fmt.get("italic",item.italic))
            family=fmt.get("family",family_for(item.font))
            font=self.font(family,bold,italic) if any(k in fmt for k in ("family","bold","italic")) else item.font
            item=replace(item,font=font,bold=bold,italic=italic,underline=bool(fmt.get("underline",item.underline)),align=fmt.get("align",item.align),size=max(5,min(144,float(fmt.get("size",item.size)))),color=fmt.get("color",item.color)).retext(value,w,h)
        else:raise ValueError("Unknown action")
        d.replace_item(item);return self.result(d,selected=item.id,item=self.item_info(item))
