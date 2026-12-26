"""Actual map pickup coordinates and transparent sprite removal."""
import sys,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
import freetype
from things import pickups
from wad import load
m=load(ROOT/'assets/freedoom-e1m1.wad');items=pickups(m)
s=json.loads((ROOT/'dist/state-schema.json').read_text());f0=s['initial'];flags=freetype.FT_LOAD_NO_AUTOHINT|freetype.FT_LOAD_PEDANTIC
f=freetype.Face(str(ROOT/'dist/doom-state.ttf'));f.set_pixel_sizes(128,128)
def tick(st):
 f.set_var_design_coords((*st[:3],0,0,0,0,0,*st[4:]))
 f.load_char(chr(0xe300),flags);return [y for _,y in f.glyph.outline.points][:len(st)]
for i,t in enumerate(items):
 st=f0[:];st[:2]=[t.x,t.y];ei=s['state_fields'].index('enemy0');st[ei:ei+s['enemy_count']]=[0]*s['enemy_count'];st[s['state_fields'].index('health')]=50
 p=tick(st);q=tick(p);mask=1<<(i%12);j=s['state_fields'].index('pickup0')+i//12
 assert p[j]&mask and all(a==b for k,(a,b) in enumerate(zip(p,q)) if s["state_fields"][k]!="tick"),(i,t,p,q)
print(len(items),'pickup coordinates correctly collect exactly once')
v=freetype.Face(str(ROOT/'dist/doom-view.ttf'));v.set_pixel_sizes(16,16)
def render(x,y,a,mask):
 v.set_var_design_coords((x,y,a,*([0]*s['doors']),*mask,0,0,*s["initial"][s["state_fields"].index("enemy0"):s["state_fields"].index("enemy_sound")]))
 p=[]
 for i in range(16):
  v.load_char(chr(0xe310+i),flags);p.extend(q[1] for q in v.glyph.outline.points)
 return p
k,t=next((i,t) for i,t in enumerate(items) if t.type==5)
mask=[0]*s['pickup_blocks'];before=render(2152,576,240,mask);mask[k//12]=1<<(k%12)
after=render(2152,576,240,mask);d=sum(x!=y for x,y in zip(before,after))
assert d>0;print('Blue key disappearance changed',d,'native pixels')
