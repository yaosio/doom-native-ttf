"""Read classic Doom map lumps, deliberately never load music or sound lumps.

This parser is an offline compiler input, not a runtime game engine. The
native font will use the original map's geometry and sector rules directly.
"""
from dataclasses import dataclass
from pathlib import Path
from struct import unpack_from,iter_unpack
import math
@dataclass(frozen=True)
class Sector:
 floor:int; ceiling:int; floor_tex:str; ceiling_tex:str; light:int; special:int; tag:int
@dataclass(frozen=True)
class Line:
 a:int;b:int;flags:int;special:int;tag:int;right:int;left:int
@dataclass
class Map:
 name:str; vertices:list; lines:list; sides:list; sectors:list; things:list
 segs:list; subsectors:list; nodes:list
 def start(self):
  return next((x,y,a) for x,y,a,typ,flags in self.things if typ==1)
 def line_sectors(self,l):
  return tuple(None if i==65535 else self.sides[i][-1] for i in (l.right,l.left))
 def static_blockers(self):
  # Initial conservative collision model: unconditionally solid lines and
  # closed/narrow portals. Dynamic doors and step direction come next.
  for i,l in enumerate(self.lines):
   r,s=self.line_sectors(l)
   if r is None or s is None or l.flags&1:yield i;continue
   x,y=self.sectors[r],self.sectors[s]
   if min(x.ceiling,y.ceiling)-max(x.floor,y.floor)<56 or abs(x.floor-y.floor)>24:yield i
def name(x):return x.split(b'\0')[0].decode('ascii')
def load(path,map_name='E1M1'):
 b=Path(path).read_bytes();magic,n,off=unpack_from('<4sii',b)
 if magic not in (b'PWAD',b'IWAD') or n<0 or off<12 or off+16*n>len(b):raise ValueError('invalid WAD directory')
 directory=[]
 for i in range(n):
  a,z,k=unpack_from('<ii8s',b,off+16*i)
  if a<0 or z<0 or a+z>len(b):raise ValueError('invalid lump')
  directory.append((name(k),a,z))
 idx=next(i for i,l in enumerate(directory) if l[0]==map_name)
 wanted={'THINGS','LINEDEFS','SIDEDEFS','VERTEXES','SEGS','SSECTORS','NODES','SECTORS'}
 lumps={}
 for k,a,z in directory[idx+1:idx+11]:
  if k in wanted:lumps[k]=b[a:a+z]
 def records(k,fmt):return list(iter_unpack(fmt,lumps[k]))
 vertices=records('VERTEXES','<hh')
 lines=[Line(*x) for x in records('LINEDEFS','<HHHHHHH')]
 sides=[(a,b,name(c),name(d),name(e),f) for a,b,c,d,e,f in records('SIDEDEFS','<hh8s8s8sH')]
 sectors=[Sector(a,b,name(c),name(d),e,f,g) for a,b,c,d,e,f,g in records('SECTORS','<hh8s8shhh')]
 return Map(map_name,vertices,lines,sides,sectors,records('THINGS','<hhhhh'),records('SEGS','<HHHHHH'),records('SSECTORS','<HH'),records('NODES','<hhhhhhhhhhhhHH'))
def report(m):
 xs,ys=zip(*m.vertices)
 print(f'{m.name}: {len(m.vertices)} vertices; {len(m.lines)} linedefs; {len(m.sectors)} sectors; {len(m.things)} things; {len(m.nodes)} BSP nodes; {len(m.subsectors)} subsectors')
 print(f'coordinate bounds {min(xs)}..{max(xs)}, {min(ys)}..{max(ys)}; start {m.start()}; {len(list(m.static_blockers()))} static blocking edges')
if __name__=='__main__':
 import sys;report(load(sys.argv[1]))
