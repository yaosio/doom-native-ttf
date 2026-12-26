"""Native lift activation across a portal, riding the platform, one-way drops."""
import sys,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
import freetype
from things import sector_at
from wad import load
m=load(ROOT/'assets/freedoom-e1m1.wad');s=json.loads((ROOT/'dist/state-schema.json').read_text());fields=s['state_fields']
f=freetype.Face(str(ROOT/'dist/doom-state.ttf'));f.set_pixel_sizes(128,128);flags=freetype.FT_LOAD_NO_AUTOHINT|freetype.FT_LOAD_PEDANTIC
def start(x,y,a):
 st=s['initial'][:];st[:3]=[x,y,a];i=fields.index('enemy0');st[i:i+s['enemy_count']]=[0]*s['enemy_count'];return st
def tick(st,use=0,fw=0):
 f.set_var_design_coords((*st[:3],fw,0,0,use,0,*st[4:]));f.load_char(chr(0xe300),flags);return [y for _,y in f.glyph.outline.points][:len(st)]
# Use the authentic central lift from neighboring sector 57, not a teleported
# position inside the tiny sector that owns the switch.
st=start(1240,-444,0);i=fields.index('floor2')
assert sector_at(m,*st[:2])==57
p=tick(st,1);assert p[i]==4
for _ in range(35):p=tick(p)
assert p[i]>=128
for _ in range(8):p=tick(p,0,1)
assert sector_at(m,*p[:2])==103,p[:4]
for _ in range(130):p=tick(p)
assert p[i]==0 and sector_at(m,*p[:2])==103
print('Native lift lowers on Use across open portal, player enters, lift rises')
# Lower side cannot step up 112 units; higher side can drop down.
a=start(2516,608,128)
for _ in range(6):a=tick(a,0,1)
assert sector_at(m,*a[:2])==124 and a[3]
b=start(2492,608,0)
for _ in range(6):b=tick(b,0,1)
assert sector_at(m,*b[:2])==124 and not b[3]
print('Native one-way drop: high-to-low succeeds, low-to-high blocked')
# Actual blocking grate in first doorway stays physically blocking.
p=start(-212,156,0)
for _ in range(4):p=tick(p,0,1)
assert p[0] == -212 and p[3]
print('Real metal grate remains physically blocking')
