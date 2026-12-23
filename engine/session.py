"""Workspace-only document editing, atomic file saves, undo and redo."""
from __future__ import annotations
import hashlib
import os
import shutil
import tempfile
from pathlib import Path
from pypdf import PdfReader

def fingerprint(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):
            h.update(block)
    return h.hexdigest()

class ExternalChange(RuntimeError): pass

class Document:
    def __init__(self, source):
        self.source=Path(source).resolve()
        reader=PdfReader(self.source)
        if reader.is_encrypted:
            raise ValueError("Encrypted documents are not supported in this preview")
        if not len(reader.pages): raise ValueError("PDF has no pages")
        self.temp=tempfile.TemporaryDirectory(prefix="pdf-assistant-")
        self.initial=Path(self.temp.name)/"original.pdf"
        shutil.copyfile(self.source,self.initial)
        self.disk_hash=fingerprint(self.initial)
        # Avoid opening a mixed snapshot if another program was writing concurrently.
        if fingerprint(self.source)!=self.disk_hash:
            self.temp.cleanup()
            raise ExternalChange("The source changed while it was being opened")
        self.versions=[self.initial]
        self.index=0
        self.saved=self.initial
        self.seq=0
    @property
    def current(self): return self.versions[self.index]
    @property
    def dirty(self): return self.current!=self.saved
    def output(self):
        self.seq+=1
        return Path(self.temp.name)/f"edit-{self.seq:05}.pdf"
    def commit(self,path):
        path=Path(path)
        if not path.is_file() or path.parent!=Path(self.temp.name):
            raise ValueError("Invalid working copy")
        if not len(PdfReader(path).pages): raise ValueError("Empty result")
        self.versions=self.versions[:self.index+1]+[path]
        self.index+=1
    def undo(self):
        if self.index>0: self.index-=1; return True
        return False
    def redo(self):
        if self.index<len(self.versions)-1: self.index+=1; return True
        return False
    def checkout(self,path):
        """Restore a view-history revision even after branching another edit."""
        path=Path(path)
        if path.parent!=Path(self.temp.name) or not path.is_file():
            raise ValueError("Invalid working copy revision")
        if path not in self.versions:self.versions.append(path)
        self.index=self.versions.index(path)
        return path
    def save(self,destination=None):
        target=Path(destination).resolve() if destination else self.source
        if target==self.source and (not target.exists() or fingerprint(target)!=self.disk_hash):
            raise ExternalChange("The original PDF was modified outside the application. Save a new copy.")
        target.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(prefix=".pdf-assistant-",suffix=".pdf",dir=target.parent)
        try:
            with os.fdopen(fd,'wb') as out, open(self.current,'rb') as src:
                shutil.copyfileobj(src,out);out.flush();os.fsync(out.fileno())
            if not len(PdfReader(tmp).pages): raise ValueError("Invalid outgoing PDF")
            # Recheck the source immediately before replacing it.
            if target==self.source and fingerprint(target)!=self.disk_hash:
                raise ExternalChange("The original PDF changed during saving.")
            os.replace(tmp,target)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)
        self.source=target
        self.disk_hash=fingerprint(target)
        self.saved=self.current
        return target
    def close(self):
        self.temp.cleanup()
