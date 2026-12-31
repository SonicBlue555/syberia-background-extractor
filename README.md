# Syberia (2002 PC) Background Extractor

Extractor for the pre-rendered background artwork of **Syberia** (2002 PC,
Microïds), reading the original `.syj` textures from an installed copy of the
game. No game data is included; you need your own copy of the original PC
release.

Current status: **Steps 1–4 and the one-step launcher are implemented and
verified** — `.syj` background extraction, Bink/WaterMask cataloging, CMO
placement mapping, WebM media conversion, the interactive HTML gallery with
animated overlays and water waves, and `run_syberia.py` (+ `.bat`/`.command`/
`.sh` wrappers). Everything below is included in release **v0.1.0**.

## Features

- **Lossless `.syj` decoding** - each `.syj` file is a JPEG/JFIF stream with the
  first 10 bytes (`FF D8 FF E0 00 10 4A 46 49 46`) missing. The extractor
  restores those bytes and writes the complete JPEG byte-for-byte, with no
  recompression.
- **Grouped by scene** - every `Textures/<scene>/*.syj` is written to
  `<output>/<scene>/<name>.jpg`, preserving the original texture folders.
- **Manifest** - `backgrounds.json` lists every extracted background with its
  `file`, `width`, `height`, byte size and original `source` path, grouped under
  `scenes`. Each scene records whether a matching `Cmo/<scene>.cmo` exists
  (`cmo` is `null` for the `InGame` UI folder).
- **Log and filter** - `extract_log.txt` records failures and the summary;
  `--only SCENE,...` extracts selected scenes (case-insensitive).
- **Scene animation catalog** - `extract_animations.py` scans `Video/**/*.syb`
  (Bink Video), parses every header without external tools, classifies the
  clips into scene (`Pack1..4`), menu (`PackMenu`) and cutscene (`Video/` +
  `Video/AN`) groups, and maps `ab<id>[-n][_r].syb` clips to backgrounds with
  the same numeric id (`sc<id>-<variant>.syj`).
- **WaterMask decoder** - `.msk` files (both the 32-byte `MSK ` v1.1 header and
  the older 24-byte header) decode into 600 scanline span lists (inclusive
  `[x0, x1]` columns); `wa<id>-<n>.msk` masks map to backgrounds by numeric id.
  `animations.json` contains the clip catalog, mask spans and id mappings.
- **CMO placement mapping** - `syberiacmo.py` reads the compressed Virtools CMO
  container, object table and class-45 local-parameter chunks. For every
  `BinkAnimBlock` behavior in `Cmo/*.cmo`, `extract_animations.py` extracts the
  clip filename, top-left `x`/`y`, `z` order, `play_once`, `play_backwards`,
  `frame_rate` and optional `volume`, then attaches the placement to the
  matching scene clip in `animations.json` (identical duplicate blocks are
  merged with an `occurrences` count). Placements are validated against
  background bounds.
- **Orphan clip resolution** - the four Pack2 `ab21045-*` clips have no
  `sc21045-*` background by id. `ValTrain.cmo` places them at `(335, 47)`, the
  same rectangle as `ab19000`/`ab19000_r` belonging to
  `ValTrain/sc19000-0`; a composite check confirms they fit that doorway.
- **Variant filtering** - `clip_variants.json` records, for the 102 scene clips
  whose numeric id has multiple background variants, which variant(s) each clip
  actually fits (boundary + static-pixel visual-fit scoring against sample
  frames). 46 clips are restricted to specific variants; the rest genuinely fit
  every matching variant. Example: `ab41120-1..4` (snowy winch/locomotive
  clips) appear only on snowy `AraStation/sc41120-1`, not on the dry
  `AraStation/sc41120-0` background.
- **Optional FFmpeg verification** - `--verify` fully decodes every
  scene/menu clip with FFmpeg and checks the decoded frame count against the
  Bink header.
