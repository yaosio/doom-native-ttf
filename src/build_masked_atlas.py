"""Preserve alpha on actual masked (two-sided middle) wall textures."""
from pathlib import Path
import zipfile,json,struct
from io import BytesIO
from PIL import Image
from wad import load
from build_art_atlas import parse
ROOT=Path(__file__).resolve().parents[1]
m=load(ROOT/'assets/freedoom-e1m1.wad')
names={m.sides[i][4] for l in m.lines if l.right!=65535 and l.left!=65535 for i in (l.right,l.left)}-{'-'}
art=json.loads((ROOT/'assets/atlas.json').read_text());pal=bytes(c for rgb in art['palette'] for c in rgb);pimg=Image.new('P',(1,1));pimg.putpalette(pal);meta={};data=[]
with zipfile.ZipFile(ROOT/'assets/freedoom-art-source.zip') as z:
 cfg=parse(z.read('lumps/textures/textures.cfg').decode())
 for name in sorted(names):
  if name not in cfg:continue
  w,h,patches=cfg[name];im=Image.new('RGBA',(w,h),(0,0,0,0))
  for patch,x,y in patches:
   path='patches/'+patch+'.png'
   if path in z.namelist():im.alpha_composite(Image.open(BytesIO(z.read(path))).convert('RGBA'),(x,y))
  resized=im.resize((32,32),Image.Resampling.NEAREST);idx=resized.convert('RGB').quantize(palette=pimg,dither=Image.Dither.NONE)
  meta[name]=[len(data),w,h];data.extend(v if a>=128 else 256 for v,a in zip(idx.tobytes(),resized.getchannel('A').tobytes()))
(ROOT/'assets/masked-atlas.bin').write_bytes(struct.pack('<'+'H'*len(data),*data));(ROOT/'assets/masked-atlas.json').write_text(json.dumps(meta,separators=(',',':')))
print('Masked texture alpha:',len(meta),'tiles,',sum(v==256 for v in data),'transparent texels')
