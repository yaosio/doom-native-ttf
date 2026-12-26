"""Native pistol, cooldown, damage, retaliation, line-of-sight and sprite state."""
import sys,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
import freetype
from things import enemies,sector_at,things
from wad import load
m=load(ROOT/'assets/freedoom-e1m1.wad');monsters=enemies(m)
s=json.loads((ROOT/'dist/state-schema.json').read_text());fields=s['state_fields'];flags=freetype.FT_LOAD_NO_AUTOHINT|freetype.FT_LOAD_PEDANTIC
f=freetype.Face(str(ROOT/'dist/doom-state.ttf'));f.set_pixel_sizes(128,128)
def tick(st,fire=0):
 f.set_var_design_coords((*st[:3],0,0,0,0,fire,*st[4:]));f.load_char(chr(0xe300),flags)
 return [y for _,y in f.glyph.outline.points][:len(st)]
e=monsters[0];st=s['initial'][:]
st[:3]=[e.x-80,e.y,0];j=fields.index('enemy0');b=fields.index('bullets');h=fields.index('health');fl=fields.index('flash')
q=tick(st,1);assert q[j]==st[j]-15 and q[b]==49 and q[fl]==4
z=tick(q,1);assert z[j]==q[j] and z[b]==q[b]
for _ in range(19):z=tick(z,1)
assert z[j]<q[j] and z[h]<100 and z[b]<q[b]
print('Native hit, ammo, flash, cooldown and retaliation:',q[j],z[j],z[h],z[b])
def cross(x,y,u,v):return x*v-y*u
def blocked(x,y,tx,ty):
 eye=m.sectors[sector_at(m,x,y)].floor+41
 for l in m.lines:
  r,u=m.line_sectors(l)
  if r==u:continue
  if r is not None and u is not None:
   a,c=m.sectors[r],m.sectors[u]
   if max(a.floor,c.floor)<eye<min(a.ceiling,c.ceiling):continue
  ax,ay=m.vertices[l.a];bx,by=m.vertices[l.b];dx,dy=bx-ax,by-ay;vx,vy=tx-x,ty-y
  den=cross(vx,vy,dx,dy);num=cross(ax-x,ay-y,dx,dy);un=cross(ax-x,ay-y,vx,vy)
  if den<0:den,num,un=-den,-num,-un
  if 0<num<den and 0<=un<=den:return True
 return False
# Independent line geometry identifies a blocked target along a legal camera ray.
found=False
for obj in things(m):
 if obj.type in (1,2,3,4,11):continue
 for t in monsters:
  x,y=obj.x,obj.y;dx,dy=t.x-x,t.y-y
  if not 64<math.hypot(dx,dy)<1000:continue
  a=round(math.atan2(dy,dx)*256/math.tau)%256;c=round(64*math.cos(a*math.tau/256));si=round(64*math.sin(a*math.tau/256))
  candidates=[]
  for i,u in enumerate(monsters):
   vx,vy=u.x-x,u.y-y;forward=(vx*c+vy*si)/64;side=(vy*c-vx*si)/64
   if 0<forward<1400 and abs(side)<=18:candidates.append((forward,i,u))
  if not candidates:continue
  _,i,target=min(candidates)
  if not blocked(x,y,target.x,target.y):continue
  st=s['initial'][:];st[:3]=[x,y,a];p=tick(st,1)
  if p[b]==49 and p[fields.index("enemy0"):fields.index("enemy0")+len(monsters)]==st[fields.index("enemy0"):fields.index("enemy0")+len(monsters)]:
   print('Independent solid-wall shot obstruction verified',x,y,a,'target',i);found=True;break
 if found:break
assert found
# A flash and a dead enemy change actual native-rendered pixels.
v=freetype.Face(str(ROOT/'dist/doom-view.ttf'));v.set_pixel_sizes(16,16)
def view(flash,hurt,dead=False):
 st=s['initial'][:];st[:3]=[e.x-80,e.y,0]
 if dead:st[fields.index('enemy0')]=0
 v.set_var_design_coords((*st[:3],*st[7:7+s['doors']],*st[fields.index('pickup0'):fields.index('pickup0')+s['pickup_blocks']],flash,hurt,*st[fields.index('enemy0'):fields.index('assist')]))
 out=[]
 for i in range(16):
  v.load_char(chr(0xe310+i),flags);out.extend(y for _,y in v.glyph.outline.points)
 assert 0<=min(out)<=max(out)<256;return out
p=view(0,0);q=view(4,0);r=view(0,0,True);hurt=view(0,5)
assert p!=q and p!=r and p!=hurt
print('Native flash, corpse and hurt changed',sum(a!=b for a,b in zip(p,q)),sum(a!=b for a,b in zip(p,r)),sum(a!=b for a,b in zip(p,hurt)),'pixels')
