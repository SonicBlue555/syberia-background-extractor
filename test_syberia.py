"""Self-check for syberialib / extract_syberia on synthetic .syj data.

Run with any Python 3:  python test_syberia.py
No game data or Pillow is needed.
"""
import base64
import contextlib
import importlib.util
import io
import json
import os
import struct
import sys
import tempfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import syberialib
import syberiacmo
import extract_syberia
import extract_animations
import build_media
import make_gallery
import run_syberia

# Two tiny synthetic JPEGs (8x6 and 12x4) generated with Pillow; used to test
# restoring the stripped 10-byte JFIF prefix and reading dimensions.
JPEG_A = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcK"
    "DcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIy"
    "MjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAAGAAgDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcI"
    "CQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRol"
    "JicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ip"
    "qrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAA"
    "AAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLR"
    "ChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaX"
    "mJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEA"
    "PwDOooor5s+4P//Z")
JPEG_B = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcK"
    "DcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIy"
    "MjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAAEAAwDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcI"
    "CQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRol"
    "JicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ip"
    "qrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAA"
    "AAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLR"
    "ChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaX"
    "mJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEA"
    "PwChRRRX2p8Gf//Z")


def test_syj_decoder():
    for jpeg, dims in ((JPEG_A, (8, 6)), (JPEG_B, (12, 4))):
        syj = jpeg[10:]  # what a real .syj stores
        assert syj[:2] != b"\xff\xd8"
        restored = syberialib.syj_to_jpeg(syj)
        assert restored == jpeg, "SYJ restoration is not byte-exact"
        assert restored[:2] == b"\xff\xd8" and restored[-2:] == b"\xff\xd9"
        assert syberialib.jpeg_size(restored) == dims
        # already-complete JPEGs pass through unchanged
        assert syberialib.syj_to_jpeg(jpeg) == jpeg
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "sample.syj")
        open(path, "wb").write(JPEG_A[10:])
        assert syberialib.read_syj(path) == JPEG_A
    for bad in (b"", b"not a jpeg", JPEG_A[10:], b"\xff\xd8\xff\xe0\x00\x02"):
        try:
            syberialib.jpeg_size(bad)
            raise AssertionError("bad JPEG accepted: %r" % (bad[:12],))
        except ValueError:
            pass


def make_bink(frames=12, width=320, height=100, fps=30, audio=False, version=b"i"):
    data = bytearray(64)
    data[0:4] = b"BIK" + version
    struct.pack_into("<10I", data, 4, len(data) - 8, frames, 123, frames, width, height,
                     fps, 1, 0, 1 if audio else 0)
    return bytes(data)


def make_msk(row_spans, magic=True, header=(40, 43, 2, 2, 7, 9)):
    out = bytearray(struct.pack("<6I", *header))
    if magic:
        out += b"MSK " + b"\x01\x01\x00\x00"
    for y in range(600):
        spans = row_spans.get(y, [])
        out += struct.pack("<2I", len(spans), 0)
        for a, b in spans:
            out += struct.pack("<2I", a, b)
    return bytes(out)


def make_local_param(name, value):
    """Build a class-45 local parameter chunk matching Syberia's format."""
    if isinstance(value, str):
        raw = value.encode("latin1") + b"\0"
    elif isinstance(value, float):
        raw = struct.pack("<f", value)
    else:
        raw = struct.pack("<i", value)
    payload = (b"\x0a\x2d\x07\x08" + struct.pack("<I", 7) + struct.pack("<I", 0x40)
               + b"\0" * 4 + b"\xfd\x16\x57\x5a\xd7\x76\xe2\x44"
               + struct.pack("<I", 1) + struct.pack("<I", len(raw)) + raw)
    return struct.pack("<I", len(payload)) + payload


def bink_block(clip_file, x, y, play_once=1, play_backwards=0, z=10, frame_rate=-1, volume=None):
    """Objects for one synthetic BinkAnimBlock behavior and its local params."""
    params = [
        ("Bink File", clip_file), ("X", x), ("Y", y),
        ("Frame Rate (-1 = movie default)", frame_rate),
        ("Play Once", play_once), ("Play Backwards", play_backwards),
        ("Z Order (10(far) - 1000(close))", z),
    ]
    if volume is not None:
        params.append(("Volume (0=off  1=full)", float(volume)))
    objs = []
    for name, value in params:
        objs.append((45, name, make_local_param(name, value)))
    objs.append((8, "BinkAnimBlock", b""))
    return objs


