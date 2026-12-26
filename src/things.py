"""Map thing descriptors; gameplay and rendering share this stable ordering."""
from dataclasses import dataclass
# Map key from Doom thing type: limits/effects are implemented in the font.
PICKUP_TYPES={5,6,13,8,2001,2002,2003,2004,2005,2006,2007,2008,2010,2011,2012,2013,2014,2015,2018,2019,2023,2046,2047,2048,2049}
ENEMY_TYPES={9,3001,3002,3004,3003,58,64,65,66,67,68,69,71,84,16,7}
@dataclass(frozen=True)
class Thing:
    x:int;y:int;angle:int;type:int;sector:int;source:int

def sector_at(m,x,y):
    n=len(m.nodes)-1
    while n<32768:
        a,b,dx,dy,*_,r,l=m.nodes[n]
        n=l if dx*(y-b)-dy*(x-a)>0 else r
    seg=m.segs[m.subsectors[n&32767][1]];line=m.lines[seg[3]]
    side=line.left if seg[4] else line.right
    if side==65535:side=line.right if line.right!=65535 else line.left
    return m.sides[side][-1]

def things(m,skill=2):
    out=[]
    for i,(x,y,a,t,f) in enumerate(m.things):
        if not f&skill or f&16:continue
        out.append(Thing(x,y,a,t,sector_at(m,x,y),i))
    return out

def pickups(m):return [t for t in things(m) if t.type in PICKUP_TYPES]
def enemies(m):return [t for t in things(m) if t.type in ENEMY_TYPES]
