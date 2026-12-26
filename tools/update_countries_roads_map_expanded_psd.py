#!/usr/bin/env python3
"""
Update Історія і геймплей/countries_roads_map_expanded.psd (6144x4096, 4 layers:
Biomes, Countries, Rivers, Roads) and countries_roads_map_expanded.png to reflect
the latest mod/map/ (provinces.bmp, terrain.bmp, rivers.bmp, continuous Prut lake,
restored village urban biomes, and seamless states 1..N).
"""

from __future__ import annotations

import csv
import re
import struct
import zlib
from pathlib import Path

import numpy as np
from PIL import Image

from apply_countries_map import COLOR_TO_COUNTRY

ROOT = Path(__file__).resolve().parent.parent
MOD_DIR = ROOT / "mod"
MAP_DIR = MOD_DIR / "map"
STATES_DIR = MOD_DIR / "history" / "states"
PSD_PATH = ROOT / "Історія і геймплей" / "countries_roads_map_expanded.psd"
PNG_PATH = ROOT / "Історія і геймплей" / "countries_roads_map_expanded.png"

W1, H1 = 3072, 2048
W2, H2 = 6144, 4096

# Exact palette from existing countries_roads_map_expanded.psd
COL_WATER = (212, 235, 255)
COL_PLAINS = (196, 219, 165)
COL_FOREST = (98, 146, 88)
COL_URBAN = (224, 192, 148)
COL_MARSH = (150, 175, 145)
COL_OUTER_UNASSIGNED = (186, 190, 194)
COL_BORDER = (25, 28, 34)
COL_RIVER = (42, 125, 215, 240)


def extract_existing_roads_layer(psd_path: Path) -> np.ndarray:
    """Extract the existing 'Roads' RGBA layer (6144x4096x4) verbatim from the PSD."""
    data = psd_path.read_bytes()
    pos = 26
    pos += 4 + struct.unpack_from(">I", data, pos)[0]  # Color Mode Data
    pos += 4 + struct.unpack_from(">I", data, pos)[0]  # Image Resources
    pos += 4  # Layer & Mask Info len
    pos += 4  # Layer Info len
    lcount = abs(struct.unpack_from(">h", data, pos)[0])
    pos += 2

    layers = []
    for _ in range(lcount):
        top, left, bottom, right, nch = struct.unpack_from(">iiiiH", data, pos)
        pos += 18
        ch_info = [struct.unpack_from(">hI", data, pos + 6 * j) for j in range(nch)]
        pos += 6 * nch
        pos += 12  # blend/opac/flags
        extra_len = struct.unpack_from(">I", data, pos)[0]
        pos += 4
        extra_end = pos + extra_len
        pos += 4 + struct.unpack_from(">I", data, pos)[0]
        pos += 4 + struct.unpack_from(">I", data, pos)[0]
        nlen = data[pos]
        pos += 1
        lname = data[pos : pos + nlen].decode("latin1", errors="replace")
        pos = extra_end
        layers.append((lname, bottom - top, right - left, ch_info))

    for lname, lh, lw, ch_info in layers:
        ch_map = {}
        for cid, clen in ch_info:
            comp = struct.unpack_from(">H", data, pos)[0]
            if lname == "Roads":
                if comp == 0:
                    arr = np.frombuffer(data, dtype=np.uint8, count=lh * lw, offset=pos + 2).reshape((lh, lw))
                elif comp == 2:
                    raw = zlib.decompress(data[pos + 2 : pos + clen])
                    arr = np.frombuffer(raw, dtype=np.uint8).reshape((lh, lw))
                elif comp == 3:
                    raw = zlib.decompress(data[pos + 2 : pos + clen])
                    arr = np.cumsum(np.frombuffer(raw, dtype=np.uint8).reshape((lh, lw)), axis=1).astype(np.uint8)
                else:
                    raise ValueError(f"Unsupported PSD compression {comp} in Roads layer")
                ch_map[cid] = arr
            pos += clen
        if lname == "Roads":
            return np.stack([ch_map[0], ch_map[1], ch_map[2], ch_map[-1]], axis=2).copy()

    raise RuntimeError("Could not find 'Roads' layer in existing PSD")


