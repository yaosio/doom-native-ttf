"""Replay every recorded actual input from an otherwise unmodified initial state."""
import json,time
from pathlib import Path
import freetype
ROOT=Path(__file__).resolve().parents[1]
s=json.loads((ROOT/'dist/state-schema.json').read_text());fields=s['state_fields'];st=s['initial'][:]
record=json.loads((ROOT/'tests/combat-route-replay.json').read_text());assert record['assist'] and not record['enemy_disabled']
st[fields.index('assist')]=1
f=freetype.Face(str(ROOT/'dist/doom-state.ttf'));f.set_pixel_sizes(128,128);health=fields.index('health');t0=time.monotonic()
for cmd in record['commands']:
 assert len(cmd)==5 and all(x in range(-16,17) for x in cmd)
 f.set_var_design_coords((*st[:3],*cmd,*st[4:]));f.load_char(chr(0xe300),freetype.FT_LOAD_NO_AUTOHINT|freetype.FT_LOAD_PEDANTIC)
 st=[y for _,y in f.glyph.outline.points][:len(st)];assert st[health]>0
assert st==record['end_state'] and st[6] and st[4]&1
print('Completed',len(record['commands']),'native input ticks with all enemies initially active, assist enabled; health',st[health],'bullets',st[fields.index('bullets')],'time',time.monotonic()-t0)
