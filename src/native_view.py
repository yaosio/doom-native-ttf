"""First native 3D view using actual Doom-format linedefs, not a tile map.

The font casts perspective rays against the original line geometry, uses the
map's BSP to find the player's floor height, projects real sector wall heights,
and outputs palette indexes through its outline. This initial milestone draws
only the nearest conservative static blocking wall; open portal spans, floor
textures, masked midtextures and dynamic doors are subsequent work.
"""
from pathlib import Path
import math,json,sys,hashlib
from array import array
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import newTable
from native_state import op,push,imm,rd,wr,put,add,sub,mul,prod,program,define
from wad import load
W,H=96,72
TILE=16;STARTCOL=696
RANGE=4096;MARCH=32;MARGIN=27
# Native storage registers.
X,Y,A,CS,SN,COL,OFF,DX,DY,EYE,DIST,XX,YY,IX,IY,LAST,BEST,BF,BC,COLOR,U,WALLID=range(22)
AX,AY,LX,LY,RF,RC,LF,LC,MAT0,MAT1,SEG_LEN,DEN,NUM,UN,TEMP,CROSS,DOT,TOP,BOT,ROW,PIX,SHADE,TX,TY,SECTOR,NP=range(22,48)
SECF,SECC=48,49
FFLAT,CFLAT,TB,TW,TH,TOX,TOY,ATX,ATY=range(50,59)
RX1,RY1,OX1,OY1,CHOSEN=range(59,64)
# Additional scratch slots after the 256-entry trig and offset tables.
T0W,T0H,T0X,T0Y,T1W,T1H,T1X,T1Y=680,681,682,683,684,685,686,687
CURX,CURY,PERIOD,VALUE,MOD,TS,TV,FLDIST=688,689,690,691,692,693,694,695
COS,SIN,OFFSETS=64,320,576
WALL,CELL,MARCH_FN,PIXEL,COLUMN,SECTORNODE,SECTORLEAF=0,1,2,3,4,5,6
RAY_FN,TEX_FN,CELL_BASE=7,8,9
def div(a,b):return a+b+op('DIV')
def min_(a,b):return a+b+op('MIN')
def max_(a,b):return a+b+op('MAX')
def clamp(a,lo,hi):return min_(max_(a,push(lo)),push(hi))
def idx(reg):return mul(rd(reg)+op('FLOOR'),push(1))
def cross(a,b,c,d):return sub(prod(a,d),prod(b,c))
def palette_base(k):return 16+k*8
BASE_COLORS=[
 (95,110,122),(139,129,100),(95,105,78),(142,82,50),(106,74,72),(96,79,65),
 (83,108,119),(141,132,119),(88,69,103),(72,100,94),(171,142,93),(107,111,109),
 (144,70,58),(75,75,86),(158,153,140),(122,100,84)]
def palette():
 colors=[(0,0,0),(52,54,57),(33,34,39),(67,66,62),(80,78,73),(39,41,43),(57,58,60),(95,92,84)]
 colors += [(25,27,30)]*8
 for rgb in BASE_COLORS:
  for shade in range(8):
   strength=0.36+shade*.091
   colors.append(tuple(round(c*strength) for c in rgb))
 return colors
def material(tex):
 return palette_base(hashlib.sha256(tex.encode()).digest()[0]%len(BASE_COLORS))
