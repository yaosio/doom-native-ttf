"""Native Doom gameplay state kernel with moving doors and use actions.

A TrueType state glyph receives movement, use, key and door axes; native bytecode turns the
player, resolves X/Y movement using finite-radius line collision, and writes
the updated state into glyph outline points. The application only copies
input and output; no collision/movement happens in a JavaScript engine.
"""
from pathlib import Path
import math,sys
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import newTable
from fontTools.ttLib.tables.ttProgram import Program
from wad import load
from doors import topology
from things import pickups,enemies
from floors import topology as floor_topology
import json
def op(s):return [s+'[ ]']
def push(*v):return ['NPUSHW[ ]' if len(v)>8 else 'PUSHW[ ]',*map(str,v)]
def imm(v):
 if -32768<=v<=32767:return push(v)
 hi,lo=divmod(v,256)
 return imm(hi)+push(16384)+op('MUL')+push(lo)+op('ADD')
def rd(i):return push(i)+op('RS')
def wr(i):return push(i)+op('SWAP')+op('WS')
def put(i,a):return a+wr(i)
def add(a,b):return a+b+op('ADD')
def sub(a,b):return a+b+op('SUB')
def mul(a,b):return a+b+op('MUL')
def prod(a,b):return mul(mul(a,push(4096)),b)
def program(a):p=Program();p.fromAssembly(a);return p
def define(fn,a):return push(fn)+op('FDEF')+a+op('ENDF')
X,Y,A,F,S,T=range(6)
NX,NY,BLOCKED,OX,OY,DX,DY,C,E,FN,LEN,THRESH,DOT,CR,IX,IY=range(6,22)
BLOCK_CHECK=0;WALL=1;USE_TEST=2;WALK_TEST=3;CELL_BASE=4;R=16;STEP=12
USE,KEYS,LASTUSE,WON,CURSEC,OLX,OLY,UC,US,UNUM,UDEN,UUN,UDIST,UDESC,UBEST,USELOCK=range(25,41)
DOORBASE=600;WAIT=70
HEALTH,ARMOR,BULLETS,SHELLS,ROCKETS,CELLS,WEAPONS,BACKPACK=range(650,658)
PICKBASE=660;PICKNEW=659
FIRE,COOL,FLASH,TICK=41,42,43,44
ENEMYBASE=700;FLOORBASE=760;FLOOR_R=775;FLOOR_L=776;SIDE_OLD=777;SIDE_NEW=778
EXBASE,EYBASE,ESBASE,ALERTBASE=800,840,880,920
PX,PY,PSEC,PBLOCK,AI_DX,AI_DY,AI_DEN,AI_DIST,AI_PHASE,AI_SELF,ACT_OLD,ACT_NEW=range(960,972)
HURT,SHOT,ASSIST=972,973,974
TARGETZ,OPENF,OPENC,VZ,DMG,E_SOUND,E_KIND,TARGETTYPE,TARGETINDEX,PLAYERZ,PJ_SPAWNED,PROJMODE=range(975,987)
ATTACKBASE=1100;PBASE=1200;PROJECTILES=4;P_FIELDS=8
TARGETX,TARGETY,TARGETREG,TARGETDIST,VX,VY,VEYE,VHIT,VDEN,VNUM,VUN,VAX,VAY,VLX,VLY=range(45,60)
def mx(a,b):return a+b+op('MAX')
def mn(a,b):return a+b+op('MIN')
def wrap(a):return a+push(256)+op('ADD')+op('DUP')+push(256)+op('GTEQ')+op('IF')+push(256)+op('SUB')+op('EIF')+op('DUP')+push(256)+op('GTEQ')+op('IF')+push(256)+op('SUB')+op('EIF')
def compile(m,out):
 doors,door_index,actions,walk=topology(m)
 floors,floor_index,floor_use,floor_walk=floor_topology(m);floor_regs=list(range(FLOORBASE,FLOORBASE+len(floors)))
 actions+= [(line,sec,len(doors)+j,0) for line,sec,j in floor_use]
 walk+= [(line,len(doors)+j) for line,j in floor_walk]
 items=pickups(m);blocks=(len(items)+11)//12;pickup_regs=list(range(PICKBASE,PICKBASE+blocks))
 stats=[HEALTH,ARMOR,BULLETS,SHELLS,ROCKETS,CELLS,WEAPONS,BACKPACK]
 monsters=enemies(m);monster_regs=list(range(ENEMYBASE,ENEMYBASE+len(monsters)));combat=[COOL,FLASH,TICK,HURT,SHOT]
 enemy_x=list(range(EXBASE,EXBASE+len(monsters)));enemy_y=list(range(EYBASE,EYBASE+len(monsters)));enemy_sec=list(range(ESBASE,ESBASE+len(monsters)));enemy_alert=list(range(ALERTBASE,ALERTBASE+len(monsters)));actor_regs=enemy_x+enemy_y+enemy_sec+enemy_alert
 attack_regs=list(range(ATTACKBASE,ATTACKBASE+len(monsters)));proj_regs=list(range(PBASE,PBASE+PROJECTILES*P_FIELDS));fx_regs=[E_SOUND,E_KIND]
 xs,ys=zip(*m.vertices)
 minx=(min(xs)-64)//64*64;miny=(min(ys)-64)//64*64
 nx=(max(xs)-minx)//64+3;ny=(max(ys)-miny)//64+3
 def floorheight(j):
  val=imm(m.sectors[j].floor)
  if j in floor_index:
   k=floor_index[j];val=sub(val,mn(rd(FLOORBASE+k)+op('ABS'),push(floors[k].delta)))
  return val
 def ceilheight(j):
  val=imm(m.sectors[j].ceiling)
  if j in door_index:
   k=door_index[j];val=add(val,mn(rd(DOORBASE+k)+op('ABS'),push(doors[k].delta)))
  return val
 walls=[]
 for i,l in enumerate(m.lines):
  a=m.vertices[l.a];b=m.vertices[l.b]
  if a==b:continue
  dx,dy=b[0]-a[0],b[1]-a[1];n2=dx*dx+dy*dy;threshold=math.isqrt(R*R*n2)
  r,s=m.line_sectors(l)
  hard=r is None or s is None or bool(l.flags&1)
  if not hard:
   x,y=m.sectors[r],m.sectors[s]
   moving=r in door_index or s in door_index or r in floor_index or s in floor_index
   if not moving and abs(x.floor-y.floor)<=24 and min(x.ceiling,y.ceiling)-max(x.floor,y.floor)>=56:continue
  walls.append((a[0],a[1],dx,dy,n2,threshold,-1 if r is None else r,-1 if s is None else s,hard))
 cells=[[] for _ in range(nx*ny)]
 for w in walls:
  x,y,dx,dy,*_=w
  for iy in range(max(0,(min(y,y+dy)-R-miny)//64),min(ny-1,(max(y,y+dy)+R-miny)//64)+1):
   for ix in range(max(0,(min(x,x+dx)-R-minx)//64),min(nx-1,(max(x,x+dx)+R-minx)//64)+1):
    cells[iy*nx+ix].append(w)
 # Actual collision predicates: compare endpoint distance squared; for interior
 # projection, compare absolute cross product with exact floor(r*length).
 code=[]
 for i in (THRESH,LEN,DY,DX,OY,OX):code+=wr(i)
 code+=rd(BLOCKED)+op('NOT')+op('IF')
 code+=put(C,sub(rd(NX),rd(OX)))+put(E,sub(rd(NY),rd(OY)))
 code+=put(DOT,add(prod(rd(C),rd(DX)),prod(rd(E),rd(DY))))
 sq=lambda addr:prod(rd(addr),rd(addr))
 code+=rd(DOT)+push(0)+op('LTEQ')+op('IF')+put(BLOCKED,add(sq(C),sq(E))+push(R*R)+op('LTEQ'))
 code+=op('ELSE')+rd(DOT)+rd(LEN)+op('GTEQ')+op('IF')
 code+=put(C,sub(rd(C),rd(DX)))+put(E,sub(rd(E),rd(DY)))
 code+=put(BLOCKED,add(sq(C),sq(E))+push(R*R)+op('LTEQ'))
 code+=op('ELSE')+put(CR,sub(prod(rd(C),rd(DY)),prod(rd(E),rd(DX))))+put(BLOCKED,rd(CR)+op('ABS')+rd(THRESH)+op('LTEQ'))
 code+=op('EIF')+op('EIF')+op('EIF')
 f=define(WALL,code)
 # Cell index from exact native FLOOR, not a host spatial lookup.
 a=put(BLOCKED,push(0))
 a+=put(IX,mul(sub(rd(NX),imm(minx))+op('FLOOR'),push(1)))
 a+=put(IY,mul(sub(rd(NY),imm(miny))+op('FLOOR'),push(1)))
 for i,n in ((IX,nx),(IY,ny)):
  a+=rd(i)+push(0)+op('GTEQ')+rd(i)+push(n)+op('LT')+op('AND')
 a+=op('AND')+op('IF')+add(add(rd(IX),mul(rd(IY),push(nx*64))),push(CELL_BASE))+op('CALL')
 a+=op('ELSE')+put(BLOCKED,push(1))+op('EIF')
 f+=define(BLOCK_CHECK,a)
 # Share identical cell geometry instead of defining full wall checks per cell.
 unique={};defs=[];indices=[]
 for cell in cells:
  key=tuple(cell)
  if key not in unique:
   unique[key]=len(defs);defs.append(key)
  indices.append(unique[key])
 base=CELL_BASE+len(cells)
 for i,v in enumerate(indices):f+=define(CELL_BASE+i,push(base+v)+op('CALL'))
 for i,cell in enumerate(defs):
  a=[]
  for w in cell:
   ax,ay,dx,dy,n2,threshold,r,s,hard=w
   if not hard:
    a+=put(FLOOR_R,floorheight(r))+put(FLOOR_L,floorheight(s))
    a+=put(SIDE_OLD,sub(prod(imm(dx),sub(rd(Y),imm(ay))),prod(imm(dy),sub(rd(X),imm(ax)))))
    a+=put(SIDE_NEW,sub(prod(imm(dx),sub(rd(NY),imm(ay))),prod(imm(dy),sub(rd(NX),imm(ax)))))
    # Clearance must fit; steps up >24 block only movement toward the higher floor.
    a+=sub(mn(ceilheight(r),ceilheight(s)),mx(rd(FLOOR_R),rd(FLOOR_L)))+push(56)+op('LT')
    a+=sub(rd(FLOOR_R),rd(FLOOR_L))+push(24)+op('GT')+rd(SIDE_OLD)+push(0)+op('GTEQ')+op('AND')+rd(SIDE_NEW)+rd(SIDE_OLD)+op('LT')+op('AND')+op('OR')
    a+=sub(rd(FLOOR_L),rd(FLOOR_R))+push(24)+op('GT')+rd(SIDE_OLD)+push(0)+op('LTEQ')+op('AND')+rd(SIDE_NEW)+rd(SIDE_OLD)+op('GT')+op('AND')+op('OR')+op('IF')
   for v in w[:6]:a+=imm(v)
   a+=push(WALL)+op('CALL')
   if not hard:a+=op('EIF')
  f+=define(base+i,a)
 # Native BSP and use-ray query on actual sector boundary descriptors.
 nodebase=base+len(defs);leafbase=nodebase+len(m.nodes)
 actionbase=leafbase+len(m.subsectors)
 secactionbase=actionbase+len(actions)
 pickbase=secactionbase+len(m.sectors)
 visbase=pickbase+len(m.sectors);VIS_SEG=visbase;VIS_QUERY=visbase+1;VIS_PATH=visbase+2;EYE_BASE=visbase+3;CEIL_BASE=EYE_BASE+len(m.sectors);ACTOR_CHECK=CEIL_BASE+len(m.sectors);DAMAGE=ACTOR_CHECK+1;COMBAT_UPDATE=DAMAGE+1;AI_UPDATE=DAMAGE+2
 def child(c):return leafbase+(c&32767) if c&32768 else nodebase+c
 for j,node in enumerate(m.nodes):
  x,y,dx,dy,*_,right,left=node
  a=sub(prod(imm(dx),sub(rd(Y),imm(y))),prod(imm(dy),sub(rd(X),imm(x))))
  a+=push(0)+op('GT')+op('IF')+push(child(left))+op('CALL')+op('ELSE')+push(child(right))+op('CALL')+op('EIF')
  f+=define(nodebase+j,a)
 for j,(n,first) in enumerate(m.subsectors):
  seg=m.segs[first];line=m.lines[seg[3]];side=line.left if seg[4] else line.right
  if side==65535:side=line.right if line.right!=65535 else line.left
  f+=define(leafbase+j,put(CURSEC,push(m.sides[side][-1])))
 def cross(a,b,c,d):return sub(prod(a,d),prod(b,c))
 # For use, the nearest actionable line in the current sector within 64
 # world units wins. A locked action won't open unless the correct key is set.
 a=[]
 for i in (UDESC,DY,DX,OY,OX):a+=wr(i)
 a+=put(UDEN,cross(rd(UC),rd(US),rd(DX),rd(DY)))
 a+=put(UNUM,cross(sub(rd(OX),rd(X)),sub(rd(OY),rd(Y)),rd(DX),rd(DY)))
 a+=put(UUN,cross(sub(rd(OX),rd(X)),sub(rd(OY),rd(Y)),rd(UC),rd(US)))
 a+=rd(UDEN)+push(0)+op('LT')+op('IF')
 a+=rd(UDEN)+push(0)+op('LT')+op('IF')
 for i in (UDEN,UNUM,UUN):a+=put(i,rd(i)+op('NEG'))
 a+=op('EIF')+rd(UNUM)+push(0)+op('GTEQ')+rd(UUN)+push(0)+op('GTEQ')+op('AND')+rd(UUN)+rd(UDEN)+op('LTEQ')+op('AND')+op('IF')
 a+=put(UDIST,rd(UNUM)+rd(UDEN)+op('DIV'))
 a+=rd(UDIST)+rd(UBEST)+op('LT')+op('IF')+put(UBEST,rd(UDIST))+put(USELOCK,rd(UDESC))+op('EIF')+op('EIF')+op('EIF')
 f+=define(USE_TEST,a)
 per_sec=[[] for _ in m.sectors]
 for j,(lineidx,sec,door,key) in enumerate(actions):
  l=m.lines[lineidx];p,q=m.vertices[l.a],m.vertices[l.b];v=(*p,q[0]-p[0],q[1]-p[1],actionbase+j)
  per_sec[sec].append(v)
  if door<0:code=put(WON,push(1))
  elif door>=len(doors):
   code=[]
   for ln,_,floor_j in floor_use:
    if ln==lineidx:code+=put(FLOORBASE+floor_j,mn(mx(rd(FLOORBASE+floor_j)+op("ABS"),push(floors[floor_j].speed)),push(floors[floor_j].delta)))
  else:
   d=doors[door];reg=DOORBASE+door
   # Initial locked doors remain closed until a key pickup is implemented.
   code=[]
   if key:
    # Keys bitfield represented by binary mask. Check relevant bit with
    # integer quotient/remainder; every key value is a power of two.
    code+=put(C,mul(rd(KEYS)+push(key)+op('DIV')+op('FLOOR'),push(1)))
    code+=sub(rd(C),mul(rd(C)+push(2)+op('DIV')+op('FLOOR'),push(2)))+push(1)+op('EQ')+op('IF')
   code+=rd(reg)+push(0)+op('LTEQ')+op('IF')+put(reg,mx(rd(reg)+op('ABS'),push(d.speed)))+op('ELSE')
   code+=rd(reg)+push(d.delta)+op('GTEQ')+op('IF')+put(reg,push(d.delta))+op('EIF')+op('EIF')
   if key:code+=op('EIF')
  f+=define(actionbase+j,code)
 for j,lines in enumerate(per_sec):
  a=[]
  for v in lines:
   for q in v:a+=imm(q)
   a+=push(USE_TEST)+op('CALL')
  f+=define(secactionbase+j,a)
 # Native pickup handling; spatial sector buckets avoid scanning every item.
 def bit(reg,mask):
  q=mul(rd(reg)+push(mask)+op('DIV')+op('FLOOR'),push(1))
  return sub(q,mul(q+push(2)+op('DIV')+op('FLOOR'),push(2)))
 def setbit(reg,mask):return bit(reg,mask)+push(0)+op('EQ')+op('IF')+put(reg,add(rd(reg),push(mask)))+op('EIF')
 def cap(reg,limit,amount,bonus=False):
  L=add(push(limit),mul(rd(BACKPACK),push(limit*64))) if bonus else push(limit)
  return rd(reg)+L+op('LT')+op('IF')+put(reg,mn(add(rd(reg),push(amount)),L))+put(PICKNEW,push(1))+op('EIF')
 per_pick=[[] for _ in m.sectors]
 for i,t in enumerate(items):
  reg=PICKBASE+i//12;mask=1<<(i%12);ty=t.type
  # A pickable item remains available unless the native effect succeeds.
  a=bit(reg,mask)+push(0)+op('EQ')+op('IF')
  a+=put(C,sub(rd(X),imm(t.x)))+put(E,sub(rd(Y),imm(t.y)))
  a+=add(prod(rd(C),rd(C)),prod(rd(E),rd(E)))+push(400)+op('LTEQ')+op('IF')+put(PICKNEW,push(0))
  if ty in (5,6,13):
   a+=setbit(KEYS,{5:1,6:2,13:4}[ty])+put(PICKNEW,push(1))
  elif ty in (2011,2012,2013,2014):a+=cap(HEALTH,200 if ty in (2013,2014) else 100,{2011:10,2012:25,2013:100,2014:1}[ty])
  elif ty==2015:a+=cap(ARMOR,200,1)
  elif ty in (2018,2019,2023):
   target=HEALTH if ty==2023 else ARMOR;level=200 if ty==2019 else 100
   a+=rd(target)+push(level)+op('LT')+op('IF')+put(target,push(level))+put(PICKNEW,push(1))+op('EIF')
  elif ty in (2007,2008,2010,2046,2047,2048,2049):
   target,limit,amount={2007:(BULLETS,200,10),2008:(SHELLS,50,4),2010:(ROCKETS,50,1),2046:(ROCKETS,50,5),2047:(CELLS,300,20),2048:(BULLETS,200,50),2049:(SHELLS,50,20)}[ty];a+=cap(target,limit,amount,True)
  elif ty==8:
   a+=put(BACKPACK,push(1))+cap(BULLETS,200,10,True)+cap(SHELLS,50,4,True)+cap(ROCKETS,50,1,True)+cap(CELLS,300,20,True)+put(PICKNEW,push(1))
  elif ty in (2001,2002,2003,2004,2005,2006):
   weapon={2001:4,2002:8,2003:16,2004:32,2005:64,2006:128}[ty]
   a+=bit(WEAPONS,weapon)+push(0)+op('EQ')+op('IF')+setbit(WEAPONS,weapon)+put(PICKNEW,push(1))+op('EIF')
   if ty!=2005:
    target,limit,amount={2001:(SHELLS,50,8),2002:(BULLETS,200,20),2003:(ROCKETS,50,2),2004:(CELLS,300,40),2006:(CELLS,300,40)}[ty];a+=cap(target,limit,amount,True)
  a+=rd(PICKNEW)+op('IF')+put(reg,add(rd(reg),push(mask)))+op('EIF')+op('EIF')+op('EIF')
  per_pick[t.sector]+=a
 for j,code in enumerate(per_pick):f+=define(pickbase+j,code)
 # Walk triggers intersect the segment of the actual native movement, not
 # the requested motion. A one-shot tag door stays open when triggered.
 a=[]
 for i in (UDESC,DY,DX,OY,OX):a+=wr(i)
 a+=put(UC,sub(rd(X),rd(OLX)))+put(US,sub(rd(Y),rd(OLY)))
 a+=put(UDEN,cross(rd(UC),rd(US),rd(DX),rd(DY)))
 a+=put(UNUM,cross(sub(rd(OX),rd(OLX)),sub(rd(OY),rd(OLY)),rd(DX),rd(DY)))
 a+=put(UUN,cross(sub(rd(OX),rd(OLX)),sub(rd(OY),rd(OLY)),rd(UC),rd(US)))
 a+=rd(UDEN)+push(0)+op('NEQ')+op('IF')
 a+=rd(UDEN)+push(0)+op('LT')+op('IF')
 for i in (UDEN,UNUM,UUN):a+=put(i,rd(i)+op('NEG'))
 a+=op('EIF')+rd(UNUM)+push(0)+op('GTEQ')+rd(UNUM)+rd(UDEN)+op('LTEQ')+op('AND')+rd(UUN)+push(0)+op('GTEQ')+op('AND')+rd(UUN)+rd(UDEN)+op('LTEQ')+op('AND')+op('IF')
 a+=rd(UDESC)+op('DUP')+op('RS')+op('ABS')+push(2)+op('MAX')+op('WS')+op('EIF')+op('EIF')
 f+=define(WALK_TEST,a)
 # Native hitscan visibility: only boundaries where the eye-level ray
 # intersects an opaque solid wall or the closed vertical portal can block.
 for j,sec in enumerate(m.sectors):
  f+=define(EYE_BASE+j,put(VEYE,add(floorheight(j),push(41))))
  f+=define(CEIL_BASE+j,put(OPENC,ceilheight(j)))
 a=[]
 for reg in (OPENC,OPENF,VLY,VLX,VAY,VAX):a+=wr(reg)
 a+=put(VDEN,cross(rd(VX),rd(VY),rd(VLX),rd(VLY)))
 a+=rd(VDEN)+push(0)+op('NEQ')+op('IF')
 a+=put(VNUM,cross(sub(rd(VAX),rd(X)),sub(rd(VAY),rd(Y)),rd(VLX),rd(VLY)))
 a+=put(VUN,cross(sub(rd(VAX),rd(X)),sub(rd(VAY),rd(Y)),rd(VX),rd(VY)))
 a+=rd(VDEN)+push(0)+op('LT')+op('IF')
 for r in (VDEN,VNUM,VUN):a+=put(r,rd(r)+op('NEG'))
 a+=op('EIF')
 a+=rd(PROJMODE)+op('IF')+rd(VNUM)+push(0)+op('GTEQ')+rd(VNUM)+rd(VDEN)+op('LTEQ')+op('AND')+op('ELSE')+rd(VNUM)+push(0)+op('GT')+rd(VNUM)+rd(VDEN)+op('LT')+op('AND')+op('EIF')
 a+=rd(VUN)+push(0)+op('GTEQ')+op('AND')+rd(VUN)+rd(VDEN)+op('LTEQ')+op('AND')+op('IF')
 # True 3D line-of-sight: interpolate the ray's elevation at the crossing.
 a+=put(VZ,add(rd(VEYE),mul(mul(sub(rd(TARGETZ),rd(VEYE)),prod(rd(VNUM),push(16))+rd(VDEN)+op('DIV')),push(4))))
 a+=rd(VZ)+rd(OPENF)+op('LTEQ')+rd(VZ)+rd(OPENC)+op('GTEQ')+op('OR')+op('IF')+put(VHIT,push(1))+op('EIF')+op('EIF')+op('EIF')
 f+=define(VIS_SEG,a)
 a=put(VX,sub(rd(TARGETX),rd(X)))+put(VY,sub(rd(TARGETY),rd(Y)))+put(VHIT,push(0))
 for l in m.lines:
  r,s=m.line_sectors(l)
  if r==s:continue
  u,v=m.vertices[l.a],m.vertices[l.b]
  if u==v:continue
  # Reject non-overlapping bounding boxes before evaluating wall geometry.
  a+=rd(VHIT)+op('NOT')+mx(rd(X),rd(TARGETX))+imm(min(u[0],v[0]))+op('GTEQ')+op('AND')+mn(rd(X),rd(TARGETX))+imm(max(u[0],v[0]))+op('LTEQ')+op('AND')+mx(rd(Y),rd(TARGETY))+imm(min(u[1],v[1]))+op('GTEQ')+op('AND')+mn(rd(Y),rd(TARGETY))+imm(max(u[1],v[1]))+op('LTEQ')+op('AND')
  a+=op('IF')
  for val in (*u,v[0]-u[0],v[1]-u[1]):a+=imm(val)
  if r is not None and s is not None:a+=mx(floorheight(r),floorheight(s))+mn(ceilheight(r),ceilheight(s))
  else:a+=push(30000,-30000)
  a+=push(VIS_SEG)+op('CALL')+op('EIF')
 f+=define(VIS_PATH,a)
 f+=define(VIS_QUERY,add(rd(CURSEC),push(EYE_BASE))+op('CALL')+push(VIS_PATH)+op('CALL'))
 # Damage is a native effect shared by melee, hitscan and projectile impact.
 a=wr(DMG)+put(HURT,push(5))
 a+=rd(ASSIST)+op('IF')+put(DMG,mx(rd(DMG)+push(192)+op('DIV'),push(2)))+op('EIF')
 a+=rd(ARMOR)+push(0)+op('GT')+op('IF')+put(ARMOR,mx(sub(rd(ARMOR),push(2)),push(0)))+put(DMG,mx(sub(rd(DMG),push(2)),push(1)))+op('EIF')
 a+=put(HEALTH,mx(sub(rd(HEALTH),rd(DMG)),push(0)))
 f+=define(DAMAGE,a)
 # The actor collision kernel is shared by player and enemies. A move
 # already inside another actor's radius may escape, but cannot move closer.
 a=[]
 for i,t in enumerate(monsters):
  a+=rd(AI_SELF)+push(i)+op('NEQ')+rd(ENEMYBASE+i)+push(0)+op('GT')+op('AND')+rd(BLOCKED)+op('NOT')+op('AND')+op('IF')
  a+=put(C,sub(rd(NX),rd(EXBASE+i)))+put(E,sub(rd(NY),rd(EYBASE+i)))+put(ACT_NEW,add(prod(rd(C),rd(C)),prod(rd(E),rd(E))))
  a+=rd(ACT_NEW)+push(32*32)+op('LT')+op('IF')
  a+=put(C,sub(rd(X),rd(EXBASE+i)))+put(E,sub(rd(Y),rd(EYBASE+i)))+put(ACT_OLD,add(prod(rd(C),rd(C)),prod(rd(E),rd(E))))
  a+=rd(ACT_NEW)+rd(ACT_OLD)+op('LT')+op('IF')+put(BLOCKED,push(1))+op('EIF')+op('EIF')+op('EIF')
 f+=define(ACTOR_CHECK,a)
 prep=[]
 for i in range(256):
  for start,v in ((64,math.cos(i*math.tau/256)),(320,math.sin(i*math.tau/256))):
   prep+=put(start+i,push(round(v*64)))
 # Native movement: turn, transform forward and strafe through sine/cosine,
 # slide independently on X and Y, returning the new player state.
 a=['SVTCA[0]']+op('GETVARIATION')
 for reg in reversed(stats+pickup_regs+combat+monster_regs+floor_regs+actor_regs+attack_regs+proj_regs+fx_regs+[ASSIST]):a+=wr(reg)
 for i in reversed(range(len(doors))):a+=wr(DOORBASE+i)
 for i in (WON,LASTUSE,KEYS,FIRE,USE,T,S,F,A,Y,X):a+=wr(i)
 a+=put(OLX,rd(X))+put(OLY,rd(Y))+put(PROJMODE,push(0))
 a+=rd(HEALTH)+push(0)+op('LTEQ')+op('IF')+put(F,push(0))+put(S,push(0))+put(T,push(0))+put(FIRE,push(0))+put(USE,push(0))+op('EIF')
 # Native door timers. Encoded positive rise, positive hold timer above
 # maximum, negative closing rise, zero closed. Renderer receives same state.
 for j,d in enumerate(doors):
  reg=DOORBASE+j
  a+=rd(reg)+push(0)+op('GT')+op('IF')
  a+=rd(reg)+push(d.delta)+op('LT')+op('IF')+put(reg,mn(add(rd(reg),push(d.speed)),push(d.delta)))
  a+=op('ELSE')
  if not d.stay:
   a+=rd(reg)+push(d.delta+WAIT)+op('LT')+op('IF')+put(reg,add(rd(reg),push(1)))+op('ELSE')+put(reg,push(-d.delta))+op('EIF')
  a+=op('EIF')+op('ELSE')+rd(reg)+push(0)+op('LT')+op('IF')
  # Do not crush the player while they occupy the doorway.
  x0,x1,y0,y1=d.bbox
  a+=rd(X)+imm(x0)+op('GTEQ')+rd(X)+imm(x1)+op('LTEQ')+op('AND')+rd(Y)+imm(y0)+op('GTEQ')+op('AND')+rd(Y)+imm(y1)+op('LTEQ')+op('AND')
  a+=op('IF')+put(reg,rd(reg)+op('ABS'))+op('ELSE')+put(reg,mn(add(rd(reg),push(d.speed)),push(0)))+op('EIF')+op('EIF')+op('EIF')
 # Moving floors lower, wait, and raise; a player on the lift rides
 # its changing sector floor, which is also sent to the render font.
 for j,d in enumerate(floors):
  reg=FLOORBASE+j
  a+=rd(reg)+push(0)+op('GT')+op('IF')+rd(reg)+push(d.delta)+op('LT')+op('IF')+put(reg,mn(add(rd(reg),push(d.speed)),push(d.delta)))+op('ELSE')
  if not d.stay:a+=rd(reg)+push(d.delta+WAIT)+op('LT')+op('IF')+put(reg,add(rd(reg),push(1)))+op('ELSE')+put(reg,push(-d.delta))+op('EIF')
  a+=op('EIF')+op('ELSE')+rd(reg)+push(0)+op('LT')+op('IF')+put(reg,mn(add(rd(reg),push(d.speed)),push(0)))+op('EIF')+op('EIF')
 def analog(reg,step):
  # +/-1 retains the original discrete input ABI for replay/keyboard.
  # Other values encode 1/16 analog magnitude.
  return rd(reg)+op('ABS')+push(1)+op('EQ')+op('IF')+mul(rd(reg),push(step*64))+op('ELSE')+mul(rd(reg),push(step*4))+op('EIF')
 a+=put(A,wrap(add(rd(A),analog(T,5))))
 cos=add(rd(A),push(64))+op('RS');sin=add(rd(A),push(320))+op('RS')
 a+=put(FN,analog(F,STEP))+put(THRESH,analog(S,STEP))
 a+=put(NX,add(rd(X),sub(mul(cos,rd(FN)),mul(sin,rd(THRESH)))))
 dd=add(mul(sin,rd(FN)),mul(cos,rd(THRESH)))
 a+=put(DOT,dd)+put(NY,rd(Y))
 # Preserve intended Y delta in a dedicated register above scratch range.
 a+=put(23,rd(DOT))+put(AI_SELF,push(-1))+push(BLOCK_CHECK)+op('CALL')+push(ACTOR_CHECK)+op('CALL')
 a+=rd(BLOCKED)+op('NOT')+op('IF')+put(X,rd(NX))+op('EIF')
 a+=put(24,rd(BLOCKED))+put(NX,rd(X))+put(NY,add(rd(Y),rd(23))) +push(BLOCK_CHECK)+op('CALL')+push(ACTOR_CHECK)+op('CALL')
 a+=rd(BLOCKED)+op('NOT')+op('IF')+put(Y,rd(NY))+op('EIF')
 a+=put(BLOCKED,rd(BLOCKED)+rd(24)+op('OR'))
 # Item collision, key ownership and inventory all update in the font.
 a+=push(nodebase+len(m.nodes)-1)+op('CALL')+add(rd(CURSEC),push(pickbase))+op('CALL')
 # Use action on rising edge. Find current sector natively and closest usable line.
 a+=rd(USE)+push(0)+op('GT')+rd(LASTUSE)+push(0)+op('EQ')+op('AND')+op('IF')
 a+=push(nodebase+len(m.nodes)-1)+op('CALL')+put(UC,cos)+put(US,sin)+put(UBEST,push(65))+put(USELOCK,push(-1))
 # Examine actual use lines along the ray, including across open neighboring sectors.
 for lines in per_sec:
  for v in lines:
   for q in v:a+=imm(q)
   a+=push(USE_TEST)+op('CALL')
 a+=rd(USELOCK)+push(0)+op('GTEQ')+op('IF')
 a+=put(TARGETX,add(rd(X),mul(rd(UC),mx(sub(rd(UBEST),push(1)),push(0)))))+put(TARGETY,add(rd(Y),mul(rd(US),mx(sub(rd(UBEST),push(1)),push(0)))))
 a+=add(rd(CURSEC),push(EYE_BASE))+op('CALL')+put(TARGETZ,rd(VEYE))+push(VIS_QUERY)+op('CALL')+rd(VHIT)+op('NOT')+op('IF')+rd(USELOCK)+op('CALL')+op('EIF')+op('EIF')+op('EIF')
 for lineidx,j in walk:
  l=m.lines[lineidx];p,q=m.vertices[l.a],m.vertices[l.b]
  for val in (*p,q[0]-p[0],q[1]-p[1],DOORBASE+j if j<len(doors) else FLOORBASE+j-len(doors)):a+=imm(val)
  a+=push(WALK_TEST)+op('CALL')
 motion=a;a=[]
 def targetheight(i):
  return add(rd(ESBASE+i),push(EYE_BASE))+op('CALL')+put(TARGETZ,sub(rd(VEYE),push(5)))
 a+=add(rd(CURSEC),push(EYE_BASE))+op('CALL')+put(PLAYERZ,rd(VEYE))
 for reg in attack_regs:a+=put(reg,mx(sub(rd(reg),push(1)),push(0)))
 # Pistol cadence, ammo and damage are native. Enemy attacks use
 # current 3D positions and actual visible attack states.
 a+=put(COOL,mx(sub(rd(COOL),push(1)),push(0)))+put(FLASH,mx(sub(rd(FLASH),push(1)),push(0)))+put(HURT,mx(sub(rd(HURT),push(1)),push(0)))
 a+=put(TICK,add(rd(TICK),push(1)))+rd(TICK)+push(120)+op('GTEQ')+op('IF')+put(TICK,push(0))+op('EIF')
 a+=rd(FIRE)+push(0)+op('GT')+rd(COOL)+push(0)+op('EQ')+op('AND')+rd(BULLETS)+push(0)+op('GT')+op('AND')+rd(HEALTH)+push(0)+op('GT')+op('AND')+op('IF')
 a+=put(BULLETS,sub(rd(BULLETS),push(1)))+put(COOL,push(6))+put(FLASH,push(4))+put(SHOT,add(rd(SHOT),push(1)))+rd(SHOT)+push(4096)+op('GTEQ')+op('IF')+put(SHOT,push(0))+op('EIF')+put(TARGETREG,push(-1))+put(TARGETDIST,push(1400))
 for i,t in enumerate(monsters):
  a+=rd(ENEMYBASE+i)+push(0)+op('GT')+op('IF')
  a+=put(C,sub(rd(EXBASE+i),rd(X)))+put(E,sub(rd(EYBASE+i),rd(Y)))+put(DOT,add(mul(rd(C),cos),mul(rd(E),sin)))+put(CR,sub(mul(rd(E),cos),mul(rd(C),sin)))
  a+=rd(DOT)+push(0)+op('GT')+rd(DOT)+rd(TARGETDIST)+op('LT')+op('AND')+rd(CR)+op('ABS')+push(20)+op('LTEQ')+op('AND')+op('IF')
  a+=put(TARGETREG,push(ENEMYBASE+i))+put(TARGETDIST,rd(DOT))+put(TARGETX,rd(EXBASE+i))+put(TARGETY,rd(EYBASE+i))+targetheight(i)+op('EIF')+op('EIF')
 a+=rd(TARGETREG)+push(0)+op('GTEQ')+op('IF')+push(VIS_QUERY)+op('CALL')+rd(VHIT)+op('NOT')+op('IF')+rd(TARGETREG)+op('DUP')+op('RS')+push(15)+op('SUB')+push(0)+op('MAX')+op('WS')+op('EIF')+op('EIF')+op('EIF')
 # Enemy attacks are type-specific. Demons bite only within melee reach;
 # former humans shoot visible 3D hitscan attacks, imps launch real projectiles.
 a+=sub(rd(TICK),mul(rd(TICK)+push(20)+op('DIV')+op('FLOOR'),push(20)))+push(0)+op('EQ')+rd(HEALTH)+push(0)+op('GT')+op('AND')+op('IF')
 a+=put(TARGETREG,push(-1))+put(TARGETDIST,imm(500*500))
 for i,t in enumerate(monsters):
  typ=2 if t.type in (3002,58) else 1 if t.type==3001 else 3 if t.type==9 else 0
  a+=rd(ENEMYBASE+i)+push(0)+op('GT')+op('IF')
  a+=put(C,sub(rd(EXBASE+i),rd(X)))+put(E,sub(rd(EYBASE+i),rd(Y)))+put(DOT,add(prod(rd(C),rd(C)),prod(rd(E),rd(E))))
  a+=rd(DOT)+rd(TARGETDIST)+op('LT')
  if typ==2:
   a+=rd(DOT)+push(64*64)+op('LT')+op('AND')+targetheight(i)+sub(rd(TARGETZ),rd(PLAYERZ))+op('ABS')+push(32)+op('LTEQ')+op('AND')
  a+=op('IF')+put(TARGETREG,push(ENEMYBASE+i))+put(TARGETINDEX,push(i))+put(TARGETTYPE,push(typ))+put(TARGETDIST,rd(DOT))+put(TARGETX,rd(EXBASE+i))+put(TARGETY,rd(EYBASE+i))+targetheight(i)+op('EIF')+op('EIF')
 a+=rd(TARGETREG)+push(0)+op('GTEQ')+op('IF')+push(VIS_QUERY)+op('CALL')+rd(VHIT)+op('NOT')+op('IF')
 a+=add(push(ATTACKBASE),rd(TARGETINDEX))+push(5)+op('WS')+put(E_SOUND,add(rd(E_SOUND),push(1)))+rd(E_SOUND)+push(4096)+op('GTEQ')+op('IF')+put(E_SOUND,push(0))+op('EIF')+put(E_KIND,rd(TARGETTYPE))
 a+=rd(TARGETTYPE)+push(1)+op('EQ')+op('IF')
 a+=put(PJ_SPAWNED,push(0))+put(AI_DX,sub(rd(X),rd(TARGETX)))+put(AI_DY,sub(rd(Y),rd(TARGETY)))+put(AI_DEN,mx(mx(rd(AI_DX)+op('ABS'),rd(AI_DY)+op('ABS')),push(1)))
 def pjvel(v):return prod(v,push(18))+mul(rd(AI_DEN),push(4096))+op('DIV')
 for p in range(PROJECTILES):
  b=PBASE+p*P_FIELDS
  a+=rd(b)+push(0)+op('EQ')+rd(PJ_SPAWNED)+op('NOT')+op('AND')+op('IF')
  a+=put(b,push(60))+put(b+1,rd(TARGETX))+put(b+2,rd(TARGETY))+put(b+3,rd(TARGETZ))+put(b+4,pjvel(rd(AI_DX)))+put(b+5,pjvel(rd(AI_DY)))+put(b+6,pjvel(sub(rd(PLAYERZ),rd(TARGETZ))))+put(b+7,add(push(ESBASE),rd(TARGETINDEX))+op('RS'))+put(PJ_SPAWNED,push(1))+op('EIF')
 a+=op('ELSE')+rd(TARGETTYPE)+push(2)+op('EQ')+op('IF')+push(8)+op('ELSE')+push(6)+op('EIF')+push(DAMAGE)+op('CALL')+op('EIF')+op('EIF')+op('EIF')+op('EIF')
 # Advance actual fireballs through 3D geometry; hits occur at the new
 # location, not immediately on launch. A player can dodge them.
 a+=put(PX,rd(X))+put(PY,rd(Y))+put(PSEC,rd(CURSEC))
 for p in range(PROJECTILES):
  b=PBASE+p*P_FIELDS
  a+=rd(b)+push(0)+op('GT')+op('IF')+put(b,sub(rd(b),push(1)))+put(X,rd(b+1))+put(Y,rd(b+2))+put(VEYE,rd(b+3))+put(CURSEC,rd(b+7))
  a+=put(TARGETX,add(rd(X),rd(b+4)))+put(TARGETY,add(rd(Y),rd(b+5)))+put(TARGETZ,add(rd(VEYE),rd(b+6)))+put(PROJMODE,push(1))+push(VIS_PATH)+op('CALL')+put(PROJMODE,push(0))
  a+=rd(VHIT)+op('IF')+put(b,push(0))+op('ELSE')
  a+=put(b+1,rd(TARGETX))+put(b+2,rd(TARGETY))+put(b+3,rd(TARGETZ))+put(X,rd(TARGETX))+put(Y,rd(TARGETY))+push(nodebase+len(m.nodes)-1)+op('CALL')+put(b+7,rd(CURSEC))
  a+=add(rd(CURSEC),push(EYE_BASE))+op('CALL')+add(rd(CURSEC),push(CEIL_BASE))+op('CALL')
  a+=rd(b+3)+sub(rd(VEYE),push(41))+op('LTEQ')+rd(b+3)+rd(OPENC)+op('GTEQ')+op('OR')+op('IF')+put(b,push(0))+op('ELSE')
  a+=put(C,sub(rd(b+1),rd(PX)))+put(E,sub(rd(b+2),rd(PY)))+add(prod(rd(C),rd(C)),prod(rd(E),rd(E)))+push(24*24)+op('LT')+sub(rd(b+3),rd(PLAYERZ))+op('ABS')+push(32)+op('LT')+op('AND')+op('IF')
  a+=put(b,push(0))+push(9,DAMAGE)+op('CALL')+op('EIF')+op('EIF')+op('EIF')+put(X,rd(PX))+put(Y,rd(PY))+put(CURSEC,rd(PSEC))+op('EIF')
 f+=define(COMBAT_UPDATE,a);a=[]
 # Native pursuit, staggered over four ticks. Each enemy activates when
 # the player is visible nearby, then steps and slides through the same
 # world collision kernel; no host-side actor motion or AI.
 a+=put(PX,rd(X))+put(PY,rd(Y))+put(PSEC,rd(CURSEC))+put(PBLOCK,rd(BLOCKED))
 a+=put(AI_PHASE,sub(rd(TICK),mul(rd(TICK)+push(4)+op('DIV')+op('FLOOR'),push(4))))
 for i,t in enumerate(monsters):
  a+=rd(AI_PHASE)+push(i%4)+op('EQ')+rd(ENEMYBASE+i)+push(0)+op('GT')+op('AND')+rd(HEALTH)+push(0)+op('GT')+op('AND')+op('IF')
  a+=put(AI_DX,sub(rd(PX),rd(EXBASE+i)))+put(AI_DY,sub(rd(PY),rd(EYBASE+i)))+put(AI_DIST,add(prod(rd(AI_DX),rd(AI_DX)),prod(rd(AI_DY),rd(AI_DY))))
  # Seeing the player activates the monster; firing nearby also wakes it.
  a+=rd(ALERTBASE+i)+op('NOT')+rd(AI_DIST)+imm(500*500)+op('LT')+op('AND')+op('IF')
  a+=put(TARGETX,rd(EXBASE+i))+put(TARGETY,rd(EYBASE+i))+targetheight(i)+push(VIS_QUERY)+op('CALL')+rd(VHIT)+op('NOT')+rd(FIRE)+op('OR')+op('IF')+put(ALERTBASE+i,push(1))+op('EIF')+op('EIF')
  a+=rd(ALERTBASE+i)+rd(AI_DIST)+imm(700*700)+op('LT')+op('AND')+rd(AI_DIST)+push(42*42)+op('GT')+op('AND')+op('IF')
  a+=put(X,rd(EXBASE+i))+put(Y,rd(EYBASE+i))+put(AI_SELF,push(i))
  a+=put(AI_DEN,mx(mx(rd(AI_DX)+op('ABS'),rd(AI_DY)+op('ABS')),push(1)))
  speed=12 if t.type==3002 else 9
  def step(reg):return prod(rd(reg),push(speed))+mul(rd(AI_DEN),push(4096))+op('DIV')
  a+=put(NX,add(rd(X),step(AI_DX)))+put(NY,rd(Y))+push(BLOCK_CHECK)+op('CALL')+push(ACTOR_CHECK)+op('CALL')
  # Do not step inside the player's own collision circle.
  a+=put(C,sub(rd(NX),rd(PX)))+put(E,sub(rd(NY),rd(PY)))+add(prod(rd(C),rd(C)),prod(rd(E),rd(E)))+push(32*32)+op('LT')+rd(BLOCKED)+op('OR')+op('NOT')+op('IF')+put(X,rd(NX))+op('EIF')
  a+=put(NX,rd(X))+put(NY,add(rd(Y),step(AI_DY)))+push(BLOCK_CHECK)+op('CALL')+push(ACTOR_CHECK)+op('CALL')
  a+=put(C,sub(rd(NX),rd(PX)))+put(E,sub(rd(NY),rd(PY)))+add(prod(rd(C),rd(C)),prod(rd(E),rd(E)))+push(32*32)+op('LT')+rd(BLOCKED)+op('OR')+op('NOT')+op('IF')+put(Y,rd(NY))+op('EIF')
  a+=put(EXBASE+i,rd(X))+put(EYBASE+i,rd(Y))+push(nodebase+len(m.nodes)-1)+op('CALL')+put(ESBASE+i,rd(CURSEC))
  a+=put(X,rd(PX))+put(Y,rd(PY))+put(CURSEC,rd(PSEC))+op('EIF')+op('EIF')
 a+=put(BLOCKED,rd(PBLOCK))
 f+=define(AI_UPDATE,a);a=motion+push(COMBAT_UPDATE)+op('CALL')+push(AI_UPDATE)+op('CALL')
 output=(X,Y,A,BLOCKED,KEYS,USE,WON,*range(DOORBASE,DOORBASE+len(doors)),*stats,*pickup_regs,*combat,*monster_regs,*floor_regs,*actor_regs,*attack_regs,*proj_regs,*fx_regs,ASSIST)
 for point,reg in enumerate(output):a+=push(point)+rd(reg)+op('SCFS')
 size=((len(output)+3)//4)*4
 p=TTGlyphPen(None)
 for i in range(size//4):
  p.moveTo((i*4,0));p.lineTo((i*4+1,0));p.lineTo((i*4+1,1));p.lineTo((i*4,1));p.closePath()
 g=p.glyph();g.program=program(a)
 fb=FontBuilder(1024,isTTF=True);fb.setupGlyphOrder(['.notdef','state']);fb.setupCharacterMap({0xe300:'state'})
 fb.setupGlyf({'.notdef':TTGlyphPen(None).glyph(),'state':g});fb.setupHorizontalMetrics({'.notdef':(1024,0),'state':(1024,0)})
 fb.setupHorizontalHeader(ascent=1024,descent=0)
 fb.setupNameTable({'familyName':'Doom Native TT State Probe','styleName':'Regular'})
 fb.setupOS2();fb.setupPost()
 fb.setupFvar(axes=[(tag,-16384,0,16384,label) for tag,label in [('XPOS','Player x'),('YPOS','Player y'),('ANGL','Angle'),('FWDR','Forward'),('STRE','Strafe'),('TURN','Turn'),('USE_','Use input'),('FIRE','Fire input'),('KEYS','Keys'),('LUSE','Last use'),('WON_','Exit state')]+[(f'D{i:03d}',f'Door {i}') for i in range(len(doors))]+[(f'S{i:03d}',f'Stat {i}') for i in range(len(stats))]+[(f'P{i:03d}',f'Pickup bits {i}') for i in range(blocks)]+[(f'C{i:03d}',f'Combat {i}') for i in range(5)]+[(f'E{i:03d}',f'Enemy HP {i}') for i in range(len(monsters))]+[(f'L{i:03d}',f'Floor {i}') for i in range(len(floors))]+[(f'X{i:03d}',f'Enemy x {i}') for i in range(len(monsters))]+[(f'Y{i:03d}',f'Enemy y {i}') for i in range(len(monsters))]+[(f'Q{i:03d}',f'Enemy sector {i}') for i in range(len(monsters))]+[(f'A{i:03d}',f'Enemy awake {i}') for i in range(len(monsters))]+[(f'K{i:03d}',f'Enemy attack {i}') for i in range(len(monsters))]+[(f'J{i:03d}',f'Projectile field {i}') for i in range(PROJECTILES*P_FIELDS)]+[('ESND','Enemy sound event'),('EKND','Enemy sound type'),('ASST','Assist mode')]],instances=[])
 fb.setupGvar({})
 for tag,asm in [('fpgm',f),('prep',prep)]:
  table=newTable(tag);table.program=program(asm);fb.font[tag]=table
 fb.font['maxp'].maxStackElements=512;fb.font['maxp'].maxStorage=PBASE+PROJECTILES*P_FIELDS;fb.font['maxp'].maxFunctionDefs=AI_UPDATE+1;fb.font['maxp'].maxSizeOfInstructions=30000
 fb.font.recalcTimestamp=False;fb.font['head'].created=fb.font['head'].modified=3880992000
 fb.save(out)
 Path(out).with_name('state-schema.json').write_text(json.dumps({'doors':len(doors),'outline_points':size,'start':list(m.start()[:2])+[round(m.start()[2]*256/360)%256],'state_fields':['x','y','angle','blocked','keys','lastUse','won']+[f'door{i}' for i in range(len(doors))]+['health','armor','bullets','shells','rockets','cells','weapons','backpack']+[f'pickup{i}' for i in range(blocks)]+['cooldown','flash','tick','hurt','shot']+[f'enemy{i}' for i in range(len(monsters))]+[f'floor{i}' for i in range(len(floors))]+[f'ex{i}' for i in range(len(monsters))]+[f'ey{i}' for i in range(len(monsters))]+[f'es{i}' for i in range(len(monsters))]+[f'alert{i}' for i in range(len(monsters))]+[f'attack{i}' for i in range(len(monsters))]+[f'projectile{i}' for i in range(PROJECTILES*P_FIELDS)]+['enemy_sound','enemy_kind','assist'],'initial':list(m.start()[:2])+[round(m.start()[2]*256/360)%256]+[0,0,0,0]+[0]*len(doors)+[100,0,50,0,0,0,3,0]+[0]*blocks+[0,0,0,0,0]+[{3001:60,3002:150,3004:20,9:30}.get(t.type,40) for t in monsters]+[0]*len(floors)+[t.x for t in monsters]+[t.y for t in monsters]+[t.sector for t in monsters]+[0]*len(monsters)+[0]*len(monsters)+[0]*(PROJECTILES*P_FIELDS)+[0,0,0], 'projectile_count':PROJECTILES, 'floor_count':len(floors), 'enemy_count':len(monsters), 'pickup_count':len(items), 'pickup_blocks':blocks},separators=(',',':')))
 print(f'{out}: {Path(out).stat().st_size} bytes; {len(walls)} blocking segments, {len(cells)} cells, {len(defs)} unique cell lists')
if __name__=='__main__':
 compile(load(sys.argv[1]),sys.argv[2])