- **Browser media conversion** - `build_media.py` transcodes every placed scene
  clip (216) from Bink `.syb` to small VP9 WebM files under `clips/` using
  FFmpeg (video only; odd dimensions preserved; parallel workers via `--jobs`).
- **Interactive gallery** - `make_gallery.py` builds `thumbs/` (Pillow) and a
  self-contained `gallery.html` (no server/network): searchable scene grid,
  per-background thumbnail strip, background stage at native aspect ratio
  (including 1200×600 wide views), positioned video overlays, looping clips
  autoplaying, one-shot clips triggered from outlined animation boxes or the side
  panel (the **Animation boxes: on/off** button above the stage hides the
  dashed boxes and disables box clicks while side-panel buttons keep working),
  alternatives grouped when they share a rectangle, per-slot loop
  switching (loop buttons carry an explicit **ON** / **PAUSED** / **OFF**
  badge and click-to-pause/resume; one-shots show **PLAYING** while active),
  an animated water effect driven by the decoded WaterMask spans
  (WebGL ripple shader: travelling waves with a gentle domain warp, speed and
  wavelength tuned to the original game, that
  distort reflections naturally and calm down toward the near edge of each
  water area; **Water animation: on/off**, on by default for masked
  backgrounds) and hash deep links
  (`#scene=ValReceptionInn&bg=sc10010-0`). Images are loaded through a small
  queued/retried loader and video errors are retried with stale-event guards,
  so transient `file://` failures do not leave a false "Clip failed to load"
  message. Masked backgrounds are also embedded as data URIs inside
  `gallery.html` so the WebGL texture stays origin-clean under `file://` (a
  2D-canvas tile warp is kept as a fallback when WebGL is unavailable).
- **One-step launcher** - `run_syberia.py` checks Pillow/FFmpeg and runs all
  four steps in order (extraction → catalog/placements → WebM conversion →
  gallery) with per-step progress and timing, then prints the gallery path;
  `--jobs`, `--verify`, `--force`, `--open` and `--ffmpeg` are passed through.
  `run_syberia.bat` (Windows), `run_syberia.command` (macOS) and
  `run_syberia.sh` (Linux) forward their arguments to it.
- **Dependencies** - Python 3 standard library for extraction and cataloging;
  Pillow is required by `make_gallery.py` for thumbnails; FFmpeg is required
  for `--verify` and `build_media.py`.

## Verified results (GOG English release, Python 3.12)

- **554 `.syj` files** in **43 `Textures/` folders**, 0 failed.
- All 554 restored JPEGs were fully decoded with Pillow and byte-compared to
  the original JPEG streams: **0 errors**.
- **42 game scenes** with matching CMO files: **474 backgrounds**
  - 465 at 800×600
  - 9 at 1200×600: `BarBirdcage1/sc21140-0`, `BarRiverSide/sc24020-0`,
    `ValField/sc11170-0`, `ValField/sc11190-0`, `ValField/sc11190-1`,
    `ValStreet/sc11100-0`, `ValStreet/sc11130-0`, `ValVoralberg/sc14050-0`,
    `ValVoralberg/sc14050-1`
- **`InGame` UI folder** (no CMO): **80 images** — 73 at 800×600, 3 at 449×418,
  3 at 533×423, 1 at 320×240.
- Total extracted JPEG size: 62.8 MB (the same as the source `.syj` files plus
  the 10-byte prefix per file).

### Steps 2 + 3 catalog and placement results (same GOG release)

- **280 Bink `.syb` files** cataloged, 0 parse failures:
  - **223 scene clips** in `Video/Pack1..4` (88 / 49 / 61 / 25; 49,634 frames,
    1,661 s total; 30 fps except 2 clips at 22 fps and 1 each at 20 and 24 fps)
  - **15 menu clips** in `Video/PackMenu`
  - **42 cutscenes** (`Video/` root + `Video/AN`, 800×600/800×432, with audio)
