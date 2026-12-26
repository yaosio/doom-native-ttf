"""Compile Doom door sector topology and trigger descriptors from the map.
No runtime game logic in this module; font programs consume the descriptors.
"""
from dataclasses import dataclass
MANUAL={1,26,27,28,31,32,33,34,117,118}
LOCKED={26:1,32:1,27:2,34:2,28:4,33:4}
STAY={31,32,33,34,118,2}
WALK={2}
@dataclass(frozen=True)
class Door:
 sector:int;delta:int;speed:int;stay:bool;bbox:tuple
def topology(m):
    neighbors=[set() for _ in m.sectors];points=[[] for _ in m.sectors]
    for l in m.lines:
        r,s=m.line_sectors(l)
        for v in (r,s):
            if v is not None:points[v].extend((m.vertices[l.a],m.vertices[l.b]))
        if r is not None and s is not None and r!=s:
            neighbors[r].add(s);neighbors[s].add(r)
    specs={}
    for l in m.lines:
        r,s=m.line_sectors(l)
        if l.special in MANUAL and s is not None:specs.setdefault(s,set()).add(l.special)
        if l.special in WALK and l.tag:
            for i,sec in enumerate(m.sectors):
                if sec.tag==l.tag:specs.setdefault(i,set()).add(l.special)
    doors=[]
    for idx,types in sorted(specs.items()):
        sec=m.sectors[idx];can=[m.sectors[n].ceiling for n in neighbors[idx] if m.sectors[n].ceiling>sec.ceiling]
        if not can or not points[idx]:continue
        delta=max(0,min(can)-4-sec.ceiling)
        if delta<4:continue
        xs,ys=zip(*points[idx]);bbox=(min(xs)-20,max(xs)+20,min(ys)-20,max(ys)+20)
        doors.append(Door(idx,delta,8 if types&{117,118} else 2,bool(types&STAY),bbox))
    index={d.sector:i for i,d in enumerate(doors)}
    actions=[]
    for i,l in enumerate(m.lines):
        r,s=m.line_sectors(l)
        if l.special in MANUAL and s in index and r is not None:actions.append((i,r,index[s],LOCKED.get(l.special,0)))
        elif l.special==11 and r is not None:actions.append((i,r,-1,0))
    walk=[]
    for i,l in enumerate(m.lines):
        if l.special in WALK and l.tag:
            for s,j in index.items():
                if m.sectors[s].tag==l.tag:walk.append((i,j))
    return doors,index,actions,walk
if __name__=='__main__':
 import sys
 from wad import load
 d,i,a,w=topology(load(sys.argv[1]))
 print(len(d),'door sectors',len(a),'use/exit lines',len(w),'walk triggers')
 print(d)
