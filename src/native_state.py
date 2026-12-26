"""First genuine native gameplay kernel on actual classic Doom map geometry.

A TrueType state glyph receives six numeric axes; native bytecode turns the
player, resolves X/Y movement using finite-radius line collision, and writes
the updated state into four glyph outline points. The application only copies
input and output; no collision/movement happens in a JavaScript engine.
"""
from pathlib import Path
import math,sys
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import newTable
from fontTools.ttLib.tables.ttProgram import Program
from wad import load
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
BLOCK_CHECK=0;WALL=1;CELL_BASE=2;R=16;STEP=12
def wrap(a):return a+push(256)+op('ADD')+op('DUP')+push(256)+op('GTEQ')+op('IF')+push(256)+op('SUB')+op('EIF')+op('DUP')+push(256)+op('GTEQ')+op('IF')+push(256)+op('SUB')+op('EIF')
def compile(m,out):
 xs,ys=zip(*m.vertices)
 minx=(min(xs)-64)//64*64;miny=(min(ys)-64)//64*64
 nx=(max(xs)-minx)//64+3;ny=(max(ys)-miny)//64+3
 walls=[]
 for i in m.static_blockers():
  l=m.lines[i];a=m.vertices[l.a];b=m.vertices[l.b]
  if a==b:continue
  dx,dy=b[0]-a[0],b[1]-a[1];n2=dx*dx+dy*dy;threshold=math.isqrt(R*R*n2)
  walls.append((a[0],a[1],dx,dy,n2,threshold))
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
   for v in w:a+=imm(v)
   a+=push(WALL)+op('CALL')
  f+=define(base+i,a)
 prep=[]
 for i in range(256):
  for start,v in ((64,math.cos(i*math.tau/256)),(320,math.sin(i*math.tau/256))):
   prep+=put(start+i,push(round(v*64)))
 # Native movement: turn, transform forward and strafe through sine/cosine,
 # slide independently on X and Y, returning the new player state.
 a=['SVTCA[0]']+op('GETVARIATION')
 for i in (T,S,F,A,Y,X):a+=wr(i)
 a+=put(A,wrap(add(rd(A),mul(rd(T),push(5*64)))))
 cos=add(rd(A),push(64))+op('RS');sin=add(rd(A),push(320))+op('RS')
 a+=put(FN,mul(rd(F),push(STEP*64)))+put(THRESH,mul(rd(S),push(STEP*64)))
 a+=put(NX,add(rd(X),sub(mul(cos,rd(FN)),mul(sin,rd(THRESH)))))
 dd=add(mul(sin,rd(FN)),mul(cos,rd(THRESH)))
 a+=put(DOT,dd)+put(NY,rd(Y))
 # Preserve intended Y delta in a dedicated register above scratch range.
 a+=put(23,rd(DOT))+push(BLOCK_CHECK)+op('CALL')
 a+=rd(BLOCKED)+op('NOT')+op('IF')+put(X,rd(NX))+op('EIF')
 a+=put(24,rd(BLOCKED))+put(NX,rd(X))+put(NY,add(rd(Y),rd(23)))+push(BLOCK_CHECK)+op('CALL')
 a+=rd(BLOCKED)+op('NOT')+op('IF')+put(Y,rd(NY))+op('EIF')
 a+=put(BLOCKED,rd(BLOCKED)+rd(24)+op('OR'))
 for point,reg in enumerate((X,Y,A,BLOCKED)):a+=push(point)+rd(reg)+op('SCFS')
 p=TTGlyphPen(None);p.moveTo((0,0));p.lineTo((4,0));p.lineTo((4,4));p.lineTo((0,4));p.closePath();g=p.glyph();g.program=program(a)
 fb=FontBuilder(1024,isTTF=True);fb.setupGlyphOrder(['.notdef','state']);fb.setupCharacterMap({0xe300:'state'})
 fb.setupGlyf({'.notdef':TTGlyphPen(None).glyph(),'state':g});fb.setupHorizontalMetrics({'.notdef':(1024,0),'state':(1024,0)})
 fb.setupHorizontalHeader(ascent=1024,descent=0)
 fb.setupNameTable({'familyName':'Doom Native TT State Probe','styleName':'Regular'})
 fb.setupOS2();fb.setupPost()
 fb.setupFvar(axes=[(tag,-16384,0,16384,label) for tag,label in [('XPOS','Player x'),('YPOS','Player y'),('ANGL','Angle'),('FWDR','Forward'),('STRE','Strafe'),('TURN','Turn')]],instances=[])
 fb.setupGvar({})
 for tag,asm in [('fpgm',f),('prep',prep)]:
  table=newTable(tag);table.program=program(asm);fb.font[tag]=table
 fb.font['maxp'].maxStackElements=64;fb.font['maxp'].maxStorage=576;fb.font['maxp'].maxFunctionDefs=base+len(defs);fb.font['maxp'].maxSizeOfInstructions=8192
 fb.font.recalcTimestamp=False;fb.font['head'].created=fb.font['head'].modified=3880992000
 fb.save(out);print(f'{out}: {Path(out).stat().st_size} bytes; {len(walls)} blocking segments, {len(cells)} cells, {len(defs)} unique cell lists')
if __name__=='__main__':
 compile(load(sys.argv[1]),sys.argv[2])
