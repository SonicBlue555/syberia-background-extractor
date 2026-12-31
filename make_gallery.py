#!/usr/bin/env python3
"""Build the interactive Syberia background + animation gallery.

Usage:
    python make_gallery.py <output_folder>

<output_folder> must contain backgrounds.json, animations.json (from
extract_syberia.py and extract_animations.py), all extracted scene JPEGs and
clips/*.webm (from build_media.py).  Writes thumbnails under thumbs/ and a
self-contained gallery.html beside them; no server or network is needed.

Pillow is required for the thumbnails (pip install pillow).  The gallery plays
looping clips automatically, triggers one-shot clips from outlined hotspots or
the side panel, groups alternative clips that share one rectangle, and applies
a WebGL wave-distortion water animation inside the decoded WaterMask regions
(masked backgrounds are embedded as data URIs so the texture works on file://).
"""
import base64
import json
import os
import sys
import time


def _thumb_rel(file_rel):
    return "thumbs/" + os.path.splitext(file_rel)[0] + ".jpg"


def _make_thumbs(out_dir, backgrounds):
    try:
        from PIL import Image
    except ImportError:
        raise RuntimeError("Pillow is required for thumbnails; install it with: python -m pip install pillow")
    made = 0
    for scene in backgrounds["scenes"]:
        for bg in scene["backgrounds"]:
            src = os.path.join(out_dir, *bg["file"].split("/"))
            dst = os.path.join(out_dir, *_thumb_rel(bg["file"]).split("/"))
            if os.path.isfile(dst) and os.path.getmtime(dst) >= os.path.getmtime(src):
                continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            try:
                with Image.open(src) as im:
                    im = im.convert("RGB")
                    im.thumbnail((320, 240))
                    im.save(dst, "JPEG", quality=82, optimize=True)
            except Exception as e:
                raise RuntimeError("cannot thumbnail %s: %s" % (bg["file"], e))
            made += 1
    return made


def build_gallery(out_dir, progress=None):
    """Generate thumbs/ and gallery.html in out_dir; return gallery path."""
    out_dir = os.path.abspath(out_dir)
    for need in ("backgrounds.json", "animations.json"):
        if not os.path.isfile(os.path.join(out_dir, need)):
            raise ValueError("%s not found in %s; run the extraction/catalog steps first" % (need, out_dir))
    with open(os.path.join(out_dir, "backgrounds.json"), encoding="utf-8") as f:
        backgrounds = json.load(f)
    with open(os.path.join(out_dir, "animations.json"), encoding="utf-8") as f:
        animations = json.load(f)

    # Validate and flatten placed scene clips (one unique placement per clip).
    clips = []
    clip_ids_by_bg = {}
    used = [c for c in animations.get("clips", [])
            if c.get("group") == "scene" and c.get("placements")]
    for clip in used:
        name = clip["name"]
        if len(clip["placements"]) != 1:
            raise ValueError("clip %s has %d placements (expected 1)" % (name, len(clip["placements"])))
        webm = os.path.join(out_dir, "clips", name + ".webm")
        if not os.path.isfile(webm) or os.path.getsize(webm) == 0:
            raise ValueError("missing clips/%s.webm; run build_media.py first" % name)
        pl = clip["placements"][0]
        entry = {
            "id": name, "name": name, "file": "clips/%s.webm" % name,
            "w": clip["width"], "h": clip["height"], "frames": clip["frames"],
            "fps": clip["fps"],
            "dur": round(clip["duration"], 3) if clip.get("duration") is not None else 0.0,
            "x": pl["x"], "y": pl["y"], "z": pl["z"],
            "once": bool(pl["play_once"]), "back": bool(pl["play_backwards"]),
            "occ": pl.get("occurrences", 1), "cmo": pl["cmo"],
        }
        clips.append(entry)
        for bg_file in clip.get("backgrounds", []):
            clip_ids_by_bg.setdefault(bg_file, []).append(name)

    masks = {}
    mask_names_by_bg = {}
    for m in animations.get("masks", []):
        if not m.get("backgrounds"):
            continue
        masks[m["name"]] = m["rows"]
        for bg_file in m["backgrounds"]:
            mask_names_by_bg.setdefault(bg_file, []).append(m["name"])

    # Masked backgrounds are embedded as data URIs so the WebGL water renderer
    # can upload them as textures when gallery.html is opened from file://
    # (local image files are cross-origin there and taint WebGL uploads).
    water_images = {}
    for bg_file in sorted(mask_names_by_bg):
        src = os.path.join(out_dir, *bg_file.split("/"))
        if os.path.isfile(src):
            with open(src, "rb") as f:
                water_images[bg_file] = ("data:image/jpeg;base64,"
                                         + base64.b64encode(f.read()).decode("ascii"))

    if progress:
        progress("thumbs", 0, 0, "building thumbnails...")
    made_thumbs = _make_thumbs(out_dir, backgrounds)

    # Scene records: CMO scenes alphabetically, then InGame (UI) last.
    raw_scenes = backgrounds.get("scenes", [])
    ordered = ([s for s in raw_scenes if s.get("cmo")]
               + [s for s in raw_scenes if not s.get("cmo")])
    scenes = []
    all_bg_count = animated_bg_count = masked_bg_count = 0
    for sc in ordered:
        bgs = []
        animated = masked = clip_count = 0
        for bg in sc["backgrounds"]:
            file_rel = bg["file"]
            cids = clip_ids_by_bg.get(file_rel, [])
            mids = mask_names_by_bg.get(file_rel, [])
            if cids:
                animated += 1
                clip_count += len(cids)
            if mids:
                masked += 1
            bgs.append({
                "name": bg["name"], "file": file_rel, "thumb": _thumb_rel(file_rel),
                "width": bg["width"], "height": bg["height"],
                "clips": cids, "masks": mids,
            })
        all_bg_count += len(bgs)
        animated_bg_count += animated
        masked_bg_count += masked
        rep = (next((b for b in bgs if b["clips"]), None)
               or next((b for b in bgs if b["masks"]), None) or bgs[0])
        scenes.append({
            "id": sc["id"], "cmo": sc.get("cmo"), "ui": not bool(sc.get("cmo")),
            "thumb": rep["thumb"], "bgCount": len(bgs), "animatedCount": animated,
            "clipCount": clip_count, "maskedCount": masked, "backgrounds": bgs,
        })

    stats = {
        "scenes": len(scenes), "cmoScenes": sum(1 for s in scenes if not s["ui"]),
        "backgrounds": all_bg_count, "animatedBackgrounds": animated_bg_count,
        "maskedBackgrounds": masked_bg_count, "placedClips": len(clips),
        "masks": len(masks),
    }
    stats["line"] = "%d scenes + InGame UI  ·  %d backgrounds (%d with clips)  ·  %d placed clips  ·  %d water masks" % (
        stats["cmoScenes"], stats["backgrounds"], stats["animatedBackgrounds"],
        stats["placedClips"], stats["masks"])

    data = {"stats": stats, "scenes": scenes, "clips": clips, "masks": masks,
            "waterImages": water_images}
    data_json = json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")
    html = GALLERY_HTML.replace("__DATA__", data_json)
    gallery_path = os.path.join(out_dir, "gallery.html")
    with open(gallery_path, "w", encoding="utf-8") as f:
        f.write(html)
    return gallery_path


