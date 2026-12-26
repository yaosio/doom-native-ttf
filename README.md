# Doom in native TrueType — experimental

Goal: a **playable first Doom-format level** whose renderer and gameplay are
executed by the native TrueType hinting VM. The host may read buttons, pass
opaque state between native ticks, transport returned pixels/PCM, and supply
time. It must not run a separate Doom game engine, WebGL renderer, collision
system, enemy AI, or game logic.

This is a research project, not a finished port. The first milestone is
the native movement/collision state glyph on genuine Doom map geometry.
The final target includes Doom-style multi-height sectors, doors, textured
walls/floors, sprites, combat, pickups, and a level exit. We will distinguish
a faithful reimplementation from a byte-for-byte or full original engine port
unless the latter is actually demonstrated.

## Why not just compile Doom to WebAssembly?

That would defeat the point. Our previous
[cinematic](https://github.com/yaosio/wolf3d-ttf) used actual font bytecode for
3D and sound. The same standard FreeType virtual machine executes this project.
The demo viewer may use stock FreeType WASM for reliable browser support;
none of the custom game engine will be compiled as WASM.

The existing [ttf-doom raycaster](https://github.com/4RH1T3CT0R7/ttf-doom)
is useful prior art, but explicitly leaves game logic in JavaScript. Our
goal is to push further: the font computes the actual new game state as well
as visual output. The earlier [Doom source release](https://github.com/id-Software/DOOM)
is the behavioral reference.

## Current milestone: actual font-side collision on an authentic Doom-format map

The bundled test map is Freedoom Phase 1 E1M1, **not the commercial Doom E1M1**.
Its PWAD contains only map lumps (no music or sound). The compiler also
accepts the original E1M1 from a player's own authorized WAD offline; the
commercial game data is not distributed in this repository. Asset provenance
and the Freedoom copyright/redistribution notice are in `assets/`.

- 1,196 vertices, 1,175 line definitions, 182 sectors, 292 things, 681 BSP nodes.
- 815 conservative static blocking edges.
- A 64-unit collision grid with 3,705 cells and 852 shared unique wall lists.
- The actual 118,364-byte `dist/doom-state.ttf` is a six-axis variable font.
  A glyph receives player x, y, angle and forward/strafe/turn input. Its native
  instructions turn the player, transform movement, check circle-to-segment
  collision, and resolve sliding along the X and Y directions.
- The glyph returns its new player x, y, angle and blocked flag in the Y
  coordinates of four points. The host only transports that state.
- Independent exact reference test: **2,400 native state transitions matched,
  including 221 blocked movements.** No game-state calculation is performed
  in the host.

Limitations: this first version has a conservative static collision model.
It is not yet fully playable, does not yet implement dynamic doors or
directional step-height changes, and is not a claim of completed Doom port.

## Build and verify

```sh
python -m pip install fonttools freetype-py
python src/wad.py assets/freedoom-e1m1.wad
python src/native_state.py assets/freedoom-e1m1.wad dist/doom-state.ttf
python tests/verify_state.py
```

Next: implement native first-person rendering of true Doom linedefs and
multi-height sectors, then integrate movement, native input-state round trips,
dynamic doors, combat, enemy state, sprites, pickups and an exit. Make every
milestone independently reproducible before expanding scope.