- **43 CMO files** parsed (264,388 objects), **237 `BinkAnimBlock` blocks** found
  in 34 scene CMOs. They place **216 distinct scene clips** at **216 unique
  placements** (21 identical duplicate occurrences merged; 237 raw blocks).
  - All 216 placements are inside their backgrounds' bounds; every CMO scene
    agrees with its ID-mapped background scenes; 0 placement failures.
  - 54 of the 170 backgrounds with placed clips have at least one looping clip
    (`play_once = false`); the rest are one-shot (`play_once = true`).
  - **7 cataloged scene clips are unused** in any CMO: `ab11190-1`,
    `ab33110-3`, `ab41120`, `ab42020-2`, `ab42110`, `ab42150`, `ab44030`.
- **All 223/223 scene clips are mapped to backgrounds:** 219 by numeric id plus
  the four **`ab21045-*`** clips (Pack2) resolved to `ValTrain/sc19000-0` via
  `ValTrain.cmo` and visual verification. 216 used clips cover **170 unique
  backgrounds across 34 scenes**.
- **Variant refinement:** of the 102 clips with multi-variant ids, 46 are
  restricted to the specific variant(s) they fit and 56 fit all matching
  variants (see `clip_variants.json`). This drops 8 mismatched background
  assignments (178 → 170 backgrounds with clips): for example
  `AraStation/sc41120-0` (dry station) now has no clips, while the snowy
  `AraStation/sc41120-1` keeps all four `ab41120-*` clips.
- **55 WaterMask `.msk` files** decoded, 0 failures: 23 use the `MSK ` v1.1
  header, 32 the older 24-byte header; **21,939 spans**, 2,384,789 mask pixels.
  All 55 masks map to backgrounds (63 unique backgrounds across 13 scenes).
  Multi-variant ids apply to all variants of that background (spot-checked
  overlays align with the water areas).
- Union of placed clips + masks: **211 backgrounds across 35 of 42 scenes**
  (22 backgrounds have both). The 7 scenes without any linked clip/mask are
  `BarUnivDir`, `BarUnivHall`, `BarUnivLab`, `BarWall`, `CitHouse`,
  `CitMuseum` and `ValAttic`.
- **FFmpeg decode verification:** all **238/238** scene + menu clips decoded
  completely with frame counts matching their Bink headers (0 failures).
- `animations.json` is ~1.43 MB (placements and mask spans included) and is
  written to the same output folder as the background extraction.

### Step 4 media + gallery results

- **216/216 placed clips** transcoded to `clips/<name>.webm` (VP9, video only)
  in 32 s with 6 workers: **16.61 MB total**, 0 failures. All 216 WebMs were
  decoded again with FFmpeg and frame counts matched the headers (0 failures).
- **554 thumbnails** generated under `thumbs/` (7.62 MB total, 320×240 max).
- `gallery.html` is ~11.5 MB: the compacted inline data (~0.44 MB) plus the 63
  masked backgrounds embedded as base64 data URIs (~11.6 MB) for the WebGL
  water renderer (1.43 MB `animations.json` was compacted and excludes
  unused/media-stream payloads). It is still a single self-contained file.
