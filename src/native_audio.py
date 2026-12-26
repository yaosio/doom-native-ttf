"""Original procedural effects encoded as PCM outline values in TrueType.

No sampled game audio or music; the standard font VM writes the sample values.
The browser only transports those numbers to the audio device.
"""
from pathlib import Path
import sys,math,random,json
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from native_state import program,push,op
RATE=16000
def effect(kind,n):
 rng=random.Random(3471 if kind=='shot' else 912)
 low=0;mid=0;out=[]
 for i in range(n):
  t=i/RATE;noise=rng.uniform(-1,1)
  low=.91*low+.09*noise;mid=.64*mid+.36*noise
  if kind=='shot':
   # Brief mechanical report, soft low-frequency thump, fading filtered tail.
   v=(.8*mid+.2*low)*math.exp(-t*32)+.55*math.sin(2*math.pi*(88*t-110*t*t))*math.exp(-t*30)
  else:
   # Distinct low, short damage grunt, not an ear-piercing beep.
   v=(.6*math.sin(2*math.pi*(125*t-170*t*t))+.21*math.sin(2*math.pi*(230*t-190*t*t))+.32*low)*math.exp(-t*20)
  attack=min(1,i/16);release=min(1,(n-i-1)/180)
  out.append(v*attack*release)
 amp=.55 if kind=='shot' else .42;peak=max(abs(x) for x in out)
 return [round(x/peak*amp*16384) for x in out]
def compile(out):
 fb=FontBuilder(1024,isTTF=True);glyphs={'.notdef':TTGlyphPen(None).glyph()};meta={}
 for i,(name,count) in enumerate([('shot',2400),('hurt',2880)]):
  samples=effect(name,count);p=TTGlyphPen(None)
  for j in range(count//4):
   x=(j%64)*4;y=(j//64)*4;p.moveTo((x,y));p.lineTo((x+1,y));p.lineTo((x+1,y+1));p.lineTo((x,y+1));p.closePath()
  g=p.glyph();a=['SVTCA[0]']
  for j,v in enumerate(samples):a+=push(j,v)+op('SCFS')
  g.program=program(a);glyphs[name]=g;meta[name]={'char':0xe400+i,'samples':count}
 fb.setupGlyphOrder(list(glyphs));fb.setupCharacterMap({v['char']:k for k,v in meta.items()});fb.setupGlyf(glyphs)
 fb.setupHorizontalMetrics({n:(1024,0) for n in glyphs});fb.setupHorizontalHeader(ascent=1024,descent=0);fb.setupNameTable({'familyName':'Doom Native Original Effects','styleName':'Regular'});fb.setupOS2();fb.setupPost()
 fb.font['maxp'].maxStackElements=4;fb.font['maxp'].maxSizeOfInstructions=30000;fb.font.recalcTimestamp=False;fb.font['head'].created=fb.font['head'].modified=3880992000;fb.save(out)
 Path(out).with_name('audio-schema.json').write_text(json.dumps({'sample_rate':RATE,'scale':16384,'effects':meta},separators=(',',':')))
if __name__=='__main__':compile(sys.argv[1])
