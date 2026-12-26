"""Native TrueType sector-portal renderer on actual Doom linedefs.

A ray walks sector adjacency in depth order: it only tests boundaries of its
current sector, clips the visible vertical window as it crosses height-changing
portals, and textures floors, ceilings, lower/upper and solid wall spans.
Every indexed output pixel is computed in the font VM.
"""
from pathlib import Path
import json,math,sys
from array import array
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import newTable
from native_state import op,push,imm,rd,wr,put,add,sub,mul,prod,program,define
from wad import load
from doors import topology
from things import things,pickups,enemies
from floors import topology as floor_topology
from struct import iter_unpack
W,H,TILE=128,96,8
FAR=16384;WORLD_FAR=4096;MAX_PORTALS=32
# state registers
X,Y,A,C,S,SEC0,EYE,COL,STARTCOL,DX,DY,OFF=range(12)
SEC,SF,SC,FFLAT,CFLAT,LIGHT,CL,CH,LAST,BEST,HIT,HITLINE,U,COUNT=range(12,26)
AX,AY,LX,LY,LEN,DESC,DEN,NUM,UN,TEMP=range(26,36)
NEXT,NF,NC,OX,OY,MB,MW,MH,UB,UW,UH,LB,LW,LH=range(36,50)
TB,TW,TH,MODE,LO,HI,ROW,PIX,SHADE,TY,FLDIST,TMP2,PF,PC=range(50,64)
COS,SIN,OFFSETS=64,320,576
# Non-overlapping scratch registers; start at 700 after trig.
TS,CURX,CURY,RX,RY,MOD,ATX,ATY,TV=range(900,909)
SAVED_FIRST,TESTONLY,OVERFLOW,TF,TC,LASTLINE=909,910,911,912,913,914
PIXBUF=1000
DHEIGHT=917;MISS=918;JITTER=919;TBASE=920;SBASE=921;POINT=922;DOORBASE=1200
PICKBASE=1220;ENEMYBASE=1240;FLOORBASE=1275;FLASHREG=1290;HURTREG=1291;SPR_LIST=1300;SPR_DEPTH=1900
(SPRX,SPRY,SPRZ,SPRW,SPRH,SPRA,SPRCOUNT,SPRIDX,SPRPTR,SPRFOR,SPRSIDE,SPRT,SPRU,SPRLO,SPRHI,SPRBT,SPRTP,SPRTX,SPRTY,SPRSHADE,SPRROW,SPRPIX,SPRPX)=range(930,953)
MASKBASE,MASKW,MASKH,MASKPEG,SAVEX,SAVEY,SAVESEC,ORDER,LASTORDER,BESTORDER=range(954,964)
E_CURSOR=964;TILEWIDTH=965;TILESTRIDE=966;TINTBASE=967;PLANENUM=968;WALLNUM=969;WOFF=970;EXBASE,EYBASE,ESBASE,ALERTBASE=2100,2140,2180,2220
E_HEAD,E_NEXT,E_COUNT=2300,2490,2600
ATTACKBASE=2800;PBASE=2840;PROJECTILES=4;P_FIELDS=8;EMISSIVE=973
WALL,QUERY,TEX,FILLPIX,FILLRANGE,STEP,RAYSET,COLUMN=range(8)
FLOORPIX,CEILPIX,WALLPIX=8,9,10
FLATTEX=15
SPR_CHECK,SPR_DRAW,SPR_ROW,HUD_ROW,MASK_CHECK,MUZZLE_ROW,TINT_ROW=16,17,18,19,20,21,22
BND_BASE=23
def div(a,b):return a+b+op('DIV')
def mn(a,b):return a+b+op('MIN')
def mx(a,b):return a+b+op('MAX')
def clamp(a,lo,hi):return mn(mx(a,push(lo)),push(hi))
def cross(a,b,c,d):return sub(prod(a,d),prod(b,c))
def call(n):return push(n)+op('CALL')
def assign(reg,a):return put(reg,a)
def compile(m,out,width=W,height=H,atlas_dir=None):
 root=Path(__file__).resolve().parents[1];assets=Path(atlas_dir) if atlas_dir else root/'assets';art=json.loads((assets/'atlas.json').read_text())
 atlas=list((assets/'atlas.bin').read_bytes())
 sprite_meta=json.loads((assets/'sprite-atlas.json').read_text())
 sprite_offset=len(atlas);atlas.extend(x[0] for x in iter_unpack('<H',(assets/'sprite-atlas.bin').read_bytes()))
 masked_offset=len(atlas);masked_meta=json.loads((assets/'masked-atlas.json').read_text());atlas.extend(x[0] for x in iter_unpack('<H',(assets/'masked-atlas.bin').read_bytes()))
 # Two native red-damage palette banks. The host never applies the tint.
 hurtbase=len(atlas)
 for strength in (.26,.48):
  for r,g,b in art['palette']:
   target=(r*(1-strength)+255*strength,g*(1-strength),b*(1-strength))
   atlas.append(min(range(256),key=lambda i:sum((a-b)**2 for a,b in zip(art['palette'][i],target))))

 item_list=pickups(m);pickindex={t.source:i for i,t in enumerate(item_list)};pickblocks=(len(item_list)+11)//12
 monster_list=enemies(m);enemyindex={t.source:i for i,t in enumerate(monster_list)}
 sprite_types={int(k):v for k,v in sprite_meta['types'].items()};sprite_tiles=sprite_meta['sprites']
 sprite_sectors=[[] for _ in m.sectors]
 for obj in things(m):
  if obj.type not in sprite_types or obj.source in enemyindex:continue
  sprite_sectors[obj.sector].append(obj)

 doors,door_index,_,_=topology(m);floors,floor_index,_,_=floor_topology(m);meta=art['textures'];shadebase=art['shade_base'];fallback=next(iter(meta.values()))
 def tex(n):return meta.get(n,meta.get('STONE',fallback))
 exits=[[] for _ in m.sectors];bound=[]
 for i,l in enumerate(m.lines):
  right,left=m.line_sectors(l)
  if right==left:continue
  for current,other,side,rev in ((right,left,l.right,False),(left,right,l.left,True)):
   if current is None or side==65535:continue
   a,b=m.vertices[l.a],m.vertices[l.b]
   if rev:a,b=b,a
   dx,dy=b[0]-a[0],b[1]-a[1]
   if not(dx or dy):continue
   ox,oy,upper,lower,mid,_=m.sides[side]
   # A closed door is usually encoded as a two-sided line with an upper texture.
   mids=mid if mid!='-' else upper if upper!='-' else lower
   upp=upper if upper!='-' else mids;low=lower if lower!='-' else mids
   n=-1 if other is None else other
   nf,nc=(0,0) if n<0 else (m.sectors[n].floor,m.sectors[n].ceiling)
   mask=masked_meta.get(mid) if n>=0 else None
   maskdesc=(masked_offset+mask[0],mask[1],mask[2],1 if l.flags&16 else 0) if mask else (-1,0,0,0)
   desc=(i,n,nf,nc,ox,oy,*tex(mids),*tex(upp),*tex(low),*maskdesc)
   j=len(bound);bound.append(desc);exits[current].append((*a,dx,dy,round(math.hypot(dx,dy)),BND_BASE+j))
 EXIT_BASE=BND_BASE+len(bound);INFO_BASE=EXIT_BASE+len(m.sectors);NODE_BASE=INFO_BASE+len(m.sectors);LEAF_BASE=NODE_BASE+len(m.nodes);SPRSEC_BASE=LEAF_BASE+len(m.subsectors);E_DESC_BASE=SPRSEC_BASE+len(m.sectors);E_ITER=E_DESC_BASE+len(monster_list);E_QUERY=E_ITER+1;E_INIT=E_ITER+2;P_QUERY=E_ITER+3
 focal=round(width*.65)
 # Only outgoing lines of the current sector are tested. Their orientations
 # are normalized with the current sector on the right. den<0 means exit.
 a=[]
 for i in (DESC,LEN,LY,LX,AY,AX):a+=wr(i)
 a+=put(DEN,cross(rd(DX),rd(DY),rd(LX),rd(LY)))
 a+=rd(DEN)+push(0)+op('LT')+op('IF')
 a+=put(DEN,rd(DEN)+op('NEG'))
 a+=put(NUM,cross(sub(rd(AX),rd(X)),sub(rd(AY),rd(Y)),rd(LX),rd(LY))+op('NEG'))
 a+=put(UN,cross(sub(rd(AX),rd(X)),sub(rd(AY),rd(Y)),rd(DX),rd(DY))+op('NEG'))
 a+=rd(NUM)+push(0)+op('GT')+rd(UN)+push(0)+op('GTEQ')+op('AND')+rd(UN)+rd(DEN)+op('LT')+op('AND')+op('IF')
 a+=put(ORDER,div(prod(rd(NUM),push(128)),rd(DEN)))
 a+=rd(ORDER)+rd(LASTORDER)+op('GT')+rd(ORDER)+rd(BESTORDER)+op('LT')+rd(ORDER)+rd(BESTORDER)+op('EQ')+rd(DESC)+rd(HIT)+op('LT')+op('AND')+op('OR')+op('AND')+op('IF')
 a+=put(BESTORDER,rd(ORDER))+put(BEST,mx(div(rd(ORDER),push(256)),push(1)))+put(HIT,rd(DESC))+put(U,mul(div(rd(UN),rd(DEN)),rd(LEN)))
 a+=op('EIF')+op('EIF')+op('EIF')
 f=define(WALL,a)
 # Descriptor IDs are loaded only for the winning intersection, not every line.
 for j,d in enumerate(bound):
  code=[]
  for reg,v in zip((HITLINE,NEXT,NF,NC,OX,OY,MB,MW,MH,UB,UW,UH,LB,LW,LH,MASKBASE,MASKW,MASKH,MASKPEG),d):code+=put(reg,imm(v))
  code+=put(DHEIGHT,push(0))
  n=d[1]
  if n in floor_index:
   i=floor_index[n];code+=put(NF,sub(rd(NF),mn(rd(FLOORBASE+i)+op('ABS'),push(floors[i].delta))))
  if n in door_index:
   i=door_index[n];code+=put(DHEIGHT,mn(rd(DOORBASE+i)+op('ABS'),push(doors[i].delta)))+put(NC,add(rd(NC),rd(DHEIGHT)))
  f+=define(BND_BASE+j,code)
 for j,lines in enumerate(exits):
  code=[];groups={0:[],1:[],2:[],3:[],4:[]}
  for l in lines:
   dx,dy=l[2:4]
   kind=(1 if dy>0 else 2) if dx==0 else ((3 if dx>0 else 4) if dy==0 else 0)
   groups[kind].append(l)
  for kind,ls in groups.items():
   if not ls:continue
   if kind:
    reg=DX if kind<=2 else DY
    # vertical +Y exits face -X; horizontal +X exits face +Y.
    test='LT' if kind in (1,4) else 'GT'
    code+=rd(reg)+push(0)+op(test)+op('IF')
   for l in ls:
    for val in l:code+=imm(val)
    code+=call(WALL)
   if kind:code+=op('EIF')
  f+=define(EXIT_BASE+j,code)
 for j,sec in enumerate(m.sectors):
  code=put(SF,imm(sec.floor))+put(SC,imm(sec.ceiling))
  if j in floor_index:
   i=floor_index[j];code+=put(SF,sub(rd(SF),mn(rd(FLOORBASE+i)+op('ABS'),push(floors[i].delta))))
  if j in door_index:
   i=door_index[j];code+=put(SC,add(rd(SC),mn(rd(DOORBASE+i)+op('ABS'),push(doors[i].delta))))
  code+=put(FFLAT,imm(tex('FLAT:'+sec.floor_tex)[0]))+put(CFLAT,imm(tex('FLAT:'+sec.ceiling_tex)[0]))
  code+=put(LIGHT,push(max(1,min(7,round(sec.light/32)+1))))
  f+=define(INFO_BASE+j,code)
 # Native BSP start sector.
 def child(n):return LEAF_BASE+(n&32767) if n&32768 else NODE_BASE+n
 for j,node in enumerate(m.nodes):
  x,y,dx,dy,*_,right,left=node
  code=cross(imm(dx),imm(dy),sub(rd(X),imm(x)),sub(rd(Y),imm(y)))+push(0)+op('GT')+op('IF')+call(child(left))+op('ELSE')+call(child(right))+op('EIF')
  f+=define(NODE_BASE+j,code)
 for j,(n,first) in enumerate(m.subsectors):
  seg=m.segs[first];l=m.lines[seg[3]];side=l.left if seg[4] else l.right
  if side==65535:side=l.right if l.right!=65535 else l.left
  f+=define(LEAF_BASE+j,put(SEC0,push(m.sides[side][-1])))
 f+=define(QUERY,put(BEST,push(FAR))+put(BESTORDER,imm(FAR*4))+put(HIT,push(-1))+add(rd(SEC),push(EXIT_BASE))+op('CALL')+rd(HIT)+push(0)+op('GTEQ')+op('IF')+rd(HIT)+op('CALL')+op('EIF'))
 # Native atlas sampler: 32x32 tile, repeat period in world units, CVT texels.
 # Inputs texture offset, world X,Y, wrap width,height. Result is shaded index.
 a=wr(RY)+wr(RX)+wr(CURY)+wr(CURX)+wr(TS)
 def tiled(reg,period):
  # floor(32*v/period) modulo 32, without a wrap-division and branch.
  # All atlas periods are multiples of 8, so 26.6 truncation cannot lose
  # the negative fractional part for these integral world coordinates.
  scaled=mul(div(mul(rd(reg),push(2048)),rd(period))+op('FLOOR'),push(2))
  return div(scaled+op('DUP')+op('FLOOR')+op('SUB'),push(128))
 a+=put(ATX,tiled(CURX,RX))+put(ATY,tiled(CURY,RY))
 a+=put(TV,add(add(rd(TS),mul(rd(ATY),push(32*64))),rd(ATX))+op('RCVT'))
 a+=add(add(imm(shadebase),mul(rd(SHADE),push(256*64))),rd(TV))+op('RCVT')
 f+=define(TEX,a)
 # For flat textures wrapping at 64 units, FLOOR already supplies the
 # integral multiple of 64, with exact behavior even for negatives.
 def flatcoord(reg):return div(sub(rd(reg),rd(reg)+op('FLOOR')),push(128))
 a=wr(CURY)+wr(CURX)+wr(TS)
 a+=add(add(rd(TS),mul(flatcoord(CURY),push(2048))),flatcoord(CURX))+op('RCVT')+wr(TV)
 a+=add(add(imm(shadebase),mul(rd(SHADE),push(16384))),rd(TV))+op('RCVT')
 f+=define(FLATTEX,a)
 def flat_sample(sign):
  texreg=FFLAT if sign<0 else CFLAT
  denom=sub(push(height//2),rd(ROW)) if sign<0 else sub(rd(ROW),push(height//2))
  aa=put(FLDIST,clamp(div(rd(PLANENUM),mul(mx(denom,push(1)),push(4096))),1,WORLD_FAR))
  aa+=put(SHADE,clamp(sub(rd(LIGHT),mul(div(rd(FLDIST),push(384))+op('FLOOR'),push(1))),1,7))
  # Calculate a wrapped coordinate directly on stack: eliminate the
  # sampler's repeated argument stores, function dispatch and pixel store.
  def coord(origin,direction):return div(add(rd(origin),mul(mul(rd(direction),rd(FLDIST)),push(8)))+op('DUP')+op('FLOOR')+op('SUB'),push(128))
  texel=add(add(rd(texreg),mul(coord(Y,DY),push(2048))),coord(X,DX))+op('RCVT')
  aa+=rd(POINT)+add(add(imm(shadebase),mul(rd(SHADE),push(16384))),texel)+op('RCVT')+op('SCFS')
  return aa
 finish=put(POINT,add(rd(POINT),rd(TILEWIDTH)))+put(ROW,add(rd(ROW),push(1)))
 f+=define(FLOORPIX,flat_sample(-1)+finish)
 f+=define(CEILPIX,flat_sample(1)+finish)
 # Wall sample uses an already accumulated numerator; no intermediate
 # world-Y or palette-index storage is required.
 coord=sub(rd(WOFF),div(rd(WALLNUM),imm(focal*256)))
 scaled=mul(div(mul(coord,push(2048)),rd(RY))+op('FLOOR'),push(2))
 at_y=div(scaled+op('DUP')+op('FLOOR')+op('SUB'),push(128))
 texel=add(rd(TBASE),mul(at_y,push(2048)))+op('RCVT')
 a=rd(POINT)+add(rd(SBASE),texel)+op('RCVT')+op('SCFS')+put(WALLNUM,add(rd(WALLNUM),rd(BEST)))+finish
 f+=define(WALLPIX,a)
 # Dispatch and calculate invariant span values once, then use the stock
 # interpreter's LOOPCALL instead of a recursive binary CALL tree.
 a=wr(HI)+wr(LO)+wr(MODE)
 a+=rd(TESTONLY)+op('NOT')+rd(LO)+rd(HI)+op('LT')+op('AND')+op('IF')
 a+=put(ROW,rd(LO))+put(POINT,add(mul(rd(LO),rd(TILESTRIDE)),sub(rd(COL),rd(STARTCOL))))+put(915,sub(rd(HI),rd(LO)))
 a+=rd(MODE)+push(2)+op('EQ')+op('IF')
 a+=put(CURX,add(rd(U),rd(OX)))+put(RX,rd(TW))+put(RY,rd(TH))
 a+=put(TBASE,add(rd(TB),tiled(CURX,RX)))
 a+=put(SHADE,clamp(sub(rd(LIGHT),mul(div(rd(BEST),push(1536))+op('FLOOR'),push(1))),1,7))
 a+=put(SBASE,add(imm(shadebase),mul(rd(SHADE),push(16384))))
 a+=put(WALLNUM,prod(sub(rd(ROW),push(height//2)),rd(BEST)))+put(WOFF,add(sub(rd(SC),rd(EYE)),rd(OY)))
 a+=rd(915)+push(WALLPIX)+op('LOOPCALL')
 a+=op('ELSE')+rd(MODE)+push(0)+op('EQ')+op('IF')
 a+=put(PLANENUM,prod(sub(rd(EYE),rd(SF)),push(focal)))+rd(915)+push(FLOORPIX)+op('LOOPCALL')
 a+=op('ELSE')+put(PLANENUM,prod(sub(rd(SC),rd(EYE)),push(focal)))+rd(915)+push(CEILPIX)+op('LOOPCALL')+op('EIF')+op('EIF')+op('EIF')
 f+=define(FILLRANGE,a)
 def fill(mode,lo,hi):return push(mode)+lo+hi+call(FILLRANGE)
 def texture(which):
  return sum((put(t,rd(s)) for t,s in zip((TB,TW,TH),which)),[])
 project=lambda z:clamp(add(push(height//2),div(prod(sub(rd(z),rd(EYE)),push(focal)),mul(rd(BEST),push(1024)))),0,height)
 # Candidate sprites are discovered only in sectors the native ray actually
 # traverses. Their projected bounds are clipped by the current portal.
 # A later sprite pass resolves depth between transparent billboards.
 def sprproject(z):return add(push(height//2),div(prod(sub(z,rd(EYE)),push(focal)),mul(rd(SPRT),push(1024))))
 a=[]
 for r in (SPRA,SPRH,SPRW,SPRZ,SPRY,SPRX):a+=wr(r)
 a+=put(SPRX,sub(rd(SPRX),rd(X)))+put(SPRY,sub(rd(SPRY),rd(Y)))
 a+=put(SPRFOR,mul(add(mul(rd(SPRX),rd(C)),mul(rd(SPRY),rd(S))),push(8)))
 a+=put(SPRT,mul(rd(SPRFOR),push(256)))
 a+=rd(SPRT)+mx(rd(LAST),push(8))+op('GT')+rd(SPRT)+rd(BEST)+op('LT')+op('AND')+rd(SPRCOUNT)+push(75)+op('LT')+op('AND')+op('IF')
 a+=put(SPRSIDE,mul(sub(mul(rd(SPRY),rd(C)),mul(rd(SPRX),rd(S))),push(8)))
 a+=put(SPRU,add(sub(mul(mul(rd(OFF),rd(SPRFOR)),push(8)),rd(SPRSIDE)),div(rd(SPRW),push(128))))
 a+=rd(SPRU)+push(0)+op('GTEQ')+rd(SPRU)+rd(SPRW)+op('LT')+op('AND')+op('IF')
 a+=put(SPRBT,sprproject(rd(SPRZ)))+put(SPRTP,sprproject(add(rd(SPRZ),rd(SPRH))))
 a+=put(SPRLO,mx(rd(CL),mx(rd(SPRBT),push(0))))+put(SPRHI,mn(rd(CH),mn(rd(SPRTP),push(height))))
 a+=rd(SPRLO)+rd(SPRHI)+op('LT')+op('IF')
 a+=put(SPRTX,clamp(mul(div(prod(rd(SPRU),push(32)),rd(SPRW))+op('FLOOR'),push(1)),0,31))
 a+=rd(EMISSIVE)+op('IF')+put(SPRSHADE,push(7))+op('ELSE')+put(SPRSHADE,clamp(sub(rd(LIGHT),mul(div(rd(SPRT),push(1536))+op('FLOOR'),push(1))),1,7))+op('EIF')
 a+=put(SPRPTR,add(push(SPR_LIST),prod(rd(SPRCOUNT),push(7))))
 for k,v in enumerate((rd(SPRT),add(rd(SPRA),rd(SPRTX)),rd(SPRBT),rd(SPRTP),rd(SPRLO),rd(SPRHI),add(imm(shadebase),mul(rd(SPRSHADE),push(16384))))):a+=add(rd(SPRPTR),push(k))+v+op('WS')
 a+=put(SPRCOUNT,add(rd(SPRCOUNT),push(1)))+op('EIF')+op('EIF')+op('EIF')
 f+=define(SPR_CHECK,a)
 # Two-sided masked middle textures (railings, bars, vines). Keep the
 # actual transparent texels and composite them like sprites at wall depth.
 a=rd(MASKBASE)+push(0)+op('GTEQ')+rd(SPRCOUNT)+push(75)+op('LT')+op('AND')+rd(CL)+rd(CH)+op('LT')+op('AND')+op('IF')
 a+=put(SPRT,rd(BEST))
 a+=rd(MASKPEG)+op('IF')+put(SPRZ,add(add(mx(rd(SF),rd(NF)),rd(MASKH)),rd(OY)))+op('ELSE')+put(SPRZ,add(mn(rd(SC),rd(NC)),rd(OY)))+op('EIF')
 a+=put(SPRTP,sprproject(rd(SPRZ)))+put(SPRBT,sprproject(sub(rd(SPRZ),rd(MASKH))))
 a+=put(SPRLO,mx(rd(CL),mx(rd(SPRBT),push(0))))+put(SPRHI,mn(rd(CH),mn(rd(SPRTP),push(height))))
 a+=rd(SPRLO)+rd(SPRHI)+op('LT')+op('IF')
 a+=put(CURX,add(rd(U),rd(OX)))+put(RX,rd(MASKW))+put(SPRTX,tiled(CURX,RX))
 a+=put(SPRSHADE,clamp(sub(rd(LIGHT),mul(div(rd(SPRT),push(1536))+op('FLOOR'),push(1))),1,7))
 a+=put(SPRPTR,add(push(SPR_LIST),prod(rd(SPRCOUNT),push(7))))
 for k,v in enumerate((rd(SPRT),add(rd(MASKBASE),rd(SPRTX)),rd(SPRBT),rd(SPRTP),rd(SPRLO),rd(SPRHI),add(imm(shadebase),mul(rd(SPRSHADE),push(16384))))):a+=add(rd(SPRPTR),push(k))+v+op('WS')
 a+=put(SPRCOUNT,add(rd(SPRCOUNT),push(1)))+op('EIF')+op('EIF')
 f+=define(MASK_CHECK,a)
 def hasbit(reg,mask):
  q=mul(div(rd(reg),push(mask))+op('FLOOR'),push(1))
  return sub(q,mul(div(q,push(2))+op('FLOOR'),push(2)))
 for j,objects in enumerate(sprite_sectors):
  code=[]
  for obj in objects:
   def sprite_call(name):
    texid,w,h=sprite_tiles[name];z=[]
    for v in (obj.x,obj.y):z+=imm(v)
    z+=rd(SF)
    for v in (w,h,sprite_offset+texid):z+=imm(v)
    return z+call(SPR_CHECK)
   pi=pickindex.get(obj.source);ei=enemyindex.get(obj.source)
   if pi is not None:code+=hasbit(PICKBASE+pi//12,1<<(pi%12))+push(0)+op('EQ')+op('IF')
   if ei is not None:
    code+=rd(ENEMYBASE+ei)+push(0)+op('GT')+op('IF')+sprite_call(sprite_types[obj.type])+op('ELSE')
    dead={3004:'possl0',9:'sposl0',3001:'trool0',3002:'sargl0',58:'sargl0'}.get(obj.type,'trool0')
    code+=sprite_call(dead)+op('EIF')
   else:code+=sprite_call(sprite_types[obj.type])
   if pi is not None:code+=op('EIF')
  f+=define(SPRSEC_BASE+j,code)
 # Enemy coordinates and current sectors come from the native state font.
 # Each strip builds a tiny linked list per sector once, then each ray only
 # examines enemies within the sectors that ray actually traverses.
 for i,obj in enumerate(monster_list):
  def dynsprite(name):
   texid,w,h=sprite_tiles[name]
   return rd(EXBASE+i)+rd(EYBASE+i)+rd(SF)+imm(w)+imm(h)+imm(sprite_offset+texid)+call(SPR_CHECK)
  living=sprite_types.get(obj.type,'sarga1');dead={3004:'possl0',9:'sposl0',3001:'trool0',3002:'sargl0',58:'sargl0'}.get(obj.type,'trool0')
  attack={3004:'possf1',9:'sposf1',3001:'troof1',3002:'sargf1',58:'sargf1'}.get(obj.type,living)
  code=rd(ENEMYBASE+i)+push(0)+op('GT')+op('IF')+rd(ATTACKBASE+i)+push(0)+op('GT')+op('IF')+dynsprite(attack)+op('ELSE')+dynsprite(living)+op('EIF')+op('ELSE')+dynsprite(dead)+op('EIF')
  f+=define(E_DESC_BASE+i,code)
 a=add(rd(E_CURSOR),push(E_DESC_BASE))+op('CALL')+put(E_CURSOR,add(rd(E_CURSOR),push(E_NEXT))+op('RS'))
 f+=define(E_ITER,a)
 a=put(E_CURSOR,add(rd(SEC),push(E_HEAD))+op('RS'))+rd(E_CURSOR)+push(0)+op('GTEQ')+op('IF')+add(rd(SEC),push(E_COUNT))+op('RS')+push(E_ITER)+op('LOOPCALL')+op('EIF')
 f+=define(E_QUERY,a)
 a=[]
 for i in range(len(monster_list)):
  sec=clamp(rd(ESBASE+i),0,len(m.sectors)-1)
  a+=put(E_NEXT+i,add(push(E_HEAD),sec)+op('RS'))+add(push(E_HEAD),sec)+push(i)+op('WS')
  a+=add(push(E_COUNT),sec)+op('DUP')+op('RS')+push(1)+op('ADD')+op('WS')
 f+=define(E_INIT,a)
 a=put(EMISSIVE,push(1))
 for p in range(PROJECTILES):
  b=PBASE+p*P_FIELDS
  a+=rd(b)+push(0)+op('GT')+rd(b+7)+rd(SEC)+op('EQ')+op('AND')+op('IF')
  def ball(name):
   tile,w,h=sprite_tiles[name]
   return rd(b+1)+rd(b+2)+sub(rd(b+3),push(h//2))+imm(w)+imm(h)+imm(sprite_offset+tile)+call(SPR_CHECK)
  a+=sub(rd(b),mul(div(rd(b),push(2))+op('FLOOR'),push(2)))+op('IF')+ball('bal1a0')+op('ELSE')+ball('bal1b0')+op('EIF')+op('EIF')
 a+=put(EMISSIVE,push(0))
 f+=define(P_QUERY,a)
 # Draw one sprite row if the sampled texel is opaque and nearer than
 # the previous sprite at the same pixel. Geometry was already clipped.
 a=add(push(SPR_DEPTH),rd(SPRROW))+op('RS')+rd(SPRT)+op('GT')+op('IF')
 a+=put(SPRTY,clamp(mul(div(prod(sub(rd(SPRTP),rd(SPRROW)),push(32)),mx(sub(rd(SPRTP),rd(SPRBT)),push(1)))+op('FLOOR'),push(1)),0,31))
 a+=put(SPRPIX,add(rd(SPRA),mul(rd(SPRTY),push(2048)))+op('RCVT'))
 a+=rd(SPRPIX)+push(256)+op('LT')+op('IF')
 a+=add(rd(SPRSHADE),rd(SPRPIX))+op('RCVT')+wr(SPRPIX)
 a+=add(mul(rd(SPRROW),rd(TILESTRIDE)),sub(rd(COL),rd(STARTCOL)))+rd(SPRPIX)+op('SCFS')
 a+=add(push(SPR_DEPTH),rd(SPRROW))+rd(SPRT)+op('WS')+op('EIF')+op('EIF')
 a+=put(SPRROW,add(rd(SPRROW),push(1)))
 f+=define(SPR_ROW,a)
 a=put(SPRPTR,add(push(SPR_LIST),prod(rd(SPRIDX),push(7))))
 for k,r in enumerate((SPRT,SPRA,SPRBT,SPRTP,SPRLO,SPRHI,SPRSHADE)):a+=put(r,add(rd(SPRPTR),push(k))+op('RS'))
 a+=put(SPRROW,rd(SPRLO))+sub(rd(SPRHI),rd(SPRLO))+push(SPR_ROW)+op('LOOPCALL')+put(SPRIDX,add(rd(SPRIDX),push(1)))
 f+=define(SPR_DRAW,a)
 # The first-person weapon is a native transparent sprite overlay.
 pistol=sprite_offset+sprite_tiles['pisga0'][0];pistol_flash=sprite_offset+sprite_tiles['pisgb0'][0];pw=round(width*.27);ph=round(height*.47);px=width//2-pw//2
 a=put(SPRTY,clamp(mul(div(prod(sub(push(ph-1),rd(SPRROW)),push(32)),push(ph))+op('FLOOR'),push(1)),0,31))
 a+=put(SPRPIX,add(add(rd(SPRA),rd(SPRTX)),mul(rd(SPRTY),push(2048)))+op('RCVT'))
 a+=rd(SPRPIX)+push(256)+op('LT')+op('IF')+add(mul(rd(SPRROW),rd(TILESTRIDE)),sub(rd(COL),rd(STARTCOL)))+rd(SPRPIX)+op('SCFS')+op('EIF')
 a+=put(SPRROW,add(rd(SPRROW),push(1)))
 f+=define(HUD_ROW,a)
 # Fullbright native muzzle flash; separate transparent Freedoom sprite.
 muzzle=sprite_offset+sprite_tiles['pisfa0'][0];mw=round(width*.18);mx0=width//2-mw//2
 mbot=max(0,ph-round(height*.12));mtop=min(height,ph+round(height*.24));mh=mtop-mbot
 a=put(SPRTY,clamp(mul(div(prod(sub(push(mtop-1),rd(SPRROW)),push(32)),push(mh))+op('FLOOR'),push(1)),0,31))
 a+=put(SPRPIX,add(add(imm(muzzle),rd(SPRTX)),mul(rd(SPRTY),push(2048)))+op('RCVT'))
 a+=rd(SPRPIX)+push(256)+op('LT')+op('IF')+add(mul(rd(SPRROW),rd(TILESTRIDE)),sub(rd(COL),rd(STARTCOL)))+rd(SPRPIX)+op('SCFS')+op('EIF')
 a+=put(SPRROW,add(rd(SPRROW),push(1)))
 f+=define(MUZZLE_ROW,a)
 # Tint existing native palette-index outline points only when damaged.
 a=rd(POINT)+op('DUP')+['GC[0]']+rd(TINTBASE)+op('ADD')+op('RCVT')+op('SCFS')+put(POINT,add(rd(POINT),rd(TILEWIDTH)))
 f+=define(TINT_ROW,a)
 # Render front to back until the entire vertical window is occluded. Solid
 # surfaces terminate a ray; upper/lower spans progressively narrow portals.
 a=rd(CL)+rd(CH)+op('LT')+op('IF')+call(QUERY)
 a+=rd(HIT)+push(0)+op('LT')+op('IF')
 a+=put(MISS,push(1))+fill(0,rd(CL),mn(rd(CH),push(height//2)))+fill(1,mx(rd(CL),push(height//2)),rd(CH))+put(CL,rd(CH))
 a+=op('ELSE')
 a+=rd(TESTONLY)+op('NOT')+op('IF')+add(rd(SEC),push(SPRSEC_BASE))+op('CALL')+call(E_QUERY)+call(P_QUERY)+op('EIF')
 a+=rd(COUNT)+push(0)+op('EQ')+op('IF')+put(SAVED_FIRST,rd(BEST))+op('EIF')
 a+=put(COUNT,add(rd(COUNT),push(1)))+put(LASTLINE,rd(HITLINE))
 a+=put(PF,project(SF))+put(PC,project(SC))
 a+=fill(0,rd(CL),mn(rd(CH),rd(PF)))+fill(1,mx(rd(CL),rd(PC)),rd(CH))
 a+=put(CL,mx(rd(CL),rd(PF)))+put(CH,mn(rd(CH),rd(PC)))
 a+=rd(CL)+rd(CH)+op('LT')+op('IF')
 # Closed or one-sided portal: mid image and terminate.
 a+=rd(NEXT)+push(0)+op('LT')+mn(rd(SC),rd(NC))+mx(rd(SF),rd(NF))+op('LTEQ')+op('OR')+op('IF')
 a+=texture((MB,MW,MH))+fill(2,rd(CL),rd(CH))+put(CL,rd(CH))
 a+=op('ELSE')
 a+=put(TF,project(NF))+put(TC,project(NC))
 # Only draw positive-sized wall strips for a higher floor or lower ceiling.
 a+=rd(NF)+rd(SF)+op('GT')+op('IF')+texture((LB,LW,LH))+fill(2,rd(CL),mn(rd(CH),rd(TF)))+put(CL,mx(rd(CL),rd(TF)))+op('EIF')
 a+=rd(NC)+rd(SC)+op('LT')+op('IF')+texture((UB,UW,UH))+put(OY,add(rd(OY),rd(DHEIGHT)))+fill(2,mx(rd(CL),rd(TC)),rd(CH))+put(CH,mn(rd(CH),rd(TC)))+op('EIF')
 a+=rd(TESTONLY)+op('NOT')+op('IF')+call(MASK_CHECK)+op('EIF')
 a+=put(LAST,rd(BEST))+put(LASTORDER,rd(BESTORDER))+put(SEC,rd(NEXT))+add(rd(SEC),push(INFO_BASE))+op('CALL')
 a+=op('EIF')+op('EIF')+op('EIF')+op('EIF')
 f+=define(STEP,a)
 # Stop scheduling groups of four portal tests after the ray is fully occluded.
 def steps():
  block=call(STEP)*4
  return block+(rd(CL)+rd(CH)+op("LT")+op("IF")+block)*(MAX_PORTALS//4-1)+op("EIF")*(MAX_PORTALS//4-1)
 a=put(OFF,add(add(rd(COL),push(OFFSETS))+op('RS'),rd(JITTER)))
 a+=put(DX,sub(rd(C),mul(mul(rd(S),rd(OFF)),push(8))))+put(DY,add(rd(S),mul(mul(rd(C),rd(OFF)),push(8))))
 a+=put(SEC,rd(SEC0))
 a+=rd(JITTER)+push(0)+op('NEQ')+op('IF')
 a+=put(SAVEX,rd(X))+put(SAVEY,rd(Y))+put(SAVESEC,rd(SEC0))
 # DX/DY are 9-bit fixed-point, 16/64 gives 128 world units; use
 # two successive fixed multiplies for a two-world-unit displacement.
 a+=put(X,add(rd(SAVEX),mul(mul(rd(DX),push(16)),push(1))))+put(Y,add(rd(SAVEY),mul(mul(rd(DY),push(16)),push(1))))
 for pos,dir in ((X,DX),(Y,DY)):
  a+=rd(dir)+push(0)+op('GT')+op('IF')+put(pos,add(rd(pos),push(1)))+op('ELSE')+rd(dir)+push(0)+op('LT')+op('IF')+put(pos,sub(rd(pos),push(1)))+op('EIF')+op('EIF')
 a+=call(NODE_BASE+len(m.nodes)-1)+put(SEC,rd(SEC0))+put(SEC0,rd(SAVESEC))+op('EIF')
 a+=add(rd(SEC),push(INFO_BASE))+op('CALL')
 a+=put(CL,push(0))+put(CH,push(height))+put(LAST,push(0))+put(LASTORDER,push(0))+put(COUNT,push(0))+put(SAVED_FIRST,push(FAR))+put(LASTLINE,push(-1))+put(OVERFLOW,push(0))+put(MISS,push(0))+put(SPRCOUNT,push(0))
 f+=define(RAYSET,a)
 a=put(JITTER,push(0))+call(RAYSET)
 # Native span fills write their palette indices directly to the output
 # glyph. Any corner retry overwrites the entire column.
 a+=steps()
 # Degenerate vertex crossings: retry the entire column with tiny subpixel perturbations.
 for jit in (2,-3,5):
  a+=rd(MISS)+op('IF')+put(JITTER,push(jit))+call(RAYSET)+steps()+put(X,rd(SAVEX))+put(Y,rd(SAVEY))+op('EIF')
 a+=rd(CL)+rd(CH)+op('LT')+op('IF')+put(OVERFLOW,push(1))+fill(0,rd(CL),mn(rd(CH),push(height//2)))+fill(1,mx(rd(CL),push(height//2)),rd(CH))+op('EIF')
 # Composite sprites after native wall/plane spans are complete.
 a+=rd(SPRCOUNT)+push(0)+op('GT')+op('IF')
 for row in range(height):a+=put(SPR_DEPTH+row,push(FAR))
 a+=put(SPRIDX,push(0))+rd(SPRCOUNT)+push(SPR_DRAW)+op('LOOPCALL')+op('EIF')
 a+=rd(COL)+push(px)+op('GTEQ')+rd(COL)+push(px+pw)+op('LT')+op('AND')+op('IF')
 a+=put(SPRTX,clamp(mul(div(prod(sub(rd(COL),push(px)),push(32)),push(pw))+op('FLOOR'),push(1)),0,31))
 a+=rd(FLASHREG)+push(0)+op('GT')+op('IF')+put(SPRA,imm(pistol_flash))+op('ELSE')+put(SPRA,imm(pistol))+op('EIF')+put(SPRROW,push(0))+push(ph,HUD_ROW)+op('LOOPCALL')+op('EIF')
 a+=rd(FLASHREG)+push(0)+op('GT')+rd(COL)+push(mx0)+op('GTEQ')+op('AND')+rd(COL)+push(mx0+mw)+op('LT')+op('AND')+op('IF')
 a+=put(SPRTX,clamp(mul(div(prod(sub(rd(COL),push(mx0)),push(32)),push(mw))+op('FLOOR'),push(1)),0,31))
 a+=put(SPRROW,push(mbot))+push(mh,MUZZLE_ROW)+op('LOOPCALL')+op('EIF')
 a+=rd(HURTREG)+push(0)+op('GT')+op('IF')
 a+=put(TINTBASE,imm(hurtbase))+rd(HURTREG)+push(3)+op('GT')+op('IF')+put(TINTBASE,add(rd(TINTBASE),push(256)))+op('EIF')
 a+=put(POINT,sub(rd(COL),rd(STARTCOL)))+push(height,TINT_ROW)+op('LOOPCALL')+op('EIF')
 # Glyph stores a row-major tile; span fills have already written it.
 a+=put(COL,add(rd(COL),push(1)));f+=define(COLUMN,a)
 setup=['SVTCA[0]']+op('GETVARIATION')
 for i in reversed(range(PROJECTILES*P_FIELDS)):setup+=wr(PBASE+i)
 for i in reversed(range(len(monster_list))):setup+=wr(ATTACKBASE+i)
 for base in (ALERTBASE,ESBASE,EYBASE,EXBASE):
  for i in reversed(range(len(monster_list))):setup+=wr(base+i)
 for i in reversed(range(len(floors))):setup+=wr(FLOORBASE+i)
 for i in reversed(range(len(monster_list))):setup+=wr(ENEMYBASE+i)
 setup+=wr(HURTREG)+wr(FLASHREG)
 for i in reversed(range(pickblocks)):setup+=wr(PICKBASE+i)
 for i in reversed(range(len(doors))):setup+=wr(DOORBASE+i)
 setup+=wr(A)+wr(Y)+wr(X)
 setup+=put(EMISSIVE,push(0))+put(C,add(rd(A),push(COS))+op('RS'))+put(S,add(rd(A),push(SIN))+op('RS'))
 setup+=call(NODE_BASE+len(m.nodes)-1)+put(SEC,rd(SEC0))+add(rd(SEC),push(INFO_BASE))+op('CALL')+put(EYE,add(rd(SF),push(41)))
 def shape(n):
  p=TTGlyphPen(None)
  for i in range(n//4):
   x=i%64*4;y=i//64*4;p.moveTo((x,y));p.lineTo((x+1,y));p.lineTo((x+1,y+1));p.lineTo((x,y+1));p.closePath()
  return p.glyph()
 frames={};charmap={}
 view_base,debug_base,half_base,quarter_base=(0xe310,0xe330,0xe380,0xe3c0) if width<=256 else (0xe500,0xe600,0xe700,0xe800)
 # Prefer eight-column strips; narrower alternate glyphs keep very complex
 # frames within stock FreeType's instruction limit. All use the identical
 # native COLUMN function and same pixel coordinates.
 for tile,base_code,label in ((TILE,view_base,'strip'),(4,half_base,'half'),(2,quarter_base,'quarter')):
  for strip in range(width//tile):
   name=f'{label}{strip}';g=shape(tile*height)
   g.program=program(setup+call(E_INIT)+put(TESTONLY,push(0))+put(TILEWIDTH,push(tile))+put(TILESTRIDE,push(tile*64))+put(COL,push(strip*tile))+put(STARTCOL,push(strip*tile))+call(COLUMN)*tile)
   frames[name]=g;charmap[base_code+strip]=name
 # Debug glyph: run the same portal walking and clipping, but skip raster.
 # Output first depth, last line ID, traversed boundary count and remaining
 # vertical window (=0 for complete, >0 for portal-limit exhaustion).
 debug={}
 for strip in range(width//TILE):
  dg=shape(TILE*4);d=setup+put(TESTONLY,push(1))+put(COL,push(strip*TILE))
  for i in range(TILE):
   d+=put(JITTER,push(0))+call(RAYSET)+steps()
   for jit in (2,-3,5):d+=rd(MISS)+op('IF')+put(JITTER,push(jit))+call(RAYSET)+steps()+put(X,rd(SAVEX))+put(Y,rd(SAVEY))+op('EIF')
   for j,reg in enumerate((SAVED_FIRST,LASTLINE,COUNT)):d+=push(i*4+j)+rd(reg)+op('SCFS')
   d+=push(i*4+3)+add(mx(sub(rd(CH),rd(CL)),push(0)),mul(rd(MISS),push(4096)))+op('SCFS')+put(COL,add(rd(COL),push(1)))
  dg.program=program(d);debug[f'debug{strip}']=dg
 fb=FontBuilder(1024,isTTF=True);fb.setupGlyphOrder(['.notdef']+list(debug)+list(frames));fb.setupCharacterMap({**{debug_base+i:f'debug{i}' for i in range(width//TILE)},**charmap})
 fb.setupGlyf({'.notdef':TTGlyphPen(None).glyph(),**debug,**frames})
 fb.setupHorizontalMetrics({n:(1024,0) for n in fb.font.getGlyphOrder()});fb.setupHorizontalHeader(ascent=1024,descent=0)
 fb.setupNameTable({'familyName':'Doom Native TT Portal View','styleName':'Regular'});fb.setupOS2();fb.setupPost()
 fb.setupFvar(axes=[(tag,-16384,0,16384,label) for tag,label in [('XPOS','Player x'),('YPOS','Player y'),('ANGL','Angle')]+[(f'D{i:03d}',f'Door {i}') for i in range(len(doors))]+[(f'P{i:03d}',f'Pickup bits {i}') for i in range(pickblocks)]+[('FLSH','Pistol flash'),('HURT','Damage flash')]+[(f'E{i:03d}',f'Enemy HP {i}') for i in range(len(monster_list))]+[(f'L{i:03d}',f'Floor {i}') for i in range(len(floors))]+[(f'X{i:03d}',f'Enemy x {i}') for i in range(len(monster_list))]+[(f'Y{i:03d}',f'Enemy y {i}') for i in range(len(monster_list))]+[(f'Q{i:03d}',f'Enemy sector {i}') for i in range(len(monster_list))]+[(f'A{i:03d}',f'Enemy awake {i}') for i in range(len(monster_list))]+[(f'K{i:03d}',f'Enemy attack {i}') for i in range(len(monster_list))]+[(f'J{i:03d}',f'Projectile {i}') for i in range(PROJECTILES*P_FIELDS)]],instances=[]);fb.setupGvar({})
 prep=[]
 for j in range(len(m.sectors)):prep+=put(E_HEAD+j,push(-1))+put(E_COUNT+j,push(0))
 for i in range(256):prep+=put(COS+i,push(round(math.cos(i*math.tau/256)*512)))+put(SIN+i,push(round(math.sin(i*math.tau/256)*512)))
 for i in range(width):prep+=put(OFFSETS+i,push(round((2*i+1-width)*392/width)+1))
 for tag,asm in [('prep',prep),('fpgm',f)]:
  table=newTable(tag);table.program=program(asm);fb.font[tag]=table
 cvt=newTable('cvt ');cvt.values=array('h',list(atlas));fb.font['cvt ']=cvt
 fb.font['maxp'].maxStackElements=384;fb.font['maxp'].maxStorage=PBASE+PROJECTILES*P_FIELDS;fb.font['maxp'].maxFunctionDefs=P_QUERY+1;fb.font['maxp'].maxSizeOfInstructions=30000
 fb.font.recalcTimestamp=False;fb.font['head'].created=fb.font['head'].modified=3880992000
 fb.save(out);Path(out).with_name('palette.json').write_text(json.dumps(art['palette'],separators=(',',':')));Path(out).with_suffix('.schema.json').write_text(json.dumps({'width':width,'height':height,'tile':TILE,'door_count':len(doors),'depth_scale':4,'view_base':view_base,'debug_base':debug_base,'half_base':half_base,'quarter_base':quarter_base}));print('native portal font',out,Path(out).stat().st_size,'directed exits',len(bound),'max exits',max(map(len,exits)))
if __name__=='__main__':compile(load(sys.argv[1]),sys.argv[2],*map(int,sys.argv[3:5]))