def make_cmo(objects):
    """Build a synthetic compressed CMO from (class_id, name, chunk) objects."""
    def build(base):
        table = bytearray()
        data = bytearray()
        for idx, (class_id, name, chunk) in enumerate(objects):
            file_index = 64 + base + len(data)
            nb = name.encode("latin1") + b"\0"
            table += struct.pack("<Iii", 1000 + idx, class_id, file_index)
            table += struct.pack("<i", len(nb)) + nb
            data += chunk
        return bytes(table), bytes(data)

    plain_hdr, _ = build(0)
    header, data = build(len(plain_hdr))
    assert len(header) == len(plain_hdr)
    hdr_z = zlib.compress(header)
    data_z = zlib.compress(data)
    raw = bytearray(64)
    raw[:8] = b"Nemo Fi\0"
    struct.pack_into("<14I", raw, 8,
                     0, 0x01200206, 8, 0, 12, len(hdr_z), len(data_z), len(data),
                     0, len(objects), len(objects), 0, 0x0200002E, len(header))
    return bytes(raw) + hdr_z + data_z


def test_bink_and_msk_decoders():
    hdr = syberialib.parse_bink_header(make_bink(frames=12, width=320, height=100, audio=False))
    assert (hdr["signature"], hdr["frames"], hdr["width"], hdr["height"]) == ("BIKi", 12, 320, 100)
    assert hdr["fps"] == 30.0 and hdr["flags"] == 1 and hdr["has_audio"] is False
    hdr2 = syberialib.parse_bink_header(make_bink(frames=50, width=800, height=432, fps=30000, audio=True))
    assert hdr2["fps"] == 30.0 and hdr2["has_audio"] is True
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "clip.syb")
        open(p, "wb").write(make_bink())
        assert syberialib.read_bink_header(p)["frames"] == 12
    for bad in (b"", b"nope" * 20, b"BIKi" + b"\0" * 40,
                make_bink(frames=0), make_bink(width=0), make_bink(fps=0)):
        try:
            syberialib.parse_bink_header(bad)
            raise AssertionError("bad Bink header accepted")
        except ValueError:
            pass

    spans = {0: [(0, 9)], 2: [(5, 10), (20, 29)], 599: [(1190, 1199)]}
    for magic in (False, True):
        raw = make_msk(spans, magic=magic)
        msk = syberialib.parse_msk(raw)
        assert msk["has_magic"] is magic and msk["header"] == [40, 43, 2, 2, 7, 9], msk
        assert msk["version"] == ("01010000" if magic else None)
        assert len(msk["rows"]) == 600 and msk["rows"][0] == [(0, 9)]
        assert msk["rows"][2] == [(5, 10), (20, 29)] and msk["rows"][599] == [(1190, 1199)]
        assert msk["area"] == 10 + 6 + 10 + 10 and msk["spans"] == 4
        assert msk["bbox"] == [0, 0, 1199, 599]
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "mask.msk")
            open(p, "wb").write(raw)
            assert syberialib.read_msk(p)["spans"] == 4
    empty = syberialib.parse_msk(make_msk({}))
    assert empty["area"] == 0 and empty["spans"] == 0 and empty["bbox"] is None
    bad_spans = [
        {0: [(10, 5)]},                 # reversed span
        {0: [(0, 5), (5, 8)]},          # overlapping spans
        {0: [(0, 5), (2, 8)]},          # unsorted spans
        {0: [(0, 1200)]},               # beyond the 1200px wide limit
    ]
    for bad in bad_spans:
        try:
            syberialib.parse_msk(make_msk(bad))
            raise AssertionError("bad MSK spans accepted: %r" % (bad,))
        except ValueError:
            pass
    raw = make_msk(spans)
    for bad in (b"", raw[:-1], raw + b"\0", raw[:20]):
        try:
            syberialib.parse_msk(bad)
            raise AssertionError("truncated/trailing MSK accepted")
        except ValueError:
            pass


def test_cmo_parser():
    objs = (bink_block("AB12345-1.bik", 10, 20, play_once=1, z=10, volume=1.0)
            + bink_block("AB99999", 5, 6, play_once=0, play_backwards=1, z=100))
    raw = make_cmo(objs)
    cmo = syberiacmo.CmoFile(raw)
    assert cmo.header["file_version"] == 8 and len(cmo.objects) == len(objs)
    assert cmo.objects[0]["class_id"] == 45 and cmo.objects[0]["name"] == "Bink File"
    assert cmo.objects[-1]["class_id"] == 8 and cmo.objects[-1]["name"] == "BinkAnimBlock"
    ps = syberiacmo.extract_bink_placements(cmo, "SceneA")
    assert len(ps) == 2, ps
    p0, p1 = ps
    assert (p0["cmo"], p0["clip"], p0["x"], p0["y"]) == ("SceneA", "ab12345-1", 10, 20)
    assert (p0["play_once"], p0["play_backwards"], p0["frame_rate"], p0["z"], p0["volume"]) == (
        True, False, -1, 10, 1.0)
    assert (p1["clip"], p1["x"], p1["y"], p1["play_once"], p1["play_backwards"], p1["z"]) == (
        "ab99999", 5, 6, False, True, 100)
    assert "volume" not in p1
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "scene.cmo")
        open(path, "wb").write(raw)
        assert len(syberiacmo.extract_bink_placements(syberiacmo.read_cmo(path), "SceneA")) == 2
    bad = [b"", b"not a cmo", b"Nemo Fi\0" + b"\0" * 56, raw[:70], raw[:-5]]
    for data in bad:
        try:
            syberiacmo.CmoFile(data)
            raise AssertionError("bad CMO accepted")
        except ValueError:
            pass