def write_psd_4layer(
    out_path: Path,
    layers_spec: list[tuple[str, np.ndarray]],
    composite_rgb: np.ndarray,
) -> None:
    """Write a standard 8-bit RGB Photoshop PSD with ZIP-compressed (comp=2) layers."""
    h, w = composite_rgb.shape[:2]

    # Compress all layer channels first
    layer_records = bytearray()
    layer_channel_data = bytearray()

    for name, arr in layers_spec:
        is_rgba = arr.shape[2] == 4
        ch_ids = (-1, 0, 1, 2) if is_rgba else (0, 1, 2)
        ch_idx_map = {-1: 3, 0: 0, 1: 1, 2: 2}
        encoded_chs: list[tuple[int, bytes]] = []
        for cid in ch_ids:
            plane = np.ascontiguousarray(arr[:, :, ch_idx_map[cid]], dtype=np.uint8)
            comp_bytes = struct.pack(">H", 2) + zlib.compress(plane.tobytes(), level=6)
            encoded_chs.append((cid, comp_bytes))

        # Layer record header
        layer_records += struct.pack(">iiiiH", 0, 0, h, w, len(encoded_chs))
        for cid, cb in encoded_chs:
            layer_records += struct.pack(">hI", cid, len(cb))
        # Blend mode signature '8BIM', key 'norm', opacity=255, clipping=0, flags=0 (visible), filler=0
        layer_records += struct.pack(">4s4sBBBB", b"8BIM", b"norm", 255, 0, 0, 0)
        # Extra data: mask (0), blending ranges (0), pascal name padded to 4 bytes
        name_b = name.encode("latin1")
        pascal = bytes([len(name_b)]) + name_b
        pad = (4 - (len(pascal) % 4)) % 4
        pascal_padded = pascal + (b"\x00" * pad)
        extra = struct.pack(">II", 0, 0) + pascal_padded
        layer_records += struct.pack(">I", len(extra)) + extra

        for _, cb in encoded_chs:
            layer_channel_data += cb

    layer_info = struct.pack(">h", len(layers_spec)) + bytes(layer_records) + bytes(layer_channel_data)
    if len(layer_info) % 2 == 1:
        layer_info += b"\x00"
    layer_and_mask = struct.pack(">I", len(layer_info)) + layer_info + struct.pack(">I", 0)

    # Composite image (planar R, G, B with PackBits RLE=1 for universal Photoshop/GIMP thumbnail support)
    comp_header = struct.pack(">H", 0)  # Raw uncompressed RGB or RLE — use Raw? No, 6144*4096*3=75MB! Use PackBits RLE!
    # Fast row-wise PackBits encoder using numpy/bytes
    rle_counts = bytearray()
    rle_body = bytearray()
    for c in range(3):
        plane = np.ascontiguousarray(composite_rgb[:, :, c], dtype=np.uint8)
        for y in range(h):
            row = plane[y].tobytes()
            # Simple fast PackBits encoder
            out = bytearray()
            i = 0
            n = w
            while i < n:
                # Check run of identical bytes
                j = i + 1
                while j < n and row[j] == row[i] and (j - i) < 128:
                    j += 1
                if j - i >= 3:
                    out.append((257 - (j - i)) & 0xFF)
                    out.append(row[i])
                    i = j
                else:
                    # Literal run
                    start = i
                    i = j
                    while i < n and (i - start) < 128:
                        if i + 2 < n and row[i] == row[i + 1] == row[i + 2]:
                            break
                        i += 1
                    out.append(i - start - 1)
                    out.extend(row[start:i])
            rle_counts += struct.pack(">H", len(out))
            rle_body += out
    image_data = struct.pack(">H", 1) + bytes(rle_counts) + bytes(rle_body)

    header = struct.pack(">4sH6sHIIHH", b"8BPS", 1, b"\x00" * 6, 3, h, w, 8, 3)
    out_bytes = (
        header
        + struct.pack(">I", 0)  # Color Mode Data
        + struct.pack(">I", 0)  # Image Resources
        + struct.pack(">I", len(layer_and_mask))
        + layer_and_mask
        + image_data
    )
    out_path.write_bytes(out_bytes)