def compile(m,out,width=W,height=H):
 art=Path(out).parent.parent/'assets'/'atlas.json'
 atlas_info=json.loads(art.read_text())
 atlas_data=(art.parent/'atlas.bin').read_bytes()
 texture_meta=atlas_info['textures']
 fallback=next(iter(texture_meta.values()))
 shade_base=atlas_info['shade_base']
 xs,ys=zip(*m.vertices);minx=(min(xs)-64)//64*64;miny=(min(ys)-64)//64*64
 nx=(max(xs)-minx)//64+3;ny=(max(ys)-miny)//64+3
 walls=[]
 for i in m.static_blockers():
  l=m.lines[i];(ax,ay),(bx,by)=m.vertices[l.a],m.vertices[l.b];lx,ly=bx-ax,by-ay
  if not(lx or ly):continue
  r,s=m.line_sectors(l);r=s if r is None else r;s=r if s is None else s
  sr,sl=m.sectors[r],m.sectors[s]
  def tex(side):
   if side==65535:return 'STONE'
   _,_,upper,lower,mid,_=m.sides[side]
   return next((v for v in (mid,upper,lower) if v!='-'),'STONE')
  def art_side(side):
   off,w,h=texture_meta.get(tex(side),texture_meta.get('STONE',fallback))
   ox,oy=m.sides[side][:2] if side!=65535 else (0,0)
   return off,w,h,ox,oy
  off0,w0,h0,ox0,oy0=art_side(l.right);off1,w1,h1,ox1,oy1=art_side(l.left)
  walls.append((ax,ay,lx,ly,sr.floor,sr.ceiling,sl.floor,sl.ceiling,off0,off1,round(math.hypot(lx,ly)),i,w0,h0,ox0,oy0,w1,h1,ox1,oy1))
 cells=[[] for _ in range(nx*ny)]
 for w in walls:
  x,y,dx,dy,*_=w
  for iy in range(max(0,(min(y,y+dy)-MARGIN-miny)//64),min(ny-1,(max(y,y+dy)+MARGIN-miny)//64)+1):
   for ix in range(max(0,(min(x,x+dx)-MARGIN-minx)//64),min(nx-1,(max(x,x+dx)+MARGIN-minx)//64)+1):
    cells[iy*nx+ix].append(w)
 # Ray-segment intersection. Exact signed cross products in 32-bit math.
 a=[]
 for i in (T1Y,T1X,T1H,T1W,T0Y,T0X,T0H,T0W,WALLID,SEG_LEN,MAT1,MAT0,LC,LF,RC,RF,LY,LX,AY,AX):a+=wr(i)
 # TEMP stores signed origin-to-segment numerator, CROSS stores signed den.
 a+=put(DEN,cross(rd(DX),rd(DY),rd(LX),rd(LY)))
 a+=put(TEMP,cross(sub(rd(AX),rd(X)),sub(rd(AY),rd(Y)),rd(LX),rd(LY)))
 a+=put(UN,cross(sub(rd(AX),rd(X)),sub(rd(AY),rd(Y)),rd(DX),rd(DY)))
 a+=rd(DEN)+push(0)+op('NEQ')+op('IF')
 a+=put(CROSS,rd(DEN))+put(NUM,rd(TEMP))
 a+=rd(DEN)+push(0)+op('LT')+op('IF')
 for i in (DEN,NUM,UN):a+=put(i,rd(i)+op('NEG'))
 a+=op('EIF')
 a+=rd(NUM)+push(0)+op('GT')+rd(UN)+push(0)+op('GTEQ')+op('AND')+rd(UN)+rd(DEN)+op('LTEQ')+op('AND')+op('IF')
 a+=put(TX,div(rd(NUM),rd(DEN)))
 a+=rd(TX)+push(2)+op('GTEQ')+rd(TX)+rd(BEST)+op('LT')+op('AND')+op('IF')
 a+=put(BEST,rd(TX))+put(U,mul(div(rd(UN),rd(DEN)),rd(SEG_LEN)))+put(CHOSEN,rd(WALLID))
 # Signed cross of segment with origin = original TEMP. Positive = left.
 a+=rd(TEMP)+push(0)+op('GT')+op('IF')+put(BF,rd(LF))+put(BC,rd(LC))
 for reg,source in ((TB,MAT1),(TW,T1W),(TH,T1H),(TOX,T1X),(TOY,T1Y)):a+=put(reg,rd(source))
 a+=op('ELSE')+put(BF,rd(RF))+put(BC,rd(RC))
 for reg,source in ((TB,MAT0),(TW,T0W),(TH,T0H),(TOX,T0X),(TOY,T0Y)):a+=put(reg,rd(source))
 a+=op('EIF')
 a+=op('EIF')+op('EIF')+op('EIF')
 f=define(WALL,a)
 # Cell traversal, no duplicate tests on successive marches in the same cell.
 a=put(IX,mul(sub(rd(XX),imm(minx))+op('FLOOR'),push(1)))
 a+=put(IY,mul(sub(rd(YY),imm(miny))+op('FLOOR'),push(1)))
 for i,n in ((IX,nx),(IY,ny)):a+=rd(i)+push(0)+op('GTEQ')+rd(i)+push(n)+op('LT')+op('AND')
 a+=op('AND')+op('IF')
 a+=put(TEMP,add(rd(IX),mul(rd(IY),push(nx*64))))
 a+=rd(TEMP)+rd(LAST)+op('NEQ')+op('IF')+put(LAST,rd(TEMP))+add(rd(TEMP),push(CELL_BASE))+op('CALL')+op('EIF')
 a+=op('EIF')
 f+=define(CELL,a)
 a=rd(DIST)+add(rd(BEST),push(MARGIN))+op('LTEQ')+op('IF')
 a+=put(XX,add(rd(X),mul(rd(DX),rd(DIST))))+put(YY,add(rd(Y),mul(rd(DY),rd(DIST))))+push(CELL)+op('CALL')
 a+=put(DIST,add(rd(DIST),push(MARCH)))+op('EIF')
 f+=define(MARCH_FN,a)
 unique={};defs=[];indices=[]
 for cell in cells:
  key=tuple(cell)
  if key not in unique:unique[key]=len(defs);defs.append(key)
  indices.append(unique[key])
 base=CELL_BASE+len(cells)
 for i,v in enumerate(indices):f+=define(CELL_BASE+i,push(base+v)+op('CALL'))
 # WALLID must not clobber the chosen hit id; upcoming portals use IDs separately.
 for i,cell in enumerate(defs):
  a=[]
  for w in cell:
   for v in w:a+=imm(v)
   a+=push(WALL)+op('CALL')
  f+=define(base+i,a)
 # Exact Doom BSP traversal in native bytecode. Each static node and leaf is
 # a function; call only the child lying on the player's side of the divider.
 node_base=base+len(defs);leaf_base=node_base+len(m.nodes)
 def child(c):return leaf_base+(c&32767) if c&32768 else node_base+c
 for j,node in enumerate(m.nodes):
  x,y,dx,dy,*_,right,left=node
  test=cross(imm(dx),imm(dy),sub(rd(X),imm(x)),sub(rd(Y),imm(y)))
  aa=test+push(0)+op('GT')+op('IF')+push(child(left))+op('CALL')+op('ELSE')+push(child(right))+op('CALL')+op('EIF')
  f+=define(node_base+j,aa)
 for j,(count,first) in enumerate(m.subsectors):
  seg=m.segs[first];l=m.lines[seg[3]];s=l.left if seg[4] else l.right
  if s==65535:s=l.right if l.right!=65535 else l.left
  sec=m.sectors[m.sides[s][-1]]
  f+=define(leaf_base+j,put(SECF,imm(sec.floor))+put(SECC,imm(sec.ceiling))+put(FFLAT,imm(texture_meta.get('FLAT:'+sec.floor_tex,fallback)[0]))+put(CFLAT,imm(texture_meta.get('FLAT:'+sec.ceiling_tex,fallback)[0])))
 # Native texel sampling from CVT. At 16 ppem and 1024 units/em,
 # CVT values scale exactly 1:1 to raw F26Dot6 values. All texture coordinates,
 # atlas addressing, distance shading and palette lookup happen in this VM.
 # args: base world-x world-y texture-width texture-height
 a=wr(TH)+wr(TW)+wr(CURY)+wr(CURX)+wr(TS)
 def tiled(reg,period):
  value=rd(reg);p=rd(period)
  aa=put(MOD,sub(value,mul(div(value,p)+op('FLOOR'),p)))
  aa+=rd(MOD)+push(0)+op('LT')+op('IF')+put(MOD,add(rd(MOD),p))+op('EIF')
  aa+=rd(MOD)+p+op('GTEQ')+op('IF')+put(MOD,sub(rd(MOD),p))+op('EIF')
  aa+=clamp(mul(div(prod(rd(MOD),push(32)),p)+op('FLOOR'),push(1)),0,31)
  return aa
 # Preserve selected wall texture metadata; scratch TW/TH belong to wall,
 # not to an individual sample. Restore them using dedicated storage.
 # TEX_FN receives width and height into scratch instead.
 a=wr(RY1)+wr(RX1)+wr(CURY)+wr(CURX)+wr(TS)
 a+=put(ATX,tiled(CURX,RX1))+put(ATY,tiled(CURY,RY1))
 a+=put(TV,add(add(rd(TS),mul(rd(ATY),push(32*64))),rd(ATX))+op('RCVT'))
 a+=add(add(imm(shade_base),mul(rd(SHADE),push(256*64))),rd(TV))+op('RCVT')
 f+=define(TEX_FN,a)
 focal=round(width*.65)
 # Floor/ceiling intersection with the current sector's plane. The first
 # version draws the starting sector flats; portal-aware floors follow.
 def flat_sample(z,tex,sign):
  denom=(sub(push(height//2),rd(ROW)) if sign<0 else sub(rd(ROW),push(height//2)))
  delta=(sub(rd(EYE),rd(z)) if sign<0 else sub(rd(z),rd(EYE)))
  aa=put(FLDIST,clamp(div(prod(delta,push(focal)),mul(max_(denom,push(1)),push(4096))),1,RANGE))
  aa+=put(SHADE,clamp(sub(push(7),mul(div(rd(FLDIST),push(256))+op('FLOOR'),push(1))),1,7))
  aa+=put(PIX,rd(tex)+add(rd(X),mul(rd(DX),rd(FLDIST)))+add(rd(Y),mul(rd(DY),rd(FLDIST)))+push(64,64,TEX_FN)+op('CALL'))
  return aa
 a=rd(ROW)+rd(BOT)+op('LT')+op('IF')+flat_sample(SECF,FFLAT,-1)
 a+=op('ELSE')+rd(ROW)+rd(TOP)+op('GTEQ')+op('IF')+flat_sample(SECC,CFLAT,1)+op('ELSE')
 a+=put(TY,add(rd(EYE),div(prod(sub(rd(ROW),push(height//2)),rd(BEST)),push(focal*64))))
 a+=put(SHADE,clamp(sub(push(7),mul(div(rd(BEST),push(256))+op('FLOOR'),push(1))),1,7))
 a+=put(PIX,rd(TB)+add(rd(U),rd(TOX))+add(sub(rd(BC),rd(TY)),rd(TOY))+rd(TW)+rd(TH)+push(TEX_FN)+op('CALL'))
 a+=op('EIF')+op('EIF')
 a+=add(mul(rd(ROW),push(TILE*64)),sub(rd(COL),rd(STARTCOL)))+rd(PIX)+op('SCFS')+put(ROW,add(rd(ROW),push(1)))
 f+=define(PIXEL,a)
 # Reusable native ray. The debug glyph exposes hit depth/line and projected
 # extents for independent per-ray testing.
 a=put(OFF,add(rd(COL),push(OFFSETS))+op('RS'))
 a+=put(DX,sub(rd(CS),mul(rd(SN),rd(OFF))))+put(DY,add(rd(SN),mul(rd(CS),rd(OFF))))
 a+=put(DIST,push(0))+put(LAST,push(-1))+put(BEST,push(RANGE))+put(BF,rd(SECF))+put(BC,rd(SECC))+put(TB,imm(fallback[0]))+put(TW,imm(fallback[1]))+put(TH,imm(fallback[2]))+put(TOX,push(0))+put(TOY,push(0))+put(U,push(0))+put(CHOSEN,push(-1))
 a+=(push(MARCH_FN)+op('CALL'))*(RANGE//MARCH+1)
 project=lambda z:clamp(add(push(height//2),div(prod(sub(rd(z),rd(EYE)),push(focal)),mul(rd(BEST),push(4096)))),0,height)
 a+=put(BOT,project(BF))+put(TOP,project(BC))
 f+=define(RAY_FN,a)
 a=push(RAY_FN)+op('CALL')+put(ROW,push(0))+(push(PIXEL)+op('CALL'))*height+put(COL,add(rd(COL),push(1)))
 f+=define(COLUMN,a)
 # First three axes are pure state input. Output is full palette-index PCM-like
 # data, not a host-side wall renderer.
 setup=['SVTCA[0]']+op('GETVARIATION')+wr(A)+wr(Y)+wr(X)
 setup+=put(CS,add(rd(A),push(COS))+op('RS'))+put(SN,add(rd(A),push(SIN))+op('RS'))
 setup+=push(node_base+len(m.nodes)-1)+op('CALL')+put(EYE,add(rd(SECF),push(41)))+put(COL,push(0))
 # A single full-frame glyph hits FreeType's execution limit. Divide into
 # six 16-column native data glyphs; all output palette pixels are still
 # computed in the font. The host only copies each rectangular strip.
 assert width%TILE==0
 frames={}
 for strip in range(width//TILE):
  p=TTGlyphPen(None)
  for i in range(TILE*height//4):
   x=i%64*4;y=i//64*4;p.moveTo((x,y));p.lineTo((x+1,y));p.lineTo((x+1,y+1));p.lineTo((x,y+1));p.closePath()
  g=p.glyph()
  a=setup+put(COL,push(strip*TILE))+put(STARTCOL,push(strip*TILE))+(push(COLUMN)+op('CALL'))*TILE
  g.program=program(a);frames[f'strip{strip}']=g
 # Independent debug output: each ray returns depth, chosen map line, bottom, top.
 pen=TTGlyphPen(None)
 for i in range(width):
  pen.moveTo((i*4,0));pen.lineTo((i*4+1,0));pen.lineTo((i*4+1,1));pen.lineTo((i*4,1));pen.closePath()
 debug=pen.glyph();d=setup[:]
 for i in range(width):
  d+=push(RAY_FN)+op('CALL')
  for k,reg in enumerate((BEST,CHOSEN,BOT,TOP)):d+=push(i*4+k)+rd(reg)+op('SCFS')
  d+=put(COL,add(rd(COL),push(1)))
 debug.program=program(d)
 fb=FontBuilder(1024,isTTF=True);fb.setupGlyphOrder(['.notdef','debug']+list(frames));fb.setupCharacterMap({0xe302:'debug',**{0xe310+i:f'strip{i}' for i in range(width//TILE)}})
 fb.setupGlyf({'.notdef':TTGlyphPen(None).glyph(),'debug':debug,**frames})
 fb.setupHorizontalMetrics({name:(1024,0) for name in fb.font.getGlyphOrder()});fb.setupHorizontalHeader(ascent=1024,descent=0)
 fb.setupNameTable({'familyName':'Doom Native TT Map View','styleName':'Regular'});fb.setupOS2();fb.setupPost()
 fb.setupFvar(axes=[(tag,-16384,0,16384,label) for tag,label in [('XPOS','Player x'),('YPOS','Player y'),('ANGL','Angle')]],instances=[]);fb.setupGvar({})
 prep=[]
 for i in range(256):
  prep+=put(COS+i,push(round(math.cos(i*math.tau/256)*64)))+put(SIN+i,push(round(math.sin(i*math.tau/256)*64)))
 for i in range(width):prep+=put(OFFSETS+i,push(round((2*i+1-width)*49/width)))
 for tag,asm in [('prep',prep),('fpgm',f)]:
  table=newTable(tag);table.program=program(asm);fb.font[tag]=table
 fb.font['maxp'].maxStackElements=128;fb.font['maxp'].maxStorage=697;fb.font['maxp'].maxFunctionDefs=leaf_base+len(m.subsectors);fb.font['maxp'].maxSizeOfInstructions=8192
 cvt=newTable('cvt ');cvt.values=array('h',list(atlas_data));fb.font['cvt ']=cvt
 fb.font.recalcTimestamp=False;fb.font['head'].created=fb.font['head'].modified=3880992000
 fb.save(out)
 Path(out).with_name('palette.json').write_text(json.dumps(atlas_info['palette'],separators=(',',':')))
 print(f'{out}: {Path(out).stat().st_size} bytes; {width}x{height}, {len(walls)} map edges, {len(defs)} shared cells, {len(m.nodes)} BSP nodes')
if __name__=='__main__':compile(load(sys.argv[1]),sys.argv[2])
