"""Native dynamic doors, high-resolution portal continuity and pixels."""
import sys,time,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
import freetype
from wad import load
from doors import topology
m=load(ROOT/'assets/freedoom-e1m1.wad')
doors,index,actions,walk=topology(m)
schema=json.loads((ROOT/'dist/state-schema.json').read_text())
flags=freetype.FT_LOAD_NO_AUTOHINT|freetype.FT_LOAD_PEDANTIC
sim=freetype.Face(str(ROOT/'dist/doom-state.ttf'));sim.set_pixel_sizes(128,128)
def tick(st,f=0,s=0,t=0,use=0):
 sim.set_var_design_coords((*st[:3],f,s,t,use,0,*st[4:]))
 sim.load_char(chr(0xe300),flags)
 return [y for _,y in sim.glyph.outline.points][:len(schema["initial"])]
def start(x,y,a):st=[x,y,a]+schema["initial"][3:];i=schema["state_fields"].index("enemy0");st[i:i+schema["enemy_count"]]=[0]*schema["enemy_count"];return st
st=start(496,1024,0)
for i in range(4):st=tick(st,f=1)
assert st[0]<544 and st[3],st
st=tick(st,use=1);door=index[34];assert st[7+door]==2,st
for i in range(35):st=tick(st)
assert st[7+door]>=56,st
for i in range(4):st=tick(st,f=1)
assert st[0]>496 and not st[3],st
print('Closed door blocks player; native use raises sector; open door permits movement',st[:7])
for name,w,h in [('doom-view-fast.ttf',96,72),('doom-view.ttf',128,96)]:
 f=freetype.Face(str(ROOT/'dist'/name));f.set_pixel_sizes(16,16)
 misses=0;n=0;p=0;t0=time.monotonic()
 for angle in range(256):
  f.set_var_design_coords((-416,256,angle,*([0]*(len(doors)+schema["pickup_blocks"]+2)),*schema["initial"][schema["state_fields"].index("enemy0"):schema["state_fields"].index("enemy_sound")]))
  for strip in range(w//8):
   f.load_char(chr(0xe330+strip),flags);v=[y for _,y in f.glyph.outline.points];assert len(v)==32
   misses+=sum(z>=64 for z in v[3::4]);n+=8
   if angle%64==0:
    f.load_char(chr(0xe310+strip),flags);px=[y for _,y in f.glyph.outline.points];assert len(px)==8*h and 0<=min(px)<=max(px)<256;p+=len(px)
 print(name,n,'spawn rays,',misses,'missing/unfinished,',p,'pixels,',round(time.monotonic()-t0,2),'s')
 assert misses==0
