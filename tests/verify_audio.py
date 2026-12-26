import json,math,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from native_audio import effect
import freetype
f=freetype.Face(str(ROOT/'dist/doom-audio.ttf'));f.set_pixel_sizes(16,16)
s=json.loads((ROOT/'dist/audio-schema.json').read_text())
for name,info in s['effects'].items():
 f.load_char(chr(info['char']),freetype.FT_LOAD_NO_AUTOHINT|freetype.FT_LOAD_PEDANTIC)
 pcm=[y for _,y in f.glyph.outline.points]
 assert pcm==effect(name,info['samples'])
 print(name,len(pcm),'exact PCM samples, peak',max(abs(x) for x in pcm)/s['scale'])
