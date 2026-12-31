#!/usr/bin/env python3
"""One-step Syberia background extractor: extract -> catalog -> media -> gallery.

Usage:
    python run_syberia.py <game_folder> <output_folder> [options]

Options:
    --ffmpeg PATH   use this FFmpeg instead of searching FFMPEG / PATH / imageio-ffmpeg
    --jobs N        parallel FFmpeg workers for clip conversion (default 4)
    --verify        also decode-check every scene/menu clip with FFmpeg
    --force         re-encode existing clips/*.webm outputs
    --open          open the finished gallery.html in the default browser

Runs the four pipeline steps in order:
    1. extract_syberia.py     .syj -> JPEG + backgrounds.json
    2. extract_animations.py  .syb catalog, CMO placements, WaterMask -> animations.json
    3. build_media.py         placed Bink clips -> VP9 WebM under clips/
    4. make_gallery.py        thumbs/ + gallery.html

<game_folder> is the installed Syberia folder containing Textures/ and Cmo/.
The output folder is created if needed; existing outputs are reused/skipped by
the individual steps.  Pillow (gallery thumbnails) and FFmpeg (clip conversion)
are required.
"""
import os
import subprocess
import sys
import time
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

STEP_SCRIPTS = (
    ("extract backgrounds", "extract_syberia.py"),
    ("catalog clips and water masks", "extract_animations.py"),
    ("convert clips to WebM", "build_media.py"),
    ("build gallery", "make_gallery.py"),
)


def parse_args(argv):
    """Return (positional_args, options); (None, None) for help."""
    args = []
    opts = {"ffmpeg": None, "jobs": None, "verify": False, "force": False, "open": False}
    i = 1
    while i < len(argv):
        a = argv[i]
        if a in ("-h", "--help"):
            return None, None
        if a in ("--verify", "--force", "--open"):
            opts[a[2:]] = True
        elif a in ("--ffmpeg", "--jobs") and i + 1 < len(argv):
            opts[a[2:]] = argv[i + 1]
            i += 1
        elif a.startswith("--ffmpeg="):
            opts["ffmpeg"] = a.split("=", 1)[1]
        elif a.startswith("--jobs="):
            opts["jobs"] = a.split("=", 1)[1]
        elif a.startswith("--"):
            raise ValueError("unknown option: %s" % a)
        else:
            args.append(a)
        i += 1
    if len(args) != 2:
        raise ValueError("expected <game_folder> <output_folder>")
    if opts["jobs"] is not None:
        try:
            opts["jobs"] = int(opts["jobs"])
        except ValueError:
            raise ValueError("--jobs must be a positive integer")
        if opts["jobs"] < 1:
            raise ValueError("--jobs must be a positive integer")
    return args, opts


def check_dependencies(ffmpeg_hint=None):
    """Return (ffmpeg_path, problems); problems is a list of user-facing messages."""
    import extract_animations

    problems = []
    try:
        import PIL  # noqa: F401
    except Exception:
        problems.append("Pillow is required for gallery thumbnails; install it with: python -m pip install pillow")
    ffmpeg = extract_animations.find_ffmpeg(ffmpeg_hint)
    if not ffmpeg:
        if ffmpeg_hint:
            problems.append("FFmpeg not found at %s" % ffmpeg_hint)
        else:
            problems.append("FFmpeg not found; install it, set the FFMPEG environment variable, or pass --ffmpeg PATH")
    return ffmpeg, problems


def build_steps(game_dir, out_dir, ffmpeg, jobs=None, verify=False, force=False):
    """Return [(label, argv), ...] for the four pipeline steps in order."""
    py = sys.executable
    extract_args = [game_dir, out_dir]
    if verify:
        extract_args.append("--verify")
    if ffmpeg:
        extract_args += ["--ffmpeg", ffmpeg]
    media_args = [game_dir, out_dir]
    if ffmpeg:
        media_args += ["--ffmpeg", ffmpeg]
    if jobs:
        media_args += ["--jobs", str(jobs)]
    if force:
        media_args.append("--force")
    argv_by_script = [
        ["extract_syberia.py", game_dir, out_dir],
        ["extract_animations.py"] + extract_args,
        ["build_media.py"] + media_args,
        ["make_gallery.py", out_dir],
    ]
    return [(label, [py, "-u", os.path.join(HERE, argv[0])] + argv[1:])
            for (label, _), argv in zip(STEP_SCRIPTS, argv_by_script)]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    try:
        args, opts = parse_args(argv)
    except ValueError as e:
        print("Error: %s" % e)
        print(__doc__)
        return 1
    if args is None:
        print(__doc__)
        return 0
    game_dir, out_dir = args
    if not os.path.isdir(game_dir):
        print("Error: game folder not found: %s" % game_dir)
        return 1
    missing = [d for d in ("Textures", "Cmo") if not os.path.isdir(os.path.join(game_dir, d))]
    if missing:
        print("Error: %s does not look like a Syberia install (missing %s)" % (game_dir, ", ".join(missing)))
        return 1
    ffmpeg, problems = check_dependencies(opts["ffmpeg"])
    if problems:
        for p in problems:
            print("Error: " + p)
        return 1

    steps = build_steps(game_dir, out_dir, ffmpeg, jobs=opts["jobs"],
                        verify=opts["verify"], force=opts["force"])
    print("Syberia extractor: %s -> %s" % (game_dir, os.path.abspath(out_dir)))
    print("FFmpeg: %s" % ffmpeg)
    t_all = time.time()
    for n, (label, cmd) in enumerate(steps, 1):
        print("\n[%d/%d] %s ..." % (n, len(steps), label), flush=True)
        t0 = time.time()
        rc = subprocess.call(cmd)
        if rc != 0:
            print("Error: step '%s' failed (exit %d)" % (label, rc))
            return rc
        print("[%d/%d] %s done in %.1fs" % (n, len(steps), label, time.time() - t0))

    gallery = os.path.join(os.path.abspath(out_dir), "gallery.html")
    print("\nDone in %.1fs" % (time.time() - t_all))
    print("Gallery: %s" % gallery)
    if opts["open"] and os.path.isfile(gallery):
        from pathlib import Path
        webbrowser.open(Path(gallery).resolve().as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
