"""Navigate the native simulation from spawn to key and exit (AI disabled).
The offline A* planner only chooses ordinary input commands. Each accepted
move, use, lift tick, key pickup and exit is executed and checked in TrueType.
The planner may alter initial monster HP solely for an isolated navigation test.
"""
from pathlib import Path
import sys,json,math,heapq,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from wad import load
from things import sector_at,pickups
from doors import topology as door_topology
from floors import topology as floor_topology
import freetype
m=load(ROOT/'assets/freedoom-e1m1.wad');doors,di,actions,_=door_topology(m);floors,fi,fu,fw=floor_topology(m)
s=json.loads((ROOT/'dist/state-schema.json').read_text());fields=s['state_fields'];initial=s['initial'];st=initial[:]
ei=fields.index('enemy0');st[fields.index('assist')]=1;
face=freetype.Face(str(ROOT/'dist/doom-state.ttf'));face.set_pixel_sizes(128,128);flags=freetype.FT_LOAD_NO_AUTOHINT|freetype.FT_LOAD_PEDANTIC
history=[];t0=time.monotonic()
def tick(f=0,side=0,turn=0,use=0,fire=0):
 global st
 face.set_var_design_coords((*st[:3],f,side,turn,use,fire,*st[4:]));face.load_char(chr(0xe300),flags)
 st=[y for _,y in face.glyph.outline.points][:len(st)];history.append([f,side,turn,use,fire])
 return st
