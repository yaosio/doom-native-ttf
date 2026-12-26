import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from native_audio import source_effect
import freetype
f=freetype.Face(str(ROOT/'dist/doom-audio.ttf'));f.set_pixel_sizes(16,16)
s=json.loads((ROOT/'dist/audio-schema.json').read_text())
for name,info in s['effects'].items():
 pcm=[]
 for block in info['blocks']:
  f.load_char(chr(block['char']),freetype.FT_LOAD_NO_AUTOHINT|freetype.FT_LOAD_PEDANTIC)
  data=[y for _,y in f.glyph.outline.points];assert len(data)==block['points'];pcm.extend(data[:block['samples']])
 assert pcm==source_effect(name) and len(pcm)==info['samples']
 print(name,len(pcm),'exact licensed sound effect PCM values, peak',max(abs(x) for x in pcm)/s['scale'])
