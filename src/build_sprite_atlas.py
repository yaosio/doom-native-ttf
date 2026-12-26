"""Compile selected licensed Freedoom sprites into transparent CVT texels."""
from pathlib import Path
from PIL import Image
from io import BytesIO
import json,zipfile,struct
ROOT=Path(__file__).resolve().parents[1]
# Doom-format thing IDs; only chosen asset frames, not original commercial art.
SPRITES={5:'bkeya0',2014:'bon1a0',2015:'bon2a0',2008:'shela0',2012:'media0',2011:'stima0',2007:'clipa0',2005:'csawa0',2018:'arm1a0',2049:'sboxa0',2048:'ammoa0',2047:'cella0',2010:'rocka0',2023:'pstra0',
 3004:'possa1',9:'sposa1',3001:'trooa1',3002:'sarga1',2035:'bar1a0',47:'smita0',54:'tre2a0',43:'tre1a0',2028:'colua0',48:'eleca0',60:'gor4a0',18:'possl0',19:'sposl0',20:'trool0',21:'sargl0',15:'playn0',10:'playw0',12:'playw0',24:'pol5a0'}
def build():
 art=json.loads((ROOT/'assets/atlas.json').read_text());pal=bytes(c for rgb in art['palette'] for c in rgb);pimg=Image.new('P',(1,1));pimg.putpalette(pal);meta={};data=[]
 with zipfile.ZipFile(ROOT/'assets/freedoom-sprites-source.zip') as z:
  for name in sorted(set(SPRITES.values())|{'pisga0','pisgb0','pisfa0','possf1','sposf1','troof1','sargf1','bal1a0','bal1b0'}):
   im=Image.open(BytesIO(z.read('sprites/'+name+'.png'))).convert('RGBA');w,h=im.size
   resized=im.resize((32,32),Image.Resampling.NEAREST);colors=resized.convert('RGB').quantize(palette=pimg,dither=Image.Dither.NONE)
   meta[name]=[len(data),w,h];data.extend(v if a>=128 else 256 for v,a in zip(colors.tobytes(),resized.getchannel('A').tobytes()))
 (ROOT/'assets/sprite-atlas.bin').write_bytes(struct.pack('<'+'H'*len(data),*data));(ROOT/'assets/sprite-atlas.json').write_text(json.dumps({'sprites':meta,'types':SPRITES},separators=(',',':')))
 print(len(meta),'sprites',len(data),'texels')
if __name__=='__main__':build()
