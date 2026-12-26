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

## Milestone 2: native textured first-person view

![Actual 96×72 native TrueType framebuffer, scaled for readability](dist/preview.png)

`doom-view.ttf` is a real native 2.5D proof of concept, operating on original
Doom-format linedefs rather than a Wolfenstein-style tile map. It casts
perspective rays against the static blocking lines, uses native BSP traversal
to determine the starting player's sector floor/ceiling, projects wall heights,
and samples a texture atlas including walls and flats in TrueType bytecode.
The atlas is sourced from 218 explicitly selected Freedoom art/config files,
not music or audio. Its 157 32×32 texture tiles and palette/shade lookup are
stored inside the font's standard `cvt ` table.

A 96×72 screen is emitted as six strips of 16 columns of palette index
values in the Y coordinates of the native glyph outlines. The split stays
inside FreeType's instruction-execution ceiling. The browser uses stock
FreeType WASM and merely copies those 6,912 palette indexes into its canvas.
The controls produce signed movement/turn inputs; all movement and collision
are native. Both fonts execute in a standard native FreeType installation.

- Independent ray-depth comparison: 7,680 actual map rays, all agree to
  integer precision (93 tie cases); 138,240 native pixels checked in range.
- Native browser-style WASM replay: 20 distinct rendered frames after 20
  native state ticks, average view render about 90 ms on the cloud test CPU.
  Actual mobile performance will vary; optimization is still underway.
- Virtual left and right thumb sticks plus desktop WASD/arrow controls.
- **Not finished:** the initial view displays nearest conservative static
  blocking walls and starting-sector floor/ceiling textures. We have not yet
  implemented multi-height portal span rendering, dynamic doors, weapon and
  enemy sprites, pickups, combat, or the level exit.

```sh
python src/build_art_atlas.py  # uses the bundled source-art archive
python src/native_view.py assets/freedoom-e1m1.wad dist/doom-view.ttf
python tests/verify_view.py
npm install
node tests/verify_wasm.mjs dist/doom-state.ttf dist/doom-view.ttf
```

