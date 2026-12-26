"""Compare native 320x200 renderers on the identical 25 combat-route poses.
Usage: python tests/benchmark_renderer.py baseline.ttf candidate.ttf [...]
Requires freetype-py. Does not run a host-side renderer.
"""
import freetype, json, time, sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
schema=json.loads((root/'dist/state-schema.json').read_text())
fields=schema['state_fields']
st=schema['initial'][:]
st[fields.index('assist')]=1
flags=freetype.FT_LOAD_NO_AUTOHINT|freetype.FT_LOAD_PEDANTIC
sim=freetype.Face(str(root/'dist/doom-state.ttf'));sim.set_pixel_sizes(128,128)
samples=[]
for i,cmd in enumerate(json.loads((root/'tests/combat-route-replay.json').read_text())['commands']):
    sim.set_var_design_coords((*st[:3],*cmd,*st[4:]))
    sim.load_char(chr(0xe300),flags)
    st=[y for _,y in sim.glyph.outline.points]
    if i%89==0:
        p=fields.index('pickup0')
        samples.append([*st[:3],*st[7:7+schema['doors']],*st[p:p+schema['pickup_blocks']],st[fields.index('flash')],st[fields.index('hurt')],*st[fields.index('enemy0'):fields.index('enemy_sound')]])
faces=[freetype.Face(p) for p in sys.argv[1:]]
assert len(faces)>=2
for face in faces: face.set_pixel_sizes(16,16)
ts=[0]*len(faces);diff=[0]*len(faces);n=0
for inp in samples:
    baseline=None
    for i,face in enumerate(faces):
        t=time.perf_counter()
        face.set_var_design_coords(inp)
        pix=[]
        for z in range(40):
            face.load_char(chr(0xe500+z),flags)
            pix.extend(y for _,y in face.glyph.outline.points)
        ts[i]+=time.perf_counter()-t
        assert len(pix)==320*200
        if baseline is None:baseline=pix;n+=len(pix)
        else:diff[i]+=sum(a!=b for a,b in zip(baseline,pix))
for path,d,t in zip(sys.argv[1:],diff,ts):
    print(path,n,'pixels;',d,'different;',round(t*1000/len(samples),2),'ms/frame')
assert not any(diff)
