"""Experimental, offline AcroForm-preserving PDF engine.

PDFium provides rendering and Unicode text objects. pypdf handles document
structure, namespacing and attaching appearance streams.
Do not use as a production editor before validating the output independently.
"""
from __future__ import annotations

import ctypes as C
import io
import os
import tempfile
from pathlib import Path
from typing import Iterable, Mapping

import pypdfium2 as pdfium
from pypdfium2 import raw as raw
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject, DecodedStreamObject, DictionaryObject, NameObject,
    RectangleObject, TextStringObject, NumberObject, BooleanObject,
)
from PIL import Image

N = NameObject


def _resolve(x):
    return x.get_object() if hasattr(x, "get_object") else x


def _ancestors(widget):
    seen = set()
    obj = widget
    while obj is not None:
        key = id(obj)
        if key in seen:
            raise ValueError("Cycle in AcroForm field tree")
        seen.add(key)
        yield obj
        obj = _resolve(obj.get("/Parent"))


def _inherit(widget, key, form=None, default=None):
    for obj in _ancestors(widget):
        if key in obj:
            return _resolve(obj[key])
    return _resolve(form.get(key, default)) if form is not None else default


def _full_name(widget):
    return ".".join(str(obj["/T"]) for obj in reversed(list(_ancestors(widget))) if "/T" in obj)


def _owner(widget):
    for obj in _ancestors(widget):
        if "/T" in obj:
            return obj
    raise ValueError("Unnamed widget is not supported")


def _widgets(document):
    for page in document.pages:
        for ref in page.get("/Annots", []):
            obj = _resolve(ref)
            if obj.get("/Subtype") == "/Widget":
                yield page, obj


def _form(document):
    root = document.root_object
    return _resolve(root.get("/AcroForm"))


def _require_unsigned(document):
    form = _form(document)
    if form is not None and form.get("/XFA"):
        raise ValueError("XFA forms are not supported by this PoC")
    if document.root_object.get("/Perms"):
        raise ValueError("PDF contains document permissions or a certification signature")
    for field in (document.get_fields() or {}).values():
        if field.get("/FT") == "/Sig" and field.get("/V"):
            raise ValueError("Cryptographically signed PDF: refuse to modify")


def _clone(src):
    reader = PdfReader(src)
    if reader.is_encrypted:
        raise ValueError("Encrypted PDFs are not supported in this PoC")
    _require_unsigned(reader)
    writer = PdfWriter()
    writer.clone_document_from_reader(reader)
    return writer