def main() -> None:
    print("Loading Roads layer from existing PSD...")
    roads_2x = extract_existing_roads_layer(PSD_PATH)
    assert roads_2x.shape == (H2, W2, 4)

    # Load definition.csv & provinces.bmp
    defs = [
        r
        for r in csv.reader((MAP_DIR / "definition.csv").open("r", encoding="utf-8"), delimiter=";")
        if len(r) >= 8 and r[0].isdigit()
    ]
    lut = np.zeros(1 << 24, dtype=np.int32)
    water_pids: set[int] = set()
    for r in defs:
        pid = int(r[0])
        lut[(int(r[1]) << 16) | (int(r[2]) << 8) | int(r[3])] = pid
        if pid > 0 and r[4] in ("sea", "lake"):
            water_pids.add(pid)
    rgb = np.array(Image.open(MAP_DIR / "provinces.bmp").convert("RGB"), dtype=np.int32)
    pgrid = lut[(rgb[:, :, 0] << 16) | (rgb[:, :, 1] << 8) | rgb[:, :, 2]]
    is_water = np.isin(pgrid, list(water_pids))

    # Map province -> (state_id, owner_tag)
    tag_to_color: dict[str, tuple[int, int, int]] = {}
    for col, info in COLOR_TO_COUNTRY.items():
        tag_to_color.setdefault(info.tag, col)

    max_pid = int(pgrid.max())
    prov_sid = np.zeros(max_pid + 1, dtype=np.int32)
    sid_color: dict[int, tuple[int, int, int]] = {}
    for sf in sorted(STATES_DIR.glob("*.txt")):
        sid = int(sf.stem.split("-", 1)[0])
        txt = sf.read_text(encoding="utf-8", errors="replace")
        om = re.search(r"\bowner\s*=\s*(\w+)", txt)
        owner = om.group(1) if om else "OTN"
        pm = re.search(r"provinces\s*=\s*\{([^}]*)\}", txt, re.S)
        if pm:
            for t in pm.group(1).split():
                if t.isdigit() and int(t) <= max_pid:
                    prov_sid[int(t)] = sid
        if sid <= 592:
            sid_color[sid] = tag_to_color.get(owner, COL_OUTER_UNASSIGNED)
        else:
            sid_color[sid] = COL_OUTER_UNASSIGNED

    sgrid = prov_sid[pgrid]

    # 1. Layer 'Biomes' (6144x4096 RGB)
    terr = np.array(Image.open(MAP_DIR / "terrain.bmp"))
    biomes_1x = np.full((H1, W1, 3), COL_PLAINS, dtype=np.uint8)
    biomes_1x[terr == 1] = COL_FOREST
    biomes_1x[terr == 13] = COL_URBAN
    biomes_1x[terr == 9] = COL_MARSH
    biomes_1x[is_water | (terr == 14) | (terr == 15)] = COL_WATER
    biomes_2x = np.repeat(np.repeat(biomes_1x, 2, axis=0), 2, axis=1)

    # 2. Layer 'Countries' (6144x4096 RGB) with crisp 2px state borders on 2x canvas
    max_sid = max(sid_color.keys())
    col_lut = np.full((max_sid + 1, 3), COL_WATER, dtype=np.uint8)
    for sid, col in sid_color.items():
        col_lut[sid] = col
    countries_1x = col_lut[sgrid]
    countries_1x[is_water] = COL_WATER
    countries_2x = np.repeat(np.repeat(countries_1x, 2, axis=0), 2, axis=1)

    # Draw clean 1px state borders at 2x resolution (only between two land states)
    sgrid_2x = np.repeat(np.repeat(sgrid, 2, axis=0), 2, axis=1)
    border_2x = np.zeros((H2, W2), dtype=bool)
    border_2x[:-1, :] |= (sgrid_2x[:-1, :] != sgrid_2x[1:, :]) & (sgrid_2x[:-1, :] > 0) & (sgrid_2x[1:, :] > 0)
    border_2x[:, :-1] |= (sgrid_2x[:, :-1] != sgrid_2x[:, 1:]) & (sgrid_2x[:, :-1] > 0) & (sgrid_2x[:, 1:] > 0)
    countries_2x[border_2x] = COL_BORDER

    # 3. Layer 'Rivers' (6144x4096 RGBA) from updated mod/map/rivers.bmp
    riv = np.array(Image.open(MAP_DIR / "rivers.bmp"))
    riv_mask_2x = np.repeat(np.repeat(riv <= 11, 2, axis=0), 2, axis=1)
    rivers_2x = np.zeros((H2, W2, 4), dtype=np.uint8)
    rivers_2x[riv_mask_2x] = COL_RIVER

    # Composite (Countries + Rivers + Roads) for PSD preview & PNG export
    comp = countries_2x.astype(np.float32)
    for overlay in (rivers_2x, roads_2x):
        a = overlay[:, :, 3:4].astype(np.float32) / 255.0
        comp = comp * (1.0 - a) + overlay[:, :, :3].astype(np.float32) * a
    composite_rgb = np.clip(np.round(comp), 0, 255).astype(np.uint8)

    print(f"Writing updated {PSD_PATH.name} (6144x4096, 4 layers)...")
    write_psd_4layer(
        PSD_PATH,
        [
            ("Biomes", biomes_2x),
            ("Countries", countries_2x),
            ("Rivers", rivers_2x),
            ("Roads", roads_2x),
        ],
        composite_rgb,
    )
    print(f"Writing updated {PNG_PATH.name}...")
    Image.fromarray(composite_rgb, mode="RGB").save(PNG_PATH, optimize=True)
    print(f"DONE! PSD={PSD_PATH.stat().st_size:,} bytes, PNG={PNG_PATH.stat().st_size:,} bytes.")


if __name__ == "__main__":
    main()
