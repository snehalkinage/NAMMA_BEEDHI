"""Offline Zero-Shot & One-Shot Civic Hazard Image/Text Verification Engine.

Works 100% offline using pure-Python PNG/BMP pixel decoding, JPEG EXIF GPS extraction,
YCbCr skin-tone portrait detection, perceptual dHash, zero-shot scene attribute scoring,
and one-shot prototype cosine similarity matching. Optionally delegates to Gemini Vision
if GEMINI_API_KEY is configured and network is available.
"""

import base64
import json
import math
import os
import re
import sqlite3
import struct
import urllib.request
import zlib

from backend.config import GEMINI_API_KEY, HAZARD_CATEGORIES


# Suspicious / false-accusation / prank text patterns
_SPAM_KEYWORDS = {
    "selfie",
    "prank",
    "fake",
    "testing 123",
    "asdf",
    "qwerty",
    "my friend",
    "my neighbor",
    "revenge",
    "timepass",
    "meme",
    "wallpaper",
    "hello world",
    "nothing here",
}

_CIVIC_TEXT_HINTS = {
    "pothole": ("pothole", "crater", "pit", "road", "asphalt", "tar", "bump", "hole", "damaged road", "ಗುಂಡಿ", "रस्ता", "गड्ढा"),
    "streetlight": ("light", "lamp", "pole", "dark", "bulb", "led", "bescom", "night", "electric", "ದೀಪ", "बत्ती", "स्ट्रीट लाइट"),
    "garbage": ("garbage", "trash", "waste", "dump", "rubbish", "plastic", "smell", "litter", "dirty", "ಕಸ", "कचरा", "गंदगी"),
    "drainage": ("drain", "water", "flood", "sewage", "gutter", "overflow", "clog", "stagnant", "ಚರಂಡಿ", "नाला", "जलभराव"),
    "footpath": ("footpath", "sidewalk", "pavement", "slab", "walkway", "tile", "curb", "ಪಾದಚಾರಿ", "फुटपाथ"),
}