def test_extract():
    with tempfile.TemporaryDirectory() as tmp:
        game = os.path.join(tmp, "game")
        os.makedirs(os.path.join(game, "Textures", "SceneA"))
        os.makedirs(os.path.join(game, "Textures", "InGame"))
        os.makedirs(os.path.join(game, "Cmo"))
        open(os.path.join(game, "Cmo", "SceneA.cmo"), "wb").write(b"")
        open(os.path.join(game, "Textures", "SceneA", "one.syj"), "wb").write(JPEG_A[10:])
        open(os.path.join(game, "Textures", "SceneA", "two.syj"), "wb").write(JPEG_B[10:])
        open(os.path.join(game, "Textures", "SceneA", "ignore.tga"), "wb").write(b"TGA")
        open(os.path.join(game, "Textures", "InGame", "ui.syj"), "wb").write(JPEG_A[10:])

        out = os.path.join(tmp, "out")
        ok, failed, log_path = extract_syberia.extract(game, out, quiet=True)
        assert (ok, failed) == (3, 0), (ok, failed)
        assert open(os.path.join(out, "SceneA", "one.jpg"), "rb").read() == JPEG_A
        assert open(os.path.join(out, "SceneA", "two.jpg"), "rb").read() == JPEG_B
        assert open(os.path.join(out, "InGame", "ui.jpg"), "rb").read() == JPEG_A
        assert not os.path.exists(os.path.join(out, "SceneA", "ignore.tga"))
        man = json.load(open(os.path.join(out, "backgrounds.json"), encoding="utf-8"))
        assert man["total"] == 3 and man["scene_count"] == 2, man
        assert [s["id"] for s in man["scenes"]] == ["InGame", "SceneA"]
        assert man["scenes"][0]["cmo"] is None
        assert man["scenes"][1]["cmo"] == "SceneA.cmo"
        sa = man["scenes"][1]["backgrounds"]
        assert [(b["name"], b["file"], b["width"], b["height"]) for b in sa] == [
            ("one", "SceneA/one.jpg", 8, 6), ("two", "SceneA/two.jpg", 12, 4)]
        assert sa[0]["source"] == "Textures/SceneA/one.syj"
        assert sa[0]["bytes"] == len(JPEG_A)
        log = open(log_path, encoding="utf-8").read()
        assert "extracted 3 SYJ backgrounds (0 failed)" in log, log

        # --only is case-insensitive and limits the manifest/folders
        out2 = os.path.join(tmp, "out_only")
        ok2, failed2, _ = extract_syberia.extract(game, out2, only=["scENea"], quiet=True)
        assert (ok2, failed2) == (2, 0), (ok2, failed2)
        man2 = json.load(open(os.path.join(out2, "backgrounds.json"), encoding="utf-8"))
        assert man2["scene_count"] == 1 and man2["scenes"][0]["id"] == "SceneA"
        assert not os.path.exists(os.path.join(out2, "InGame"))

        # a malformed .syj is skipped, logged, and not written
        os.makedirs(os.path.join(game, "Textures", "SceneB"))
        open(os.path.join(game, "Textures", "SceneB", "bad.syj"), "wb").write(b"not a jpeg")
        open(os.path.join(game, "Textures", "SceneB", "good.syj"), "wb").write(JPEG_B[10:])
        out3 = os.path.join(tmp, "out_bad")
        ok3, failed3, log3 = extract_syberia.extract(game, out3, quiet=True)
        assert (ok3, failed3) == (4, 1), (ok3, failed3)
        assert not os.path.exists(os.path.join(out3, "SceneB", "bad.jpg"))
        assert open(os.path.join(out3, "SceneB", "good.jpg"), "rb").read() == JPEG_B
        log_text = open(log3, encoding="utf-8").read()
        assert "SceneB/bad.syj skipped:" in log_text and "extracted 4 SYJ backgrounds (1 failed)" in log_text
        man3 = json.load(open(os.path.join(out3, "backgrounds.json"), encoding="utf-8"))
        assert man3["total"] == 4 and man3["scene_count"] == 3
        for bad_game in (os.path.join(tmp, "missing"), os.path.join(tmp, "empty_game")):
            os.makedirs(bad_game, exist_ok=True)
            try:
                extract_syberia.extract(bad_game, os.path.join(tmp, "nope"), quiet=True)
                raise AssertionError("invalid game folder accepted: %s" % bad_game)
            except ValueError as e:
                assert "Textures" in str(e) or "no .syj" in str(e), e

        # CLI smoke tests (suppress stdout)
        out_cli = os.path.join(tmp, "out_cli")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = extract_syberia.main(["extract_syberia.py", game, out_cli, "--only=SceneA"])
        assert rc == 0 and os.path.isfile(os.path.join(out_cli, "SceneA", "one.jpg"))
        assert "extracted 2 SYJ backgrounds (0 failed) in 1 scenes" in buf.getvalue(), buf.getvalue()
        with contextlib.redirect_stdout(io.StringIO()):
            assert extract_syberia.main(["extract_syberia.py", "--help"]) == 0
            assert extract_syberia.main([]) == 1
            assert extract_syberia.main(["extract_syberia.py", os.path.join(tmp, "absent"), out_cli]) == 1
            assert extract_syberia.main(["extract_syberia.py", game, out_cli, "--only", ""]) == 1
            assert extract_syberia.main(["extract_syberia.py", game, out_cli, "--bogus"]) == 1
        man_cli = json.load(open(os.path.join(out_cli, "backgrounds.json"), encoding="utf-8"))
        assert man_cli["total"] == 2 and man_cli["scene_count"] == 1


