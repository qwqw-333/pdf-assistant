"""Small, explicit family list, using installed fonts; no network or font downloads."""
from pathlib import Path
import os
import platform

def family_paths():
    win=Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"
    linux=Path("/usr/share/fonts/truetype/dejavu")
    choices={
      "Arial": (win,["arial.ttf","arialbd.ttf","ariali.ttf","arialbi.ttf"]),
      "Times New Roman":(win,["times.ttf","timesbd.ttf","timesi.ttf","timesbi.ttf"]),
      "Calibri":(win,["calibri.ttf","calibrib.ttf","calibrii.ttf","calibriz.ttf"]),
      "DejaVu Sans":(linux,["DejaVuSans.ttf","DejaVuSans-Bold.ttf","DejaVuSans-Oblique.ttf","DejaVuSans-BoldOblique.ttf"]),
      "DejaVu Serif":(linux,["DejaVuSerif.ttf","DejaVuSerif-Bold.ttf","DejaVuSerif-Italic.ttf","DejaVuSerif-BoldItalic.ttf"]),
    }
    if platform.system()=="Darwin":
        mac=Path("/System/Library/Fonts/Supplemental")
        choices.update({"Arial":(mac,["Arial.ttf","Arial Bold.ttf","Arial Italic.ttf","Arial Bold Italic.ttf"]),"Times New Roman":(mac,["Times New Roman.ttf","Times New Roman Bold.ttf","Times New Roman Italic.ttf","Times New Roman Bold Italic.ttf"])})
    return {name:tuple(str(root/f) for f in files) for name,(root,files) in choices.items() if (root/files[0]).exists()}

def family_for(path):
    for name,paths in family_paths().items():
        if str(path).lower() in [p.lower() for p in paths]:return name
    return Path(path).stem if path else ""

def resolve_font(name,bold=False,italic=False):
    paths=family_paths().get(name)
    if not paths:return None
    p=paths[int(bold)+2*int(italic)]
    return p if Path(p).exists() else None