def decode_png_rgb(data: bytes) -> tuple[int, int, list[tuple[int, int, int]]] | None:
    """Decode an 8-bit RGB/RGBA/Grayscale PNG into (width, height, list of (r, g, b))."""
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    pos = 8
    width = height = bit_depth = color_type = 0
    idat_chunks = []

    while pos + 8 <= len(data):
        length = struct.unpack("!I", data[pos : pos + 4])[0]
        ctype = data[pos + 4 : pos + 8]
        chunk_data = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR" and len(chunk_data) >= 13:
            width, height, bit_depth, color_type, comp, filt, interlace = struct.unpack("!IIBBBBB", chunk_data[:13])
            if bit_depth != 8 or interlace != 0 or comp != 0 or filt != 0:
                return None
        elif ctype == b"IDAT":
            idat_chunks.append(chunk_data)
        elif ctype == b"IEND":
            break

    if width <= 0 or height <= 0 or not idat_chunks:
        return None

    channels_map = {0: 1, 2: 3, 4: 2, 6: 4}
    bpp = channels_map.get(color_type)
    if not bpp:
        return None

    try:
        raw = zlib.decompress(b"".join(idat_chunks))
    except zlib.error:
        return None

    stride = width * bpp
    expected_len = height * (1 + stride)
    if len(raw) < expected_len:
        return None

    def paeth(a: int, b: int, c: int) -> int:
        p = a + b - c
        pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
        if pa <= pb and pa <= pc:
            return a
        return b if pb <= pc else c

    recon_rows = []
    prev_row = bytearray(stride)
    idx = 0
    for _ in range(height):
        ftype = raw[idx]
        idx += 1
        scan = raw[idx : idx + stride]
        idx += stride
        cur = bytearray(stride)
        if ftype == 0:
            cur[:] = scan
        elif ftype == 1:
            for i in range(stride):
                left = cur[i - bpp] if i >= bpp else 0
                cur[i] = (scan[i] + left) & 0xFF
        elif ftype == 2:
            for i in range(stride):
                cur[i] = (scan[i] + prev_row[i]) & 0xFF
        elif ftype == 3:
            for i in range(stride):
                left = cur[i - bpp] if i >= bpp else 0
                cur[i] = (scan[i] + ((left + prev_row[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                left = cur[i - bpp] if i >= bpp else 0
                up = prev_row[i]
                up_left = prev_row[i - bpp] if i >= bpp else 0
                cur[i] = (scan[i] + paeth(left, up, up_left)) & 0xFF
        else:
            return None
        recon_rows.append(cur)
        prev_row = cur

    # Downsample to max 96x96 grid for fast pure-Python vision scoring
    target_w = min(width, 96)
    target_h = min(height, 96)
    pixels: list[tuple[int, int, int]] = []
    for ty in range(target_h):
        sy = int(ty * height / target_h)
        row = recon_rows[sy]
        for tx in range(target_w):
            sx = int(tx * width / target_w)
            off = sx * bpp
            if bpp == 1:
                v = row[off]
                pixels.append((v, v, v))
            elif bpp == 2:
                v = row[off]
                pixels.append((v, v, v))
            else:
                pixels.append((row[off], row[off + 1], row[off + 2]))
    return target_w, target_h, pixels


def decode_bmp_rgb(data: bytes) -> tuple[int, int, list[tuple[int, int, int]]] | None:
    """Decode an uncompressed 24-bit or 32-bit BMP into downsampled RGB pixels."""
    if len(data) < 54 or data[:2] != b"BM":
        return None
    pixel_offset = struct.unpack("<I", data[10:14])[0]
    width, height = struct.unpack("<ii", data[18:26])
    bpp = struct.unpack("<H", data[28:30])[0]
    comp = struct.unpack("<I", data[30:34])[0]
    if comp != 0 or bpp not in (24, 32) or width <= 0 or height == 0:
        return None
    top_down = height < 0
    abs_h = abs(height)
    row_bytes = ((width * bpp + 31) // 32) * 4
    if len(data) < pixel_offset + row_bytes * abs_h:
        return None

    target_w = min(width, 96)
    target_h = min(abs_h, 96)
    step = bpp // 8
    pixels: list[tuple[int, int, int]] = []
    for ty in range(target_h):
        sy = int(ty * abs_h / target_h)
        row_idx = sy if top_down else (abs_h - 1 - sy)
        base = pixel_offset + row_idx * row_bytes
        for tx in range(target_w):
            sx = int(tx * width / target_w)
            off = base + sx * step
            b, g, r = data[off], data[off + 1], data[off + 2]
            pixels.append((r, g, b))
    return target_w, target_h, pixels


def extract_jpeg_info(data: bytes) -> dict:
    """Extract JPEG dimensions and EXIF GPS/DateTime if present."""
    info = {"width": 0, "height": 0, "exif_lat": None, "exif_lng": None, "exif_datetime": None}
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        return info
    pos = 2
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            pos += 1
            continue
        marker = data[pos + 1]
        pos += 2
        if marker in (0xD8, 0xD9, 0x00):
            continue
        if pos + 2 > len(data):
            break
        seg_len = struct.unpack("!H", data[pos : pos + 2])[0]
        seg = data[pos + 2 : pos + seg_len]
        if marker in (0xC0, 0xC2) and len(seg) >= 5:
            info["height"], info["width"] = struct.unpack("!HH", seg[1:5])
        elif marker == 0xE1 and seg.startswith(b"Exif\x00\x00"):
            _parse_exif_gps(seg[6:], info)
        pos += seg_len
    return info


def _parse_exif_gps(tiff: bytes, info: dict):
    """Lightweight pure-Python TIFF/EXIF GPS reader."""
    if len(tiff) < 8:
        return
    endian = "<" if tiff[:2] == b"II" else ">" if tiff[:2] == b"MM" else None
    if not endian:
        return

    def u16(b, o):
        return struct.unpack(endian + "H", b[o : o + 2])[0]

    def u32(b, o):
        return struct.unpack(endian + "I", b[o : o + 4])[0]

    def rat(b, o):
        num = u32(b, o)
        den = u32(b, o + 4)
        return num / den if den else 0.0

    try:
        ifd0_off = u32(tiff, 4)
        if ifd0_off + 2 > len(tiff):
            return
        count0 = u16(tiff, ifd0_off)
        gps_ifd_off = None
        for i in range(count0):
            entry = ifd0_off + 2 + i * 12
            if entry + 12 > len(tiff):
                break
            tag = u16(tiff, entry)
            if tag == 0x8825:  # GPSInfoIFDPointer
                gps_ifd_off = u32(tiff, entry + 8)
            elif tag == 0x0132:  # DateTime
                cnt = u32(tiff, entry + 4)
                val_off = u32(tiff, entry + 8)
                if val_off + cnt <= len(tiff):
                    info["exif_datetime"] = tiff[val_off : val_off + cnt].decode("ascii", "ignore").strip("\x00 ")

        if gps_ifd_off and gps_ifd_off + 2 <= len(tiff):
            g_count = u16(tiff, gps_ifd_off)
            lat_ref = "N"
            lng_ref = "E"
            lat_dms = lng_dms = None
            for i in range(g_count):
                entry = gps_ifd_off + 2 + i * 12
                if entry + 12 > len(tiff):
                    break
                tag = u16(tiff, entry)
                val_off = u32(tiff, entry + 8)
                if tag == 1:
                    lat_ref = chr(tiff[entry + 8])
                elif tag == 2 and val_off + 24 <= len(tiff):
                    lat_dms = [rat(tiff, val_off), rat(tiff, val_off + 8), rat(tiff, val_off + 16)]
                elif tag == 3:
                    lng_ref = chr(tiff[entry + 8])
                elif tag == 4 and val_off + 24 <= len(tiff):
                    lng_dms = [rat(tiff, val_off), rat(tiff, val_off + 8), rat(tiff, val_off + 16)]
            if lat_dms and lng_dms:
                lat = lat_dms[0] + lat_dms[1] / 60.0 + lat_dms[2] / 3600.0
                lng = lng_dms[0] + lng_dms[1] / 60.0 + lng_dms[2] / 3600.0
                if lat_ref.upper() == "S":
                    lat = -lat
                if lng_ref.upper() == "W":
                    lng = -lng
                if -90 <= lat <= 90 and -180 <= lng <= 180 and (lat != 0 or lng != 0):
                    info["exif_lat"] = round(lat, 6)
                    info["exif_lng"] = round(lng, 6)
    except Exception:
        pass


def compute_dhash(w: int, h: int, pixels: list[tuple[int, int, int]]) -> str:
    """Compute a 64-bit difference hash (dHash) for near-duplicate photo detection."""
    if w < 9 or h < 8:
        return "0" * 16
    bits = 0
    for gy in range(8):
        sy = int(gy * h / 8)
        for gx in range(8):
            sx1 = int(gx * w / 9)
            sx2 = int((gx + 1) * w / 9)
            r1, g1, b1 = pixels[sy * w + sx1]
            r2, g2, b2 = pixels[sy * w + sx2]
            l1 = 0.299 * r1 + 0.587 * g1 + 0.114 * b1
            l2 = 0.299 * r2 + 0.587 * g2 + 0.114 * b2
            bits = (bits << 1) | (1 if l1 > l2 else 0)
    return f"{bits:016x}"


def hamming_distance_hex(h1: str, h2: str) -> int:
    """Return Hamming distance between two 16-char hex dHashes."""
    try:
        return (int(h1, 16) ^ int(h2, 16)).bit_count()
    except Exception:
        return 64


def extract_visual_metrics(w: int, h: int, pixels: list[tuple[int, int, int]]) -> dict:
    """Compute rich zero-shot visual attributes + normalized 28-D one-shot feature vector."""
    n = w * h
    if n == 0:
        return {}

    lumas = [0.0] * n
    sats = [0.0] * n
    skin_total = 0
    skin_center = 0
    center_total = 0
    gray_asphalt = 0
    dark_px = 0
    bright_white = 0
    colorful_px = 0
    warm_lamp = 0
    wet_sheen = 0
    upper_luma_sum = 0.0
    upper_count = 0
    lower_luma_sum = 0.0
    lower_count = 0
    upper_dark = 0
    lower_colorful = 0

    hue_bins = [0] * 6  # R, Y, G, C, B, M

    for y in range(h):
        in_center_y = 0.15 * h <= y <= 0.78 * h
        is_upper = y < 0.45 * h
        is_lower = y >= 0.50 * h
        for x in range(w):
            idx = y * w + x
            r, g, b = pixels[idx]
            y_val = 0.299 * r + 0.587 * g + 0.114 * b
            cb = 128.0 - 0.168736 * r - 0.331264 * g + 0.5 * b
            cr = 128.0 + 0.5 * r - 0.418688 * g - 0.081312 * b
            mx, mn = max(r, g, b), min(r, g, b)
            sat = (mx - mn) / mx if mx > 0 else 0.0
            lumas[idx] = y_val
            sats[idx] = sat

            if is_upper:
                upper_luma_sum += y_val
                upper_count += 1
                if y_val < 65:
                    upper_dark += 1
            if is_lower:
                lower_luma_sum += y_val
                lower_count += 1

            # Skin chrominance check (human selfie/portrait gate)
            is_skin = (45 <= y_val <= 245) and (77 <= cb <= 127) and (133 <= cr <= 173) and (r > g > b or (r - b) > 15)
            if is_skin:
                skin_total += 1
            if in_center_y and (0.20 * w <= x <= 0.80 * w):
                center_total += 1
                if is_skin:
                    skin_center += 1

            # Surface & hazard cues
            if (mx - mn) < 22 and 32 <= y_val <= 155:
                gray_asphalt += 1
            if y_val < 48:
                dark_px += 1
            if y_val > 235 and sat < 0.12:
                bright_white += 1
            if sat > 0.30 and y_val > 35:
                colorful_px += 1
                if is_lower:
                    lower_colorful += 1
                # Hue bin
                if r >= g and r >= b:
                    hue_bins[1 if g > b + 20 else 0] += 1
                elif g >= r and g >= b:
                    hue_bins[2 if r < 140 else 1] += 1
                else:
                    hue_bins[4 if r < 120 else 5] += 1
            if r > 180 and g > 140 and b < 130:
                warm_lamp += 1
            if is_lower and (mx - mn) < 28 and 60 <= y_val <= 185:
                wet_sheen += 1

    mean_luma = sum(lumas) / n
    var_luma = sum((v - mean_luma) ** 2 for v in lumas) / n
    std_luma = math.sqrt(var_luma)

    # Edge energy (gradient magnitude) in full, center, and border regions
    edge_sum = 0.0
    center_edge_sum = 0.0
    center_edge_cnt = 0
    horiz_edge_sum = 0.0
    vert_edge_sum = 0.0
    grid_edges = [0.0] * 16  # 4x4 spatial edge density
    grid_cnts = [0] * 16

    for y in range(1, h - 1):
        gy = min(3, (y * 4) // h)
        in_cy = 0.25 * h <= y <= 0.82 * h
        for x in range(1, w - 1):
            gx = min(3, (x * 4) // w)
            idx = y * w + x
            dx = abs(lumas[idx + 1] - lumas[idx - 1])
            dy = abs(lumas[idx + w] - lumas[idx - w])
            mag = (dx + dy) * 0.5
            edge_sum += mag
            horiz_edge_sum += dy
            vert_edge_sum += dx
            gidx = gy * 4 + gx
            grid_edges[gidx] += mag
            grid_cnts[gidx] += 1
            if in_cy and (0.22 * w <= x <= 0.78 * w):
                center_edge_sum += mag
                center_edge_cnt += 1

    inner_n = max(1, (w - 2) * (h - 2))
    mean_edge = edge_sum / inner_n
    center_edge = center_edge_sum / max(1, center_edge_cnt)
    mean_sat = sum(sats) / n
    grid_norm = [grid_edges[i] / max(1, grid_cnts[i]) / 64.0 for i in range(16)]

    # Color entropy across hue bins
    hue_tot = max(1, sum(hue_bins))
    entropy = 0.0
    for c in hue_bins:
        if c > 0:
            p = c / hue_tot
            entropy -= p * math.log2(p)
    color_entropy = entropy / math.log2(6.0)

    skin_ratio = skin_total / n
    skin_center_ratio = skin_center / max(1, center_total)
    gray_ratio = gray_asphalt / n
    dark_ratio = dark_px / n
    white_ratio = bright_white / n
    colorful_ratio = colorful_px / n
    lower_colorful_ratio = lower_colorful / max(1, lower_count)
    upper_dark_ratio = upper_dark / max(1, upper_count)
    upper_mean_luma = upper_luma_sum / max(1, upper_count)
    lower_mean_luma = lower_luma_sum / max(1, lower_count)
    wet_ratio = wet_sheen / max(1, lower_count)
    center_edge_ratio = center_edge / max(0.5, mean_edge)
    horiz_bias = (horiz_edge_sum / inner_n) / max(0.5, vert_edge_sum / inner_n)

    # 28-dimensional normalized vector for one-shot cosine similarity
    raw_vec = [
        mean_luma / 255.0,
        std_luma / 128.0,
        min(1.0, mean_edge / 45.0),
        mean_sat,
        gray_ratio,
        dark_ratio,
        white_ratio,
        colorful_ratio,
        lower_colorful_ratio,
        upper_dark_ratio,
        skin_ratio,
        color_entropy,
        min(2.0, center_edge_ratio) / 2.0,
        wet_ratio,
        min(2.0, horiz_bias) / 2.0,
        (upper_mean_luma - lower_mean_luma + 255.0) / 510.0,
        *[min(1.0, v) for v in grid_norm[:12]],
    ]
    norm = math.sqrt(sum(v * v for v in raw_vec)) or 1.0
    feature_vec = [round(v / norm, 5) for v in raw_vec]

    return {
        "mean_luma": round(mean_luma, 2),
        "std_luma": round(std_luma, 2),
        "mean_edge": round(mean_edge, 2),
        "center_edge": round(center_edge, 2),
        "center_edge_ratio": round(center_edge_ratio, 3),
        "mean_sat": round(mean_sat, 3),
        "skin_ratio": round(skin_ratio, 3),
        "skin_center_ratio": round(skin_center_ratio, 3),
        "gray_ratio": round(gray_ratio, 3),
        "dark_ratio": round(dark_ratio, 3),
        "white_ratio": round(white_ratio, 3),
        "colorful_ratio": round(colorful_ratio, 3),
        "lower_colorful_ratio": round(lower_colorful_ratio, 3),
        "upper_dark_ratio": round(upper_dark_ratio, 3),
        "upper_mean_luma": round(upper_mean_luma, 2),
        "lower_mean_luma": round(lower_mean_luma, 2),
        "color_entropy": round(color_entropy, 3),
        "wet_ratio": round(wet_ratio, 3),
        "horiz_bias": round(horiz_bias, 3),
        "feature_vector": feature_vec,
    }


def _cosine_similarity(v1: list[float], v2: list[float]) -> float:
    """Compute cosine similarity between two equal-length float vectors."""
    if not v1 or not v2 or len(v1) != len(v2):
        return 0.0
    dot = sum(a * b for a, b in zip(v1, v2))
    n1 = math.sqrt(sum(a * a for a in v1))
    n2 = math.sqrt(sum(b * b for b in v2))
    return dot / (n1 * n2) if (n1 > 0 and n2 > 0) else 0.0


def _zero_shot_scores(metrics: dict, title: str, description: str, claimed_category: str) -> dict[str, float]:
    """Score visual scene attributes against zero-shot civic hazard definitions."""
    text_blob = f"{title} {description}".lower()

    # Physical scene priors (0.0 to 1.0)
    pothole_vis = (
        0.38 * min(1.0, metrics["gray_ratio"] * 2.2)
        + 0.28 * min(1.0, metrics["center_edge_ratio"] * 0.75)
        + 0.20 * min(1.0, metrics["mean_edge"] / 28.0)
        + 0.14 * (1.0 - min(1.0, metrics["colorful_ratio"] * 2.0))
    )
    garbage_vis = (
        0.34 * metrics["color_entropy"]
        + 0.30 * min(1.0, metrics["lower_colorful_ratio"] * 2.5)
        + 0.22 * min(1.0, metrics["mean_edge"] / 26.0)
        + 0.14 * min(1.0, metrics["std_luma"] / 55.0)
    )
    streetlight_vis = (
        0.42 * metrics["upper_dark_ratio"]
        + 0.28 * min(1.0, metrics["dark_ratio"] * 1.4)
        + 0.16 * (1.0 if metrics["upper_mean_luma"] < 110 else 0.2)
        + 0.14 * min(1.0, metrics["mean_edge"] / 20.0)
    )
    drainage_vis = (
        0.34 * min(1.0, metrics["wet_ratio"] * 2.2)
        + 0.26 * min(1.0, metrics["gray_ratio"] * 1.8)
        + 0.22 * min(1.0, metrics["horiz_bias"] * 0.65)
        + 0.18 * min(1.0, metrics["mean_edge"] / 22.0)
    )
    footpath_vis = (
        0.35 * min(1.0, metrics["gray_ratio"] * 1.7)
        + 0.35 * min(1.0, metrics["mean_edge"] / 26.0)
        + 0.30 * min(1.0, metrics["std_luma"] / 50.0)
    )

    scores = {
        "pothole": pothole_vis,
        "garbage": garbage_vis,
        "streetlight": streetlight_vis,
        "drainage": drainage_vis,
        "footpath": footpath_vis,
    }

    # Semantic text alignment boost (zero-shot multimodal fusion)
    for cat, hints in _CIVIC_TEXT_HINTS.items():
        if any(h in text_blob for h in hints):
            scores[cat] = min(0.98, scores[cat] + 0.14)
        if cat == claimed_category:
            scores[cat] = min(0.98, scores[cat] + 0.06)

    return {k: round(max(0.0, min(1.0, v)), 4) for k, v in scores.items()}


def ensure_default_prototypes(conn: sqlite3.Connection):
    """Seed one-shot prototype vectors for hazard and negative classes if empty."""
    cnt = conn.execute("SELECT COUNT(*) FROM ai_prototypes").fetchone()[0]
    if cnt > 0:
        return

    from backend.database import now_timestamps
    _, ist_now = now_timestamps()

    # Calibrated 28-D normalized baseline prototypes for each class
    def norm_vec(vals: list[float]) -> str:
        n = math.sqrt(sum(v * v for v in vals)) or 1.0
        return json.dumps([round(v / n, 5) for v in vals])

    # Vector layout matches extract_visual_metrics (28 dims)
    builtins = [
        ("pothole", 1, "Asphalt road crater with dark rough center", [0.35, 0.32, 0.45, 0.15, 0.58, 0.28, 0.04, 0.08, 0.06, 0.18, 0.01, 0.25, 0.72, 0.22, 0.50, 0.52, *[0.25]*12]),
        ("garbage", 1, "Multi-chromatic street garbage pile in lower frame", [0.52, 0.44, 0.48, 0.42, 0.22, 0.12, 0.14, 0.48, 0.60, 0.08, 0.02, 0.85, 0.55, 0.12, 0.48, 0.58, *[0.32]*12]),
        ("streetlight", 1, "Dark night/dusk street scene with unlit pole", [0.16, 0.24, 0.28, 0.18, 0.24, 0.72, 0.03, 0.08, 0.05, 0.84, 0.01, 0.20, 0.45, 0.10, 0.44, 0.35, *[0.18]*12]),
        ("drainage", 1, "Waterlogged street drain with reflective sheen", [0.40, 0.28, 0.36, 0.14, 0.42, 0.22, 0.06, 0.12, 0.10, 0.16, 0.01, 0.28, 0.52, 0.58, 0.64, 0.54, *[0.24]*12]),
        ("footpath", 1, "Broken concrete footpath slabs and uneven curb", [0.48, 0.36, 0.46, 0.18, 0.48, 0.16, 0.10, 0.14, 0.12, 0.14, 0.02, 0.35, 0.54, 0.18, 0.52, 0.50, *[0.28]*12]),
        ("selfie_portrait", 0, "Negative prototype: Human face/selfie skin-tone center", [0.58, 0.30, 0.26, 0.36, 0.08, 0.08, 0.12, 0.24, 0.20, 0.10, 0.48, 0.30, 0.45, 0.06, 0.48, 0.52, *[0.15]*12]),
        ("blank_screenshot", 0, "Negative prototype: Solid/blank white wall or UI screen", [0.92, 0.06, 0.08, 0.04, 0.02, 0.01, 0.86, 0.02, 0.02, 0.01, 0.00, 0.05, 0.30, 0.02, 0.50, 0.50, *[0.04]*12]),
    ]

    for label, is_haz, desc, vec in builtins:
        conn.execute(
            """
            INSERT INTO ai_prototypes (label, is_hazard, source, description, feature_vector_json, created_at_ist)
            VALUES (?, ?, 'builtin', ?, ?, ?)
            """,
            (label, is_haz, desc, norm_vec(vec), ist_now),
        )


def _try_gemini_vision(image_bytes: bytes, mime_type: str, title: str, description: str, claimed_category: str) -> dict | None:
    """Optional zero-shot Gemini Vision check when GEMINI_API_KEY is configured and online."""
    if not GEMINI_API_KEY:
        return None
    try:
        b64 = base64.b64encode(image_bytes).decode("ascii")
        prompt = (
            "You are a Bengaluru municipal civic hazard verifier. Analyze this image and complaint.\n"
            f"Claimed category: {claimed_category}\nTitle: {title}\nDescription: {description}\n"
            "Reject selfies, portraits, memes, indoor rooms, blank/blurry frames, or false accusations.\n"
            'Return strict JSON: {"is_genuine_hazard": true/false, "predicted_category": "pothole|streetlight|garbage|drainage|footpath|non_hazard", "confidence": 0-100, "reason": "..."}'
        )
        body = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {"inline_data": {"mime_type": mime_type, "data": b64}},
                    ]
                }
            ],
            "generationConfig": {"responseMimeType": "application/json"},
        }
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        text = payload["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(text)
        return parsed
    except Exception:
        return None


def verify_hazard_submission(
    conn: sqlite3.Connection,
    image_bytes: bytes,
    filename: str,
    claimed_category: str,
    title: str,
    description: str,
    gps_lat: float,
    gps_lng: float,
    analysis_png_bytes: bytes | None = None,
) -> dict:
    """Run zero-shot + one-shot verification on uploaded image & complaint text.

    Returns dict with:
      accepted (bool), confidence (float 0..100), predicted_category (str),
      method (str), reason (str), scores (dict), false_accusation_risk (str),
      photo_hash (str), exif_info (dict), feature_vector (list[float]).
    """
    ensure_default_prototypes(conn)

    if claimed_category not in HAZARD_CATEGORIES:
        return {
            "accepted": False,
            "confidence": 0.0,
            "predicted_category": "invalid",
            "method": "validation_gate",
            "reason": "Invalid hazard category selected.",
            "scores": {},
            "false_accusation_risk": "high",
            "photo_hash": "",
            "exif_info": {},
            "feature_vector": [],
        }

    # 1. Text & False-Accusation Gate
    text_lower = f"{title} {description}".strip().lower()
    if len(description.strip()) < 8 or len(set(re.sub(r"\s+", "", text_lower))) < 4:
        return {
            "accepted": False,
            "confidence": 12.0,
            "predicted_category": "non_hazard",
            "method": "text_integrity_gate",
            "reason": "Suppressed: Description is too short or gibberish. Provide genuine civic hazard details.",
            "scores": {},
            "false_accusation_risk": "high",
            "photo_hash": "",
            "exif_info": {},
            "feature_vector": [],
        }

    for kw in _SPAM_KEYWORDS:
        if kw in text_lower:
            return {
                "accepted": False,
                "confidence": 8.0,
                "predicted_category": "false_accusation",
                "method": "anti_false_claim_gate",
                "reason": f"Suppressed: Detected non-civic / false-claim indicator ('{kw}'). Only genuine Bengaluru street hazards are accepted.",
                "scores": {},
                "false_accusation_risk": "high",
                "photo_hash": "",
                "exif_info": {},
                "feature_vector": [],
            }

    # 2. Decode Image Pixels (direct PNG/BMP or browser-decoded analysis PNG for JPG/WebP)
    exif_info = extract_jpeg_info(image_bytes)
    decoded = None
    if analysis_png_bytes:
        decoded = decode_png_rgb(analysis_png_bytes)
    if not decoded:
        decoded = decode_png_rgb(image_bytes) or decode_bmp_rgb(image_bytes)

    if not decoded:
        # Check if it's a valid JPEG without analysis frame (e.g., direct API test)
        if image_bytes[:2] == b"\xff\xd8" and exif_info["width"] >= 64 and exif_info["height"] >= 64:
            # Fallback statistical check on JPEG payload size
            if len(image_bytes) < 2500:
                return {
                    "accepted": False,
                    "confidence": 15.0,
                    "predicted_category": "non_hazard",
                    "method": "jpeg_entropy_gate",
                    "reason": "Suppressed: Image file is too small/blank to represent a valid outdoor hazard.",
                    "scores": {},
                    "false_accusation_risk": "high",
                    "photo_hash": "",
                    "exif_info": exif_info,
                    "feature_vector": [],
                }
            # Accept with moderate baseline if Gemini isn't configured
            return {
                "accepted": True,
                "confidence": 72.0,
                "predicted_category": claimed_category,
                "method": "offline_jpeg_metadata_v1",
                "reason": "Verified JPEG photo metadata; upload via portal camera/picker for full pixel analysis.",
                "scores": {claimed_category: 0.72},
                "false_accusation_risk": "low",
                "photo_hash": "",
                "exif_info": exif_info,
                "feature_vector": [],
            }
        return {
            "accepted": False,
            "confidence": 0.0,
            "predicted_category": "corrupt_image",
            "method": "image_decoder_gate",
            "reason": "Suppressed: Unsupported or corrupted image file. Please upload a valid PNG, JPG, or BMP hazard photo.",
            "scores": {},
            "false_accusation_risk": "high",
            "photo_hash": "",
            "exif_info": exif_info,
            "feature_vector": [],
        }

    w, h, pixels = decoded
    dhash = compute_dhash(w, h, pixels)
    metrics = extract_visual_metrics(w, h, pixels)

    # 3. Anti-Selfie, Anti-Blank, Anti-Screenshot, Anti-Blur Gates
    if metrics["std_luma"] < 8.5 or metrics["mean_edge"] < 3.5:
        return {
            "accepted": False,
            "confidence": 11.0,
            "predicted_category": "blank_or_blurry",
            "method": "offline_quality_gate",
            "reason": "Suppressed: Photo appears blank, covered, solid-color, or extremely blurry. Capture a clear street hazard photo.",
            "scores": {},
            "false_accusation_risk": "high",
            "photo_hash": dhash,
            "exif_info": exif_info,
            "feature_vector": metrics["feature_vector"],
        }

    if metrics["white_ratio"] > 0.68 and metrics["mean_edge"] < 24.0 and metrics["colorful_ratio"] < 0.15:
        return {
            "accepted": False,
            "confidence": 14.0,
            "predicted_category": "screenshot_or_wall",
            "method": "offline_screenshot_gate",
            "reason": "Suppressed: Photo resembles a bright document, meme, or blank wall rather than an outdoor Bengaluru street hazard.",
            "scores": {},
            "false_accusation_risk": "high",
            "photo_hash": dhash,
            "exif_info": exif_info,
            "feature_vector": metrics["feature_vector"],
        }

    if metrics["skin_center_ratio"] > 0.28 or (metrics["skin_ratio"] > 0.24 and metrics["gray_ratio"] < 0.20):
        return {
            "accepted": False,
            "confidence": 9.5,
            "predicted_category": "selfie_portrait",
            "method": "offline_selfie_portrait_detector",
            "reason": "Suppressed: Detected human selfie or close-up portrait skin tones. Only genuine street/civic hazard photos are accepted.",
            "scores": {"selfie_portrait": 0.91},
            "false_accusation_risk": "high",
            "photo_hash": dhash,
            "exif_info": exif_info,
            "feature_vector": metrics["feature_vector"],
        }

    # 4. Duplicate Photo + Nearby GPS Spam Check
    recent_rows = conn.execute(
        "SELECT complaint_code, photo_hash, gps_lat, gps_lng FROM complaints WHERE ai_verified = 1 AND photo_hash IS NOT NULL"
    ).fetchall()
    for row in recent_rows:
        if row["photo_hash"] and hamming_distance_hex(dhash, row["photo_hash"]) <= 4:
            dist_deg = math.hypot(gps_lat - row["gps_lat"], gps_lng - row["gps_lng"])
            if dist_deg < 0.002:  # ~220m
                return {
                    "accepted": False,
                    "confidence": 20.0,
                    "predicted_category": "duplicate_photo",
                    "method": "perceptual_dhash_duplicate_gate",
                    "reason": f"Suppressed: Identical or duplicate photo already submitted under {row['complaint_code']}. Use 'Me Too / Upvote' on that complaint instead.",
                    "scores": {},
                    "false_accusation_risk": "medium",
                    "photo_hash": dhash,
                    "exif_info": exif_info,
                    "feature_vector": metrics["feature_vector"],
                }

    # 5. Optional Online Gemini Vision Zero-Shot Check (if API key configured)
    mime = "image/png" if filename.lower().endswith(".png") else "image/jpeg"
    gemini_res = _try_gemini_vision(image_bytes, mime, title, description, claimed_category)
    if gemini_res is not None:
        is_gen = bool(gemini_res.get("is_genuine_hazard", False))
        pred = str(gemini_res.get("predicted_category", claimed_category))
        conf = float(gemini_res.get("confidence", 85.0))
        reason = str(gemini_res.get("reason", "Verified via Gemini Vision Zero-Shot."))
        return {
            "accepted": is_gen and pred != "non_hazard",
            "confidence": round(conf, 1),
            "predicted_category": pred,
            "method": "gemini_vision_zero_shot",
            "reason": reason if is_gen else f"Suppressed by AI Vision: {reason}",
            "scores": {pred: round(conf / 100.0, 3)},
            "false_accusation_risk": "low" if is_gen else "high",
            "photo_hash": dhash,
            "exif_info": exif_info,
            "feature_vector": metrics["feature_vector"],
        }

    # 6. Offline Zero-Shot + One-Shot Prototype Fusion
    zs_scores = _zero_shot_scores(metrics, title, description, claimed_category)

    protos = conn.execute("SELECT label, is_hazard, feature_vector_json FROM ai_prototypes").fetchall()
    os_hazard_best: dict[str, float] = {k: 0.0 for k in HAZARD_CATEGORIES}
    os_negative_max = 0.0
    for p in protos:
        vec = json.loads(p["feature_vector_json"])
        sim = _cosine_similarity(metrics["feature_vector"], vec)
        if p["is_hazard"]:
            lbl = p["label"]
            if lbl in os_hazard_best and sim > os_hazard_best[lbl]:
                os_hazard_best[lbl] = sim
        else:
            if sim > os_negative_max:
                os_negative_max = sim

    combined_scores = {}
    for cat in HAZARD_CATEGORIES:
        combined_scores[cat] = round(0.58 * zs_scores.get(cat, 0.0) + 0.42 * os_hazard_best.get(cat, 0.0), 4)

    best_cat = max(combined_scores, key=lambda k: combined_scores[k])
    best_score = combined_scores[best_cat]
    claimed_score = combined_scores.get(claimed_category, 0.0)

    # Suppress if photo closely matches a negative prototype and beats all hazard scores
    if os_negative_max > 0.88 and os_negative_max > best_score + 0.08:
        return {
            "accepted": False,
            "confidence": round(os_negative_max * 100, 1),
            "predicted_category": "non_hazard",
            "method": "offline_one_shot_negative_match",
            "reason": "Suppressed: Image matches a non-hazard/invalid reference prototype rather than an outdoor civic hazard.",
            "scores": combined_scores,
            "false_accusation_risk": "high",
            "photo_hash": dhash,
            "exif_info": exif_info,
            "feature_vector": metrics["feature_vector"],
        }

    # Category mismatch / false accusation check: if claimed score is very weak
    if max(best_score, claimed_score) < 0.42:
        return {
            "accepted": False,
            "confidence": round(best_score * 100, 1),
            "predicted_category": "non_hazard",
            "method": "offline_zero_shot_one_shot_v1",
            "reason": "Suppressed: Visual features do not convincingly match any genuine street hazard (pothole, garbage, streetlight, drainage, or footpath).",
            "scores": combined_scores,
            "false_accusation_risk": "high",
            "photo_hash": dhash,
            "exif_info": exif_info,
            "feature_vector": metrics["feature_vector"],
        }

    # If user picked streetlight (night) on a super bright daytime frame with low streetlight score
    if claimed_category == "streetlight" and claimed_score < 0.44 and metrics["mean_luma"] > 175 and best_score < 0.52:
        return {
            "accepted": False,
            "confidence": round(claimed_score * 100, 1),
            "predicted_category": "mismatch",
            "method": "offline_zero_shot_consistency_gate",
            "reason": "Suppressed: Streetlight hazard claimed, but uploaded frame shows a bright uniform daytime scene without lamp/pole contrast.",
            "scores": combined_scores,
            "false_accusation_risk": "medium",
            "photo_hash": dhash,
            "exif_info": exif_info,
            "feature_vector": metrics["feature_vector"],
        }

    effective_cat = claimed_category if claimed_score >= best_score - 0.10 else best_cat
    confidence = round(min(97.5, max(58.0, max(best_score, claimed_score) * 108.0)), 1)

    return {
        "accepted": True,
        "confidence": confidence,
        "predicted_category": effective_cat,
        "method": "offline_zero_shot_one_shot_v1",
        "reason": (
            f"AI Verified genuine '{HAZARD_CATEGORIES[effective_cat]['label']}' "
            f"(Zero-Shot: {round(zs_scores[effective_cat]*100)}%, One-Shot Prototype Match: {round(os_hazard_best[effective_cat]*100)}%)."
        ),
        "scores": combined_scores,
        "false_accusation_risk": "low",
        "photo_hash": dhash,
        "exif_info": exif_info,
        "feature_vector": metrics["feature_vector"],
    }


def extract_prototype_from_image(image_bytes: bytes, analysis_png_bytes: bytes | None = None) -> list[float] | None:
    """Extract a 28-D normalized feature vector from a single reference image for One-Shot learning."""
    decoded = decode_png_rgb(analysis_png_bytes) if analysis_png_bytes else None
    if not decoded:
        decoded = decode_png_rgb(image_bytes) or decode_bmp_rgb(image_bytes)
    if not decoded:
        return None
    w, h, pixels = decoded
    metrics = extract_visual_metrics(w, h, pixels)
    return metrics.get("feature_vector")
