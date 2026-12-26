"""Optimistic sector reachability: identifies which native movers are required.
This is not a complete gameplay witness: triggers and continuous movement
must still be tested after implementing the floor special states.
"""
import sys
from collections import deque
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from wad import load
from doors import topology as door_topology
from floors import topology as floor_topology
from things import sector_at,pickups
m=load(ROOT/'assets/freedoom-e1m1.wad');doors,di,actions,walk=door_topology(m);floors,fi,_,_=floor_topology(m)
start=sector_at(m,*m.start()[:2]);key=next(t.sector for t in pickups(m) if t.type==5);exits={s for _,s,j,_ in actions if j<0}
def reachable(drops,platforms):
 adj=[set() for _ in m.sectors]
 for l in m.lines:
  r,s=m.line_sectors(l)
  if r is None or s is None or r==s or l.flags&1:continue
  for u,v in ((r,s),(s,r)):
   a,b=m.sectors[u],m.sectors[v];ca=a.ceiling+(doors[di[u]].delta if u in di else 0);cb=b.ceiling+(doors[di[v]].delta if v in di else 0)
   fa=(a.floor,a.floor-floors[fi[u]].delta) if platforms and u in fi else (a.floor,)
   fb=(b.floor,b.floor-floors[fi[v]].delta) if platforms and v in fi else (b.floor,)
   if any((bf-af<=24 if drops else abs(bf-af)<=24) and min(ca,cb)-max(af,bf)>=56 for af in fa for bf in fb):adj[u].add(v)
 seen={start};q=deque([start])
 while q:
  v=q.popleft()
  for w in adj[v]-seen:seen.add(w);q.append(w)
 return seen
for drops,platforms in [(False,False),(True,False),(True,True)]:
 seen=reachable(drops,platforms);print('drops',drops,'platforms',platforms,'sectors',len(seen),'key',key in seen,'exit',bool(exits&seen))
assert key not in reachable(False,False)
assert key in reachable(True,True) and exits&reachable(True,True)