def cross(a,b,c,d):return a*d-b*c
walls={};R=16;STEP=12
for l in m.lines:
 r,u=m.line_sectors(l)
 if r==u and not(l.flags&1):continue
 (ax,ay),(bx,by)=m.vertices[l.a],m.vertices[l.b];dx,dy=bx-ax,by-ay;n2=dx*dx+dy*dy
 if not n2:continue
 for ix in range((min(ax,bx)-R)//64,(max(ax,bx)+R)//64+1):
  for iy in range((min(ay,by)-R)//64,(max(ay,by)+R)//64+1):walls.setdefault((ix,iy),[]).append((ax,ay,dx,dy,n2,r,u,l.flags))
def heights(snapshot):
 fl=[x.floor for x in m.sectors];ce=[x.ceiling for x in m.sectors]
 for j,d in enumerate(doors):ce[d.sector]+=min(d.delta,abs(snapshot[fields.index('door'+str(j))]))
 for j,d in enumerate(floors):fl[d.sector]-=min(d.delta,abs(snapshot[fields.index('floor'+str(j))]))
 return fl,ce
def can(p,q,heights):
 x,y=q;fl,ce=heights
 for ax,ay,dx,dy,n2,r,u,flags in walls.get((x//64,y//64),[]):
  a,b=x-ax,y-ay;dot=a*dx+b*dy
  if dot<=0:near=a*a+b*b<=R*R
  elif dot>=n2:near=(a-dx)**2+(b-dy)**2<=R*R
  else:near=abs(cross(a,b,dx,dy))<=math.isqrt(R*R*n2)
  if not near:continue
  if r is None or u is None or flags&1:return False
  if min(ce[r],ce[u])-max(fl[r],fl[u])<56:return False
  old=cross(dx,dy,p[0]-ax,p[1]-ay);new=cross(dx,dy,a,b)
  if fl[r]-fl[u]>24 and old>=0 and new<old:return False
  if fl[u]-fl[r]>24 and old<=0 and new>old:return False
 return True
# Offline targeting: just choose a legal aim command; damage is computed
# exclusively by native state. Independent ray geometry checks visibility.
monsters=s['enemy_count'];ix=fields.index('ex0');iy=fields.index('ey0');bul=fields.index('bullets');health=fields.index('health')
def visible(x,y,tx,ty,heights):
 fl,ce=heights;eye=fl[sector_at(m,x,y)]+41;targetz=fl[sector_at(m,tx,ty)]+36;vx,vy=tx-x,ty-y
 seen=set()
 for cx in range(min(x,tx)//64,max(x,tx)//64+1):
  for cy in range(min(y,ty)//64,max(y,ty)//64+1):
   for a in walls.get((cx,cy),[]):
    if a in seen:continue
    seen.add(a);ax,ay,dx,dy,n2,r,u,flags=a
    den=cross(vx,vy,dx,dy);num=cross(ax-x,ay-y,dx,dy);un=cross(ax-x,ay-y,vx,vy)
    if den<0:den,num,un=-den,-num,-un
    if 0<num<den and 0<=un<=den:
     z=eye+(targetz-eye)*num/den
     if r is not None and u is not None and max(fl[r],fl[u])<z<min(ce[r],ce[u]):continue
     return False
 return True
def threat(maxdist=530):
 x,y=st[:2];h=heights(st);ts=[]
 for i in range(monsters):
  if st[ei+i]<=0:continue
  tx,ty=st[ix+i],st[iy+i];d=math.dist((x,y),(tx,ty))
  if d<=maxdist and visible(x,y,tx,ty,h):ts.append((d,i))
 return min(ts)[1] if ts else None
def turn0():
 while st[2]!=0 and st[health]>0:
  d=((0-st[2]+128)%256)-128
  tick(turn=(1 if d>0 else -1)*(1 if abs(d)>=4 else 2))
def fight(maxdist=530):
 killed=0;beg=sum(st[ei:ei+monsters]);n=0
 while n<400 and st[health]>0 and st[bul]>0:
  i=threat(maxdist)
  if i is None:break
  x,y=st[:2];tx,ty=st[ix+i],st[iy+i];a=round(math.atan2(ty-y,tx-x)*256/math.tau)%256;d=((a-st[2]+128)%256)-128
  if abs(d)>2:tick(turn=(1 if d>0 else -1)*(1 if abs(d)>=4 else 2))
  else:tick(fire=1)
  n+=1
  if n%80==0:print('fight ticks',n,'health',st[health],'ammo',st[bul],flush=True)
 if n:print('fight',n,'ticks, damage',beg-sum(st[ei:ei+monsters]),'HP',st[health],'ammo',st[bul],flush=True)
 if st[health]<=0:raise RuntimeError(('died',st[:3],len(history)))
 turn0()
 if st[health]<=0:raise RuntimeError(('died turning',st[:3],len(history)))
def path_to(goal,target,limit=120000):
 p=tuple(st[:2]);height=heights(st);q=[(math.dist(p,target),0,p)];d={p:0};prev={p:None};found=None
 while q:
  _,g,u=heapq.heappop(q)
  if g!=d[u]:continue
  if goal(u):found=u;break
  if len(d)>limit:break
  for dx,dy in [(STEP,0),(-STEP,0),(0,STEP),(0,-STEP)]:
   v=(u[0]+dx,u[1]+dy)
   if v in d and d[v]<=g+STEP:continue
   if not can(u,v,height):continue
   if sector_at(m,*v)==98:continue # avoid an optional timed lift on the route
   d[v]=g+STEP;prev[v]=u;heapq.heappush(q,(g+STEP+math.dist(v,target),g+STEP,v))
 if found is None:
  print('reached sectors',sorted({sector_at(m,*z) for z in d}), 'closest',min(d,key=lambda z:math.dist(z,target)),flush=True)
  raise RuntimeError(('no route',p,target,len(d),sector_at(m,*p)))
 out=[];u=found
 while prev[u] is not None:out.append(u);u=prev[u]
 return out[::-1]
def travel(goal,target):
 assert st[2]==0
 for attempt in range(60):
  fight();path=path_to(goal,target)
  for k,(x,y) in enumerate(path):
   if k%8==0 and st[bul]>0 and threat(360) is not None:
    fight();break
   dx,dy=x-st[0],y-st[1];tick(dx//12,dy//12)
   if st[:2]!=[x,y]:break
  if goal(tuple(st[:2])):return
 raise RuntimeError(('native path blocked',st[:4],target))
def near(point,r=18,sec=None):
 return lambda p:math.dist(p,point)<=r and (sec is None or sector_at(m,*p)==sec)
def mid(i):
 l=m.lines[i];a,b=m.vertices[l.a],m.vertices[l.b]
 return ((a[0]+b[0])/2,(a[1]+b[1])/2)
def approach(i):
 l=m.lines[i];(ax,ay),(bx,by)=m.vertices[l.a],m.vertices[l.b];cx,cy=mid(i);dx,dy=bx-ax,by-ay
 # Front side, gives a line-of-sight ray facing its midpoint.
 target=(cx+dy/math.hypot(dx,dy)*36,cy-dx/math.hypot(dx,dy)*36)
 goal=lambda p:math.dist(p,(cx,cy))<=54 and math.dist(p,(cx,cy))>=20 and cross(dx,dy,p[0]-ax,p[1]-ay)<0
 travel(goal,target)
def face_and_use(i):
 cx,cy=mid(i);angle=round(math.atan2(cy-st[1],cx-st[0])*256/math.tau)%256
 k=min(range(-26,27),key=lambda n:abs(((n*5-angle+128)%256)-128))
 for _ in range(abs(k)):tick(turn=1 if k>0 else -1)
 tick(use=1)
 for _ in range(abs(k)):tick(turn=-1 if k>0 else 1)
 assert st[2]==0
def door(a,b):
 target=next(j for i,sec,j,_ in actions if i==a);index=fields.index('door'+str(target))
 approach(a);face_and_use(a)
 assert st[index]>0,('door did not open',a,st[:4],st[index])
 while st[index]<min(doors[target].delta,70):tick()
 # Cross the opposite boundary as soon as the gap fits. Select the room
 # beyond the opposite sidedef, using its front direction as an anchor.
 l=m.lines[b];r,_=m.line_sectors(l);p,q=m.vertices[l.a],m.vertices[l.b];cx,cy=mid(b);dx,dy=q[0]-p[0],q[1]-p[1];n=math.hypot(dx,dy);dest=(cx+dy/n*40,cy-dx/n*40)
 travel(near(dest,26),dest)
 print('Door',a,'->',b,'position',st[:3],len(history),flush=True)
print('start',st[:3],flush=True)
door(599,602)
# The central lift can be used from neighboring sector 57.
approach(620);face_and_use(620);i=fields.index('floor2');assert st[i]>0
while st[i]<128:tick()
travel(lambda p:sector_at(m,*p)==103 and math.dist(p,(1340,-444))<100,(1340,-444))
print('boarded lift',st[:3],st[i],flush=True)
fight(420)
for _ in range(155):
 if st[i]==0:break
 tick()
assert st[i]==0 and sector_at(m,*st[:2])==103
# Lower the authentic row of pillars blocking the northern passage.
approach(753);face_and_use(753)
for j in (0,3,4):assert st[fields.index("floor"+str(j))]>0,(j,st[:3],st[-5:])
fight(420)
for _ in range(140):tick()
print("lowered pillar gate",[st[fields.index('floor'+str(j))] for j in range(s['floor_count'])],flush=True)
travel(near((1680,-880),18,128),(1680,-880))
print("AMMO BOX",st[bul],st[health],flush=True)
travel(near((2192,160),18,134),(2192,160))
print("MEDKIT",st[health],flush=True)
# Route to the next door requires the raised platform.
door(698,345)
key=next(t for t in pickups(m) if t.type==5)
travel(near((key.x,key.y),18,key.sector),(key.x,key.y));assert st[4]&1
print('BLUE KEY',st[:3],len(history),flush=True)
door(203,201)
door(391,389)
approach(407);face_and_use(407);assert st[6]==1,('exit not triggered',st[:3])
print('EXIT REACHED',st[:3],len(history),'native ticks',time.monotonic()-t0,'seconds')
(ROOT/'tests'/'combat-route-replay.json').write_text(json.dumps({'enemy_disabled':False,'assist':True,'commands':history,'end_state':st},separators=(',',':')))
