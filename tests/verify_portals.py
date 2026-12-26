"""Independent integer/rational sector traversal compared with debug glyphs."""
import sys,math,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from wad import load
import freetype
m=load(ROOT/'assets/freedoom-e1m1.wad')
adj=[[] for _ in m.sectors]
for i,l in enumerate(m.lines):
 r,s=m.line_sectors(l)
 if r==s:continue
 for cur,n,rev in ((r,s,False),(s,r,True)):
  if cur is None:continue
  a,b=m.vertices[l.a],m.vertices[l.b]
  if rev:a,b=b,a
  if a!=b:adj[cur].append((i,a,b,n))
def sector(x,y):
 n=len(m.nodes)-1
 while n<32768:
  ax,ay,dx,dy,*_,r,l=m.nodes[n]
  n=l if dx*(y-ay)-dy*(x-ax)>0 else r
 seg=m.segs[m.subsectors[n&32767][1]];line=m.lines[seg[3]]
 side=line.left if seg[4] else line.right
 if side==65535:side=line.right if line.right!=65535 else line.left
 return m.sides[side][-1]
def rnddiv(a,b):
 return (abs(a)+b//2)//b*(1 if a>=0 else -1)
def mul(a,b):return rnddiv(a*b,64)
def cross(a,b,c,d):return a*d-b*c
def ref(x,y,angle,col):
 sec=sector(x,y);eye=m.sectors[sec].floor+41
 c=round(64*math.cos(angle*math.tau/256));s=round(64*math.sin(angle*math.tau/256))
 off=round((2*col+1-96)*49/96);dx=c-mul(s,off);dy=s+mul(c,off)
 low,high,last=0,72,0;first=4096;line=-1;count=0
 for k in range(32):
  if low>=high:break
  best=4096;hit=None
  for i,(ax,ay),(bx,by),n in adj[sec]:
   lx,ly=bx-ax,by-ay;den=-cross(dx,dy,lx,ly)
   if den<=0:continue
   num=-cross(ax-x,ay-y,lx,ly);un=-cross(ax-x,ay-y,dx,dy)
   if num<=0 or not 0<=un<=den:continue
   t=(num*64)//den
   if t>=2 and last<t<best:best=t;hit=(i,n)
  if hit is None:low=high;break
  if count==0:first=best
  count+=1;line,n=hit
  sf,sc=m.sectors[sec].floor,m.sectors[sec].ceiling
  proj=lambda z:max(0,min(72,36+rnddiv((z-eye)*round(96*.65),best)))
  low=max(low,proj(sf));high=min(high,proj(sc))
  if low>=high:break
  if n is None:low=high;break
  nf,nc=m.sectors[n].floor,m.sectors[n].ceiling
  if min(sc,nc)<=max(sf,nf):low=high;break
  if nf>sf:low=max(low,proj(nf))
  if nc<sc:high=min(high,proj(nc))
  sec=n;last=best
 return first,line,count,max(0,high-low)
f=freetype.Face(str(sys.argv[1] if len(sys.argv)>1 else ROOT/'dist/doom-view.ttf'));f.set_pixel_sizes(16,16)
flags=freetype.FT_LOAD_NO_AUTOHINT|freetype.FT_LOAD_PEDANTIC
positions=[(-416,256),(-360,256),(-480,256),(-416,300),(-416,210),(-296,256),(-200,256)]
rays=0;max_depth=0;pix=0;t0=time.monotonic()
for x,y in positions:
 for angle in range(0,256,16):
  f.set_var_design_coords((x,y,angle))
  for strip in range(6):
   f.load_char(chr(0xe330+strip),flags);v=[y for _,y in f.glyph.outline.points]
   assert len(v)==64
   for i in range(16):
    col=strip*16+i;actual=tuple(v[i*4:i*4+4]);wanted=ref(x,y,angle,col)
    assert actual==wanted,((x,y,angle,col),actual,wanted)
    rays+=1;max_depth=max(max_depth,actual[2])
   if angle%64==0:
    f.load_char(chr(0xe310+strip),flags);v=[y for _,y in f.glyph.outline.points]
    assert len(v)==1152 and min(v)>=0 and max(v)<256
    pix+=len(v)
print(f'{rays} exact independent portal ray results; max {max_depth} visited boundaries; {pix} native pixels range checked; {time.monotonic()-t0:.2f}s')
