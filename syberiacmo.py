"""Minimal reader for Syberia's Virtools 2.1 CMO scene files.

Only what is needed to read BinkAnimBlock overlay placements is implemented:
the compressed Nemo Fi header/data sections, the object table, and class-45
local-parameter state chunks.  A CMO is a container whose object table is
zlib-compressed after a 64-byte header, followed by a zlib-compressed data
section holding each object's state chunk.

BinkAnimBlock building blocks store their settings as local parameters:
  Bink File                   e.g. "AB10010-2.bik"
  X, Y                        top-left pixel position in the background
  Frame Rate (-1 = movie default)
  Play Once                   0 = loop, 1 = play once
  Play Backwards              0/1
  Z Order (10(far) - 1000(close))
  Volume (0=off  1=full)      optional
  BinkParams                  runtime state (unused sentinel)
"""
import struct
import zlib

CMO_FIELDS = (
    "skip", "ck_version", "file_version", "file_version2", "write_mode",
    "hdr1_pack_size", "data_pack_size", "data_unpack_size", "manager_count",
    "object_count", "max_id", "product_version", "product_build",
    "hdr1_unpack_size",
)

BINK_BLOCK_NAME = "BinkAnimBlock"
PARAM_NAMES = (
    "Bink File", "X", "Y", "Frame Rate (-1 = movie default)", "Play Once",
    "Play Backwards", "Z Order (10(far) - 1000(close))",
    "Volume (0=off  1=full)", "BinkParams",
)


class CmoFile:
    """Parsed CMO container: header, object table and decompressed data."""

    def __init__(self, raw):
        if len(raw) < 64 or raw[:8] != b"Nemo Fi\0":
            raise ValueError("not a Virtools CMO file (missing Nemo Fi header)")
        vals = struct.unpack_from("<14I", raw, 8)
        self.header = dict(zip(CMO_FIELDS, vals))
        h = self.header
        if h["file_version"] < 7:
            raise ValueError("unsupported CMO file version %d" % h["file_version"])
        hdr_pack, hdr_unpack = h["hdr1_pack_size"], h["hdr1_unpack_size"]
        data_pack, data_unpack = h["data_pack_size"], h["data_unpack_size"]
        if hdr_pack <= 0 or 64 + hdr_pack > len(raw):
            raise ValueError("invalid CMO header section size")
        hdr_raw = raw[64:64 + hdr_pack]
        try:
            hdr = zlib.decompress(hdr_raw) if hdr_unpack != hdr_pack else hdr_raw
        except zlib.error as e:
            raise ValueError("CMO header decompression failed: %s" % e)
        if hdr_unpack and len(hdr) != hdr_unpack:
            raise ValueError("CMO header size mismatch")
        data_start = 64 + hdr_pack
        if data_pack < 0 or data_start + data_pack > len(raw):
            raise ValueError("truncated CMO data section")
        data_raw = raw[data_start:data_start + data_pack]
        try:
            data = zlib.decompress(data_raw) if data_unpack != data_pack else data_raw
        except zlib.error as e:
            raise ValueError("CMO data decompression failed: %s" % e)
        if data_unpack and len(data) != data_unpack:
            raise ValueError("CMO data size mismatch")
        self.hdr1_unpack_size = hdr_unpack
        self.data = data
        self.data_base = 64 + hdr_unpack
        self.objects = []
        pos = 0
        for i in range(h["object_count"]):
            if pos + 16 > len(hdr):
                raise ValueError("truncated CMO object table at object %d" % i)
            ck_id, class_id, file_index = struct.unpack_from("<Iii", hdr, pos)
            pos += 12
            n = struct.unpack_from("<i", hdr, pos)[0]
            pos += 4
            if n < 0 or n > 4096 or pos + n > len(hdr):
                raise ValueError("invalid CMO object name at object %d" % i)
            name = hdr[pos:pos + n].split(b"\0", 1)[0].decode("latin1")
            pos += n
            self.objects.append({
                "index": i, "id": ck_id, "class_id": class_id,
                "file_index": file_index, "name": name,
            })

    def object_chunk(self, index):
        """Return the raw state chunk (length prefix + payload) for an object."""
        obj = self.objects[index]
        off = obj["file_index"] - self.data_base
        if off < 0 or off + 4 > len(self.data):
            return b""
        n = struct.unpack_from("<I", self.data, off)[0]
        if n > 16 * 1024 * 1024 or off + 4 + n > len(self.data):
            return b""
        return self.data[off:off + 4 + n]


def read_cmo(path):
    """Read and parse a CMO file."""
    with open(path, "rb") as f:
        return CmoFile(f.read())


def parse_local_param(chunk, name):
    """Decode a class-45 local-parameter state chunk.

    Returns a string for 'Bink File', bytes for 'BinkParams', float for
    'Volume...', and an int for the other numeric parameters.  Returns None if
    the chunk is not a local-parameter value chunk.
    """
    if len(chunk) < 40 or chunk[4:8] != b"\x0a\x2d\x07\x08":
        return None
    payload_len = struct.unpack_from("<I", chunk, 0)[0]
    if payload_len + 4 != len(chunk):
        return None
    valsize = struct.unpack_from("<I", chunk, 32)[0]
    if 36 + valsize > len(chunk):
        return None
    raw = chunk[36:36 + valsize]
    if name == "Bink File":
        return raw.split(b"\0", 1)[0].decode("latin1")
    if name == "BinkParams":
        return raw
    if name.startswith("Volume") and valsize == 4:
        return struct.unpack("<f", raw)[0]
    if valsize == 4:
        return struct.unpack("<i", raw)[0]
    if valsize == 1:
        return raw[0]
    return None


def bink_clip_name(bink_file):
    """Normalize a Bink File value ('AB10010-2.bik' or 'AB10020') to a stem."""
    stem = bink_file[:-4] if bink_file.lower().endswith(".bik") else bink_file
    return stem.lower()


def extract_bink_placements(cmo, cmo_name=""):
    """Return BinkAnimBlock placement dicts found in a parsed CMO.

    Each placement has cmo, object, bink_file, clip (normalized lowercase stem),
    x, y, play_once, play_backwards, frame_rate, z and optional volume.
    """
    out = []
    objects = cmo.objects
    for i, obj in enumerate(objects):
        if obj["class_id"] != 8 or obj["name"] != BINK_BLOCK_NAME:
            continue
        params = {}
        j = i - 1
        while j >= 0 and objects[j]["class_id"] != 8:
            o = objects[j]
            if o["class_id"] == 45 and o["name"] in PARAM_NAMES and o["name"] not in params:
                v = parse_local_param(cmo.object_chunk(j), o["name"])
                if v is not None:
                    params[o["name"]] = v
            j -= 1
        bf = params.get("Bink File")
        if not isinstance(bf, str) or not bf:
            continue
        placement = {
            "cmo": cmo_name,
            "object": i,
            "bink_file": bf,
            "clip": bink_clip_name(bf),
            "x": params.get("X"),
            "y": params.get("Y"),
            "play_once": bool(params.get("Play Once", 0)),
            "play_backwards": bool(params.get("Play Backwards", 0)),
            "frame_rate": params.get("Frame Rate (-1 = movie default)", -1),
            "z": params.get("Z Order (10(far) - 1000(close))", 10),
        }
        if "Volume (0=off  1=full)" in params:
            placement["volume"] = params["Volume (0=off  1=full)"]
        out.append(placement)
    return out
