"""Compose Freedoom's explicitly selected art assets into a native CVT atlas.

The archive contains only licensed graphics and texture config, never music or
sound. Atlas entries are real pixel palette indices, not prerecorded frames.
The font uses them during native per-pixel texture sampling.
"""
from pathlib import Path
from PIL import Image
from hashlib import sha1
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json,sys,subprocess,zipfile
from wad import load
ROOT=Path(__file__).resolve().parents[1]
def parse(data):
 textures={}; cur=None; active=True; stack=[]
 for line in data.splitlines():
  l=line.split(';',1)[0].strip()
  if not l:continue
  if l.startswith('#ifdef '):
   stack.append(active);active=active and l.split()[1]=='DOOM1_VERSIONS';continue
  if l.startswith('#else'):active=stack[-1] and not active;continue
  if l.startswith('#endif'):active=stack.pop();continue
  if not active:continue
  a=l.split()
  if a[0]=='*':
   if cur:cur[2].append((a[1].lower(),int(a[2]),int(a[3])))
  elif len(a)==3:
   cur=(int(a[1]),int(a[2]),[]);textures[a[0]]=cur
 return textures
def selected(m,cfg):
 titles=sorted({t for side in m.sides for t in side[2:5] if t!='-'}|{'STONE'})
 flats=sorted({s.floor_tex for s in m.sectors}|{s.ceiling_tex for s in m.sectors})
 paths=['lumps/textures/textures.cfg','lumps/playpal/playpal-base.lmp']
 for name in titles:
  if name in cfg:paths.extend('patches/'+p+'.png' for p,_,_ in cfg[name][2])
 paths.extend('flats/'+p.lower()+'.png' for p in flats)
 return titles,flats,sorted(set(paths))
def download(m,archive,treefile):
 tree=json.loads(Path(treefile).read_text());files={x['path']:x for x in tree['tree'] if x['type']=='blob'}
 cfg=(ROOT/'assets'/'textures.cfg').read_text();titles,flats,wanted=selected(m,parse(cfg))
 wanted=[p for p in wanted if p in files]
 def fetch(p):
  b=subprocess.check_output(['curl','-Lsf','--retry','1','--max-time','25','https://raw.githubusercontent.com/freedoom/freedoom/master/'+p])
  sha=sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
  if sha!=files[p]['sha']:raise ValueError((p,sha,files[p]['sha']))
  return p,b
 items={}
 with ThreadPoolExecutor(max_workers=8) as ex:
  for i,(p,b) in enumerate(ex.map(fetch,wanted)):
   items[p]=b
   if i%20==0:print('art downloads',i+1,'/',len(wanted),flush=True)
 with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
  for p,b in items.items():z.writestr(p,b)
  z.writestr('SOURCE.json',json.dumps({p:files[p]['sha'] for p in items},indent=2))
  z.write(ROOT/'assets'/'FREEDOOM-COPYING.md','COPYING.md')
 print('Selected licensed art archive:',archive,len(items),'files')
def build(m,archive):
 atlas=bytearray();meta={}
 with zipfile.ZipFile(archive) as z:
  cfg=parse(z.read('lumps/textures/textures.cfg').decode())
  titles,flats,_=selected(m,cfg);pal=z.read('lumps/playpal/playpal-base.lmp')
  assert len(pal)==768
  pimg=Image.new('P',(1,1));pimg.putpalette(pal)
  def tile(key,image,ow,oh):
   im=image.convert('RGB').resize((32,32),Image.Resampling.NEAREST).quantize(palette=pimg,dither=Image.Dither.NONE)
   meta[key]=[len(atlas),ow,oh];atlas.extend(im.tobytes())
  for name in titles:
   if name not in cfg:continue
   w,h,patches=cfg[name];im=Image.new('RGBA',(w,h),(35,35,35,255))
   for patch,x,y in patches:
    path='patches/'+patch+'.png'
    if path in z.namelist():im.alpha_composite(Image.open(BytesIO(z.read(path))).convert('RGBA'),(x,y))
   tile(name,im,w,h)
  for name in flats:
   path='flats/'+name.lower()+'.png'
   if path in z.namelist():tile('FLAT:'+name,Image.open(BytesIO(z.read(path))),64,64)
 # Shaded palette lookup, indexed by brightness level and texel index;
 # nearest actual Freedoom palette entries to darkened colors.
 colors=[tuple(pal[i:i+3]) for i in range(0,768,3)];shade_base=len(atlas)
 for shade in range(8):
  scale=.26+.74*shade/7
  for rgb in colors:
   target=tuple(c*scale for c in rgb)
   atlas.append(min(range(256),key=lambda i:sum((c-d)**2 for c,d in zip(colors[i],target))))
 (ROOT/'assets'/'atlas.bin').write_bytes(atlas)
 (ROOT/'assets'/'atlas.json').write_text(json.dumps({'tile':32,'textures':meta,'shade_base':shade_base,'palette':colors},separators=(',',':')))
 print('Atlas:',len(meta),'tiles;',len(atlas),'bytes, including native shading lookup.')
if __name__=='__main__':
 m=load(ROOT/'assets'/'freedoom-e1m1.wad');archive=ROOT/'assets'/'freedoom-art-source.zip'
 if len(sys.argv)>1:download(m,archive,sys.argv[1])
 build(m,archive)