[Open the browser exploration prototype](https://yaosio.github.io/doom-native-ttf/dist/index.html)

## Milestone 3: native Doom-sector portal rendering

The first static view produced texture changes across the whole floor/ceiling
when the player crossed into a different sector. We replaced it with true
per-ray sector traversal in `src/native_portal.py`. Instead of marching a ray
through a spatial grid and looking only for a solid wall, native code identifies
the initial sector via Doom's BSP, calculates the next exit among that sector's
oriented boundaries, clips the visible vertical window at each actual
height-changing portal, and textures the near floor and ceiling, upper/lower
walls, and solid wall spans. All spans are rasterized to palette pixels inside
the native font; the host still merely transports the strips.

The map has 1,815 directed sector exits, averaging about 10 per sector
(maximum 64), rather than repeatedly testing all 1,175 map linedefs.
Independent CPU comparison: **10,752 exact native portal-ray results,
up to 18 boundary crossings per ray; 193,536 native indexed pixels
range-checked.** The earlier static renderer remains in `src/native_view.py`
for reproducible comparison; the current public view font is the portal
renderer.

```sh
python src/native_portal.py assets/freedoom-e1m1.wad dist/doom-view.ttf
python tests/verify_portals.py
```

Dynamic doors, masked wall/sprites, weapons, enemy behavior, health, ammo,
pickups, exits, and directional step height are still in progress. This is
a native map-exploration prototype, not yet the completed game.

## Milestone 4: higher-resolution view and native doors

The default native pixel buffer is now **128×96** (12,288 pixels, 78% more
than the previous 96×72 view). Select "Quality: fast" to use a separate
96×72 font instead. Both fonts compute pixels themselves, rather than
upscaling a low-resolution image.

We increased angular precision eightfold and intersection depth precision
fourfold. Degenerate corners are detected inside the font; a ray is retried
with small deterministic subpixel perturbations if its sector has no reachable
exit. Across all 256 camera angles at spawn, the native diagnostics report
zero missing or unfinished rays (24,576 fast-mode rays and 32,768 high-mode
rays), compared with 453 missed rays under the earlier integer traversal.
The same simulator now updates 15 movable door sectors, detects manual,
key-locked and walk-triggered doors, handles opening/closing, adjusts collision
clearance, and recognizes the exit trigger. The renderer shares the door
state via opaque numeric axes. Keys are not yet collectible; combat, sprites,
and remaining specials are still work in progress.

Measured with the same stock FreeType WASM on the cloud computer, 12
moving/turning frames averaged 120 ms at fast resolution and 187 ms at high.
The higher mode is optional because phone performance varies.

```sh
python src/native_game.py assets/freedoom-e1m1.wad dist/doom-state.ttf
python src/native_game_view.py assets/freedoom-e1m1.wad dist/doom-view-fast.ttf 96 72
python src/native_game_view.py assets/freedoom-e1m1.wad dist/doom-view.ttf 128 96
python tests/verify_game.py
npm install
node tests/verify_game_wasm.mjs
```

The older verification scripts target the earlier static/portal builds,
not the new dynamic font ABI.

## Milestone 5: native texture optimization and parallel rendering

All native texture calculations still run in TrueType bytecode. We avoid
repeating invariant wall-span horizontal texture coordinates and lighting,
wrap integral texture coordinates using fixed-point floor/modular arithmetic,
and write directly into outline points instead of a separate pixel buffer.
A comparison of 32 positions/angles produced **393,216 identical pixels**;
mean system FreeType time went from 167 to 140 ms. The stock WASM benchmark
over 12 moving/turning frames changed from 120 to 101 ms (96×72) and from
187 to 153 ms (128×96).

The optional parallel host uses up to four independent standard FreeType
instances in web workers. Each receives identical opaque state axes, loads
only its assigned glyph strips, and returns their native palette indices.
No rendering or game logic was moved out of the font. Parallel speed varies
by CPU and browser; "Render: single" provides a fallback and comparison.
The main thread continues reading input and ticking the native simulation
while workers build a frame, improving control responsiveness.

The browser bundle also includes the exact unmodified stock FreeType WASM
2.14.3 package and its upstream licenses under `dist/vendor/freetype`. The
host fetches the binary only once and hands the same bytes to each worker,
avoiding worker-specific CDN/network initialization. No game engine is
compiled into that WASM.

## Milestone 6: transparent sprites and native pickups

The renderer now uses selected BSD-licensed Freedoom sprites. The native
font walks the sectors a ray actually crosses, tests billboard intersections,
clips sprite spans to the current portal opening, then composites transparent
and opaque texels in depth order. A native pistol overlay uses the same
transparent atlas. The state font also holds health, armor, ammunition,
weapon ownership, key ownership and pickup-consumed bitfields: 78 actual
medium-skill pickups are implemented. The host simply displays those values
and transports the pickup masks to the rendering font. All 78 actual item
coordinates tested successfully, with each pickup applying exactly once. A
second check shows the blue key vanishing from the font-rendered pixels after
its bit is set. Enemy sprites currently stand still; shooting, enemy AI,
damage, remaining level specials and full gameplay are upcoming.

```sh
python src/build_sprite_atlas.py
python src/native_game.py assets/freedoom-e1m1.wad dist/doom-state.ttf
python src/native_game_view.py assets/freedoom-e1m1.wad dist/doom-view-fast.ttf 96 72
python src/native_game_view.py assets/freedoom-e1m1.wad dist/doom-view.ttf 128 96
python tests/verify_pickups.py
python tests/verify_game.py
node tests/verify_game_wasm.mjs
```

For the previous no-sprite renderer, the matched stock WASM parallel benchmark
was 157 ms using one worker, 92 ms using two, and 76 ms with four. All 147,456
pixels matched. The live browser displayed 77 ms at 128×96 with four workers.
The sprite build adds real work, so its frame time differs.

## Milestone 7: first native combat prototype

Both Fire buttons and Space now send a native fire input. The state font
performs pistol cadence, ammunition consumption, hit selection, wall/door
line-of-sight, damage, armor absorption, enemy health and periodic enemy
retaliation. The view font receives opaque health and flash axes, changes
the pistol sprite during firing and replaces dead monsters with corpse
sprites. The current prototype has 29 medium-skill enemies at their actual
map positions. They can attack and die but do not yet move. Weapon switching,
full Doom AI, lifts, other moving-floor specials and complete level traversal
remain unfinished. This is not yet a verified complete run of E1M1.

```sh
python tests/verify_combat.py
```

## Milestone 8: real grates, sector boundary recovery, moving floors

The apparent invisible walls near the beginning were partly real impassable
metal grates whose two-sided middle textures were missing. The compiler now
preserves the alpha of eight actual masked textures, and the font composites
them at wall depth in the same native transparent-span pass as sprites.
The collision remains intentional; the metal is now visible.

Boundary-origin recovery was also corrected. A camera exactly on a portal
line could cause all 128 rays to fail and repeatedly retry, producing a
long floor/ceiling texture and lower frame rate. A native failed-ray retry
now samples a tiny direction-aware offset across the boundary, reselects
its starting sector and traces from the nudged point. Fourfold finer depth
ordering also separates close portal intersections. In an identical stress
test of **152,576 rays across opening-room grid points and map-wide sample
positions**, the old build had 4,383 missing ray results; the new build
had **zero** missing rays and zero incomplete vertical windows.

All five actual moving-floor sectors are now supported (repeatable
lifts and one-shot floor-lowering switches). Use rays can activate a switch
across an adjacent open sector but not through an intervening solid wall.
Native collision treats large steps directionally: a climb too high is
blocked, but a drop from the higher floor works. The player camera and
sprite anchors follow actual moving-floor heights. In the native test, the
central lift lowers from a switch on its approach, the player rides it, and
the floor rises back. Two real downward ledges were tested; the grate
remains solid. Optimistic sector connectivity now reaches both the blue
key and the exit; a complete gameplay replay is still being developed.

```sh
python src/build_masked_atlas.py
python tests/verify_boundary_rays.py
python tests/verify_lifts.py
python tests/verify_route_structure.py
```

## Milestone 9: pursuers, analog controls, visible effects and sound

All 29 medium-skill creatures have actual native position, health, current
sector and awareness state. Their staggered pursuit uses native line of sight,
world collision and actor collision, and sprites are discovered using native
runtime per-sector enemy buckets. They can move, retaliate, and leave corpses.
This is a basic pursuit AI, not a faithful reproduction of every Doom monster
state machine.

The thumbsticks now deliver sixteen analog levels with a gentle curve near
center. Native motion tests produced 2, 3, 6, 9 and 12 world units for increasing
stick deflection. Native damage applies a red palette tint to every output
pixel; the real licensed Freedoom muzzle sprite is drawn fullbright at the
barrel for four ticks. The state font produces explicit shot and hurt events.
A separate font encodes two original procedural, non-musical effects (2,400
and 2,880 exact PCM samples), which the host sends to Web Audio. Health reaching
zero shows an unmistakable YOU DIED / Restart overlay; the actual player
movement stops in the state font. The landscape menu is confined to a safe
side gutter rather than covering the view.

An 800-view stress test around the lift and its destination returned no native
glyph errors in the preceding build. To make complex views more robust, the
new renderer has identical 8-, 4- and 2-column glyph variants. The host normally
loads eight columns and retries smaller native glyphs only on interpreter
failure; it never computes or approximates their artwork. All 12,288 pixels
matched exactly even with damage and muzzle effects active.

An isolated navigation replay of 1,275 ordinary native inputs goes from spawn
through the central lift, the pillar-lowering switch, the blue key and exit.
Enemies are deliberately disabled for that test. Full combat traversal remains
to be audited separately.

```sh
python src/native_audio.py dist/doom-audio.ttf
python tests/verify_audio.py
python tests/verify_analog_ai.py
python tests/replay_route.py
```

## Milestone 10: completed combat run, optional Assist

The first full native combat replay reached the actual level exit from spawn
with every enemy initially alive and pursuing. The script used ordinary
movement, turn, Use and Fire inputs only. It collected the ammo box revealed
by the pillar switch, a medkit and the blue key, rode the actual lift,
fought enemies and reached the exit with 40 health and 31 bullets in
**2,183 native ticks**. This run used the optional reduced-damage Assist
setting: two health lost without armor and one with armor, versus normal
six/four. Normal mode is unchanged; Assist is a project-specific accessibility
option, not a claim of exact classic Doom difficulty rules.

```sh
python tests/verify_combat_replay.py   # replay every recorded input, no planner
python tests/replay_combat.py           # reproduce the input-search process
```

## Milestone 11: authentic Freedoom sound effects

Replaced the experimental synthesized effects with the BSD-licensed Freedoom
`dspistol.wav` and `dsplpain.wav` effects. Their complete original 8-bit mono
PCM values at 22,050 Hz are preserved exactly (linear conversion to signed
outline units) in short native-font glyph blocks. The licensed WAVs, Git
object hashes, attribution and reproducible compiler are included. No music
or commercial Doom recordings are used. The browser still only transports
the native outline samples to Web Audio.

## Milestone 12: over 5× more pixels at practical speed

The world rasterizer now calculates invariant plane and wall span terms once.
The exact perspective numerator for a wall is incremented by the same depth
on each output row; per-pixel rendering uses specialized floor/ceiling/wall
functions and the native interpreter's bounded LOOPCALL rather than the
recursive binary call tree. The renderer also initializes static enemy
bucket storage in prep (verified storage is restored on every glyph).
The original and optimized font returned all **294,912 identical pixels**
across a 24-view position/angle test; mean system FreeType time fell from
163 ms to 76 ms. Tests of preshaded oversized texture banks and 16-column
tiles were slower and were not shipped.

Four actual quality settings are available: 96×72, 128×96, 192×144, and
the original Doom 320×200 pixel dimensions. The last is not a scaled 128×96
image: every one of its 64,000 palette pixels is evaluated by the native
font. The browser only copies them and displays the classic 4:3 rectangle.

Stock FreeType WASM, 12 matched moving/turning views, one vs four workers:

| Native resolution | Single (ms/frame) | Four workers (ms/frame) |
|---|---:|---:|
| 96×72 | 60.5 | 36.9 |
| 128×96 | 78.7 | 28.9 |
| 192×144 | 146.8 | 57.3 |
| 320×200 | 279.4 | 107.4 |

All one-worker and four-worker pixels were equal, with zero fallback glyphs
needed on this benchmark. Browser/mobile hardware will vary; the measured
cloud Node WASM results are not a promise of those FPS on every phone.

```sh
node tests/verify_quality.mjs
```

## Milestone 13: visible 3D combat and more parallel speed

Enemy attack height is now interpolated along each segment and compared
against the actual opening at every portal, including moving floors/doors.
A regression at the real elevator trench placed a ranged enemy on floor 0
and the player above at floor 136: the previous horizontal-only test
incorrectly caused damage (94 health); the new 3D ray leaves health at 100.
Demons now bite only within close melee range. Humans and shotgun enemies
display native attack sprite frames; imps launch actual native moving fireballs
with three-dimensional position, velocity, lifetime, portal collision and
player impact. A test confirms an imp fireball hits a stationary player after
four ticks (91 health), but misses a player who strafes (100 health). The
actual Freedoom attack frames and fireball, bite and shotgun sound effects
are included under their upstream BSD license. No music is bundled.

The new recorded complete combat replay finishes in 2,146 ordinary input
ticks with all enemies initially active and Assist enabled, collecting the
ammo box, medkit and blue key, and ends with 61 health and 36 bullets.

Further native inlining eliminated avoidable per-pixel storage operations.
On identical original-resolution views, 1,536,000 pixels matched and mean
single-worker time fell from 248 to 200 ms (about 19%). In a separate varied
320×200 worker benchmark, round-robin strip assignment reduced four-worker
time from 93 to 78 ms; six workers with round-robin achieved 57 ms, compared
with eight at 64 ms. These are cloud measurements, not guarantees for a
phone. The host now offers an adjustable worker count and distributes actual
native glyphs across workers. It never renders or simulates gameplay itself.

```sh
python tests/verify_enemy_attacks.py
python tests/verify_combat_replay.py
```

## Milestone 14: stop checking occluded geometry

Native portal traversal now stops scheduling groups of four intersection
steps as soon as the vertical visibility window has closed. Directed
axis-aligned sector exits are also grouped by normal, skipping all
back-facing groups at once. Equal-distance intersections retain the original
descriptor order. No geometry, samples, or image quality were removed.

A native FreeType benchmark replayed 25 camera/state samples from the actual
complete combat route at 320×200. All 1,600,000 pixels matched the preceding
build. Mean single-worker time was 175.20 ms before, 159.11 ms with
direction groups, and 134.74 ms with both optimizations (23.1% less time).
These are cloud CPU timings, not measured phone FPS.

The compiler emits per-font schema sidecars separately from the four-quality
browser manifest, preventing a font rebuild from overwriting that manifest.
Run the all-resolution worker test before publishing a release.

The browser now dynamically distributes pairs of scattered strips in original
320×200 mode once the worker fonts are loaded. This is only host scheduling
of identical native glyphs, not a second renderer. In a six-worker Node WASM
benchmark over 46 actual combat states, average fixed-share times were
41.2, 38.7, and 34.8 ms; two-strip dynamic batches took 34.6 and 35.3 ms
(each had identical native pixels). Device/core scheduling varies.
The browser also copies a packed RGBA palette value rather than four writes
per pixel; this is only pixel transport. Lower resolutions and initial font
load retain the simpler fixed-share dispatch.