def jpeg_with_size(jpeg, width, height):
    """Patch the baseline SOF dimensions so catalog tests get 800x600 scenes."""
    i = jpeg.index(b"\xff\xc0")
    buf = bytearray(jpeg)
    struct.pack_into(">HH", buf, i + 5, height, width)
    return bytes(buf)


def test_animation_catalog():
    big = jpeg_with_size(JPEG_A, 800, 600)
    with tempfile.TemporaryDirectory() as tmp:
        game = os.path.join(tmp, "game")
        out = os.path.join(tmp, "out")
        for sub in ("Textures/SceneA", "Textures/ValTrain", "Cmo", "Video/Pack1",
                    "Video/Pack2", "Video/PackMenu", "Video/AN", "Data/WaterMask"):
            os.makedirs(os.path.join(game, *sub.split("/")))
        open(os.path.join(game, "Textures", "SceneA", "sc12345-0.syj"), "wb").write(big[10:])
        open(os.path.join(game, "Textures", "SceneA", "sc54321-0.syj"), "wb").write(big[10:])
        open(os.path.join(game, "Textures", "ValTrain", "sc19000-0.syj"), "wb").write(big[10:])
        ok, failed, _ = extract_syberia.extract(game, out, quiet=True)
        assert (ok, failed) == (3, 0)

        clips = {
            "Video/Pack1/ab12345-1.syb": make_bink(frames=12, width=320, height=100),
            "Video/Pack1/ab12345-1_r.syb": make_bink(frames=12, width=320, height=100),
            "Video/Pack2/ab21045-1.syb": make_bink(frames=70, width=227, height=454),
            "Video/Pack2/ab99999.syb": make_bink(frames=24, width=200, height=150, fps=24),
            "Video/PackMenu/menu.syb": make_bink(frames=6, width=100, height=50),
            "Video/cut.syb": make_bink(frames=30, width=800, height=432, audio=True),
            "Video/AN/extra.syb": make_bink(frames=30, width=800, height=432, audio=True),
        }
        for rel, data in clips.items():
            open(os.path.join(game, *rel.split("/")), "wb").write(data)
        mask_spans = {0: [(0, 9)], 2: [(5, 10), (20, 29)], 599: [(1190, 1199)]}
        open(os.path.join(game, "Data", "WaterMask", "wa12345-0.msk"), "wb").write(
            make_msk(mask_spans, magic=True))
        open(os.path.join(game, "Data", "WaterMask", "wa99999-0.msk"), "wb").write(
            make_msk({10: [(1, 2)]}, magic=False))
        scene_objs = (bink_block("AB12345-1.bik", 10, 20, play_once=1, z=10, volume=1.0)
                      + bink_block("AB12345-1.bik", 10, 20, play_once=1, z=10, volume=1.0)
                      + bink_block("AB12345-1_r.bik", 10, 20, play_once=1, z=10)
                      + bink_block("AB99999", 5, 6, play_once=0, play_backwards=1, z=100))
        valtrain_objs = bink_block("AB21045-1.bik", 335, 47, play_once=1, z=10)
        open(os.path.join(game, "Cmo", "SceneA.cmo"), "wb").write(make_cmo(scene_objs))
        open(os.path.join(game, "Cmo", "ValTrain.cmo"), "wb").write(make_cmo(valtrain_objs))

        res = extract_animations.catalog(game, out, quiet=True)
        assert res["total_clips"] == 7 and res["scene_clips"] == 4, res
        assert (res["menu_clips"], res["cutscene_clips"]) == (1, 2), res
        assert (res["scene_clips_mapped"], res["scene_clips_placed"],
                res["scene_clips_unused"]) == (3, 4, 0), res
        assert (res["bink_blocks"], res["placements"], res["backgrounds_with_clips"]) == (5, 4, 2), res
        assert (res["masks"], res["masks_mapped"]) == (2, 1), res
        assert res["failures"] == [] and res["verified_clips"] is None
        man = json.load(open(os.path.join(out, "animations.json"), encoding="utf-8"))
        cs = man["clips"]
        assert [c["source"] for c in cs] == [
            "Video/Pack1/ab12345-1.syb", "Video/Pack1/ab12345-1_r.syb",
            "Video/Pack2/ab21045-1.syb", "Video/Pack2/ab99999.syb",
            "Video/PackMenu/menu.syb", "Video/AN/extra.syb", "Video/cut.syb"]
        c0, c1, c2, c3, c4, c5, c6 = cs
        assert (c0["group"], c0["folder"], c0["id"], c0["reverse"]) == ("scene", "Pack1", "12345", False)
        assert c0["backgrounds"] == ["SceneA/sc12345-0.jpg"] and c0["scenes"] == ["SceneA"]
        assert (c0["width"], c0["height"], c0["frames"], c0["fps"], c0["duration"]) == (
            320, 100, 12, 30.0, 0.4)
        assert c0["has_audio"] is False and c0["bytes"] == 64 and c0["used"] is True
        assert c0["placements"] == [{
            "cmo": "SceneA", "x": 10, "y": 20, "z": 10, "play_once": True,
            "play_backwards": False, "frame_rate": -1, "occurrences": 2, "volume": 1.0}]
        assert c1["reverse"] is True and c1["id"] == "12345" and c1["used"] is True
        assert c1["placements"][0]["occurrences"] == 1 and "volume" not in c1["placements"][0]
        # The orphan override assigns ab21045-1 to ValTrain/sc19000-0.
        assert c2["id"] == "21045" and c2["backgrounds"] == ["ValTrain/sc19000-0.jpg"]
        assert c2["scenes"] == ["ValTrain"] and c2["background_override"] is True
        assert c2["placements"][0]["x"] == 335 and c2["placements"][0]["y"] == 47
        assert (c3["id"], c3["backgrounds"], c3["scenes"]) == ("99999", [], [])
        assert c3["fps"] == 24.0 and c3["duration"] == 1.0 and c3["used"] is True
        assert (c3["placements"][0]["play_once"], c3["placements"][0]["play_backwards"],
                c3["placements"][0]["z"]) == (False, True, 100)
        assert c3["placements"][0]["cmo"] == "SceneA"
        assert (c4["group"], c4["id"], c4["backgrounds"], c4["placements"], c4["used"]) == (
            "menu", None, [], [], False)
        assert c5["group"] == "cutscene" and c5["folder"] == "AN" and c5["has_audio"] is True
        assert c5["placements"] == [] and c5["used"] is False
        assert c6["group"] == "cutscene" and c6["folder"] == "" and c6["id"] is None
        ms = man["masks"]
        assert [m["name"] for m in ms] == ["wa12345-0", "wa99999-0"]
        assert ms[0]["backgrounds"] == ["SceneA/sc12345-0.jpg"] and ms[0]["scenes"] == ["SceneA"]
        assert ms[0]["has_magic"] is True and ms[0]["version"] == "01010000"
        assert ms[0]["rows"][2] == [[5, 10], [20, 29]] and ms[0]["bbox"] == [0, 0, 1199, 599]
        assert ms[0]["area"] == 36 and ms[0]["spans"] == 4
        assert ms[1]["backgrounds"] == [] and ms[1]["has_magic"] is False
        log = open(res["log"], encoding="utf-8").read()
        assert "cataloged 7 Bink clips" in log
        assert "scene clips mapped to backgrounds: 3/4; masks mapped: 1/2" in log
        assert "placements: 4 used clips, 4 unique placements from 5 BinkAnimBlock blocks" in log

        # malformed files and out-of-bounds placements are reported and skipped
        open(os.path.join(game, "Video", "Pack1", "broken.syb"), "wb").write(b"nope")
        open(os.path.join(game, "Data", "WaterMask", "broken.msk"), "wb").write(b"nope")
        open(os.path.join(game, "Cmo", "broken.cmo"), "wb").write(b"nope")
        open(os.path.join(game, "Cmo", "BadPlace.cmo"), "wb").write(
            make_cmo(bink_block("AB12345-1.bik", 700, 20)))
        res_bad = extract_animations.catalog(game, out, quiet=True)
        assert len(res_bad["failures"]) == 4, res_bad["failures"]
        assert res_bad["total_clips"] == 7 and res_bad["masks"] == 2
        assert res_bad["placements"] == 4
        log_bad = open(res_bad["log"], encoding="utf-8").read()
        assert ("broken.syb skipped:" in log_bad and "broken.msk skipped:" in log_bad
                and "Cmo/broken.cmo skipped:" in log_bad), log_bad
        assert "BadPlace.cmo: ab12345-1 placement (700,20) 320x100 outside SceneA/sc12345-0.jpg" in log_bad
        os.remove(os.path.join(game, "Video", "Pack1", "broken.syb"))
        os.remove(os.path.join(game, "Data", "WaterMask", "broken.msk"))
        os.remove(os.path.join(game, "Cmo", "broken.cmo"))
        os.remove(os.path.join(game, "Cmo", "BadPlace.cmo"))

        # verify without ffmpeg is a clear error; missing backgrounds.json too
        try:
            extract_animations.catalog(game, out, verify=True, quiet=True,
                                       ffmpeg=os.path.join(tmp, "no-ffmpeg"))
            raise AssertionError("missing ffmpeg accepted")
        except ValueError:
            pass
        try:
            extract_animations.catalog(game, os.path.join(tmp, "no_bg"), quiet=True)
            raise AssertionError("missing backgrounds.json accepted")
        except ValueError:
            pass

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = extract_animations.main(["extract_animations.py", game, out])
        out_text = buf.getvalue()
        assert rc == 0 and "cataloged 7 clips" in out_text, (rc, out_text)
        assert "placed 4 clips in 4 unique placements from 5 BinkAnimBlock blocks (0 unused)" in out_text, out_text
        with contextlib.redirect_stdout(io.StringIO()):
            assert extract_animations.main(["extract_animations.py", "--help"]) == 0
            assert extract_animations.main([]) == 1
            assert extract_animations.main(["extract_animations.py", os.path.join(tmp, "absent"), out]) == 1
            assert extract_animations.main(["extract_animations.py", game, out, "--bogus"]) == 1


