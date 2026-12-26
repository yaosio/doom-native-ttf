"""Verify analog stick levels, native monster pursuit/collision, and effect glyphs."""
import sys,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
import freetype
from wad import load
from things import enemies
s=json.loads((ROOT/'dist/state-schema.json').read_text());fields=s['state_fields'];m=load(ROOT/'assets/freedoom-e1m1.wad');e=enemies(m)[0];initial=s['initial'];flags=freetype.FT_LOAD_NO_AUTOHINT|freetype.FT_LOAD_PEDANTIC
f=freetype.Face(str(ROOT/'dist/doom-state.ttf'));f.set_pixel_sizes(128,128)
def tick(st,fw=0,side=0,turn=0,fire=0):
 f.set_var_design_coords((*st[:3],fw,side,turn,0,fire,*st[4:]));f.load_char(chr(0xe300),flags);return [y for _,y in f.glyph.outline.points][:len(st)]
speeds=[tick(initial,fw=i)[0]-initial[0] for i in (2,4,8,12,16)]
assert speeds==sorted(speeds) and speeds[0]<speeds[-1]==12
print('Analog speeds',speeds)
st=initial[:];st[:3]=[e.x-80,e.y,0];ex=fields.index('ex0');ey=fields.index('ey0');alert=fields.index('alert0');orig=st[:]
for _ in range(20):st=tick(st)
assert st[alert] and math.dist(st[:2],(st[ex],st[ey]))<math.dist(orig[:2],(orig[ex],orig[ey]))
print('Native enemy pursued player',orig[ex],orig[ey],'->',st[ex],st[ey])
for _ in range(5):st=tick(st,fw=1)
assert math.dist(st[:2],(st[ex],st[ey]))>=32
print('Native actor collision prevents walking through live enemy')
v=freetype.Face(str(ROOT/'dist/doom-view.ttf'));v.set_pixel_sizes(16,16)
def pix(tile,base):
 p=initial[:];p[fields.index('flash')]=4;p[fields.index('hurt')]=5
 axis=(*p[:3],*p[7:7+s['doors']],*p[fields.index('pickup0'):fields.index('pickup0')+s['pickup_blocks']],p[fields.index('flash')],p[fields.index('hurt')],*p[fields.index('enemy0'):fields.index('enemy_sound')])
 v.set_var_design_coords(axis);out=[0]*(128*96)
 for j in range(128//tile):
  v.load_char(chr(base+j),flags);q=[y for _,y in v.glyph.outline.points]
  assert min(q)>=0 and max(q)<256
  for y in range(96):out[y*128+j*tile:y*128+(j+1)*tile]=q[y*tile:(y+1)*tile]
 return out
assert pix(8,0xe310)==pix(4,0xe380)==pix(2,0xe3c0)
print('All 12,288 effect pixels identical in three native glyph widths')
