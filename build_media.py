#!/usr/bin/env python3
"""Transcode placed Syberia scene animation clips to browser-playable WebM.

Usage:
    python build_media.py <game_folder> <output_folder> [--ffmpeg PATH] [--jobs N] [--force]

<output_folder> must already contain backgrounds.json and animations.json from
extract_syberia.py and extract_animations.py.  Every scene clip that has a CMO
placement is converted from its Bink .syb source to clips/<name>.webm (VP9,
video only, no audio) so the HTML gallery can play it over the background.

FFmpeg is required (found via --ffmpeg, the FFMPEG environment variable, PATH,
or the optional imageio-ffmpeg package).  Existing non-empty outputs are
skipped unless --force is given.  Writes media_log.txt.
"""
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import extract_animations

WEBM_ARGS = [
    "-c:v", "libvpx-vp9", "-b:v", "0", "-crf", "30", "-row-mt", "1",
    "-deadline", "good", "-cpu-used", "4", "-pix_fmt", "yuv420p",
    "-an", "-f", "webm",
]


def planned_clips(animations):
    """Return placed scene clips from an animations.json dict, sorted by name."""
    out = []
    for clip in animations.get("clips", []):
        if clip.get("group") != "scene" or not clip.get("placements"):
            continue
        out.append({
            "name": clip["name"],
            "source": clip["source"],
            "output": "clips/%s.webm" % clip["name"],
            "width": clip["width"],
            "height": clip["height"],
            "frames": clip["frames"],
            "fps": clip["fps"],
            "duration": clip.get("duration"),
        })
    out.sort(key=lambda c: c["name"].lower())
    return out


def ffmpeg_command(ffmpeg, src, dst):
    return [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-nostdin",
            "-i", src] + WEBM_ARGS + [dst]


def build_media(game_dir, out_dir, ffmpeg=None, jobs=4, force=False, quiet=False,
                progress=None):
    """Transcode every placed scene clip to <out_dir>/clips/<name>.webm."""
    game_dir = os.path.abspath(game_dir)
    out_dir = os.path.abspath(out_dir)
    anim_path = os.path.join(out_dir, "animations.json")
    if not os.path.isfile(anim_path):
        raise ValueError("animations.json not found in %s; run extract_animations.py first" % out_dir)
    with open(anim_path, encoding="utf-8") as f:
        animations = json.load(f)
    items = planned_clips(animations)
    if not items:
        raise ValueError("no placed scene clips in %s" % anim_path)
    ff = extract_animations.find_ffmpeg(ffmpeg)
    if not ff:
        raise ValueError("ffmpeg not found (install ffmpeg or pass --ffmpeg PATH)")
    clips_dir = os.path.join(out_dir, "clips")
    os.makedirs(clips_dir, exist_ok=True)
    jobs = max(1, int(jobs or 1))
    t0 = time.time()
    failures = []
    total_bytes = 0

    def one(item):
        src = os.path.join(game_dir, *item["source"].split("/"))
        dst = os.path.join(out_dir, *item["output"].split("/"))
        if not force and os.path.isfile(dst) and os.path.getsize(dst) > 0:
            return item, "skipped", os.path.getsize(dst), None
        if not os.path.isfile(src):
            return item, "failed", 0, "source file not found: %s" % item["source"]
        try:
            p = subprocess.run(ffmpeg_command(ff, src, dst), capture_output=True, text=True)
        except Exception as e:
            return item, "failed", 0, str(e)
        if p.returncode != 0 or not os.path.isfile(dst) or os.path.getsize(dst) == 0:
            detail = (p.stderr or "").strip().splitlines()
            try:
                if os.path.isfile(dst):
                    os.remove(dst)
            except OSError:
                pass
            return item, "failed", 0, detail[-1] if detail else "ffmpeg exit %d" % p.returncode
        return item, "converted", os.path.getsize(dst), None

    results = []
    if jobs == 1:
        for i, item in enumerate(items, 1):
            res = one(item)
            results.append(res)
            if progress:
                progress(i, len(items), res[0])
    else:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            futures = [pool.submit(one, item) for item in items]
            for i, fut in enumerate(futures, 1):
                res = fut.result()
                results.append(res)
                if progress:
                    progress(i, len(items), res[0])
    converted = skipped = 0
    for item, status, nbytes, err in results:
        if status == "converted":
            converted += 1
            total_bytes += nbytes
        elif status == "skipped":
            skipped += 1
            total_bytes += nbytes
        else:
            line = "%s: %s" % (item["output"], err)
            failures.append(line)
            if not quiet:
                print(line)
    summary = {
        "clips": len(items), "converted": converted, "skipped": skipped,
        "failed": len(failures), "bytes": total_bytes, "failures": failures,
        "out_dir": out_dir, "seconds": round(time.time() - t0, 1),
    }
    lines = [
        "converted %d, skipped %d, failed %d of %d scene clips -> %s" % (
            converted, skipped, len(failures), len(items), os.path.join(out_dir, "clips")),
        "total WebM size: %.2f MB; elapsed %.1fs" % (total_bytes / 1048576.0, summary["seconds"]),
    ] + failures
    log_path = os.path.join(out_dir, "media_log.txt")
    with open(log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    summary["log"] = log_path
    return summary


def main(argv):
    args = []
    ffmpeg = None
    jobs = 4
    force = False
    i = 1
    while i < len(argv):
        a = argv[i]
        if a in ("-h", "--help"):
            print(__doc__)
            return 0
        if a == "--force":
            force = True
            i += 1
        elif a in ("--ffmpeg", "--jobs") and i + 1 < len(argv):
            val = argv[i + 1]
            i += 2
            if a == "--ffmpeg":
                ffmpeg = val
            else:
                try:
                    jobs = int(val)
                except ValueError:
                    print("Invalid --jobs value: %s" % val)
                    return 1
        elif a.startswith("--ffmpeg="):
            ffmpeg = a.split("=", 1)[1]
            i += 1
        elif a.startswith("--jobs="):
            try:
                jobs = int(a.split("=", 1)[1])
            except ValueError:
                print("Invalid --jobs value")
                return 1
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
    try:
        res = build_media(game_dir, out_dir, ffmpeg=ffmpeg, jobs=jobs, force=force)
    except Exception as e:
        print("Error: %s" % e)
        return 1
    print("converted %d, skipped %d, failed %d of %d clips -> %s (%.2f MB, %.1fs)" % (
        res["converted"], res["skipped"], res["failed"], res["clips"],
        os.path.join(res["out_dir"], "clips"), res["bytes"] / 1048576.0, res["seconds"]))
    print("log:", res["log"])
    return 1 if res["failed"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
