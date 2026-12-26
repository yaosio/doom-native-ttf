"""Native 3D occlusion, visible attack states, dodgeable moving fireballs."""
import sys,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
import freetype
from things import enemies,sector_at
from wad import load
m=load(ROOT/'assets/freedoom-e1m1.wad');objects=enemies(m);s=json.loads((ROOT/'dist/state-schema.json').read_text());fields=s['state_fields'];f=freetype.Face(str(ROOT/'dist/doom-state.ttf'));f.set_pixel_sizes(128,128);flags=freetype.FT_LOAD_NO_AUTOHINT|freetype.FT_LOAD_PEDANTIC
h=fields.index('health');pidx=fields.index('projectile0')
def tick(st,side=0):
 f.set_var_design_coords((*st[:3],0,side,0,0,0,*st[4:]));f.load_char(chr(0xe300),flags);return [y for _,y in f.glyph.outline.points][:len(st)]
def start(i,x,y,a=0,ex=None,ey=None):
 st=s['initial'][:];st[:3]=[x,y,a];j=fields.index('enemy0');st[j:j+len(objects)]=[0]*len(objects);st[j+i]=150;st[fields.index('tick')]=19
 if ex is not None:
  st[fields.index('ex'+str(i))]=ex;st[fields.index('ey'+str(i))]=ey;st[fields.index('es'+str(i))]=sector_at(m,ex,ey)
 return st
# Actual trench geometry. The old horizontal-only attack lowered health to 94.
i=next(j for j,t in enumerate(objects) if t.type==3004)
st=start(i,1278,-362,0,1246,-426)
assert m.sectors[sector_at(m,*st[:2])].floor==136 and m.sectors[sector_at(m,1246,-426)].floor==0
p=tick(st);assert p[h]==100 and p[fields.index('attack'+str(i))]==0
print('Trench floor-height occlusion now correctly blocks attack')
# Demon attacks no longer act as invisible remote hitscan.
i=next(j for j,t in enumerate(objects) if t.type==3002);t=objects[i];p=tick(start(i,t.x-80,t.y))
assert p[h]==100
print('Demon cannot damage at range')
# Actual imp launches a projectile; standing still is hit, strafing dodges.
found=False
for i,t in enumerate(objects):
 if t.type!=3001:continue
 for dx,dy,a in [(-96,0,0),(96,0,128),(0,-96,64),(0,96,192),(-64,0,0),(64,0,128)]:
  if sector_at(m,t.x+dx,t.y+dy)!=t.sector:continue
  st=start(i,t.x+dx,t.y+dy,a);q=tick(st)
  if q[pidx]<=0:continue
  assert q[h]==100 and q[fields.index('attack'+str(i))]>0
  launched=q[:]
  for _ in range(10):q=tick(q)
  dodge=tick(st)
  for _ in range(10):dodge=tick(dodge,side=1)
  assert q[h]<100 and dodge[h]==100,(q[h],dodge[h])
  found=True
  break
 if found:break
assert found
print('Imp fireball launches visibly; direct path hits, sidestep avoids damage',q[h],dodge[h])
# Native pixels change when firing sprite and real projectile exist.
v=freetype.Face(str(ROOT/'dist/doom-view.ttf'));v.set_pixel_sizes(16,16)
def pic(st):
 axis=(*st[:3],*st[7:7+s['doors']],*st[fields.index('pickup0'):fields.index('pickup0')+s['pickup_blocks']],st[fields.index('flash')],st[fields.index('hurt')],*st[fields.index('enemy0'):fields.index('enemy_sound')]);v.set_var_design_coords(axis);out=[]
 for j in range(16):
  v.load_char(chr(0xe310+j),flags);p=[y for _,y in v.glyph.outline.points];assert min(p)>=0 and max(p)<256;out.extend(p)
 return out
normal=pic(st);attacking=pic(launched);assert normal!=attacking
p=launched[:];p[pidx]=0;assert pic(p)!=attacking
print('Attack animation and fireball both alter actual native pixels')
