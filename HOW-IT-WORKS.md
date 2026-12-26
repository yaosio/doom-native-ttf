# DOOM in TrueType: how it works and how we made it faster

This is a playable, experimental reconstruction of a Doom-format level running its game and renderer as **native TrueType hinting bytecode**, using the real BSD-licensed Freedoom Phase 1 E1M1 map and selected artwork/sound effects. It is not the original commercial Doom engine and does not include its WAD or soundtrack. No JavaScript or WebAssembly game engine is hiding behind a font display: WebAssembly is the unmodified standard FreeType interpreter, and the browser is the input, clock, audio playback and pixel-copying host.

## How a font becomes a game

- [State-font compiler](src/native_game.py): the input controls and previous game state arrive as variation-axis values. A glyph's hinting program computes new state (position, collision, doors, lifts, items, health, ammo, enemies and projectiles). Its outline point coordinates encode the updated numbers.
- [View-font compiler](src/native_game_view.py): the hinting program traces directed walls through actual adjacent sectors. It clips vertical visibility as portals open or close, samples texture palettes, and depth-composites grates, sprites, projectiles, the pistol, muzzle flashes and damage tint. The native glyph outline coordinates encode palette indices, one per actual output pixel.
- [Audio-font compiler](src/native_audio.py): licensed Freedoom sound-effect PCM samples are stored in native glyph blocks. The standard interpreter reads the outline values; Web Audio plays them. There is no bundled music.
- [Browser host](dist/host.mjs) and [worker](dist/view-worker.mjs): forward input/state to the font engine, request independent column-strip glyphs, copy their resulting pixels into a canvas and hand samples to the audio device. The canvas does not calculate any game geometry. Keyboard and mobile dual-stick controls use the same native input path.

The four selectable resolutions are 96×72, 128×96, 192×144 and 320×200 (64,000 actual font-computed pixels per frame). At original resolution, a full frame contains more than five times the pixels of 128×96. The font must calculate every one of them.

## Optimizations that actually worked

| Approach | What changed |
|---|---|
| Sector adjacency | Instead of checking all map walls for every ray, only traverse boundaries of the current sector and then the next visible sector. |
| Native span specialization | Separate floor, ceiling and wall sampling; compute invariant terms once per span, increment the wall perspective numerator exactly per row, and use stock TrueType LOOPCALL. |
| Less interpreter bookkeeping | Inline frequently used sampling operations and reuse invariants instead of repeatedly reading and writing storage. |
| Sprite sector buckets | Avoid checking every moving enemy for every ray. Only query enemies in a sector the ray reaches. |
| Back-facing boundary groups | Skip a whole group of directed axis-aligned walls when its normal faces the wrong way. Keep the previous deterministic tie-break for equal-depth intersections. |
| Early occlusion termination | Stop scheduling groups of portal checks once the ray's vertical visibility window has completely closed. This skips work without losing visible geometry. |
| Independent native strips | Render identical strips in multiple FreeType worker instances. Interleave columns to balance scene complexity; at 320×200, let the next free worker claim another pair of strips once fonts are loaded. |
| Packed pixel transport | Copy the returned palette index as a precomputed RGBA value; the browser only transports the result. |
| Narrow native glyph recovery | If a complex 8-column glyph hits an interpreter limit, retry the same native columns as 4- or 2-column glyphs. No approximate fallback or quality loss. |

## Measured results

These are same-input comparisons where stated, using the project's cloud CPU. They are not a promise of identical frame times on every phone.

| Experiment | Baseline | Optimized | Verification |
|---|---:|---:|---|
| Native span sampler, 24 views | 163 ms | 76 ms | 294,912 identical pixels |
| Inlined native sampler, original resolution | 248 ms | 200 ms | 1,536,000 identical pixels |
| Direction groups + early occlusion, 25 real combat poses at 320×200 | 175.20 ms | 134.74 ms | 1,600,000 identical pixels |
| Four-worker strip assignment, original resolution | 93 ms contiguous | 78 ms interleaved | Same native pixels |
| Six-worker dynamic work distribution, 46 combat poses | 34.8–41.2 ms fixed | 34.6–35.3 ms dynamic | Same native pixels |

In a separate live-browser smoke test of the final release, one full-resolution frame took 56 ms with six workers; actual frame times vary by scene, hardware and scheduling. These are distinct tests, so multiplying their ratios would not be an honest end-to-end speedup.

## What didn't work

Pre-shaded expanded texture atlases, combined lighting/distance lookup tables, larger glyph tiles, direction-specialized wall dispatch without grouping, excessive storage caching, stack-resident pixel indices, merging equal-vector denominators, and a further behind-camera plane rejection were either slower, inconclusive, or increased interpreter-limit failures. They were not shipped. The meaningful savings came from avoiding whole categories of geometry checks and balancing independent real glyph work, rather than repeatedly tuning individual operations.

## Correctness checks

- 152,576 map and sector-boundary rays checked, including exact sector edges, with no missing ray exits in that test.
- All four resolution presets compared across single and multi-worker rendering.
- Native pickup, doors, lifts, collision and combat tests.
- A real trench attack regression: an enemy on floor 0 could incorrectly damage a player on floor 136 in the old implementation. The corrected native 3D visibility test leaves health at 100 instead of 94.
- The native projectile test confirms that an imp fireball hits a stationary player after four ticks, but misses when the player strafes.
- A complete recorded combat route of 2,146 input ticks, starting with active enemies and Assist enabled, reaches the exit with 61 health and 36 bullets.

## Reproduce and explore

The [repository README](README.md) contains architecture, build instructions, asset provenance and milestone history. Useful tests and benchmarks:

```sh
python tests/verify_enemy_attacks.py
python tests/verify_combat_replay.py
python tests/verify_boundary_rays.py
node tests/verify_quality.mjs
python tests/benchmark_renderer.py baseline.ttf candidate.ttf
node tests/benchmark_worker_distribution.mjs
```

The Python renderer benchmark compares original-resolution native font files over recorded combat poses; the worker benchmark uses stock FreeType WASM. See the README for dependencies and build commands.

[Play the final prototype](https://yaosio.github.io/doom-native-ttf/dist/index.html?v=20) · [Source and downloadable fonts](https://github.com/yaosio/doom-native-ttf)

The project is deliberately one level, with a simplified Doom-style gameplay system. It demonstrates that the genuine font interpreter can perform this unusually ambitious work; it does not claim complete engine compatibility, every original game mechanic, or a browser-free autonomous font.
