"""Check all 152,576 rays at grid positions across the opening and map samples.
Several camera positions lie exactly on real sector boundaries."""
import freetype,json,random,time,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from wad import load
from things import things,sector_at
m=load(ROOT/'assets/freedoom-e1m1.wad');s=json.loads((ROOT/'dist/state-schema.json').read_text());flags=freetype.FT_LOAD_NO_AUTOHINT|freetype.FT_LOAD_PEDANTIC
rng=random.Random(42);points=[(x,y) for x in range(-416,520,24) for y in [232,256,280]]
points.extend((p.x,p.y) for p in rng.sample(things(m),32));points=[p for p in points if m.sectors[sector_at(m,*p)].ceiling-m.sectors[sector_at(m,*p)].floor>=56]
f=freetype.Face(str(ROOT/'dist/doom-view.ttf'));f.set_pixel_sizes(16,16);n=0;t0=time.monotonic()
for x,y in points:
 for a in range(0,256,32):
  f.set_var_design_coords((x,y,a,*([0]*(s['doors']+s['pickup_blocks'])),0,0,*s['initial'][s['state_fields'].index('enemy0'):s['state_fields'].index('enemy_sound')]))
  for strip in range(16):
   f.load_char(chr(0xe330+strip),flags);v=[q[1] for q in f.glyph.outline.points]
   assert all(z==0 for z in v[3::4]),(x,y,a,strip,v[3::4]);n+=8
print(n,'boundary and map-wide rays completed',time.monotonic()-t0,'s')