GALLERY_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Syberia background &amp; animation gallery</title>
<style>
  :root { color-scheme: dark; --bg:#0f1218; --panel:#171c24; --panel2:#1e2430; --line:#2c3442; --text:#e7ebf1; --muted:#94a0b3; --accent:#66c2ff; --amber:#ffd166; --green:#7ee787; }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--bg); color:var(--text); font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif; }
  button { font:inherit; color:inherit; }
  [hidden] { display:none !important; }
  .top { background:linear-gradient(180deg,#161c26,#11161e); border-bottom:1px solid var(--line); padding:16px 20px 14px; }
  .brand { max-width:1400px; margin:0 auto; }
  .brand h1 { margin:0; font-size:22px; font-weight:700; letter-spacing:.2px; }
  .brand h1 span { color:var(--muted); font-weight:400; font-size:15px; margin-left:6px; }
  .sub { color:var(--muted); font-size:12.5px; margin-top:4px; }
  .muted { color:var(--muted); }
  #gridView, #sceneView { max-width:1400px; margin:0 auto; padding:16px 20px 40px; }
  .toolbar { display:flex; gap:12px; align-items:center; margin-bottom:14px; flex-wrap:wrap; }
  #search { flex:1 1 320px; max-width:520px; background:#121822; border:1px solid var(--line); color:var(--text); border-radius:8px; padding:9px 12px; outline:none; }
  #search:focus { border-color:var(--accent); }
  .grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(230px,1fr)); gap:14px; }
  .scene-card { text-align:left; background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:0; overflow:hidden; cursor:pointer; transition:border-color .12s, transform .12s; }
  .scene-card:hover { border-color:var(--accent); transform:translateY(-1px); }
  .scene-card .thumb { width:100%; aspect-ratio:16/10; background:#0a0d12; overflow:hidden; }
  .scene-card .thumb img { width:100%; height:100%; object-fit:cover; display:block; opacity:0; transition:opacity .18s; }
  .scene-card .thumb img.loaded { opacity:1; }
  .scene-card .body { padding:9px 11px 10px; }
  .scene-card .title { font-weight:650; font-size:14.5px; display:flex; align-items:center; gap:6px; }
  .scene-card .meta { color:var(--muted); font-size:12px; margin-top:2px; }
  .badge { display:inline-block; background:#243244; color:var(--accent); border:1px solid #33506d; border-radius:999px; padding:0 7px; font-size:11px; font-weight:600; line-height:18px; }
  .badge.amber { color:var(--amber); border-color:#6b5624; background:#332b16; }
  .badge.green { color:var(--green); border-color:#2c5d3b; background:#173021; }
  .empty { color:var(--muted); text-align:center; padding:40px 10px; }
  .scenebar { display:flex; gap:14px; align-items:center; margin-bottom:12px; flex-wrap:wrap; }
  .scene-title { font-size:20px; font-weight:700; line-height:1.2; }
  .btn { background:var(--panel2); border:1px solid var(--line); border-radius:8px; padding:7px 11px; cursor:pointer; font-size:13px; }
  .btn:hover { border-color:var(--accent); }
  .btn.on { border-color:var(--amber); color:var(--amber); }
  .btn:disabled { opacity:.45; cursor:default; }
  .workspace { display:grid; grid-template-columns:minmax(0,1fr) 350px; gap:16px; align-items:start; }
  @media (max-width: 1000px) { .workspace { grid-template-columns:1fr; } }
  .stage-col { min-width:0; }
  #stage { position:relative; width:100%; aspect-ratio:var(--ar, 4/3); background:#000; border-radius:10px; overflow:hidden; border:1px solid var(--line); user-select:none; }
  #stageImg { position:absolute; inset:0; width:100%; height:100%; display:block; z-index:0; }
  #maskCanvas { position:absolute; inset:0; width:100%; height:100%; z-index:1; pointer-events:none; display:none; }
  #maskCanvas.on { display:block; }
  #videoLayer { position:absolute; inset:0; z-index:2; pointer-events:none; }
  #videoLayer video { position:absolute; display:none; pointer-events:none; object-fit:fill; }
  #hotLayer { position:absolute; inset:0; z-index:3; display:none; }
  #hotLayer.on { display:block; }
  .hotspot { position:absolute; border:1.5px dashed rgba(255,255,255,.28); background:rgba(255,209,102,.03); cursor:pointer; border-radius:2px; }
  .hotspot:hover { border-color:var(--amber); background:rgba(255,209,102,.12); }
  .stage-hint { position:absolute; left:10px; bottom:10px; z-index:4; background:rgba(0,0,0,.66); color:#fff; font-size:12px; padding:4px 8px; border-radius:5px; pointer-events:none; max-width:75%; }
  .stage-note { position:absolute; right:10px; top:10px; z-index:5; background:rgba(120,20,20,.85); color:#fff; font-size:12px; padding:4px 8px; border-radius:5px; }
  .stage-tools { display:flex; gap:8px; align-items:center; flex-wrap:wrap; margin:0 0 9px; }
  .bg-bar { display:flex; gap:8px; overflow-x:auto; padding:2px 2px 8px; }
  .bg-chip { flex:0 0 auto; width:104px; background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:4px; cursor:pointer; text-align:left; }
  .bg-chip:hover { border-color:var(--accent); }
  .bg-chip.active { border-color:var(--amber); box-shadow:0 0 0 1px var(--amber) inset; }
  .bg-chip img { width:100%; height:56px; object-fit:cover; display:block; border-radius:4px; background:#0a0d12; opacity:0; transition:opacity .18s; }
  .bg-chip img.loaded { opacity:1; }
  .bg-chip .nm { font-size:11.5px; margin-top:3px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .bg-chip .dots { display:flex; gap:4px; height:6px; align-items:center; margin-top:2px; }
  .dot { width:6px; height:6px; border-radius:50%; display:inline-block; }
  .dot.clip { background:var(--green); }
  .dot.mask { background:var(--accent); }
  .panel { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:13px 13px 15px; position:sticky; top:10px; max-height:calc(100vh - 20px); overflow:auto; }
  @media (max-width: 1000px) { .panel { position:static; max-height:none; } }
  .bg-title { font-size:17px; font-weight:650; }
  .bg-sub { font-size:12px; margin-top:2px; word-break:break-all; }
  .hint { color:var(--muted); font-size:12.5px; margin:10px 0; }
  .hint.small { font-size:12px; margin:6px 0 0; }
  .slot { border-top:1px solid var(--line); padding:10px 0 4px; margin-top:8px; }
  .slot-head { display:flex; justify-content:space-between; gap:8px; color:var(--muted); font-size:12px; margin-bottom:6px; }
  .slot-z { white-space:nowrap; }
  .clip-btn { width:100%; display:flex; align-items:center; gap:9px; text-align:left; background:var(--panel2); border:1px solid var(--line); border-radius:8px; padding:7px 9px; margin:5px 0; cursor:pointer; }
  .clip-btn:hover { border-color:var(--accent); }
  .clip-btn .ico { flex:0 0 20px; width:20px; text-align:center; font-size:14px; color:var(--muted); }
  .clip-btn .clip-main { min-width:0; display:flex; flex-direction:column; }
  .clip-btn .clip-name { font-weight:600; font-size:13px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  .clip-btn .clip-meta { color:var(--muted); font-size:11.5px; }
  .clip-btn.loop.active { border-color:var(--green); }
  .clip-btn.loop.active .ico { color:var(--green); }
  .clip-btn.loop.paused { border-color:var(--amber); }
  .clip-btn.loop.paused .ico { color:var(--amber); }
  .clip-btn.once.playing { border-color:var(--amber); background:#2a2416; }
  .clip-btn.once.playing .ico { color:var(--amber); }
  .clip-state { flex:0 0 auto; margin-left:auto; font-size:10.5px; font-weight:700; letter-spacing:.4px; border-radius:999px; padding:1px 7px; line-height:16px; border:1px solid var(--line); color:var(--muted); white-space:nowrap; }
  .clip-state:empty { display:none; }
  .clip-state.on { color:var(--green); border-color:#2c5d3b; background:#173021; }
  .clip-state.paused, .clip-state.playing { color:var(--amber); border-color:#6b5624; background:#332b16; }
  .clip-state.off { color:var(--muted); border-color:var(--line); background:transparent; }
  .mask-box { border-top:1px solid var(--line); padding-top:10px; margin-top:10px; }
  .mask-list { display:flex; flex-wrap:wrap; gap:6px; }
  .mask-chip { background:#122436; border:1px solid #2e5d82; color:#9ad6ff; border-radius:5px; padding:1px 6px; font-size:11.5px; font-family:ui-monospace,Consolas,monospace; }
  .empty-panel { color:var(--muted); font-size:13px; padding:10px 0; }
</style>
</head>
<body>
<header class="top"><div class="brand">
  <h1>Syberia <span>background &amp; animation gallery</span></h1>
  <div class="sub" id="stats"></div>
</div></header>

<main id="gridView">
  <div class="toolbar">
    <input id="search" type="search" placeholder="Search scenes, backgrounds, clips, masks..." autocomplete="off">
    <span id="searchInfo" class="muted"></span>
  </div>
  <div id="grid" class="grid"></div>
  <div id="empty" class="empty" hidden>No scenes match that search.</div>
</main>

<main id="sceneView" hidden>
  <div class="scenebar">
    <button id="back" class="btn">&#8592; All scenes</button>
    <div><div id="sceneTitle" class="scene-title"></div><div id="sceneSub" class="muted"></div></div>
  </div>
  <div class="workspace">
    <section class="stage-col">
      <div class="stage-tools">
        <button id="toggleHot" class="btn" title="Show or hide outlines around areas with one-shot animations">Animation boxes: on</button>
        <button id="toggleMask" class="btn" hidden title="Animate the water regions defined by the WaterMask files">Water animation: on</button>
        <span id="bgDims" class="muted"></span>
      </div>
      <div id="stage">
        <img id="stageImg" alt="">
        <canvas id="maskCanvas"></canvas>
        <div id="videoLayer"></div>
        <div id="hotLayer"></div>
        <div id="stageHint" class="stage-hint"></div>
        <div id="stageNote" class="stage-note" hidden></div>
      </div>
      <div id="bgBar" class="bg-bar"></div>
    </section>
    <aside class="panel">
      <div class="bg-title" id="bgTitle"></div>
      <div class="bg-sub muted" id="bgSub"></div>
      <div id="panelBody"></div>
    </aside>
  </div>
</main>

<script>
const DATA = __DATA__;
const CLIPS = new Map(DATA.clips.map(c => [c.id, c]));
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
let hotOn = true;
let waterOn = true;
let S = null;
let WATER = null;

function pct(v, total) { return (v / total * 100) + "%"; }
function plural(n, word) { return n + " " + word + (n === 1 ? "" : "s"); }

// Small image queue with retries: loading dozens of file:// images at once
// can fail transiently in some Chromium shells.
const imgQueue = [];
let imgActive = 0;
const IMG_MAX = 4;
function queueImg(img, src) {
  img.dataset.src = src;
  img.removeAttribute("src");
  imgQueue.push(img);
  pumpImgs();
}
function pumpImgs() {
  while (imgActive < IMG_MAX && imgQueue.length) {
    const img = imgQueue.shift();
    imgActive++;
    loadQueuedImage(img).then(() => { imgActive--; pumpImgs(); });
  }
}
function loadQueuedImage(img) {
  const src = img.dataset.src;
  return new Promise(resolve => {
    let tries = 0;
    const attempt = () => {
      tries++;
      const probe = new Image();
      probe.onload = () => { img.src = probe.src; img.classList.add("loaded"); resolve(); };
      probe.onerror = () => {
        if (tries < 4) setTimeout(attempt, 60 * tries);
        else resolve();
      };
      probe.src = src + (tries > 1 ? "?r=" + tries : "");
    };
    attempt();
  });
}

function cleanupVideos() {
  stopWater();
  if (!S) return;
  for (const v of S.videos.values()) {
    v.dataset.stale = "1";
    try { v.pause(); v.removeAttribute("src"); v.load(); } catch (e) {}
  }
  $("videoLayer").innerHTML = "";
  $("hotLayer").innerHTML = "";
  S = null;
}

function onVideoError(c) {
  if (!S) return;
  const v = S.videos.get(c.id);
  if (!v || v.dataset.stale === "1") return;
  const tries = Number(v.dataset.retry || 0);
  if (tries >= 2) {
    $("stageNote").textContent = "Clip failed to load: " + c.name;
    $("stageNote").hidden = false;
    return;
  }
  v.dataset.retry = String(tries + 1);
  const sl = S.slotOf.get(c.id);
  const shouldLoop = !c.once && sl && S.activeLoop.get(sl.key) === c.id && !S.playingOnce.get(sl.key);
  const shouldOnce = c.once && sl && S.playingOnce.get(sl.key) === c.id;
  v.src = c.file + "?r=" + (tries + 1);
  v.load();
  v.addEventListener("loadeddata", function restore() {
    if (!S || S.videos.get(c.id) !== v || v.dataset.stale === "1") return;
    if (c.once) {
      v.loop = false;
      if (shouldOnce) {
        v.style.display = "block";
        try { v.currentTime = 0; } catch (e) {}
        const p = v.play();
        if (p && p.catch) p.catch(() => {});
      } else {
        v.style.display = "none";
      }
    } else {
      v.loop = true;
      if (shouldLoop) {
        v.style.display = "block";
        const p = v.play();
        if (p && p.catch) p.catch(() => {});
      } else {
        v.style.display = "none";
      }
    }
  }, { once: true });
}

function defaultBackground(scene) {
  return scene.backgrounds.find(b => b.clips.length) || scene.backgrounds.find(b => b.masks.length) || scene.backgrounds[0];
}

function setHash(sceneId, bgName) {
  const h = "scene=" + encodeURIComponent(sceneId) + (bgName ? "&bg=" + encodeURIComponent(bgName) : "");
  if (location.hash.slice(1) !== h) location.hash = h; else route();
}

function showGrid() {
  cleanupVideos();
  $("sceneView").hidden = true;
  $("gridView").hidden = false;
  document.title = "Syberia background & animation gallery";
}

function renderGrid() {
  const grid = $("grid");
  grid.innerHTML = "";
  for (const sc of DATA.scenes) {
    const animated = sc.animatedCount, clips = sc.clipCount;
    const parts = [plural(sc.bgCount, "background")];
    if (sc.ui) parts.push("UI / menu textures");
    else parts.push(animated + " with clips");
    if (clips) parts.push(plural(clips, "clip"));
    const search = [sc.id, ...sc.backgrounds.flatMap(b => [b.name, b.file, ...b.clips, ...b.masks])].join(" ").toLowerCase();
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "scene-card";
    btn.dataset.search = search;
    btn.innerHTML = '<div class="thumb"><img alt=""></div>' +
      '<div class="body"><div class="title">' + esc(sc.id) + (sc.ui ? ' <span class="badge amber">UI</span>' : (animated ? ' <span class="badge green">&#9654; ' + animated + '</span>' : '')) + '</div>' +
      '<div class="meta">' + esc(parts.join(" · ")) + '</div></div>';
    btn.addEventListener("click", () => {
      const bg = defaultBackground(sc);
      setHash(sc.id, bg.name);
    });
    grid.appendChild(btn);
    queueImg(btn.querySelector("img"), sc.thumb);
  }
}

function filterGrid() {
  const q = $("search").value.trim().toLowerCase();
  let shown = 0;
  for (const card of $("grid").children) {
    const ok = !q || card.dataset.search.includes(q);
    card.hidden = !ok;
    if (ok) shown++;
  }
  $("searchInfo").textContent = q ? shown + " of " + DATA.scenes.length + " scenes" : "";
  $("empty").hidden = shown > 0;
}

function route() {
  const raw = location.hash.replace(/^#/, "");
  if (!raw) { showGrid(); return; }
  const p = new URLSearchParams(raw);
  const sceneId = p.get("scene"), bgName = p.get("bg");
  const scene = DATA.scenes.find(s => s.id === sceneId);
  if (!scene) { showGrid(); return; }
  openScene(scene, bgName);
}

function openScene(scene, bgName) {
  cleanupVideos();
  $("gridView").hidden = true;
  $("sceneView").hidden = false;
  window.scrollTo(0, 0);
  const bg = scene.backgrounds.find(b => b.name === bgName) || defaultBackground(scene);
  if (!bg) { showGrid(); return; }
  S = { scene: scene, bg: bg, clips: [], slots: [], slotByKey: new Map(), slotOf: new Map(),
        videos: new Map(), buttons: new Map(), activeLoop: new Map(), playingOnce: new Map(), nextOnce: new Map() };
  $("sceneTitle").textContent = scene.id + (scene.ui ? " (UI)" : "");
  $("sceneSub").textContent = plural(scene.backgrounds.length, "background") +
    (scene.cmo ? " · CMO: " + scene.cmo : " · UI / menu textures (no CMO)") +
    " · " + scene.animatedCount + " with clips";
  document.title = scene.id + " — Syberia background & animation gallery";
  renderBgBar(scene, bg);
  selectBackground(scene, bg);
}

function renderBgBar(scene, current) {
  const bar = $("bgBar");
  bar.innerHTML = "";
  for (const b of scene.backgrounds) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "bg-chip" + (b.name === current.name ? " active" : "");
    const dots = (b.clips.length ? '<span class="dot clip" title="' + b.clips.length + ' clips"></span>' : '') +
                 (b.masks.length ? '<span class="dot mask" title="' + b.masks.length + ' water masks"></span>' : '');
    btn.title = b.name + " · " + b.width + "×" + b.height + " · " + plural(b.clips.length, "clip") + " · " + plural(b.masks.length, "mask");
    btn.innerHTML = '<img alt=""><div class="nm">' + esc(b.name) + '</div><div class="dots">' + dots + '</div>';
    btn.addEventListener("click", () => {
      if (S && S.bg.name === b.name) return;
      setHash(scene.id, b.name);
    });
    bar.appendChild(btn);
    queueImg(btn.querySelector("img"), b.thumb);
  }
}

function makeVideo(c, bg) {
  const v = document.createElement("video");
  v.muted = true;
  v.playsInline = true;
  v.preload = "auto";
  v.loop = !c.once;
  v.src = c.file;
  v.style.left = pct(c.x, bg.width);
  v.style.top = pct(c.y, bg.height);
  v.style.width = pct(c.w, bg.width);
  v.style.height = pct(c.h, bg.height);
  v.style.zIndex = String(c.z);
  v.style.display = "none";
  v.dataset.retry = "0";
  v.addEventListener("ended", () => onClipEnded(c));
  v.addEventListener("error", () => onVideoError(c));
  v.addEventListener("play", () => refreshButtons());
  v.addEventListener("pause", () => refreshButtons());
  return v;
}

function selectBackground(scene, bg) {
  $("stage").style.setProperty("--ar", bg.width + " / " + bg.height);
  const stageImg = $("stageImg");
  const waterSrc = (DATA.waterImages && DATA.waterImages[bg.file]) || "";
  stageImg.dataset.retry = "0";
  stageImg.onerror = waterSrc ? null : () => {
    const t = Number(stageImg.dataset.retry || 0);
    if (t < 3) { stageImg.dataset.retry = String(t + 1); stageImg.src = bg.file + "?r=" + (t + 1); }
  };
  stageImg.src = waterSrc || bg.file;
  stageImg.alt = bg.name;
  $("bgTitle").textContent = bg.name;
  $("bgSub").textContent = bg.file + " · " + bg.width + "×" + bg.height;
  $("bgDims").textContent = bg.width + "×" + bg.height + " · " + plural(bg.clips.length, "clip") + " · " + plural(bg.masks.length, "mask");
  $("stageNote").hidden = true;
  stopWater();
  const tm = $("toggleMask");
  tm.hidden = bg.masks.length === 0;
  tm.classList.toggle("on", bg.masks.length > 0 && waterOn);
  tm.textContent = "Water animation: " + (waterOn ? "on" : "off");
  tm.title = bg.masks.length ? "Animate the water regions defined by the WaterMask files" : "";
  $("toggleHot").textContent = "Animation boxes: " + (hotOn ? "on" : "off");
  $("hotLayer").classList.toggle("on", hotOn);
  for (const v of S.videos.values()) v.dataset.stale = "1";
  $("videoLayer").innerHTML = "";
  $("hotLayer").innerHTML = "";
  S.clips = [];
  S.slots = [];
  S.slotByKey = new Map();
  S.slotOf = new Map();
  S.videos = new Map();
  S.buttons = new Map();
  S.activeLoop = new Map();
  S.playingOnce = new Map();
  S.nextOnce = new Map();

  for (const cid of bg.clips) {
    const c = CLIPS.get(cid);
    if (!c) continue;
    const v = makeVideo(c, bg);
    $("videoLayer").appendChild(v);
    S.videos.set(c.id, v);
    S.clips.push(c);
  }
  const map = new Map();
  for (const c of S.clips) {
    const key = [c.x, c.y, c.w, c.h, c.z].join(",");
    let sl = map.get(key);
    if (!sl) {
      sl = { key: key, x: c.x, y: c.y, w: c.w, h: c.h, z: c.z, clips: [], loops: [], onces: [] };
      map.set(key, sl);
      S.slots.push(sl);
    }
    sl.clips.push(c);
    (c.once ? sl.onces : sl.loops).push(c);
    S.slotOf.set(c.id, sl);
  }
  S.slots.sort((a, b) => a.z - b.z || a.y - b.y || a.x - b.x || (a.clips[0].name < b.clips[0].name ? -1 : 1));
  for (const sl of S.slots) {
    S.slotByKey.set(sl.key, sl);
    if (sl.onces.length) {
      const h = document.createElement("div");
      h.className = "hotspot";
      h.style.left = pct(sl.x, bg.width);
      h.style.top = pct(sl.y, bg.height);
      h.style.width = pct(sl.w, bg.width);
      h.style.height = pct(sl.h, bg.height);
      h.title = "Play: " + sl.onces.map(c => c.name).join(", ");
      h.addEventListener("click", () => triggerNextOnce(sl));
      $("hotLayer").appendChild(h);
    }
  }
  renderPanel();
  for (const sl of S.slots) {
    if (sl.loops.length) playLoop(sl, sl.loops[0], true);
  }
  refreshButtons();
  updateHint();
  if (bg.masks.length && waterOn) startWater(bg);
}

// Water animation: a slow, organic 2D ripple (sum of travelling sine waves
// with a gentle domain warp) that displaces the background inside the decoded
// WaterMask spans. Mask texture channels: R = ripple strength, A = mask. Each
// vertical water run gets full strength near its far edge and calms toward the
// near edge, so reflections shimmer naturally while foreground water stays
// calm. Preferred renderer is WebGL (per-pixel smooth waves on the GPU, using
// the inline data-URI image so the texture is origin-clean under file://);
// browsers without WebGL fall back to a coarser 2D-canvas tile warp.
let WATER_GL = null; // null = untried, false = unavailable, else GL state
const WATER_SPEED = 3.5; // temporal frequency multiplier, tuned by eye
const WATER_K = 1.35;    // spatial frequency multiplier: waves ~26% shorter

const WATER_VERT =
  "attribute vec2 aPos; varying vec2 vUv;" +
  "void main() { vUv = vec2(aPos.x * 0.5 + 0.5, 0.5 - aPos.y * 0.5);" +
  "  gl_Position = vec4(aPos, 0.0, 1.0); }";

const WATER_FRAG = [
  "precision highp float;",
  "varying vec2 vUv;",
  "uniform sampler2D uBg, uMask;",
  "uniform float uTime;",
  "uniform vec2 uRes;",
  "void main() {",
  "  vec2 p = vUv * uRes * " + WATER_K.toFixed(2) + ";",
  "  float t = uTime;",
  // Bend the wave fronts so they do not read as straight diagonal stripes.
  "  vec2 q = p + vec2(14.0 * sin(p.y * 0.026 + 0.55 * t) + 6.0 * sin(p.x * 0.011 - 0.30 * t),",
  "                    8.0 * sin(p.x * 0.022 - 0.45 * t));",
  "  float dx = 0.0, dy = 0.0;",
  "  dx += 1.05 * sin(0.020 * q.x + 0.088 * q.y + 1.05 * t);",
  "  dx += 0.80 * sin(0.095 * q.x + 0.095 * q.y + 1.45 * t + 1.3);",
  "  dx += 0.42 * sin(-0.030 * q.x + 0.220 * q.y + 1.90 * t + 2.6);",
  "  dx += 1.05 * sin(0.056 * q.x + 0.012 * q.y + 0.85 * t + 4.1);",
  "  dx += 0.50 * sin(-0.140 * q.x + 0.095 * q.y + 1.70 * t + 5.2);",
  "  dx += 0.22 * sin(0.050 * q.x + 0.300 * q.y + 2.40 * t + 0.7);",
  "  dy += 0.78 * sin(0.045 * q.x + 0.130 * q.y + 1.35 * t + 0.4);",
  "  dy += 0.50 * sin(-0.085 * q.x + 0.075 * q.y + 1.15 * t + 3.1);",
  "  dy += 0.30 * sin(0.160 * q.x + 0.040 * q.y + 1.80 * t + 5.6);",
  "  vec4 m = texture2D(uMask, vUv);",
  "  vec2 suv = vUv + vec2(dx, dy) * m.r / uRes;",
  // Fade the ripple out at the mask border so shoreline pixels never bleed in.
  "  float inside = m.a * texture2D(uMask, suv).a;",
  "  gl_FragColor = vec4(texture2D(uBg, suv).rgb, inside);",
  "}"
].join("\n");

function createWaterGL(canvas) {
  let gl = null;
  const opts = { alpha: true, premultipliedAlpha: false, antialias: false, depth: false, stencil: false };
  try { gl = canvas.getContext("webgl", opts) || canvas.getContext("experimental-webgl", opts); } catch (e) { gl = null; }
  if (!gl) return false;
  const compile = (type, src) => {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) { gl.deleteShader(sh); return null; }
    return sh;
  };
  const vs = compile(gl.VERTEX_SHADER, WATER_VERT), fs = compile(gl.FRAGMENT_SHADER, WATER_FRAG);
  if (!vs || !fs) return false;
  const prog = gl.createProgram();
  gl.attachShader(prog, vs);
  gl.attachShader(prog, fs);
  gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return false;
  gl.useProgram(prog);
  const buf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buf);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  const loc = gl.getAttribLocation(prog, "aPos");
  gl.enableVertexAttribArray(loc);
  gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  const bgTex = gl.createTexture(), maskTex = gl.createTexture();
  [bgTex, maskTex].forEach((tex, unit) => {
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  });
  gl.uniform1i(gl.getUniformLocation(prog, "uBg"), 0);
  gl.uniform1i(gl.getUniformLocation(prog, "uMask"), 1);
  gl.disable(gl.DEPTH_TEST);
  gl.disable(gl.BLEND);
  return { gl: gl, prog: prog, bgTex: bgTex, maskTex: maskTex,
           uTime: gl.getUniformLocation(prog, "uTime"),
           uRes: gl.getUniformLocation(prog, "uRes") };
}

// 2D fallback: wave constants [kx, ky, omega, phase, amplitude] in pixels.
const WATER_DX = [
  [ 0.020,  0.330, 1.70, 0.0, 0.38],
  [ 0.060,  0.210, 1.15, 1.9, 0.40],
  [-0.050,  0.140, 2.00, 4.0, 0.28],
  [ 0.100,  0.020, 1.20, 2.7, 0.42],
  [ 0.160, -0.100, 2.30, 5.1, 0.20],
  [ 0.012,  0.034, 0.85, 0.6, 0.20]
];
const WATER_DY = [
  [ 0.035,  0.260, 1.90, 3.3, 0.38],
  [-0.060,  0.155, 1.30, 0.8, 0.30],
  [ 0.100,  0.070, 2.10, 2.2, 0.20],
  [ 0.015,  0.040, 0.75, 2.0, 0.14]
];
const WATER_TILE_W = 16;
const WATER_TILE_H = 8;
const WATER_PAD = 3;
const WATER_FRAME_MS = 32;

function stopWater() {
  if (WATER && WATER.raf) cancelAnimationFrame(WATER.raf);
  WATER = null;
  const canvas = $("maskCanvas");
  if (WATER_GL) {
    const gl = WATER_GL.gl;
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
  } else if (WATER_GL === false && canvas) {
    // Only touch the 2D context once WebGL is known to be unavailable;
    // requesting 2D first would permanently prevent WebGL on this canvas.
    const ctx = canvas.getContext("2d");
    if (ctx) ctx.clearRect(0, 0, canvas.width, canvas.height);
  }
  if (canvas) canvas.classList.remove("on");
}

// Returns a canvas whose R channel holds the ripple strength (1 at the far
// edge of each vertical water run, fading to 0.28 at the near edge) and whose
// alpha is 1 inside the union of the mask spans.
function buildWaterMask(bg) {
  const W = bg.width, H = bg.height;
  const solid = new Uint8Array(W * H);
  for (const name of bg.masks) {
    const rows = DATA.masks[name];
    if (!rows) continue;
    for (let y = 0; y < rows.length && y < H; y++) {
      const row = rows[y];
      for (let i = 0; i < row.length; i++) {
        const a = Math.max(0, row[i][0]), b = Math.min(row[i][1], W - 1);
        if (b >= a) solid.fill(1, y * W + a, y * W + b + 1);
      }
    }
  }
  const pix = new Uint8ClampedArray(W * H * 4);
  for (let x = 0; x < W; x++) {
    let y = 0;
    while (y < H) {
      if (!solid[y * W + x]) { y++; continue; }
      const y0 = y;
      while (y < H && solid[y * W + x]) y++;
      const span = Math.max(1, y - 1 - y0);
      for (let yy = y0; yy < y; yy++) {
        const rel = (yy - y0) / span;
        const s = Math.min(1, Math.max(0, (rel - 0.55) / 0.45));
        const w = 1 - 0.72 * s * s * (3 - 2 * s);
        const o = (yy * W + x) * 4;
        pix[o] = Math.round(255 * w);
        pix[o + 3] = 255;
      }
    }
  }
  const mask = document.createElement("canvas");
  mask.width = W;
  mask.height = H;
  mask.getContext("2d").putImageData(new ImageData(pix, W, H), 0, 0);
  return mask;
}

function uploadWaterGL(w) {
  const G = w.gl, gl = G.gl, img = w.img;
  gl.viewport(0, 0, w.canvas.width, w.canvas.height);
  gl.useProgram(G.prog);
  gl.activeTexture(gl.TEXTURE0);
  gl.bindTexture(gl.TEXTURE_2D, G.bgTex);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
  gl.activeTexture(gl.TEXTURE1);
  gl.bindTexture(gl.TEXTURE_2D, G.maskTex);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, w.mask);
  gl.uniform2f(G.uRes, w.canvas.width, w.canvas.height);
  gl.uniform1f(G.uTime, 0);
  gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
}

function startWater(bg) {
  stopWater();
  if (!bg.masks.length) return;
  const canvas = $("maskCanvas");
  canvas.width = bg.width;
  canvas.height = bg.height;
  const w = { bg: bg, canvas: canvas, mask: buildWaterMask(bg), raf: 0,
              t0: performance.now(), last: -1e9 };
  if (WATER_GL === null) WATER_GL = createWaterGL(canvas);
  if (WATER_GL) {
    w.mode = "gl";
    w.gl = WATER_GL;
    w.img = $("stageImg");
    w.uploaded = false;
    WATER = w;
    const frame = now => {
      if (WATER !== w) return;
      const img = w.img;
      if (!w.uploaded) {
        if (img.complete && img.naturalWidth) {
          try {
            uploadWaterGL(w);
            w.uploaded = true;
            canvas.classList.add("on");
          } catch (e) {
            // Texture upload blocked; stay on the static background.
            WATER = null;
            return;
          }
        }
      } else {
        w.gl.gl.uniform1f(w.gl.uTime, (now - w.t0) / 1000 * WATER_SPEED);
        w.gl.gl.drawArrays(w.gl.gl.TRIANGLE_STRIP, 0, 4);
      }
      w.raf = requestAnimationFrame(frame);
    };
    w.raf = requestAnimationFrame(frame);
    return;
  }
  // 2D canvas fallback for browsers without WebGL.
  w.mode = "2d";
  w.img = $("stageImg");
  w.ctx = canvas.getContext("2d");
  if (!w.ctx) return;
  WATER = w;
  const frame = now => {
    if (WATER !== w) return;
    const img = w.img;
    if (img.complete && img.naturalWidth) {
      if (now - w.last >= WATER_FRAME_MS) {
        w.last = now;
        if (!canvas.classList.contains("on")) canvas.classList.add("on");
        drawWaterFrame(w, (now - w.t0) / 1000 * WATER_SPEED);
      }
    }
    w.raf = requestAnimationFrame(frame);
  };
  w.raf = requestAnimationFrame(frame);
}

function drawWaterFrame(w, t) {
  const W = w.canvas.width, H = w.canvas.height, ctx = w.ctx, img = w.img;
  ctx.globalCompositeOperation = "source-over";
  ctx.clearRect(0, 0, W, H);
  for (let ty = 0; ty < H; ty += WATER_TILE_H) {
    const th = Math.min(WATER_TILE_H, H - ty);
    const cy = ty + th / 2;
    const sy0 = Math.max(0, ty - WATER_PAD), sy1 = Math.min(H, ty + th + WATER_PAD);
    for (let tx = 0; tx < W; tx += WATER_TILE_W) {
      const tw = Math.min(WATER_TILE_W, W - tx);
      const cx = tx + tw / 2;
      const sx0 = Math.max(0, tx - WATER_PAD), sx1 = Math.min(W, tx + tw + WATER_PAD);
      let dx = 0, dy = 0;
      for (const q of WATER_DX) dx += q[4] * Math.sin((q[0] * cx + q[1] * cy) * WATER_K + q[2] * t + q[3]);
      for (const q of WATER_DY) dy += q[4] * Math.sin((q[0] * cx + q[1] * cy) * WATER_K + q[2] * t + q[3]);
      ctx.save();
      ctx.beginPath();
      ctx.rect(tx, ty, tw, th);
      ctx.clip();
      ctx.drawImage(img, sx0, sy0, sx1 - sx0, sy1 - sy0, sx0 - dx, sy0 - dy, sx1 - sx0, sy1 - sy0);
      ctx.restore();
    }
  }
  ctx.globalCompositeOperation = "destination-in";
  ctx.drawImage(w.mask, 0, 0);
  ctx.globalCompositeOperation = "source-over";
}

function renderPanel() {
  const bg = S.bg;
  const body = $("panelBody");
  S.buttons.clear();
  let html = "";
  if (S.slots.length) {
    html += '<p class="hint">Loops autoplay (click a loop to pause/resume it). One-shots play once when triggered; clips sharing the same rectangle are alternatives.</p>';
    for (const sl of S.slots) {
      html += '<div class="slot"><div class="slot-head"><span>' + sl.x + ", " + sl.y + " · " + sl.w + "×" + sl.h + '</span><span class="slot-z">Z ' + sl.z + (sl.clips.length > 1 ? " · " + sl.clips.length + " alternatives" : "") + '</span></div>';
      for (const c of sl.clips) {
        const meta = (c.once ? "one-shot" : "loop") + " · " + Number(c.dur).toFixed(2) + " s · " + c.frames + " frames · " + c.w + "×" + c.h;
        html += '<button type="button" class="clip-btn ' + (c.once ? "once" : "loop") + '" data-clip="' + esc(c.id) + '" title="' + (c.once ? "Play one-shot" : "Play/pause loop") + ': ' + esc(c.name) + '">' +
          '<span class="ico"></span><span class="clip-main"><span class="clip-name">' + esc(c.name) + '</span><span class="clip-meta">' + esc(meta) + '</span></span><span class="clip-state"></span></button>';
      }
      html += '</div>';
    }
  } else if (!bg.clips.length) {
    html += '<div class="empty-panel">No animation clips are mapped to this background.</div>';
  }
  if (bg.masks.length) {
    html += '<div class="mask-box"><div class="slot-head"><span>Water masks</span><span class="slot-z">' + bg.masks.length + '</span></div><div class="mask-list">' +
      bg.masks.map(m => '<span class="mask-chip">' + esc(m) + '</span>').join("") +
      '</div><p class="hint small">Use “Water animation” above the stage to animate the masked water (turn it off to compare with the static background).</p></div>';
  }
  body.innerHTML = html;
  body.querySelectorAll(".clip-btn").forEach(btn => {
    const c = CLIPS.get(btn.dataset.clip);
    const sl = S.slotOf.get(c.id);
    S.buttons.set(c.id, btn);
    btn.addEventListener("click", () => {
      if (c.once) { playOnce(sl, c); return; }
      const v = S.videos.get(c.id);
      if (S.activeLoop.get(sl.key) === c.id && v) {
        // Active loop: toggle pause/resume like an ON/OFF button.
        if (v.paused || v.ended) {
          if (v.ended) { try { v.currentTime = 0; } catch (e) {} }
          const p = v.play();
          if (p && p.catch) p.catch(() => {});
        } else {
          v.pause();
        }
        refreshButtons();
        updateHint();
        return;
      }
      playLoop(sl, c, true);
    });
  });
  refreshButtons();
}

function refreshButtons() {
  if (!S) return;
  for (const [cid, btn] of S.buttons) {
    const c = CLIPS.get(cid), sl = S.slotOf.get(cid);
    if (!sl) continue;
    const isLoop = !c.once;
    const active = isLoop && S.activeLoop.get(sl.key) === cid;
    const v = S.videos.get(cid);
    const running = !!(v && !v.paused && !v.ended);
    const playing = !isLoop && S.playingOnce.get(sl.key) === cid;
    btn.classList.toggle("active", active && running);
    btn.classList.toggle("paused", active && !running);
    btn.classList.toggle("playing", playing);
    btn.setAttribute("aria-pressed", isLoop ? String(active && running) : String(playing));
    const ico = btn.querySelector(".ico");
    if (ico) ico.textContent = isLoop ? (active ? (running ? "↻" : "❚❚") : "○") : (playing ? "■" : "▶");
    const st = btn.querySelector(".clip-state");
    if (st) {
      if (isLoop) {
        st.textContent = active ? (running ? "ON" : "PAUSED") : "OFF";
        st.className = "clip-state " + (active ? (running ? "on" : "paused") : "off");
      } else {
        st.textContent = playing ? "PLAYING" : "";
        st.className = "clip-state " + (playing ? "playing" : "off");
      }
    }
  }
}

function updateHint() {
  if (!S) return;
  const hint = $("stageHint");
  const bg = S.bg;
  if (!bg.clips.length) { hint.style.display = "none"; return; }
  const hasOnce = S.slots.some(s => s.onces.length), hasLoop = S.slots.some(s => s.loops.length);
  let text;
  if (hasLoop && hasOnce) text = hotOn ? "Loops autoplay · click outlined areas for one-shots" : "Loops autoplay · one-shots are in the side panel";
  else if (hasLoop) text = "Loops autoplay";
  else if (hasOnce) text = hotOn ? "Click an outlined area (or the side panel) to play a one-shot" : "One-shots can be played from the side panel";
  hint.textContent = text;
  hint.style.display = "block";
}

function triggerNextOnce(sl) {
  if (!sl.onces.length) return;
  const i = S.nextOnce.get(sl.key) || 0;
  const c = sl.onces[i % sl.onces.length];
  S.nextOnce.set(sl.key, (i + 1) % sl.onces.length);
  playOnce(sl, c);
}

function playLoop(sl, c, autoplay) {
  for (const o of sl.onces) {
    const v = S.videos.get(o.id);
    if (v) { v.pause(); v.currentTime = 0; v.style.display = "none"; }
  }
  S.playingOnce.delete(sl.key);
  for (const l of sl.loops) {
    const v = S.videos.get(l.id);
    if (!v) continue;
    const on = l.id === c.id;
    v.style.display = on ? "block" : "none";
    if (!on) v.pause();
  }
  S.activeLoop.set(sl.key, c.id);
  const v = S.videos.get(c.id);
  v.loop = true;
  if (autoplay) {
    try { v.currentTime = 0; } catch (e) {}
    const p = v.play();
    if (p && p.catch) p.catch(() => {});
  }
  refreshButtons();
  updateHint();
}

function playOnce(sl, c) {
  for (const o of sl.onces) {
    if (o.id === c.id) continue;
    const v = S.videos.get(o.id);
    if (v) { v.pause(); v.currentTime = 0; v.style.display = "none"; }
  }
  const act = S.activeLoop.get(sl.key);
  if (act) {
    const lv = S.videos.get(act);
    if (lv) { lv.pause(); lv.style.display = "none"; }
  }
  const v = S.videos.get(c.id);
  v.style.display = "block";
  try { v.currentTime = 0; } catch (e) {}
  S.playingOnce.set(sl.key, c.id);
  const p = v.play();
  if (p && p.catch) p.catch(() => {});
  refreshButtons();
  updateHint();
}

function onClipEnded(c) {
  if (!S) return;
  const sl = S.slotOf.get(c.id);
  if (!sl || S.playingOnce.get(sl.key) !== c.id) return;
  S.playingOnce.delete(sl.key);
  const v = S.videos.get(c.id);
  if (v) { v.pause(); v.style.display = "none"; }
  const act = S.activeLoop.get(sl.key);
  if (act) {
    const lv = S.videos.get(act);
    if (lv) {
      lv.style.display = "block";
      const p = lv.play();
      if (p && p.catch) p.catch(() => {});
    }
  }
  refreshButtons();
  updateHint();
}

$("toggleHot").addEventListener("click", () => {
  hotOn = !hotOn;
  $("toggleHot").textContent = "Animation boxes: " + (hotOn ? "on" : "off");
  $("hotLayer").classList.toggle("on", hotOn);
  updateHint();
});
$("toggleMask").addEventListener("click", () => {
  if (!S || !S.bg.masks.length) return;
  waterOn = !waterOn;
  $("toggleMask").classList.toggle("on", waterOn);
  $("toggleMask").textContent = "Water animation: " + (waterOn ? "on" : "off");
  if (waterOn) startWater(S.bg); else stopWater();
});
$("back").addEventListener("click", () => { location.hash = ""; });
$("search").addEventListener("input", filterGrid);
window.addEventListener("hashchange", route);

$("stats").textContent = DATA.stats.line;
renderGrid();
filterGrid();
route();
</script>
</body>
</html>
"""


def main(argv):
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__)
        return 0 if len(argv) >= 2 else 1
    if len(argv) != 2:
        print(__doc__)
        return 1
    t0 = time.time()
    try:
        path = build_gallery(argv[1])
    except Exception as e:
        print("Error: %s" % e)
        return 1
    print("wrote %s (%.1f MB) in %.1fs" % (
        path, os.path.getsize(path) / 1048576.0, time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