- Browser checks (embedded Chromium, `file://`):
  - 43/43 scene cards and 80/80 background chips in the largest scene (InGame)
    loaded after switching to a queued/retried image loader.
  - Worst-case background `CitGrav/sc34510-0` (13 clips, 10 slots) loaded all
    videos with 0 errors.
  - Verified: looping `ab10020` on `ValReceptionInn/sc10020-0` autoplays;
    one-shots `ab10010-2` and `ab10010-1` play and hide on completion;
    alternatives/loop-switching and one-shot-to-loop restore on
    `CitFactory/sc33113-1`; animation-box hit-testing and the **Animation
    boxes** toggle (outlines hidden, side-panel playback still works);
    1200×600 wide view `ValField/sc11190-0`; search, Back and InGame UI;
    0 fresh console errors.
  - Water animation (WebGL shader: sum of 9 travelling waves — fine ripples
    plus a slow swell — with a gentle domain warp; speed and wavelength tuned
    by eye to the original game; per-column strength fades from 1 at the far
    edge of each water run to 0.28 at the near edge, and the ripple fades out
    at mask borders):
    all 63 masked backgrounds were swept in WebGL mode — each uploaded its
    data-URI texture, rendered inside its mask (>=93% of mask pixels opaque,
    the rest the border fade; includes the four 1200×600 wide views), changed
    51–98% of water pixels between t = 1.0 s and t = 2.2 s, and reported 0 GL
    and console errors. On `AraHotelBath/sc42110-0` the 0.4 s frame difference
    is ~1.2 levels in the upper reflection zone vs ~0.18 in the calm
    foreground and 0 outside the mask (max diff ~25 levels); on
    `AraHotelBath/sc42170-0` the hot-tub and back-pool reflections move
    (mean 0.9–1.7 levels, max 23) while the non-water floor is unchanged.
    **Water animation: off** clears the canvas, **on** restarts it; switching
    to a non-masked background hides the button and canvas; rapid
    masked/non-masked switching left 0 console errors.
  - Real `file://` check (headless Edge, no preview server): the 11.5 MB
    gallery loaded and rendered; two runs with different virtual-time budgets
    differed only in the water area (9,334 pixels > 0.5 levels, max 26.7),
    confirming the WebGL water effect works from a plain local file.
  - The 2D-canvas tile fallback (used only if WebGL context creation fails)
    also animated `sc42110-0` with no console errors when WebGL was disabled.
  - Variant/error checks: `AraStation/sc41120-0` (dry) shows no clips;
    `AraStation/sc41120-1` (snow) lists all four `ab41120-*` clips and plays
    `ab41120-3` seamlessly; a forced transient clip failure on `ab41120-4`
    recovered through the retry path with no error note, and rapid scene
    switches left no stale error message.
- **Loop state / autoplay sweep** (after adding ON/PAUSED/OFF badges):
  - All **170/170 animated backgrounds** re-tested after the badge change:
    **57/57 loop slots** autoplayed, showed the green **ON** badge and
    `aria-pressed="true"`, and their videos advanced during playback (0 errors).
  - Clicking an active loop toggles pause/resume: on `BarUnivAud/sc23340-0`
    the 18.1 s loop `ab23340-1` plays automatically (its content is a slow,
    subtle balcony animation), the button reads **ON**; one click pauses it
    (**PAUSED**, pause icon, video paused), the next resumes it (**ON**,
    `currentTime` advancing).
  - On `CitFactory/sc33113-1` (loops `ab33113-1`, `ab33113-3` + one-shot
    `ab33113-2`): switching loops shows ON for the active clip and OFF for the
    other; playing the one-shot shows PLAYING while the loop shows PAUSED and
    the loop returns to ON and resumes after the one-shot ends.
  - One-shot-only `ValReceptionInn/sc10010-0` (`ab10010-1`, 1.63 s): button
    shows PLAYING while active and returns to idle (no badge, hidden video)
    with no error note; 0 console errors.
- **Final animated-background sweep** (gallery with WebGL water):
  - All **170/170 backgrounds with clips** tested (355 video elements, since
    variants share clips): every `<video>` reached `readyState` ≥ 2 (4 in
    practice), matched its expected clip width/height and had no error.
  - All default looping clips across the 170 backgrounds started automatically
    and advanced during playback (57 loop slots); the first one-shot clip on
    every background with one-shots started via its panel button; 0 console
    errors.
