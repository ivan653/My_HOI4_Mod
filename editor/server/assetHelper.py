#!/usr/bin/env python3
import sys
import os
import re
import json
import glob
from PIL import Image


def cmd_convert(src: str, dst: str):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    im = Image.open(src).convert("RGBA")
    im.save(dst, "PNG")


def cmd_make_flag(src: str, mod_root: str, tag: str):
    im = Image.open(src).convert("RGBA")
    targets = [
        (os.path.join(mod_root, "gfx", "flags", f"{tag}.tga"), (82, 52)),
        (os.path.join(mod_root, "gfx", "flags", "medium", f"{tag}.tga"), (41, 26)),
        (os.path.join(mod_root, "gfx", "flags", "small", f"{tag}.tga"), (10, 7)),
    ]
    for path, size in targets:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        resized = im.resize(size, Image.Resampling.LANCZOS)
        resized.save(path, format="TGA", compression=None)


def cmd_make_portrait(src: str, dst: str, mode: str = "large"):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    im = Image.open(src).convert("RGBA")
    size = (65, 67) if mode == "small" else (156, 210)
    # Center-crop to target aspect ratio
    tw, th = size
    sw, sh = im.size
    target_ratio = tw / th
    src_ratio = sw / sh
    if src_ratio > target_ratio:
        new_w = int(sh * target_ratio)
        left = (sw - new_w) // 2
        im = im.crop((left, 0, left + new_w, sh))
    else:
        new_h = int(sw / target_ratio)
        top = (sh - new_h) // 2
        im = im.crop((0, top, sw, top + new_h))
    im = im.resize(size, Image.Resampling.LANCZOS)
    im.save(dst, format="TGA", compression=None)


def parse_country_colors(mod_root: str):
    colors = {}
    colors_file = os.path.join(mod_root, "common", "countries", "colors.txt")
    if os.path.exists(colors_file):
        text = open(colors_file, "r", encoding="utf-8", errors="ignore").read()
        # Match TAG = { color = rgb { R G B } ... }
        pattern = re.compile(
            r"([A-Z0-9]{3})\s*=\s*\{[^}]*?color\s*=\s*(?:rgb\s*)?\{\s*(\d+)\s+(\d+)\s+(\d+)\s*\}",
            re.S,
        )
        for m in pattern.finditer(text):
            colors[m.group(1)] = (int(m.group(2)), int(m.group(3)), int(m.group(4)))
    return colors