def test_variant_map():
    vm = extract_animations.load_variant_map()
    assert "ab41120-3" in vm and vm["ab41120-3"] == ["AraStation/sc41120-1.jpg"], vm.get("ab41120-3")
    assert vm["ab41120-1"] == ["AraStation/sc41120-1.jpg"]
    assert vm["ab21060"] == ["BarBirdcage1/sc21060-0.jpg"]
    assert "AraStation/sc41120-0.jpg" not in vm["ab41120-3"]
    big = jpeg_with_size(JPEG_A, 800, 600)
    with tempfile.TemporaryDirectory() as tmp:
        game = os.path.join(tmp, "game")
        out = os.path.join(tmp, "out")
        for sub in ("Textures/AraStation", "Cmo", "Video/Pack4"):
            os.makedirs(os.path.join(game, *sub.split("/")))
        open(os.path.join(game, "Textures", "AraStation", "sc41120-0.syj"), "wb").write(big[10:])
        open(os.path.join(game, "Textures", "AraStation", "sc41120-1.syj"), "wb").write(big[10:])
        open(os.path.join(game, "Video", "Pack4", "ab41120-3.syb"), "wb").write(
            make_bink(frames=242, width=181, height=167))
        open(os.path.join(game, "Cmo", "AraStation.cmo"), "wb").write(
            make_cmo(bink_block("AB41120-3.bik", 134, 232)))
        assert extract_syberia.extract(game, out, quiet=True)[:2] == (2, 0)
        res = extract_animations.catalog(game, out, quiet=True)
        assert res["scene_clips_placed"] == 1 and res["backgrounds_with_clips"] == 1, res
        man = json.load(open(os.path.join(out, "animations.json"), encoding="utf-8"))
        c = man["clips"][0]
        assert c["name"] == "ab41120-3"
        assert c["backgrounds"] == ["AraStation/sc41120-1.jpg"], c["backgrounds"]
        assert c["scenes"] == ["AraStation"] and c["variant_matched"] is True
        assert c["placements"][0]["x"] == 134 and c["placements"][0]["y"] == 232
        log = open(res["log"], encoding="utf-8").read()
        assert "variant map: 1 multi-background clips narrowed" in log, log