- **One-step launcher end-to-end run** (fresh output folder, real game data):
  - `python run_syberia.py "<game>" <out> --jobs 6` completed in 37.4 s:
    554 backgrounds (0 failed), 280 clips cataloged / 216 placed, 216/216 WebM
    converted (0 failed, 16.61 MB), 554 thumbnails, `gallery.html` 11.5 MB.
  - Its `gallery.html` SHA-256 is identical to the preview gallery built
    separately (`FC88BDFB…CE3769`); the Windows `.bat` wrapper forwards
    arguments correctly.

## Installation / Usage

Python 3 is required. Pillow is needed for gallery thumbnails and FFmpeg for
clip conversion and `--verify`.

```
python -m pip install pillow
```

### Quick start (one step)

Or install FFmpeg system-wide (or use `pip install imageio-ffmpeg`), then:

```
python run_syberia.py "<game folder>" syberia_backgrounds [--ffmpeg PATH] [--jobs N] [--verify] [--force] [--open]
```

or use the wrappers with the same arguments: `run_syberia.bat` (Windows),
`run_syberia.command` (macOS, `chmod +x` if needed) or `run_syberia.sh`
(Linux). The launcher checks Pillow and FFmpeg, runs extraction → catalog and
placements → WebM conversion → gallery, prints per-step timing, and prints the
`gallery.html` path (`--open` opens it in the default browser). `--jobs N`
sets parallel FFmpeg workers, `--verify` adds the full FFmpeg decode check,
`--force` re-encodes existing clips, and `--ffmpeg PATH` selects a specific
FFmpeg binary.

### Manual steps

Step 1:

```
python extract_syberia.py "<game folder>" <output folder> [--only SCENE,...]
```

Examples:

```
python extract_syberia.py "<game folder>" syberia_backgrounds
python extract_syberia.py "<game folder>" syberia_backgrounds --only ValStreet,ValField
python extract_syberia.py "<game folder>" syberia_backgrounds --only InGame
```

`<game folder>` is the installed Syberia folder containing `Textures/` and
`Cmo/`. Steps 2 + 3 (run after Step 1 so `backgrounds.json` exists):

```
python extract_animations.py "<game folder>" syberia_backgrounds
python extract_animations.py "<game folder>" syberia_backgrounds --verify
python extract_animations.py "<game folder>" syberia_backgrounds --verify --ffmpeg /path/to/ffmpeg
```

`--verify` is optional and only decodes the scene/menu clips (Pack1..4 and
PackMenu) to check frame counts; FFmpeg is found via `--ffmpeg`, the `FFMPEG`
environment variable, `PATH`, or the optional `imageio-ffmpeg` Python package.

Step 4 (media conversion, then gallery):

```
python build_media.py "<game folder>" syberia_backgrounds [--ffmpeg PATH] [--jobs N] [--force]
python make_gallery.py syberia_backgrounds
```

`build_media.py` converts every placed scene clip to `clips/<name>.webm`
(existing outputs are skipped unless `--force`) and writes `media_log.txt`.
`make_gallery.py` writes `thumbs/` and `gallery.html`; open `gallery.html` in a
browser. Output files in `syberia_backgrounds`:

```
syberia_backgrounds/
  AraHotelBar/sc42120-0.jpg
  ...
  InGame/menu_ingame_principal.jpg
  ...
  backgrounds.json
  extract_log.txt
  animations.json       # Steps 2+3: clips, placements, mask spans, mappings
  animations_log.txt
  clips/ab10010-2.webm  # Step 4: browser-playable VP9 media (216 clips)
  media_log.txt
  thumbs/               # Step 4: thumbnails for all 554 backgrounds
  gallery.html          # Step 4: interactive gallery (open this)
```

`animations.json` scene clip entries look like:

```json
{
 "name": "ab10010-2", "source": "Video/Pack1/ab10010-2.syb",
 "group": "scene", "width": 361, "height": 453, "frames": 280, "fps": 30.0,
 "backgrounds": ["ValReceptionInn/sc10010-0.jpg"], "used": true,
 "placements": [
  {"cmo": "ValReceptionInn", "x": 166, "y": 51, "z": 10,
   "play_once": true, "play_backwards": false, "frame_rate": -1,
   "occurrences": 1}
 ]
}
```

