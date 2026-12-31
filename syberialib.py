"""Syberia (2002 PC) format helpers.

- .syj: JFIF/JPEG streams with the first 10 bytes (SOI + APP0/JFIF
  marker/length/identifier) removed.  Restoring those 10 bytes yields the
  original JPEG; no recompression is involved.
- .syb: Bink Video streams (BIK header) used for cutscenes and the pre-rendered
  scene animation clips under Video/Pack1..4.
- .msk: WaterMask files: a 24- or 32-byte header followed by 600 per-scanline
  span records (span count, then pairs of inclusive x start/end columns).
"""
import struct

SYJ_JFIF_PREFIX = b"\xff\xd8\xff\xe0\x00\x10JFIF"
MSK_ROWS = 600
MSK_MAX_X = 1200

_SOF_MARKERS = frozenset((
    0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
    0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
))


def syj_to_jpeg(data):
    """Return the complete JPEG byte stream for a .syj file's bytes.

    Files that already carry a JPEG SOI marker are returned unchanged.
    """
    if data[:2] == b"\xff\xd8":
        return data
    return SYJ_JFIF_PREFIX + data


def read_syj(path):
    """Read a .syj file and return its restored JPEG bytes."""
    with open(path, "rb") as f:
        return syj_to_jpeg(f.read())


def jpeg_size(jpeg):
    """Return (width, height) from a JPEG byte stream using its SOF marker."""
    if len(jpeg) < 4 or jpeg[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG stream (missing SOI)")
    i = 2
    n = len(jpeg)
    while i < n:
        if jpeg[i] != 0xFF:
            raise ValueError("invalid JPEG marker at offset %d" % i)
        while i < n and jpeg[i] == 0xFF:
            i += 1
        if i >= n:
            break
        marker = jpeg[i]
        i += 1
        if marker == 0xD9 or marker == 0xDA:  # EOI or SOS before any SOF
            break
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            continue
        if i + 2 > n:
            raise ValueError("truncated JPEG segment")
        seglen = (jpeg[i] << 8) | jpeg[i + 1]
        if seglen < 2:
            raise ValueError("invalid JPEG segment length")
        if marker in _SOF_MARKERS:
            if i + 7 > n:
                raise ValueError("truncated JPEG SOF segment")
            height = (jpeg[i + 3] << 8) | jpeg[i + 4]
            width = (jpeg[i + 5] << 8) | jpeg[i + 6]
            if width <= 0 or height <= 0:
                raise ValueError("invalid JPEG dimensions %dx%d" % (width, height))
            return width, height
        i += seglen
    raise ValueError("JPEG has no SOF frame header")


def parse_bink_header(data):
    """Parse the fixed header of a Bink 1 (.syb) video stream.

    Returns a dict with signature, version, declared_size, frames,
    largest_frame, frames2, width, height, fps (float), fps_raw, flags and
    has_audio.  The declared size field is 8 bytes less than the file size on
    disk for all Syberia clips; callers should use len(file bytes) for bytes.
    """
    if len(data) < 44 or data[:3] != b"BIK":
        raise ValueError("not a Bink video (missing BIK header)")
    version = chr(data[3])
    (declared_size, frames, largest_frame, frames2, width, height, fps_raw,
     flags, _unknown, audio_flag) = struct.unpack_from("<10I", data, 4)
    if frames <= 0:
        raise ValueError("Bink header has no frames")
    if not (0 < width <= 8192 and 0 < height <= 8192):
        raise ValueError("invalid Bink dimensions %dx%d" % (width, height))
    fps = fps_raw / 1000.0 if fps_raw > 1000 else float(fps_raw)
    if not (0 < fps <= 240):
        raise ValueError("invalid Bink frame rate %r" % fps_raw)
    return {
        "signature": data[:4].decode("ascii", "replace"),
        "version": version,
        "declared_size": declared_size,
        "frames": frames,
        "largest_frame": largest_frame,
        "frames2": frames2,
        "width": width,
        "height": height,
        "fps": fps,
        "fps_raw": fps_raw,
        "flags": flags,
        "has_audio": bool(audio_flag),
    }


def read_bink_header(path):
    """Read the Bink header from a .syb file."""
    with open(path, "rb") as f:
        return parse_bink_header(f.read(44))


def parse_msk(data):
    """Decode a Syberia WaterMask (.msk) file into per-row horizontal spans.

    Layout: 6 little-endian uint32 header values; when bytes 24..27 are
    ``MSK `` a version field follows (32-byte header), otherwise the data
    starts at byte 24.  Then 600 rows follow, each: uint32 span_count,
    uint32 zero, then span_count pairs of inclusive (x0, x1) columns.
    Returns header, has_magic, version, rows, area, span count and bbox.
    """
    if len(data) < 24:
        raise ValueError("MSK file is too short")
    header = list(struct.unpack_from("<6I", data, 0))
    has_magic = data[24:28] == b"MSK "
    version = None
    pos = 24
    if has_magic:
        if len(data) < 32:
            raise ValueError("truncated MSK header")
        version = data[28:32].hex()
        pos = 32
    rows = []
    area = 0
    nspans = 0
    min_x = min_y = None
    max_x = max_y = -1
    for y in range(MSK_ROWS):
        if pos + 8 > len(data):
            raise ValueError("truncated MSK row %d" % y)
        n, _unk = struct.unpack_from("<2I", data, pos)
        pos += 8
        if n > 256:
            raise ValueError("too many MSK spans in row %d (%d)" % (y, n))
        if pos + 8 * n > len(data):
            raise ValueError("truncated MSK spans in row %d" % y)
        spans = []
        prev_end = -1
        for _ in range(n):
            a, b = struct.unpack_from("<2I", data, pos)
            pos += 8
            if a > b or b >= MSK_MAX_X:
                raise ValueError("invalid MSK span (%d,%d) in row %d" % (a, b, y))
            if a <= prev_end:
                raise ValueError("unsorted/overlapping MSK spans in row %d" % y)
            prev_end = b
            spans.append((a, b))
            area += b - a + 1
            nspans += 1
            min_x = a if min_x is None else min(min_x, a)
            max_x = max(max_x, b)
        if spans:
            min_y = y if min_y is None else min_y
            max_y = y
        rows.append(spans)
    if pos != len(data):
        raise ValueError("trailing MSK data (%d bytes)" % (len(data) - pos))
    bbox = [min_x, min_y, max_x, max_y] if min_x is not None else None
    return {
        "header": header,
        "has_magic": has_magic,
        "version": version,
        "rows": rows,
        "area": area,
        "spans": nspans,
        "bbox": bbox,
    }


def read_msk(path):
    """Read and decode a WaterMask (.msk) file."""
    with open(path, "rb") as f:
        return parse_msk(f.read())
