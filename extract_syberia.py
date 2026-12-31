#!/usr/bin/env python3
"""Extract Syberia (2002 PC) pre-rendered background textures (.syj) to JPEG.

Usage:
    python extract_syberia.py <game_folder> <output_folder> [--only SCENE,...]

<game_folder> is the installed Syberia folder containing Textures/ and Cmo/.
Every Textures/<scene>/*.syj file is restored to a complete JPEG (the first 10
bytes of the JFIF header are missing from .syj) and written losslessly to
<output_folder>/<scene>/<name>.jpg.  backgrounds.json lists every image grouped
by scene with its dimensions and whether Cmo/<scene>.cmo exists, and
extract_log.txt records failures and the summary.

Only Python 3 is needed; Pillow is not required for extraction (it is used
later by the gallery for thumbnails).
"""
import json
import os
import sys
import time

import syberialib

TITLE = "Syberia Background Extractor"


def scan_syj(game_dir, only=None):
    """Return sorted (scene, filename, full_path) tuples for Textures/*/*.syj."""
    tex_dir = os.path.join(game_dir, "Textures")
    if not os.path.isdir(tex_dir):
        raise ValueError("Textures folder not found in %s (not a Syberia install?)" % game_dir)
    wanted = {x.lower() for x in only} if only else None
    scenes = [d for d in os.listdir(tex_dir) if os.path.isdir(os.path.join(tex_dir, d))]
    scenes.sort(key=str.lower)
    tasks = []
    for scene in scenes:
        if wanted is not None and scene.lower() not in wanted:
            continue
        scene_dir = os.path.join(tex_dir, scene)
        names = [f for f in os.listdir(scene_dir)
                 if os.path.isfile(os.path.join(scene_dir, f))
                 and os.path.splitext(f)[1].lower() == ".syj"]
        names.sort(key=str.lower)
        for name in names:
            tasks.append((scene, name, os.path.join(scene_dir, name)))
    return tasks


def extract(game_dir, out_dir, only=None, quiet=False):
    """Extract all Textures/<scene>/*.syj under `game_dir` into `out_dir`.

    Writes <out_dir>/<scene>/<name>.jpg, background.json and extract_log.txt.
    Returns (extracted, failed, log_path).
    """
    game_dir = os.path.abspath(game_dir)
    out_dir = os.path.abspath(out_dir)
    tasks = scan_syj(game_dir, only=only)
    if not tasks:
        raise ValueError("no .syj files found under %s" % os.path.join(game_dir, "Textures"))
    os.makedirs(out_dir, exist_ok=True)
    log = []
    scenes = []
    scene_map = {}
    ok = failed = 0
    for scene, name, src in tasks:
        stem = os.path.splitext(name)[0]
        rel_out = scene + "/" + stem + ".jpg"
        dest = os.path.join(out_dir, scene, stem + ".jpg")
        try:
            with open(src, "rb") as f:
                data = f.read()
            jpeg = syberialib.syj_to_jpeg(data)
            width, height = syberialib.jpeg_size(jpeg)
            os.makedirs(os.path.join(out_dir, scene), exist_ok=True)
            with open(dest, "wb") as f:
                f.write(jpeg)
        except Exception as e:
            failed += 1
            line = "%s/%s skipped: %s" % (scene, name, e)
            log.append(line)
            if not quiet:
                print(line)
            continue
        ok += 1
        entry = {
            "name": stem,
            "file": rel_out,
            "width": width,
            "height": height,
            "bytes": len(jpeg),
            "source": "Textures/%s/%s" % (scene, name),
        }
        if scene not in scene_map:
            cmo_name = scene + ".cmo"
            cmo = cmo_name if os.path.isfile(os.path.join(game_dir, "Cmo", cmo_name)) else None
            rec = {"id": scene, "cmo": cmo, "count": 0, "backgrounds": []}
            scene_map[scene] = rec
            scenes.append(rec)
        scene_map[scene]["backgrounds"].append(entry)
        scene_map[scene]["count"] += 1
    manifest = {
        "game": "Syberia (2002 PC)",
        "kind": "backgrounds",
        "source": "Textures/*/*.syj",
        "total": ok,
        "scene_count": len(scenes),
        "scenes": scenes,
    }
    with open(os.path.join(out_dir, "backgrounds.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1)
    log.append("extracted %d SYJ backgrounds (%d failed) -> %s" % (ok, failed, out_dir))
    log_path = os.path.join(out_dir, "extract_log.txt")
    with open(log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(log) + "\n")
    return ok, failed, log_path


def main(argv):
    args = []
    only = None
    i = 1
    while i < len(argv):
        a = argv[i]
        if a in ("-h", "--help"):
            print(__doc__)
            return 0
        if a == "--only" and i + 1 < len(argv):
            raw = argv[i + 1]
            i += 2
        elif a.startswith("--only="):
            raw = a.split("=", 1)[1]
            i += 1
        elif a.startswith("--"):
            print("Unknown option: %s" % a)
            print(__doc__)
            return 1
        else:
            args.append(a)
            i += 1
            continue
        only = [x for x in raw.split(",") if x]
        if not only:
            print("--only needs at least one scene name")
            return 1
    if len(args) != 2:
        print(__doc__)
        return 1
    game_dir, out_dir = args
    if not os.path.isdir(game_dir):
        print("Error: game folder not found: %s" % game_dir)
        return 1
    t0 = time.time()
    try:
        ok, failed, log_path = extract(game_dir, out_dir, only=only)
    except Exception as e:
        print("Error: %s" % e)
        return 1
    out_abs = os.path.abspath(out_dir)
    with open(os.path.join(out_abs, "backgrounds.json"), encoding="utf-8") as f:
        scene_count = json.load(f)["scene_count"]
    print("extracted %d SYJ backgrounds (%d failed) in %d scenes -> %s (%.1fs)" % (
        ok, failed, scene_count, out_abs, time.time() - t0))
    print("log:", log_path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