`(x, y)` is the top-left pixel of the clip on the background; `frame_rate: -1`
means the movie's own frame rate; `play_once: false` marks a looping clip.

`backgrounds.json` structure:

```json
{
 "game": "Syberia (2002 PC)",
 "kind": "backgrounds",
 "source": "Textures/*/*.syj",
 "total": 554,
 "scene_count": 43,
 "scenes": [
  {
   "id": "AraHotelBar",
   "cmo": "AraHotelBar.cmo",
   "count": 7,
   "backgrounds": [
    {"name": "sc42120-0", "file": "AraHotelBar/sc42120-0.jpg",
     "width": 800, "height": 600, "bytes": 124115,
     "source": "Textures/AraHotelBar/sc42120-0.syj"}
   ]
  }
 ]
}
```

## Tests

```
python test_syberia.py
```

Synthetic tests with tiny embedded JPEG fixtures and synthetic Bink/MSK/CMO
data (no game data, no FFmpeg): byte-exact `.syj` restoration, SOF dimension
parsing, scene grouping and `cmo` detection, `--only` filtering, malformed
`.syj` failure handling, Bink header parsing, MSK span decoding (both header
variants and invalid spans), CMO container/object/local-parameter parsing,
BinkAnimBlock placement extraction, duplicate merging, the `ab21045` background
override, variant-map application, out-of-bounds placement rejection, malformed
clip/mask/CMO handling, media plan/command helpers, gallery data/HTML
generation (when Pillow is installed; skipped otherwise), launcher argument
parsing / step commands / dependency errors, and CLI error paths.

The real-data and browser verification above was run manually against the local
GOG install; no game path is stored in the repository.

## Known limitations / possible polish

- Script triggers/conditions are not fully simulated: loop and one-shot flags
  come from CMO parameters, and multi-variant matching uses the
  `clip_variants.json` visual-fit table rather than executing game scripts.
- The water animation is a procedural masked ripple-displacement approximation
  (travelling-wave distortion with a gentle domain warp, no tint or added
  glints), not a reconstruction of the original Virtools water shader; flat
  colour water areas therefore show little visible change.
- Some looping clips animate very slowly (for example `ab23340-1` on
  `BarUnivAud/sc23340-0` is an 18 s loop whose motion is mostly a subtle
  balcony head movement), so they can look static for the first seconds even
  while their loop button shows **ON**.
- Only the English GOG release was tested; macOS/Linux launchers were not run
  on those platforms.
- Character animation files (`Data/Animations/*.nmo`) are out of scope.

## Sources and credits

- **Syberia Texture (`.syj`)** — ArchiveTeam File Formats wiki:
  <https://fileformats.archiveteam.org/wiki/Syberia_Texture> (documents the
  missing 10-byte JPEG/JFIF prefix).
- **deark** by Jason Summers — `syberia_syj` format module used as a reference:
  <https://github.com/jsummers/deark>
- **SyberiaDatamine** by Hiro420 — reference for the game's file layout and
  CMO/Bink container format (AGPL-3.0; no code copied into this project):
  <https://github.com/Hiro420/SyberiaDatamine>
- **libcmo21** by yyc12345 and **nmotools** by artlavrov — reference
  documentation for Virtools 2.1 NMO/CMO containers and object types:
  <https://github.com/yyc12345/libcmo21>, <https://github.com/artlavrov/nmotools>
- **FFmpeg** — Bink video decoding used by the optional `--verify` check:
  <https://github.com/FFmpeg/FFmpeg>
- Syberia is a trademark of Microïds; this project is unofficial and not
  affiliated with or endorsed by Microïds. No game assets are included in this
  repository.

## License

GPL-3.0 — see [LICENSE](LICENSE).
