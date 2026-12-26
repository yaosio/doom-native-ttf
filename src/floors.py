"""Doom moving-floor sectors used by this map's lift and floor switch specials."""
from dataclasses import dataclass
@dataclass(frozen=True)
class Floor:
    sector:int;delta:int;speed:int;stay:bool

def topology(m):
    neighbors=[set() for _ in m.sectors]
    bytag={}
    for l in m.lines:
        r,s=m.line_sectors(l)
        if r is not None and s is not None and r!=s:
            neighbors[r].add(s);neighbors[s].add(r)
        if l.special in (23,62,88) and l.tag:
            bytag.setdefault(l.tag,set()).add(l.special)
    floors=[]
    for i,sec in enumerate(m.sectors):
        if sec.tag not in bytag:continue
        types=bytag[sec.tag]
        target=min([sec.floor]+[m.sectors[j].floor for j in neighbors[i]])
        if target<sec.floor:floors.append(Floor(i,sec.floor-target,1 if 23 in types else 4,23 in types))
    index={d.sector:i for i,d in enumerate(floors)};use=[];walk=[]
    for i,l in enumerate(m.lines):
        if l.special not in (23,62,88) or not l.tag:continue
        r,_=m.line_sectors(l)
        for j,d in enumerate(floors):
            if m.sectors[d.sector].tag!=l.tag:continue
            if l.special==88:walk.append((i,j))
            elif r is not None:use.append((i,r,j))
    return floors,index,use,walk
if __name__=='__main__':
    from wad import load
    import sys
    print(topology(load(sys.argv[1])))