def test_media_and_gallery_helpers():
    animations = {
        "clips": [
            {"name": "ab2", "group": "scene", "source": "Video/Pack1/ab2.syb",
             "width": 100, "height": 50, "frames": 10, "fps": 30.0, "duration": 0.333,
             "placements": [{"cmo": "S", "x": 1, "y": 2, "z": 10, "play_once": True,
                             "play_backwards": False, "frame_rate": -1, "occurrences": 1}]},
            {"name": "ab1", "group": "scene", "source": "Video/Pack1/ab1.syb",
             "width": 80, "height": 40, "frames": 20, "fps": 30.0, "duration": 0.667,
             "placements": [{"cmo": "S", "x": 3, "y": 4, "z": 20, "play_once": False,
                             "play_backwards": False, "frame_rate": -1, "occurrences": 2}]},
            {"name": "ab3", "group": "scene", "source": "Video/Pack1/ab3.syb",
             "placements": []},
            {"name": "ab9", "group": "menu", "source": "Video/PackMenu/ab9.syb",
             "placements": [{"cmo": "S", "x": 0, "y": 0, "z": 10, "play_once": True}]},
        ]
    }
    planned = build_media.planned_clips(animations)
    assert [p["name"] for p in planned] == ["ab1", "ab2"], planned
    assert planned[0]["output"] == "clips/ab1.webm" and planned[0]["width"] == 80
    cmd = build_media.ffmpeg_command("ffmpeg.exe", "in.syb", "out.webm")
    assert cmd[0] == "ffmpeg.exe" and cmd[-1] == "out.webm"
    assert "libvpx-vp9" in cmd and "webm" in cmd and "in.syb" in cmd
    with tempfile.TemporaryDirectory() as tmp:
        try:
            build_media.build_media(tmp, tmp, ffmpeg="no-ffmpeg.exe", quiet=True)
            raise AssertionError("missing animations.json accepted")
        except ValueError as e:
            assert "animations.json" in str(e)
        open(os.path.join(tmp, "animations.json"), "w", encoding="utf-8").write(json.dumps(animations))
        try:
            build_media.build_media(tmp, tmp, ffmpeg=os.path.join(tmp, "no-ffmpeg.exe"), quiet=True)
            raise AssertionError("missing ffmpeg accepted")
        except ValueError as e:
            assert "ffmpeg not found" in str(e), e
        with contextlib.redirect_stdout(io.StringIO()):
            assert build_media.main(["build_media.py", "--help"]) == 0
            assert build_media.main([]) == 1
            assert build_media.main(["build_media.py", os.path.join(tmp, "missing"), tmp]) == 1
            assert build_media.main(["build_media.py", tmp, tmp, "--bogus"]) == 1

    if importlib.util.find_spec("PIL") is None:
        print("skip gallery builder test (Pillow not installed)")
        return
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "out")
        os.makedirs(os.path.join(out, "SceneA"))
        os.makedirs(os.path.join(out, "clips"))
        open(os.path.join(out, "SceneA", "sc1.jpg"), "wb").write(JPEG_A)
        open(os.path.join(out, "SceneA", "sc2.jpg"), "wb").write(JPEG_B)
        backgrounds = {
            "scenes": [{"id": "SceneA", "cmo": "SceneA.cmo", "count": 2, "backgrounds": [
                {"name": "sc1", "file": "SceneA/sc1.jpg", "width": 8, "height": 6},
                {"name": "sc2", "file": "SceneA/sc2.jpg", "width": 12, "height": 4}]}]
        }
        anims = {
            "summary": {"total_clips": 2, "scene_clips": 2},
            "clips": [
                {"name": "ab1", "group": "scene", "width": 5, "height": 5, "frames": 10,
                 "fps": 30.0, "duration": 0.333, "backgrounds": ["SceneA/sc1.jpg"],
                 "placements": [{"cmo": "SceneA", "x": 1, "y": 1, "z": 10, "play_once": False,
                                 "play_backwards": False, "frame_rate": -1, "occurrences": 1}]},
                {"name": "ab2", "group": "scene", "width": 4, "height": 3, "frames": 20,
                 "fps": 30.0, "duration": 0.667, "backgrounds": ["SceneA/sc1.jpg"],
                 "placements": [{"cmo": "SceneA", "x": 1, "y": 1, "z": 10, "play_once": True,
                                 "play_backwards": False, "frame_rate": -1, "occurrences": 2}]},
            ],
            "masks": [{"name": "wa1", "backgrounds": ["SceneA/sc1.jpg"],
                       "rows": [[], [[0, 2], [4, 4]], []]}],
        }
        open(os.path.join(out, "backgrounds.json"), "w", encoding="utf-8").write(json.dumps(backgrounds))
        open(os.path.join(out, "animations.json"), "w", encoding="utf-8").write(json.dumps(anims))
        open(os.path.join(out, "clips", "ab1.webm"), "wb").write(b"dummy-webm")
        open(os.path.join(out, "clips", "ab2.webm"), "wb").write(b"dummy-webm")
        path = make_gallery.build_gallery(out)
        assert os.path.isfile(path)
        html = open(path, encoding="utf-8").read()
        assert "const DATA =" in html and "__DATA__" not in html
        assert '"name":"ab1"' in html and '"name":"ab2"' in html and '"wa1"' in html
        assert "Water animation" in html and "function startWater" in html
        assert "createWaterGL" in html and "WATER_FRAG" in html and "waterImages" in html
        assert "clip-state" in html and "PAUSED" in html and "aria-pressed" in html
        assert base64.b64encode(JPEG_A).decode("ascii") in html
        assert os.path.isfile(os.path.join(out, "thumbs", "SceneA", "sc1.jpg"))
        assert os.path.isfile(os.path.join(out, "thumbs", "SceneA", "sc2.jpg"))
        # missing WebM is a clear error
        os.remove(os.path.join(out, "clips", "ab2.webm"))
        try:
            make_gallery.build_gallery(out)
            raise AssertionError("missing clip accepted")
        except ValueError as e:
            assert "build_media.py" in str(e), e
        with contextlib.redirect_stdout(io.StringIO()):
            assert make_gallery.main(["make_gallery.py", "--help"]) == 0
            assert make_gallery.main([]) == 1
            assert make_gallery.main(["make_gallery.py", os.path.join(tmp, "absent")]) == 1


