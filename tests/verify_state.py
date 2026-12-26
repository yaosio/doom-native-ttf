"""Independent reference, comparing actual native FreeType outlines to CPU math."""
from pathlib import Path
import math,random,sys,time
import freetype
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from wad import load
m=load(ROOT/'assets/freedoom-e1m1.wad')
walls=[(m.vertices[m.lines[i].a],m.vertices[m.lines[i].b]) for i in m.static_blockers()]
def blocked(x,y):
 for (ax,ay),(bx,by) in walls:
  if x<min(ax,bx)-16 or x>max(ax,bx)+16 or y<min(ay,by)-16 or y>max(ay,by)+16:continue
  dx=bx-ax;dy=by-ay;cx=x-ax;cy=y-ay
  ln=dx*dx+dy*dy;dot=cx*dx+cy*dy
  if dot<=0:
   if cx*cx+cy*cy<=256:return True
  elif dot>=ln:
   if (x-bx)**2+(y-by)**2<=256:return True
  elif (cx*dy-cy*dx)**2<=256*ln:return True
 return False
def mul(a,b):
 v=a*b;return (abs(v)+32)//64*(1 if v>=0 else -1)
def update(x,y,a,f,s,t):
 a=(a+t*5)%256
 c=round(math.cos(a*math.tau/256)*64);h=round(math.sin(a*math.tau/256)*64)
 nx=x+mul(c,f*12)-mul(h,s*12);ny=y+mul(h,f*12)+mul(c,s*12)
 bx=blocked(nx,y)
 if not bx:x=nx
 by=blocked(x,ny)
 if not by:y=ny
 return x,y,a,int(bx or by)
face=freetype.Face(str(ROOT/'dist/doom-state.ttf'));face.set_pixel_sizes(128,128)
def native(*axes):
 face.set_var_design_coords(axes);face.load_char(chr(0xe300),freetype.FT_LOAD_NO_AUTOHINT|freetype.FT_LOAD_PEDANTIC)
 return tuple(y for _,y in face.glyph.outline.points)
rr=random.Random(42);state=(-416,256,0);tests=0;hits=0
t0=time.monotonic()
for k in range(1200):
 if k%150==0:
  x,y,a=m.start();state=(x,y,rr.randrange(256))
 cmd=tuple(rr.choice((-1,0,1)) for _ in range(3))
 args=state+cmd;expected=update(*args);actual=native(*args)
 if expected!=actual:raise AssertionError((args,expected,actual))
 state=actual[:3];hits+=actual[3];tests+=1
for k in range(1200):
 args=(rr.randrange(-700,3248),rr.randrange(-1064,2336),rr.randrange(256),rr.choice((-1,0,1)),rr.choice((-1,0,1)),rr.choice((-1,0,1)))
 expected=update(*args);actual=native(*args)
 if expected!=actual:raise AssertionError((args,expected,actual))
 hits+=actual[3];tests+=1
print(f'{tests} exact native/independent state transitions; {hits} blocked movements; {time.monotonic()-t0:.3f} s')
