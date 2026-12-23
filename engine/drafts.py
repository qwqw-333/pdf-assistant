"""Page-space objects and reversible edits, independent of Tk and display scaling.

All coordinates are in PDF points relative to the visible crop box's top-left.
The selection/zoom state is deliberately not stored in the PDF.
"""
from dataclasses import dataclass, replace
from math import hypot
from uuid import uuid4
from pathlib import Path
from functools import lru_cache

from PIL import ImageFont


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    w: float
    h: float

    def contains(self, x, y, pad=0):
        return self.x-pad <= x <= self.x+self.w+pad and self.y-pad <= y <= self.y+self.h+pad

    def fit(self, pw, ph):
        scale=min(1., pw/self.w, ph/self.h)
        w,h=self.w*scale,self.h*scale
        return Box(max(0.,min(self.x,pw-w)),max(0.,min(self.y,ph-h)),w,h)

    def move(self, dx, dy, pw, ph):
        return replace(self,x=self.x+dx,y=self.y+dy).fit(pw,ph)

    def handles(self):
        return {"nw":(self.x,self.y),"ne":(self.x+self.w,self.y),
                "sw":(self.x,self.y+self.h),"se":(self.x+self.w,self.y+self.h)}

    def resize(self, corner, px, py, pw, ph, minimum=8., maximum=20.):
        """Project the mouse onto the original diagonal, fixing opposite corner."""
        sx=-1 if corner[1]=='w' else 1
        sy=-1 if corner[0]=='n' else 1
        ax=self.x+self.w if sx<0 else self.x
        ay=self.y+self.h if sy<0 else self.y
        vx,vy=sx*self.w,sy*self.h
        ratio=((px-ax)*vx+(py-ay)*vy)/(vx*vx+vy*vy)
        maxw=ax if sx<0 else pw-ax
        maxh=ay if sy<0 else ph-ay
        limit=max(0.001,min(maxw/self.w,maxh/self.h,maximum))
        floor=min(limit,max(minimum/self.w,minimum/self.h))
        # Extremely wide signatures remain resizable without a minimum-height jump.
        floor=min(floor,1.)
        s=max(floor,min(ratio,limit))
        w,h=self.w*s,self.h*s
        return Box(ax-w if sx<0 else ax,ay-h if sy<0 else ay,w,h)


@lru_cache(maxsize=256)
def metric_font(path, size):
    return ImageFont.truetype(path,size)


def text_size(text, font, size):
    # Oversample measurements to prevent zoom-dependent geometry.
    f=metric_font(str(font),max(1,round(size*8)))
    return max(size*.55,f.getlength(text)/8), size*1.35


@dataclass(frozen=True)
class Item:
    id: str
    page: int
    kind: str
    box: Box
    asset: str = ""
    text: str = ""
    font: str = ""
    size: float = 12.
    color: str = "#20252e"
    bold: bool = False
    italic: bool = False
    underline: bool = False
    align: str = "left"
    original_asset: str = ""
    image_rotation: int = 0
    image_tint: str = ""

    @staticmethod
    def image(page, x,y, asset, image_wh, pw,ph, width=None):
        iw,ih=image_wh
        w=min(width,pw) if width else min(120.,pw*.28)
        h=w*ih/iw
        box=Box(x-w/2,y-h/2,w,h).fit(pw,ph)
        return Item(uuid4().hex,page,"image",box,asset=str(asset),original_asset=str(asset))

    @staticmethod
    def label(page,x,y,value,font,size,pw,ph,color="#20252e"):
        w,h=text_size(value,font,size)
        box=Box(x,y,w,h).fit(pw,ph)
        return Item(uuid4().hex,page,"text",box,text=value,font=str(font),size=size*box.h/h,color=color)

    def moved(self,dx,dy,pw,ph):
        return replace(self,box=self.box.move(dx,dy,pw,ph))

    def resized(self,corner,x,y,pw,ph):
        minimum=5 if self.kind=="image" else max(3,self.box.h*5/self.size)
        max_scale=20 if self.kind=="image" else 144/self.size
        b=self.box.resize(corner,x,y,pw,ph,minimum,max_scale)
        return replace(self,box=b,size=self.size*b.h/self.box.h if self.kind=="text" else self.size)

    def retext(self,text,pw,ph):
        w,h=text_size(text,self.font,self.size)
        x=self.box.x if self.align=="left" else self.box.x+(self.box.w-w)/2 if self.align=="center" else self.box.x+self.box.w-w
        b=Box(x,self.box.y,w,h).fit(pw,ph)
        return replace(self,text=text,box=b,size=self.size*b.h/h)

    def recolor(self,color):
        return replace(self,color=color)


class Drafts:
    """Immutable snapshots make each mouse gesture one undoable edit."""
    def __init__(self):
        self.items=()
        self.past=[]
        self.future=[]

    def get(self,id):
        return next((i for i in self.items if i.id==id),None)

    def on_page(self,page):
        return tuple(i for i in self.items if i.page==page)

    def set(self,items):
        items=tuple(items)
        if items==self.items:return False
        self.past.append(self.items);self.items=items;self.future.clear()
        if len(self.past)>100:self.past.pop(0)
        return True

    def put(self,item):
        if self.get(item.id):
            return self.set(item if i.id==item.id else i for i in self.items)
        return self.set((*self.items,item))

    def remove(self,id):
        return self.set(i for i in self.items if i.id!=id)

    def undo(self):
        if not self.past:return False
        self.future.append(self.items);self.items=self.past.pop();return True

    def redo(self):
        if not self.future:return False
        self.past.append(self.items);self.items=self.future.pop();return True

    def clear(self):
        self.items=();self.past.clear();self.future.clear()
