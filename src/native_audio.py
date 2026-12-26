"""BSD-licensed Freedoom sound effects as exact PCM values in native glyphs.

Only sound effects, no game soundtrack. Split into safe 2048-sample glyphs.
The TrueType interpreter writes sample coordinates; the host only copies PCM.
"""
from pathlib import Path
import json,sys,wave,zipfile,io
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from native_state import program,push,op
ROOT=Path(__file__).resolve().parents[1]
RATE=22050
BLOCK=2048
def source_wave(name):
 path={'shot':'sounds/dspistol.wav','hurt':'sounds/dsplpain.wav','fireball':'sounds/dsfirsht.wav','bite':'sounds/dssgtatk.wav','shotgun':'sounds/dsshotgn.wav'}[name]
 with zipfile.ZipFile(ROOT/'assets/freedoom-sounds-source.zip') as z:
  with wave.open(io.BytesIO(z.read(path))) as w:
   assert w.getnchannels()==1 and w.getsampwidth()==1
   return w.getframerate(),[(v-128)*128 for v in w.readframes(w.getnframes())]
def source_effect(name):return source_wave(name)[1]
def compile(out):
 fb=FontBuilder(1024,isTTF=True);glyphs={'.notdef':TTGlyphPen(None).glyph()};meta={};cmap={};ch=0xe400
 for name in ('shot','hurt','fireball','bite','shotgun'):
  rate,samples=source_wave(name);blocks=[]
  for j in range(0,len(samples),BLOCK):
   pcm=samples[j:j+BLOCK];count=len(pcm);points=(count+3)//4*4;pcm=pcm+[0]*(points-count)
   p=TTGlyphPen(None)
   for i in range(points//4):
    x=(i%64)*4;y=(i//64)*4;p.moveTo((x,y));p.lineTo((x+1,y));p.lineTo((x+1,y+1));p.lineTo((x,y+1));p.closePath()
   g=p.glyph();a=['SVTCA[0]']
   for i,v in enumerate(pcm):a+=push(i,v)+op('SCFS')
   g.program=program(a);label=f'{name}{j//BLOCK}';glyphs[label]=g;cmap[ch]=label;blocks.append({'char':ch,'samples':count,'points':points});ch+=1
  meta[name]={'samples':len(samples),'sample_rate':rate,'blocks':blocks}
 fb.setupGlyphOrder(list(glyphs));fb.setupCharacterMap(cmap);fb.setupGlyf(glyphs)
 fb.setupHorizontalMetrics({n:(1024,0) for n in glyphs});fb.setupHorizontalHeader(ascent=1024,descent=0);fb.setupNameTable({'familyName':'Doom Native Freedoom Effects','styleName':'Regular'});fb.setupOS2();fb.setupPost()
 fb.font['maxp'].maxStackElements=4;fb.font['maxp'].maxSizeOfInstructions=30000;fb.font.recalcTimestamp=False;fb.font['head'].created=fb.font['head'].modified=3880992000;fb.save(out)
 Path(out).with_name('audio-schema.json').write_text(json.dumps({'sample_rate':RATE,'scale':16384,'effects':meta},separators=(',',':')))
if __name__=='__main__':compile(sys.argv[1])