def _write(writer, dest, sources=()):
    """Atomic replacement of a NEW output path; input files cannot be overwritten."""
    dest = Path(dest).resolve()
    for src in sources:
        if isinstance(src, (str, Path)) and Path(src).resolve() == dest:
            raise ValueError("PoC deliberately refuses to overwrite an input file")
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, filename = tempfile.mkstemp(suffix=".pdf", dir=dest.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            writer.write(stream)
            stream.flush()
            os.fsync(stream.fileno())
        # Reopen before replacing the output.
        check = PdfReader(filename, strict=False)
        if len(check.pages) == 0:
            raise ValueError("Refusing to save a zero-page PDF")
        os.replace(filename, dest)
    finally:
        if os.path.exists(filename):
            os.unlink(filename)
    return dest


def inspect_fields(src):
    reader = PdfReader(src)
    form = _form(reader)
    return [
        {
            "name": _full_name(w),
            "type": str(_inherit(w, "/FT", form, "")),
            "alignment": int(_inherit(w, "/Q", form, 0)),
            "rect": [float(x) for x in w["/Rect"]],
            "value": str(_inherit(w, "/V", form, "")),
        }
        for _, w in _widgets(reader)
    ]


def _wide(s: str):
    data = s.encode("utf-16-le") + b"\x00\x00"
    return (C.c_ushort * (len(data) // 2)).from_buffer_copy(data)


def _bounds(obj):
    values = [C.c_float() for _ in range(4)]
    if not raw.FPDFPageObj_GetBounds(obj, *(C.byref(v) for v in values)):
        raise RuntimeError("PDFium cannot get text bounds")
    return tuple(v.value for v in values)


def _appearance_document(specs, font_path):
    """Creates one transparent vector-content page per updated field.

    All use a TrueType CID font. Actual glyph bounds determine fit/alignment.
    No rasterization and no regeneration through PDFium's form-filling fallback.
    """
    doc = pdfium.PdfDocument.new()
    data = Path(font_path).read_bytes()
    buf = (C.c_ubyte * len(data)).from_buffer_copy(data)
    font = raw.FPDFText_LoadFont(doc, buf, len(data), raw.FPDF_FONT_TRUETYPE, True)
    if not font:
        doc.close()
        raise RuntimeError("Unable to load supplied TrueType font")
    try:
        for value, width, height, align, size in specs:
            page = doc.new_page(width, height)
            obj = None
            try:
                if value:
                    for _ in range(3):
                        obj = raw.FPDFPageObj_CreateTextObj(doc, font, size)
                        if not obj:
                            raise RuntimeError("Cannot create text object")
                        if not raw.FPDFText_SetText(obj, _wide(value)):
                            raise ValueError("Cannot encode text in selected font")
                        x0, y0, x1, y1 = _bounds(obj)
                        w, h = x1 - x0, y1 - y0
                        if w <= 0 or h <= 0:
                            raise ValueError("Text has no measurable glyph bounds")
                        factor = min(1.0, max(0.1, width - 2) / w, max(0.1, height - 2) / h)
                        if factor >= .999:
                            break
                        raw.FPDFPageObj_Destroy(obj)
                        obj = None
                        size *= factor * .999
                    if not obj:
                        raise ValueError("Text did not fit field")
                    if align == 1:
                        x = (width - w) / 2 - x0
                    elif align == 2:
                        x = width - 1 - w - x0
                    else:
                        x = 1 - x0
                    y = (height - h) / 2 - y0
                    raw.FPDFPageObj_Transform(obj, 1, 0, 0, 1, x, y)
                    raw.FPDFPage_InsertObject(page, obj)
                    obj = None  # PDFium owns it now
                    if not raw.FPDFPage_GenerateContent(page):
                        raise RuntimeError("PDFium failed to generate text content")
            finally:
                if obj:
                    raw.FPDFPageObj_Destroy(obj)
                page.close()
        stream = io.BytesIO()
        doc.save(stream)
        stream.seek(0)
        return PdfReader(stream)
    finally:
        raw.FPDFFont_Close(font)
        doc.close()


def _set_default_font(form, writer, font_ref):
    dr = _resolve(form.get("/DR"))
    if dr is None:
        dr = DictionaryObject()
        form[N("/DR")] = dr
    fonts = _resolve(dr.get("/Font"))
    if fonts is None:
        fonts = DictionaryObject()
        dr[N("/Font")] = fonts
    # Avoid colliding with existing fonts.
    index = 0
    while N(f"/PocUnicode{index}") in fonts:
        index += 1
    key = N(f"/PocUnicode{index}")
    fonts[key] = font_ref
    if "/DA" not in form:
        form[N("/DA")] = TextStringObject(f"{key} 0 Tf 0 g")
    return key


def fill_text_fields(src, output, values: Mapping[str, str], font_path):
    """Fill existing single-line text fields, preserving per-field /Q.

    Intentionally narrow: only explicit named /Tx fields; rejects multiline,
    comb, rich text and password fields instead of silently corrupting them.
    """
    writer = _clone(src)
    form = _form(writer)
    if form is None:
        raise ValueError("No AcroForm")
    found = set()
    jobs = []
    specs = []
    for _, widget in _widgets(writer):
        name = _full_name(widget)
        if name not in values:
            continue
        found.add(name)
        if _inherit(widget, "/FT", form) != "/Tx":
            raise ValueError(f"{name}: not a text field")
        flags = int(_inherit(widget, "/Ff", form, 0))
        unsupported = (1 << 12) | (1 << 13) | (1 << 24) | (1 << 25)
        if flags & unsupported or "\n" in values[name] or "\r" in values[name]:
            raise ValueError(f"{name}: unsupported text field mode")
        if flags & 1:
            raise ValueError(f"{name}: read-only field")
        value = values[name]
        maxlen = _inherit(widget, "/MaxLen", form)
        if maxlen and len(value) > int(maxlen):
            raise ValueError(f"{name}: exceeds maximum length")
        x0, y0, x1, y1 = map(float, widget["/Rect"])
        width, height = abs(x1-x0), abs(y1-y0)
        if width <= 2 or height <= 2:
            raise ValueError(f"{name}: invalid rectangle")
        align = int(_inherit(widget, "/Q", form, 0))
        # Prefer legible size for wider fields; shrink to measured bounds.
        size = min(14.0, height * .8)
        specs.append((value, width, height, align, size))
        jobs.append((widget, value, width, height))
    missing = set(values) - found
    if missing:
        raise ValueError(f"Unknown fields: {sorted(missing)}")
    if not jobs:
        raise ValueError("No fields selected")
    appearances = _appearance_document(specs, font_path)
    default_font = None
    for page in appearances.pages:
        fdict = _resolve(page["/Resources"].get("/Font"))
        if fdict:
            default_font = next(iter(fdict.values())).clone(writer)
            break
    font_key = _set_default_font(form, writer, default_font) if default_font else None
    for i, (widget, value, width, height) in enumerate(jobs):
        src_page = appearances.pages[i]
        owner = _owner(widget)
        # Rendered appearance and logical field value must agree.
        owner[N("/V")] = TextStringObject(value)
        if widget is not owner and "/V" in widget:
            widget[N("/V")] = TextStringObject(value)
        if font_key is not None:
            owner[N("/DA")] = TextStringObject(f"{font_key} 0 Tf 0 g")
        content = src_page.get_contents()
        ap = DecodedStreamObject()
        ap.set_data(b"/Tx BMC\n" + (content.get_data() if content is not None else b"") + b"\nEMC\n")
        ap.update({
            N("/Type"): N("/XObject"), N("/Subtype"): N("/Form"),
            N("/FormType"): NumberObject(1),
            N("/BBox"): RectangleObject([0, 0, width, height]),
            N("/Resources"): src_page["/Resources"].clone(writer),
        })
        widget[N("/AP")] = DictionaryObject({N("/N"): writer._add_object(ap)})
    form[N("/NeedAppearances")] = BooleanObject(False)
    dest = _write(writer, output, [src])
    check = PdfReader(dest)
    canonical = check.get_fields() or {}
    widgets = list(_widgets(check))
    for name, value in values.items():
        if name not in canonical or str(canonical[name].get("/V", "")) != value:
            raise RuntimeError(f"Canonical field verification failed: {name}")
        for _, widget in widgets:
            if _full_name(widget) == name:
                if str(_inherit(widget, "/V", _form(check), "")) != value or not widget.get("/AP"):
                    raise RuntimeError(f"Widget verification failed: {name}")
    return dest


def merge_pdfs(sources: Iterable, output, *, position=None):
    """Merge full PDFs, separating each source's field names."""
    sources = list(sources)
    if not sources:
        raise ValueError("No input PDFs")
    writer = PdfWriter()
    expected = {}
    count = 0
    for num, source in enumerate(sources, 1):
        reader = PdfReader(source)
        if reader.is_encrypted:
            raise ValueError("Encrypted PDF not supported")
        _require_unsigned(reader)
        prefix = f"document_{num}"
        if reader.get_fields():
            old = reader.get_fields()
            for name, field in old.items():
                if field.get("/FT") is not None:
                    expected[f"{prefix}.{name}"] = str(field.get("/V", ""))
            reader.add_form_topname(prefix)
        count += len(reader.pages)
        if num == 1 or position is None:
            writer.append(reader, import_outline=True)
        else:
            if not 0 <= position <= len(writer.pages):
                raise ValueError("Invalid insertion position")
            writer.merge(position, reader, import_outline=True)
            position += len(reader.pages)
    form = _form(writer)
    if form is not None:
        form[N("/NeedAppearances")] = BooleanObject(False)
    dest = _write(writer, output, sources)
    result = PdfReader(dest)
    if len(result.pages) != count:
        raise RuntimeError("Merged page count is wrong")
    fields = result.get_fields() or {}
    for name, value in expected.items():
        if name not in fields or str(fields[name].get("/V", "")) != value:
            raise RuntimeError(f"Merged form integrity check failed: {name}")
    return dest


def overlay_image(src, output, page_index, png, rect):
    """Overlay an RGBA PNG via reportlab, retaining existing PDF form widgets."""
    from reportlab.pdfgen import canvas
    from reportlab.lib.utils import ImageReader
    writer = _clone(src)
    page = writer.pages[page_index]
    # Restrict to zero rotation and origin for explicitly defined PDF coordinates.
    if page.rotation % 360 or list(map(float, page.mediabox.lower_left)) != [0.0, 0.0]:
        raise ValueError("Rotated/nonzero-origin pages not supported by overlay PoC")
    x, y, width, height = map(float, rect)
    if width <= 0 or height <= 0:
        raise ValueError("Invalid image rectangle")
    im = Image.open(png).convert("RGBA")
    stream = io.BytesIO()
    cv = canvas.Canvas(stream, pagesize=(float(page.mediabox.width), float(page.mediabox.height)))
    cv.drawImage(ImageReader(im), x, y, width=width, height=height, mask="auto",
                 preserveAspectRatio=True, anchor="c")
    cv.showPage()
    cv.save()
    stream.seek(0)
    page.merge_page(PdfReader(stream).pages[0])
    return _write(writer, output, [src])


def _map_bbox(appearance, rect):
    from itertools import product
    a, b, c, d, e, f = map(float, appearance.get("/Matrix", [1, 0, 0, 1, 0, 0]))
    x0, y0, x1, y1 = map(float, appearance["/BBox"])
    corners = [(a*x+c*y+e, b*x+d*y+f) for x,y in product((x0,x1),(y0,y1))]
    left, right = min(x for x,y in corners), max(x for x,y in corners)
    bottom, top = min(y for x,y in corners), max(y for x,y in corners)
    rx0, rx1 = sorted((float(rect[0]), float(rect[2])))
    ry0, ry1 = sorted((float(rect[1]), float(rect[3])))
    if right <= left or top <= bottom:
        raise ValueError("Invalid appearance bounding box")
    sx, sy = (rx1-rx0)/(right-left), (ry1-ry0)/(top-bottom)
    return sx, sy, rx0-sx*left, ry0-sy*bottom


def flatten_text_forms(src, output):
    """Paint existing normal text appearance streams; never regenerate them."""
    writer = _clone(src)
    form = _form(writer)
    if form is None:
        raise ValueError("No AcroForm")
    for page in writer.pages:
        commands = []
        resources = page.get("/Resources")
        if resources is None:
            resources = DictionaryObject()
            page[N("/Resources")] = resources
        resources = _resolve(resources)
        xobjs = _resolve(resources.get("/XObject"))
        if xobjs is None:
            xobjs = DictionaryObject()
            resources[N("/XObject")] = xobjs
        kept = ArrayObject()
        for idx, ref in enumerate(page.get("/Annots", [])):
            widget = _resolve(ref)
            if widget.get("/Subtype") != "/Widget":
                kept.append(ref)
                continue
            if _inherit(widget, "/FT", form) != "/Tx":
                raise ValueError("Flatten PoC supports text widgets only")
            flags = int(widget.get("/F", 0))
            if flags & (1 | 2 | 32):
                continue
            normal_ref = _resolve(widget.get("/AP", {})).get("/N")
            normal = _resolve(normal_ref)
            if normal is None or not hasattr(normal, "get_data"):
                raise ValueError("Missing or unsupported appearance")
            # Refuse to flatten a filled field with an empty appearance.
            if _inherit(widget, "/V", form, "") and not normal.get_data():
                raise ValueError("Filled field has empty appearance")
            sx, sy, dx, dy = _map_bbox(normal, widget["/Rect"])
            name = N(f"/PocFlatten{idx}")
            while name in xobjs:
                name = N(str(name) + "_")
            xobjs[name] = normal_ref
            commands.append(f"q {sx:.9f} 0 0 {sy:.9f} {dx:.9f} {dy:.9f} cm {name} Do Q")
        if commands:
            # Wrap existing content to isolate transformations and append appearances.
            old = page.get_contents()
            combined = DecodedStreamObject()
            combined.set_data(b"q\n" + (old.get_data() if old is not None else b"") + b"\nQ\n" +
                              "\n".join(commands).encode("ascii") + b"\n")
            page[N("/Contents")] = writer._add_object(combined)
        page[N("/Annots")] = kept
    writer.root_object.pop(N("/AcroForm"), None)
    dest = _write(writer, output, [src])
    result = PdfReader(dest)
    if list(_widgets(result)) or result.get_fields():
        raise RuntimeError("Flatten left interactive fields")
    return dest


def select_pages(src, output, indices):
    """Keep/reorder unique zero-based pages and retain their AcroForm widgets."""
    reader = PdfReader(src)
    if reader.is_encrypted:
        raise ValueError("Encrypted PDF not supported")
    _require_unsigned(reader)
    indices = list(indices)
    if not indices or len(set(indices)) != len(indices):
        raise ValueError("Select at least one unique page")
    if any(i < 0 or i >= len(reader.pages) for i in indices):
        raise IndexError("Invalid page index")
    expected = {}
    for i in indices:
        for ref in reader.pages[i].get("/Annots", []):
            widget = _resolve(ref)
            if widget.get("/Subtype") == "/Widget":
                expected[_full_name(widget)] = str(_inherit(widget, "/V", _form(reader), ""))
    writer = PdfWriter()
    writer.append(reader, pages=indices, import_outline=True)
    dest = _write(writer, output, [src])
    check = PdfReader(dest)
    fields = check.get_fields() or {}
    actual = {_full_name(w): str(_inherit(w, "/V", _form(check), "")) for _,w in _widgets(check)}
    if len(check.pages) != len(indices) or actual != expected:
        raise RuntimeError("Retained page/widget verification failed")
    for name,value in expected.items():
        if name not in fields or str(fields[name].get("/V", "")) != value:
            raise RuntimeError(f"Retained canonical field verification failed: {name}")
    return dest


def delete_pages(src, output, indices):
    reader = PdfReader(src)
    indices = set(indices)
    if any(i < 0 or i >= len(reader.pages) for i in indices):
        raise IndexError("Invalid page index")
    return select_pages(src, output, [i for i in range(len(reader.pages)) if i not in indices])


def overlay_text(src, output, page_index, value, font_path, x, y, size=12, color="#000000"):
    """Add independent Unicode text (PDF coordinates; baseline in points)."""
    from hashlib import sha256
    from reportlab.pdfgen import canvas
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.colors import HexColor
    writer = _clone(src)
    page = writer.pages[page_index]
    if page.rotation % 360 or list(map(float, page.mediabox.lower_left)) != [0.0, 0.0]:
        raise ValueError("Rotated/nonzero-origin pages not supported by overlay PoC")
    if size <= 0 or not value or "\n" in value or "\r" in value:
        raise ValueError("Provide positive size and single-line text")
    font = "PocOverlay" + sha256(Path(font_path).read_bytes()).hexdigest()[:12]
    pdfmetrics.registerFont(TTFont(font, str(font_path)))
    stream = io.BytesIO()
    cv = canvas.Canvas(stream, pagesize=(float(page.mediabox.width), float(page.mediabox.height)))
    cv.setFont(font, size)
    cv.setFillColor(HexColor(color))
    cv.drawString(x, y, value)
    cv.showPage()
    cv.save()
    stream.seek(0)
    page.merge_page(PdfReader(stream).pages[0])
    return _write(writer, output, [src])


def render_page(src, index, scale=1.5):
    """Render one PDF page with its interactive field appearances via PDFium."""
    doc = pdfium.PdfDocument(src)
    try:
        # No JavaScript platform is registered by the PoC for AcroForms.
        doc.init_forms(raw.FPDF_FORMFILLINFO(version=2, xfa_disabled=True))
        page = doc[index]
        try:
            bitmap = page.render(scale=scale)
            try:
                return bitmap.to_pil().copy()
            finally:
                bitmap.close()
        finally:
            page.close()
    finally:
        doc.close()


def overlay_drafts(src, output, items):
    """Write all staged objects in one PDF transaction, preserving form widgets.

    Item coordinates are relative to the visible crop box, top-left.
    The original PDF is never modified. The shared writer is discarded on error.
    """
    from hashlib import sha256
    from reportlab.pdfgen import canvas
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.colors import HexColor
    from reportlab.lib.utils import ImageReader
    writer = _clone(src)
    grouped = {}
    for item in items:
        if not 0 <= item.page < len(writer.pages):
            raise ValueError("Invalid overlay page")
        grouped.setdefault(item.page, []).append(item)
    for index, objects in grouped.items():
        page=writer.pages[index]
        # Matches the supported geometry of the original engine.
        if page.rotation % 360 or list(map(float,page.mediabox.lower_left)) != [0.,0.]:
            raise ValueError("Rotated/nonzero-origin pages not supported by overlays")
        l,b,r,t=map(float,page.cropbox)
        stream=io.BytesIO()
        cv=canvas.Canvas(stream,pagesize=(float(page.mediabox.width),float(page.mediabox.height)))
        for item in objects:
            rect=item.box
            x,y=l+rect.x,t-rect.y
            if rect.w<=0 or rect.h<=0:raise ValueError("Invalid overlay dimensions")
            if item.kind=="image":
                with Image.open(item.asset) as im:
                    cv.drawImage(ImageReader(im.convert("RGBA")),x,y-rect.h,width=rect.w,height=rect.h,mask="auto")
            elif item.kind=="text":
                if not item.text or "\n" in item.text or "\r" in item.text or item.size<=0:
                    raise ValueError("Invalid text object")
                f="PocOverlay"+sha256(Path(item.font).read_bytes()).hexdigest()[:12]
                if f not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont(f,item.font))
                cv.setFont(f,item.size);cv.setFillColor(HexColor(item.color))
                cv.drawString(x,y-item.size,item.text)
                if getattr(item,"underline",False):
                    cv.setStrokeColor(HexColor(item.color));cv.setLineWidth(max(.4,item.size*.06))
                    cv.line(x,y-item.size*1.12,x+pdfmetrics.stringWidth(item.text,f,item.size),y-item.size*1.12)
            else:raise ValueError("Unsupported overlay object")
        cv.showPage();cv.save();stream.seek(0)
        page.merge_page(PdfReader(stream).pages[0])
    return _write(writer,output,[src])

def insert_blank(src, output, after):
    writer = _clone(src)
    if not 0 <= after < len(writer.pages):
        raise ValueError("Invalid page")
    ref = writer.pages[after]
    w, h = float(ref.cropbox.width), float(ref.cropbox.height)
    if ref.rotation % 180:
        w, h = h, w
    writer.insert_blank_page(width=w, height=h, index=after+1)
    return _write(writer, output, [src])