def test_launcher_helpers():
    args, opts = run_syberia.parse_args(
        ["run_syberia.py", "game", "out", "--jobs", "3", "--verify", "--open", "--force", "--ffmpeg", "/x/ffmpeg"])
    assert args == ["game", "out"]
    assert opts == {"ffmpeg": "/x/ffmpeg", "jobs": 3, "verify": True, "force": True, "open": True}
    assert run_syberia.parse_args(["run_syberia.py", "--help"]) == (None, None)
    args, opts = run_syberia.parse_args(["run_syberia.py", "--jobs=2", "--ffmpeg=/y/ffmpeg", "g", "o"])
    assert args == ["g", "o"] and opts["jobs"] == 2 and opts["ffmpeg"] == "/y/ffmpeg" and not opts["verify"]
    for bad in (["run_syberia.py", "only-one"], ["run_syberia.py", "a", "b", "--nope"],
                ["run_syberia.py", "a", "b", "--jobs", "0"], ["run_syberia.py", "a", "b", "--jobs", "x"]):
        try:
            run_syberia.parse_args(bad)
            raise AssertionError("accepted bad args: %r" % (bad,))
        except ValueError:
            pass

    steps = run_syberia.build_steps("game", "out", "/x/ffmpeg", jobs=3, verify=True, force=True)
    assert len(steps) == 4
    cmds = [c for _, c in steps]
    assert all(c[0] == sys.executable and c[1] == "-u" for c in cmds)
    assert cmds[0][2].endswith("extract_syberia.py") and cmds[0][3:] == ["game", "out"]
    assert cmds[1][2].endswith("extract_animations.py") and "--verify" in cmds[1] and "/x/ffmpeg" in cmds[1]
    assert cmds[2][2].endswith("build_media.py") and "--force" in cmds[2] and "--jobs" in cmds[2] and "3" in cmds[2]
    assert cmds[3][2].endswith("make_gallery.py") and cmds[3][3:] == ["out"]
    # minimal invocation: no optional flags added
    plain = [c for _, c in run_syberia.build_steps("game", "out", "/ff")]
    assert plain[0][3:] == ["game", "out"] and plain[3][3:] == ["out"]
    assert "--verify" not in plain[1] and "--jobs" not in plain[2] and "--force" not in plain[2]

    with tempfile.TemporaryDirectory() as tmp:
        with contextlib.redirect_stdout(io.StringIO()):
            assert run_syberia.main(["run_syberia.py", "--help"]) == 0
            assert run_syberia.main(["run_syberia.py"]) == 1
            assert run_syberia.main(["run_syberia.py", os.path.join(tmp, "absent"), os.path.join(tmp, "out")]) == 1
            assert run_syberia.main(["run_syberia.py", tmp, os.path.join(tmp, "out")]) == 1  # not a game folder
            assert run_syberia.main(["run_syberia.py", "a", "b", "--jobs", "x"]) == 1
            assert run_syberia.main(["run_syberia.py", "a", "b", "--bogus"]) == 1


def main():
    test_syj_decoder()
    test_bink_and_msk_decoders()
    test_cmo_parser()
    test_extract()
    test_animation_catalog()
    test_variant_map()
    test_media_and_gallery_helpers()
    test_launcher_helpers()
    print("test_syberia OK")


if __name__ == "__main__":
    main()
