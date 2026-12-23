"""Non-destructive signature transforms; rotate and tint from a private original."""
from dataclasses import replace
from pathlib import Path
from uuid import uuid4
from PIL import Image,ImageChops,ImageOps
from drafts import Box

def transform(item,folder,pw,ph,rotation=0,tint=None):
    if item.kind!="image":raise ValueError("Not an image")
    new_rotation=(item.image_rotation+rotation)%360
    new_tint=item.image_tint if tint is None else tint
    if new_rotation==item.image_rotation and new_tint==item.image_tint:return item
    original=item.original_asset or item.asset
    with Image.open(original) as f:im=f.convert("RGBA")
    if new_rotation:im=im.rotate(-new_rotation,expand=True)
    if new_tint:
        alpha=im.getchannel("A")
        # For a fully opaque scan, keep dark ink and treat white paper as background.
        if alpha.getextrema()==(255,255):alpha=ImageOps.invert(im.convert("L"))
        im=Image.new("RGBA",im.size,new_tint);im.putalpha(alpha)
    dest=Path(folder)/(uuid4().hex+".png");im.save(dest)
    b=item.box
    if rotation%180:b=Box(b.x+(b.w-b.h)/2,b.y+(b.h-b.w)/2,b.h,b.w).fit(pw,ph)
    return replace(item,asset=str(dest),box=b,original_asset=original,image_tint=new_tint,image_rotation=new_rotation)
