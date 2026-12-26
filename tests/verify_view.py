"""Independent CPU ray intersection reference; the native debug glyph returns
the nearest wall depth and line ID for each of the 96 screen columns."""
import sys,math,time,random,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from wad import load
import freetype
m=load(ROOT/'assets/freedoom-e1m1.wad');walls=[(i,m.vertices[m.lines[i].a],m.vertices[m.lines[i].b]) for i in m.static_blockers()]
f=freetype.Face(str(sys.argv[1] if len(sys.argv)>1 else ROOT/'dist/doom-view.ttf'));f.set_pixel_sizes(16,16)
flags=freetype.FT_LOAD_NO_AUTOHINT|freetype.FT_LOAD_PEDANTIC
def mul(a,b):v=a*b;return (abs(v)+32)//64*(1 if v>=0 else -1)
def cross(a,b,c,d):return a*d-b*c
def reference(x,y,angle,col):
 c=round(64*math.cos(angle*math.tau/256));s=round(64*math.sin(angle*math.tau/256))
 off=round((2*col+1-96)*49/96);dx=c-mul(s,off);dy=s+mul(c,off)
 best=4096;ids={-1}
 for i,(ax,ay),(bx,by) in walls:
  lx,ly=bx-ax,by-ay
  den=cross(dx,dy,lx,ly);num=cross(ax-x,ay-y,lx,ly);un=cross(ax-x,ay-y,dx,dy)
  if den==0:continue
  if den<0:den,num,un=-den,-num,-un
  if num<=0 or not 0<=un<=den:continue
  t=(num*64+den//2)//den
  if t<2:continue
  if t<best:best=t;ids={i}
  elif t==best:ids.add(i)
 return best,ids
positions=[(-416,256),(-360,256),(-480,256),(-416,300),(-416,210)]
t0=time.monotonic();rays=0;ties=0;pix=0
for x,y in positions:
 for angle in range(0,256,16):
  f.set_var_design_coords((x,y,angle));f.load_char(chr(0xe302),flags)
  values=[yy for xx,yy in f.glyph.outline.points]
  for col in range(96):
   t,ids=reference(x,y,angle,col);actual,wall,bottom,top=values[4*col:4*col+4]
   assert t==actual or abs(t-actual)<=1,((x,y,angle,col),t,ids,actual,wall)
   assert wall in ids or abs(t-actual)<=1,(t,ids,actual,wall)
   assert 0<=bottom<=72 and 0<=top<=72
   rays+=1;ties+=len(ids)>1
  if angle%64==0:
   for strip in range(6):
    f.load_char(chr(0xe310+strip),flags);v=[yy for xx,yy in f.glyph.outline.points]
    assert len(v)==1152 and min(v)>=0 and max(v)<256
    pix+=len(v)
print(f'{rays} ray depths agree with independent exact line intersections ({ties} ties); {pix} native indexed pixels range-checked; {time.monotonic()-t0:.2f}s')