def cmd_build_state_map(mod_root: str, cache_dir: str):
    os.makedirs(cache_dir, exist_ok=True)
    prov_bmp = os.path.join(mod_root, "map", "provinces.bmp")
    def_csv = os.path.join(mod_root, "map", "definition.csv")
    states_dir = os.path.join(mod_root, "history", "states")

    # 1. RGB -> province_id + type
    rgb_to_prov = {}
    prov_is_water = {}
    with open(def_csv, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            parts = line.strip().split(";")
            if len(parts) >= 5:
                try:
                    pid = int(parts[0])
                    r, g, b = int(parts[1]), int(parts[2]), int(parts[3])
                    ptype = parts[4].strip().lower()
                    rgb_to_prov[(r, g, b)] = pid
                    prov_is_water[pid] = ptype in ("sea", "lake")
                except ValueError:
                    pass

    # 2. province_id -> state_id + state metadata
    prov_to_state = {}
    state_owner = {}
    for sf in glob.glob(os.path.join(states_dir, "*.txt")):
        text = open(sf, "r", encoding="utf-8", errors="ignore").read()
        id_m = re.search(r"\bid\s*=\s*(\d+)", text)
        if not id_m:
            continue
        sid = int(id_m.group(1))
        owner_m = re.search(r"\bowner\s*=\s*([A-Z0-9]{3})", text)
        owner = owner_m.group(1) if owner_m else ""
        state_owner[sid] = owner
        provs_m = re.search(r"provinces\s*=\s*\{([^}]*)\}", text, re.S)
        if provs_m:
            for p_str in re.findall(r"\d+", provs_m.group(1)):
                prov_to_state[int(p_str)] = sid

    # 3. Owner colors
    country_colors = parse_country_colors(mod_root)

    def color_for_owner(owner: str, sid: int):
        if owner in country_colors:
            return country_colors[owner]
        if owner:
            h = hash(owner)
            return (70 + (h & 0x7F), 70 + ((h >> 7) & 0x7F), 70 + ((h >> 14) & 0x7F))
        return (55, 65, 81)

    # 4. Downsample provinces.bmp by 2x using NEAREST (1024x512)
    im = Image.open(prov_bmp).convert("RGB")
    w, h = im.size
    tw, th = w // 2, h // 2
    small = im.resize((tw, th), Image.Resampling.NEAREST)
    src_px = small.load()

    map_img = Image.new("RGB", (tw, th), (15, 23, 42))
    grid_img = Image.new("RGB", (tw, th), (0, 0, 0))
    map_px = map_img.load()
    grid_px = grid_img.load()

    state_grid = [[0] * tw for _ in range(th)]
    accum = {}  # sid -> [sum_x, sum_y, count, min_x, min_y, max_x, max_y]

    for y in range(th):
        row = state_grid[y]
        for x in range(tw):
            rgb = src_px[x, y]
            pid = rgb_to_prov.get(rgb, 0)
            if pid == 0 or prov_is_water.get(pid, False):
                map_px[x, y] = (17, 34, 64)
                continue
            sid = prov_to_state.get(pid, 0)
            row[x] = sid
            if sid > 0:
                owner = state_owner.get(sid, "")
                map_px[x, y] = color_for_owner(owner, sid)
                grid_px[x, y] = ((sid >> 8) & 0xFF, sid & 0xFF, 0)
                if sid not in accum:
                    accum[sid] = [x, y, 1, x, y, x, y]
                else:
                    a = accum[sid]
                    a[0] += x
                    a[1] += y
                    a[2] += 1
                    if x < a[3]:
                        a[3] = x
                    if y < a[4]:
                        a[4] = y
                    if x > a[5]:
                        a[5] = x
                    if y > a[6]:
                        a[6] = y
            else:
                map_px[x, y] = (40, 48, 62)

    # Draw subtle state borders (and bolder country borders)
    for y in range(1, th - 1):
        row = state_grid[y]
        row_u = state_grid[y - 1]
        for x in range(1, tw - 1):
            sid = row[x]
            if sid == 0:
                continue
            left_sid = row[x - 1]
            up_sid = row_u[x]
            if (left_sid != sid and left_sid != 0) or (up_sid != sid and up_sid != 0):
                o1 = state_owner.get(sid, "")
                o2 = state_owner.get(left_sid if left_sid != sid else up_sid, "")
                r, g, b = map_px[x, y]
                if o1 != o2:
                    map_px[x, y] = (max(0, r - 90), max(0, g - 90), max(0, b - 90))
                else:
                    map_px[x, y] = (max(0, r - 32), max(0, g - 32), max(0, b - 32))

    map_img.save(os.path.join(cache_dir, "state_map.png"), "PNG")
    grid_img.save(os.path.join(cache_dir, "state_id_grid.png"), "PNG")

    centroids = {}
    for sid, a in accum.items():
        centroids[str(sid)] = {
            "cx": round(a[0] / a[2], 1),
            "cy": round(a[1] / a[2], 1),
            "bbox": [a[3], a[4], a[5], a[6]],
            "owner": state_owner.get(sid, ""),
        }

    with open(os.path.join(cache_dir, "state_centroids.json"), "w", encoding="utf-8") as f:
        json.dump({"width": tw, "height": th, "states": centroids}, f)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "convert":
        cmd_convert(sys.argv[2], sys.argv[3])
    elif cmd == "make-flag":
        cmd_make_flag(sys.argv[2], sys.argv[3], sys.argv[4])
    elif cmd == "make-portrait":
        cmd_make_portrait(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else "large")
    elif cmd == "build-state-map":
        cmd_build_state_map(sys.argv[2], sys.argv[3])
    else:
        raise SystemExit(f"Unknown command: {cmd}")
