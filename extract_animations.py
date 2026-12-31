#!/usr/bin/env python3
"""Catalog Syberia (2002 PC) pre-rendered scene animations and water masks.

Usage:
    python extract_animations.py <game_folder> <output_folder> [--verify] [--ffmpeg PATH]

<output_folder> must already contain backgrounds.json from extract_syberia.py.
Reads:
  - Video/Pack1..4/*.syb  pre-rendered scene animation clips (Bink Video)
  - Video/PackMenu/*.syb  menu animations (not attached to backgrounds)
  - Video/*.syb, Video/AN/*.syb  cutscenes (cataloged, not scene overlays)
  - Data/WaterMask/*.msk  water masks
  - Cmo/*.cmo  BinkAnimBlock overlay placements (X, Y, Z order, Play Once,
              Play Backwards, frame rate, volume)

Numeric ids in file names map clips/masks to backgrounds:
  ab<id>[-n][_r].syb  ->  sc<id>-<variant>.syj
  wa<id>-<n>.msk      ->  sc<id>-<variant>.syj
Four ab21045 clips in Pack2 have no id-21045 background; ValTrain.cmo places
them at the same rectangle as ab19000/ab19000_r, which belong to
ValTrain/sc19000-0 (see MANUAL_BACKGROUND_OVERRIDES).

For scene ids with several background variants (weather/train/state variants),
clip_variants.json narrows each multi-variant clip to the variant(s) whose
pixels it actually fits (boundary/static-pixel visual fit scoring); without it
a clip would be offered on every variant of that id.

Written: <output_folder>/animations.json (catalog, placements, mask spans,
mappings) and animations_log.txt.  --verify additionally fully decodes every
Pack1..4 and PackMenu clip with ffmpeg and checks its frame count against the
Bink header (ffmpeg or the optional imageio-ffmpeg package must be available).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

import syberialib
import syberiacmo

SCENE_PACKS = {"Pack1", "Pack2", "Pack3", "Pack4"}
MENU_PACKS = {"PackMenu"}
GROUP_ORDER = {"scene": 0, "menu": 1, "cutscene": 2, "other": 3}

# Numeric-id mapping finds no background with id 21045 for these four Pack2
# clips.  ValTrain.cmo places them at (335,47) -- the same rectangle as
# ab19000/ab19000_r, which belong to ValTrain/sc19000-0 -- and a composite
# check confirms they fit that background's doorway.
MANUAL_BACKGROUND_OVERRIDES = {
    "ab21045-1": ["ValTrain/sc19000-0.jpg"],
    "ab21045-1_r": ["ValTrain/sc19000-0.jpg"],
    "ab21045-2": ["ValTrain/sc19000-0.jpg"],
    "ab21045-2_r": ["ValTrain/sc19000-0.jpg"],
}

VARIANT_MAP_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "clip_variants.json")


def load_variant_map():
    """Return the clip -> background variant list table (empty if missing)."""
    if not os.path.isfile(VARIANT_MAP_PATH):
        return {}
    with open(VARIANT_MAP_PATH, encoding="utf-8") as f:
        return json.load(f)


def find_ffmpeg(explicit=None):
    if explicit:
        return explicit if os.path.isfile(explicit) else None
    env = os.environ.get("FFMPEG")
    if env and os.path.isfile(env):
        return env
    for name in ("ffmpeg", "ffmpeg.exe"):
        p = shutil.which(name)
        if p:
            return p
    try:
        import imageio_ffmpeg
        p = imageio_ffmpeg.get_ffmpeg_exe()
        if p and os.path.isfile(p):
            return p
    except Exception:
        pass
    return None


def _verify_clip(ffmpeg, path):
    """Decode all video frames with ffmpeg; return decoded frame count."""
    cmd = [ffmpeg, "-hide_banner", "-nostats", "-loglevel", "error",
           "-progress", "pipe:1", "-i", path, "-map", "0:v:0", "-f", "null", "-"]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if p.returncode != 0:
        detail = (p.stderr or "").strip().splitlines()
        raise RuntimeError("ffmpeg failed: %s" % (detail[-1] if detail else "exit %d" % p.returncode))
    frames = None
    for line in p.stdout.splitlines():
        if line.startswith("frame="):
            try:
                frames = int(line.split("=", 1)[1].strip())
            except ValueError:
                pass
    if frames is None:
        raise RuntimeError("ffmpeg produced no frame count")
    return frames


def _load_backgrounds(out_dir):
    path = os.path.join(out_dir, "backgrounds.json")
    if not os.path.isfile(path):
        raise ValueError("backgrounds.json not found in %s; run extract_syberia.py first" % out_dir)
    with open(path, encoding="utf-8") as f:
        manifest = json.load(f)
    by_id = {}
    all_files = set()
    dims = {}
    for scene in manifest.get("scenes", []):
        for bg in scene.get("backgrounds", []):
            all_files.add(bg["file"])
            dims[bg["file"]] = (bg.get("width", 0), bg.get("height", 0))
            m = re.match(r"sc(\d+)-\d+$", bg["name"])
            if m:
                by_id.setdefault(m.group(1), []).append(bg["file"])
    for files in by_id.values():
        files.sort()
    return by_id, all_files, dims


def _background_info(by_id, bg_id):
    files = list(by_id.get(bg_id, [])) if bg_id else []
    scenes = sorted({f.split("/", 1)[0] for f in files})
    return files, scenes


def catalog(game_dir, out_dir, verify=False, ffmpeg=None, quiet=False):
    """Scan clips and masks, write animations.json + animations_log.txt."""
    game_dir = os.path.abspath(game_dir)
    out_dir = os.path.abspath(out_dir)
    by_id, all_bg_files, bg_dims = _load_backgrounds(out_dir)
    video_dir = os.path.join(game_dir, "Video")
    mask_dir = os.path.join(game_dir, "Data", "WaterMask")
    failures = []
    clips = []
    masks = []

    if os.path.isdir(video_dir):
        for dirpath, dirnames, filenames in os.walk(video_dir):
            dirnames.sort(key=str.lower)
            rel_dir = os.path.relpath(dirpath, video_dir).replace("\\", "/")
            if rel_dir == ".":
                rel_dir = ""
            packet = rel_dir.split("/", 1)[0] if rel_dir else ""
            if packet in SCENE_PACKS:
                group = "scene"
            elif packet in MENU_PACKS:
                group = "menu"
            elif packet in ("", "AN"):
                group = "cutscene"
            else:
                group = "other"
            for name in sorted(filenames, key=str.lower):
                if not name.lower().endswith(".syb"):
                    continue
                path = os.path.join(dirpath, name)
                rel = "Video/" + (rel_dir + "/" if rel_dir else "") + name
                try:
                    header = syberialib.read_bink_header(path)
                except Exception as e:
                    line = "%s skipped: %s" % (rel, e)
                    failures.append(line)
                    if not quiet:
                        print(line)
                    continue
                stem = os.path.splitext(name)[0]
                bg_id = None
                reverse = False
                if group == "scene":
                    m = re.match(r"ab(\d+)(?:-\d+)?(_r)?$", stem)
                    if m:
                        bg_id = m.group(1)
                        reverse = bool(m.group(2))
                files, scenes = _background_info(by_id, bg_id)
                fps = header["fps"]
                entry = {
                    "name": stem,
                    "source": rel,
                    "folder": rel_dir,
                    "group": group,
                    "id": bg_id,
                    "reverse": reverse,
                    "width": header["width"],
                    "height": header["height"],
                    "frames": header["frames"],
                    "fps": fps,
                    "duration": round(header["frames"] / fps, 3) if fps else None,
                    "has_audio": header["has_audio"],
                    "flags": header["flags"],
                    "bytes": os.path.getsize(path),
                    "backgrounds": files,
                    "scenes": scenes,
                }
                clips.append(entry)
        clips.sort(key=lambda c: (GROUP_ORDER.get(c["group"], 9), c["source"].lower()))

    if os.path.isdir(mask_dir):
        for name in sorted(os.listdir(mask_dir), key=str.lower):
            if not name.lower().endswith(".msk"):
                continue
            path = os.path.join(mask_dir, name)
            rel = "Data/WaterMask/" + name
            try:
                msk = syberialib.read_msk(path)
            except Exception as e:
                line = "%s skipped: %s" % (rel, e)
                failures.append(line)
                if not quiet:
                    print(line)
                continue
            stem = os.path.splitext(name)[0]
            m = re.match(r"wa(\d+)(?:-(\d+))?$", stem)
            bg_id = m.group(1) if m else None
            variant = m.group(2) if m else None
            files, scenes = _background_info(by_id, bg_id)
            masks.append({
                "name": stem,
                "source": rel,
                "id": bg_id,
                "variant": variant,
                "backgrounds": files,
                "scenes": scenes,
                "bbox": msk["bbox"],
                "area": msk["area"],
                "spans": msk["spans"],
                "header": msk["header"],
                "has_magic": msk["has_magic"],
                "version": msk["version"],
                "rows": msk["rows"],
            })
    if not clips and not masks:
        raise ValueError("no .syb clips or .msk masks found under %s" % game_dir)

    by_clip = {c["name"].lower(): c for c in clips}
    for name, bg_files in MANUAL_BACKGROUND_OVERRIDES.items():
        clip = by_clip.get(name.lower())
        if clip and clip["group"] == "scene" and not clip["backgrounds"]:
            valid = sorted(f for f in bg_files if f in all_bg_files)
            if valid:
                clip["backgrounds"] = valid
                clip["scenes"] = sorted({f.split("/", 1)[0] for f in valid})
                clip["background_override"] = True

    # Multi-variant ids: keep only the background variant(s) the clip fits.
    variant_narrowed = 0
    for name, bg_files in load_variant_map().items():
        clip = by_clip.get(name.lower())
        if not clip or clip["group"] != "scene" or len(clip["backgrounds"]) <= 1:
            continue
        valid = sorted(f for f in bg_files if f in all_bg_files
                       and f in clip["backgrounds"])
        if valid and len(valid) < len(clip["backgrounds"]):
            clip["backgrounds"] = valid
            clip["scenes"] = sorted({f.split("/", 1)[0] for f in valid})
            clip["variant_matched"] = True
            variant_narrowed += 1
        elif valid and len(valid) == len(clip["backgrounds"]) and set(valid) == set(clip["backgrounds"]):
            clip["variant_matched"] = True

    # Read BinkAnimBlock placements from the scene CMO files.
    placements_by_clip = {c["name"].lower(): [] for c in clips}
    placement_index = {}
    raw_placements = 0
    cmo_dir = os.path.join(game_dir, "Cmo")
    if os.path.isdir(cmo_dir):
        for name in sorted(os.listdir(cmo_dir), key=str.lower):
            if not name.lower().endswith(".cmo"):
                continue
            rel = "Cmo/" + name
            try:
                cmo = syberiacmo.read_cmo(os.path.join(cmo_dir, name))
                found = syberiacmo.extract_bink_placements(cmo, name[:-4])
            except Exception as e:
                line = "%s skipped: %s" % (rel, e)
                failures.append(line)
                if not quiet:
                    print(line)
                continue
            for pl in found:
                clip = by_clip.get(pl["clip"])
                if clip is None or clip["group"] != "scene":
                    line = "%s: BinkAnimBlock %s has no matching scene clip" % (rel, pl["bink_file"])
                    failures.append(line)
                    if not quiet:
                        print(line)
                    continue
                x, y = pl["x"], pl["y"]
                if not isinstance(x, int) or not isinstance(y, int):
                    line = "%s: BinkAnimBlock %s has invalid X/Y" % (rel, pl["bink_file"])
                    failures.append(line)
                    if not quiet:
                        print(line)
                    continue
                bad = None
                for bg_file in clip["backgrounds"]:
                    w, h = bg_dims.get(bg_file, (0, 0))
                    if x < 0 or y < 0 or x + clip["width"] > w or y + clip["height"] > h:
                        bad = bg_file
                        break
                if bad:
                    line = "%s: %s placement (%d,%d) %dx%d outside %s" % (
                        rel, clip["name"], x, y, clip["width"], clip["height"], bad)
                    failures.append(line)
                    if not quiet:
                        print(line)
                    continue
                raw_placements += 1
                key = (clip["name"].lower(), pl["cmo"], x, y, pl["z"],
                       pl["play_once"], pl["play_backwards"], pl["frame_rate"])
                if key in placement_index:
                    placement_index[key]["occurrences"] += 1
                    continue
                entry = {
                    "cmo": pl["cmo"], "x": x, "y": y, "z": pl["z"],
                    "play_once": pl["play_once"],
                    "play_backwards": pl["play_backwards"],
                    "frame_rate": pl["frame_rate"],
                    "occurrences": 1,
                }
                if "volume" in pl:
                    entry["volume"] = pl["volume"]
                placement_index[key] = entry
                placements_by_clip[clip["name"].lower()].append(entry)
    for clip in clips:
        clip["placements"] = placements_by_clip.get(clip["name"].lower(), [])
        clip["used"] = bool(clip["placements"])

    verify_failures = []
    verified = 0
    if verify:
        ff = find_ffmpeg(ffmpeg)
        if not ff:
            raise ValueError("ffmpeg not found (install ffmpeg or pass --ffmpeg PATH)")
        for clip in clips:
            if clip["group"] not in ("scene", "menu"):
                continue
            path = os.path.join(game_dir, *clip["source"].split("/"))
            try:
                decoded = _verify_clip(ff, path)
                clip["decoded_frames"] = decoded
                if decoded == clip["frames"]:
                    clip["decoded_ok"] = True
                    verified += 1
                else:
                    clip["decoded_ok"] = False
                    line = "%s decoded %d frames, header says %d" % (
                        clip["source"], decoded, clip["frames"])
                    verify_failures.append(line)
            except Exception as e:
                clip["decoded_ok"] = False
                verify_failures.append("%s decode failed: %s" % (clip["source"], e))
        failures.extend(verify_failures)

    scene_clips = [c for c in clips if c["group"] == "scene"]
    clip_bgs = {b for c in scene_clips if c["placements"] for b in c["backgrounds"]}
    manifest = {
        "game": "Syberia (2002 PC)",
        "kind": "animations",
        "summary": {
            "total_clips": len(clips),
            "scene_clips": len(scene_clips),
            "menu_clips": sum(1 for c in clips if c["group"] == "menu"),
            "cutscene_clips": sum(1 for c in clips if c["group"] == "cutscene"),
            "scene_clips_mapped": sum(1 for c in scene_clips if c["backgrounds"]),
            "scene_clips_placed": sum(1 for c in scene_clips if c["placements"]),
            "scene_clips_unused": sum(1 for c in scene_clips if not c["placements"]),
            "bink_blocks": raw_placements,
            "placements": sum(len(c["placements"]) for c in scene_clips),
            "backgrounds_with_clips": len(clip_bgs),
            "masks": len(masks),
            "masks_mapped": sum(1 for m in masks if m["backgrounds"]),
            "verified_clips": verified if verify else None,
            "verify_failed": len(verify_failures) if verify else None,
        },
        "clips": clips,
        "masks": masks,
    }
    with open(os.path.join(out_dir, "animations.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1)
    summary = manifest["summary"]
    lines = []
    lines.append("cataloged %d Bink clips (%d scene, %d menu, %d cutscene) and %d water masks -> %s" % (
        summary["total_clips"], summary["scene_clips"], summary["menu_clips"],
        summary["cutscene_clips"], summary["masks"], out_dir))
    lines.append("scene clips mapped to backgrounds: %d/%d; masks mapped: %d/%d" % (
        summary["scene_clips_mapped"], summary["scene_clips"],
        summary["masks_mapped"], summary["masks"]))
    lines.append("placements: %d used clips, %d unique placements from %d BinkAnimBlock blocks (%d unused scene clips)" % (
        summary["scene_clips_placed"], summary["placements"], summary["bink_blocks"],
        summary["scene_clips_unused"]))
    lines.append("variant map: %d multi-background clips narrowed to matching background variants" % variant_narrowed)
    if verify:
        lines.append("ffmpeg verified %d/%d scene+menu clips (%d failed)" % (
            verified, summary["scene_clips"] + summary["menu_clips"], len(verify_failures)))
    lines.extend(failures)
    log_path = os.path.join(out_dir, "animations_log.txt")
    with open(log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    out = dict(summary)
    out.update({"log": log_path, "failures": failures, "out_dir": out_dir})
    return out


def main(argv):
    args = []
    verify = False
    ffmpeg = None
    i = 1
    while i < len(argv):
        a = argv[i]
        if a in ("-h", "--help"):
            print(__doc__)
            return 0
        if a == "--verify":
            verify = True
            i += 1
        elif a == "--ffmpeg" and i + 1 < len(argv):
            ffmpeg = argv[i + 1]
            i += 2
        elif a.startswith("--ffmpeg="):
            ffmpeg = a.split("=", 1)[1]
            i += 1
        elif a.startswith("--"):
            print("Unknown option: %s" % a)
            print(__doc__)
            return 1
        else:
            args.append(a)
            i += 1
    if len(args) != 2:
        print(__doc__)
        return 1
    game_dir, out_dir = args
    if not os.path.isdir(game_dir):
        print("Error: game folder not found: %s" % game_dir)
        return 1
    t0 = time.time()
    try:
        res = catalog(game_dir, out_dir, verify=verify, ffmpeg=ffmpeg)
    except Exception as e:
        print("Error: %s" % e)
        return 1
    print("cataloged %d clips (%d scene, %d menu, %d cutscene), %d water masks -> %s (%.1fs)" % (
        res["total_clips"], res["scene_clips"], res["menu_clips"],
        res["cutscene_clips"], res["masks"], res["out_dir"], time.time() - t0))
    print("mapped scene clips %d/%d, masks %d/%d; placed %d clips in %d unique placements from %d BinkAnimBlock blocks (%d unused)" % (
        res["scene_clips_mapped"], res["scene_clips"], res["masks_mapped"], res["masks"],
        res["scene_clips_placed"], res["placements"], res["bink_blocks"],
        res["scene_clips_unused"]))
    if verify:
        print("ffmpeg verified %d/%d scene+menu clips (%d failed)" % (
            res["verified_clips"], res["scene_clips"] + res["menu_clips"], res["verify_failed"]))
    print("log:", res["log"])
    return 1 if res["failures"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
