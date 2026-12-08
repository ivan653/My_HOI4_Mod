#!/usr/bin/env python3
"""
Add OSM roads on Republic of Otyniia (OTN) territory:
1. Updates mod/map/railways.txt:
   - Level 4: Existing railway (railway=rail) across the map
   - Level 3: Primary highway (highway=primary, N-10) inside OTN
   - Level 2: Local roads (highway=tertiary / tertiary_link) inside OTN
   - Level 1: Inter-village roads (highway=unclassified) inside OTN
2. Draws visually distinct road types onto mod/map/terrain/colormap_rgb_cityemissivemask_a.dds
   strictly within OTN territory (backing up the clean base colormap to tools/colormap_base.dds).
3. Saves a visual verification preview to otyniia_roads_ingame_preview.png.
"""

import glob
import json
import math
import os
import re
import shutil
import struct
from collections import deque
import numpy as np
from PIL import Image, ImageDraw

PROJECT_DIR = "/home/ivan/ImportantFiles/My HOI4 Mod"
GEOJSON_PATH = os.path.join(PROJECT_DIR, "planet_24.675,48.609_25.060,48.775.osm.geojson")
MOD_DIR = os.path.join(PROJECT_DIR, "mod")
MAP_DIR = os.path.join(MOD_DIR, "map")
TERRAIN_DIR = os.path.join(MAP_DIR, "terrain")
STATES_DIR = os.path.join(MOD_DIR, "history", "states")

COLORMAP_PATH = os.path.join(TERRAIN_DIR, "colormap_rgb_cityemissivemask_a.dds")
COLORMAP_BASE_BACKUP = os.path.join(PROJECT_DIR, "tools", "colormap_base.dds")
RAILWAYS_PATH = os.path.join(MAP_DIR, "railways.txt")
RAILWAYS_BASE_BACKUP = os.path.join(PROJECT_DIR, "tools", "railways_base.txt")
PREVIEW_PATH = os.path.join(PROJECT_DIR, "otyniia_roads_ingame_preview.png")

LON_MIN, LAT_MIN = 24.675, 48.609
LON_MAX, LAT_MAX = 25.060, 48.775
W, H = 2048, 1024
HALF_W, HALF_H = W // 2, H // 2
RX0, RY0, RX1, RY1 = 374, 100, 1674, 924


def lonlat_to_px(lon: float, lat: float):
    x = RX0 + (lon - LON_MIN) / (LON_MAX - LON_MIN) * (RX1 - RX0)
    y = RY0 + (LAT_MAX - lat) / (LAT_MAX - LAT_MIN) * (RY1 - RY0)
    return x, y


def read_dds_rgba(path: str) -> Image.Image:
    with open(path, "rb") as f:
        header = f.read(128)
        raw = f.read()
    magic, size, flags, height, width = struct.unpack_from("<4s4I", header, 0)
    if magic != b"DDS ":
        raise ValueError(f"Not a DDS file: {path}")
    arr = np.frombuffer(raw, dtype=np.uint8).reshape((height, width, 4))
    # Stored as BGRA in generate_geojson_map.py
    rgba = arr[:, :, [2, 1, 0, 3]].copy()
    return Image.fromarray(rgba, mode="RGBA")


def write_dds_rgba(path: str, img_rgba: Image.Image) -> None:
    img = img_rgba.convert("RGBA")
    width, height = img.size
    pitch = width * 4
    r, g, b, a = img.split()
    bgra = Image.merge("RGBA", (b, g, r, a)).tobytes()
    header = struct.pack(
        "<4s7I11I8I5I",
        b"DDS ", 124, 0x1 | 0x2 | 0x4 | 0x1000 | 0x8,
        height, width, pitch, 0, 1, *([0] * 11),
        32, 0x40 | 0x1, 0, 32,
        0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000,
        0x1000, 0, 0, 0, 0,
    )
    with open(path, "wb") as f:
        f.write(header)
        f.write(bgra)


def load_otn_provinces() -> set[int]:
    otn_provs = set()
    for path in glob.glob(os.path.join(STATES_DIR, "*.txt")):
        with open(path, encoding="utf-8") as f:
            txt = f.read()
        if re.search(r"\bowner\s*=\s*OTN\b", txt):
            m = re.search(r"provinces\s*=\s*\{([^}]+)\}", txt)
            if m:
                for tok in m.group(1).split():
                    if tok.isdigit():
                        otn_provs.add(int(tok))
    return otn_provs


def load_province_grid():
    rgb_to_pid = {}
    land_pids = set()
    with open(os.path.join(MAP_DIR, "definition.csv"), encoding="utf-8") as f:
        for line in f:
            parts = line.strip().split(";")
            if len(parts) >= 5 and parts[0].isdigit():
                pid = int(parts[0])
                r, g, b = int(parts[1]), int(parts[2]), int(parts[3])
                rgb_to_pid[(r, g, b)] = pid
                if parts[4] == "land":
                    land_pids.add(pid)

    prov_img = np.array(Image.open(os.path.join(MAP_DIR, "provinces.bmp")).convert("RGB"))
    packed = (
        (prov_img[:, :, 0].astype(np.int32) << 16)
        | (prov_img[:, :, 1].astype(np.int32) << 8)
        | prov_img[:, :, 2].astype(np.int32)
    )
    lut = np.zeros(1 << 24, dtype=np.int32)
    for (r, g, b), pid in rgb_to_pid.items():
        lut[(r << 16) | (g << 8) | b] = pid
    pid_grid = lut[packed]

    # 4-connected adjacency
    adj = {}
    for pid in land_pids:
        adj[pid] = set()
    diff_h = pid_grid[:, :-1] != pid_grid[:, 1:]
    for u, v in zip(pid_grid[:, :-1][diff_h].tolist(), pid_grid[:, 1:][diff_h].tolist()):
        if u in land_pids and v in land_pids:
            adj[u].add(v)
            adj[v].add(u)
    diff_v = pid_grid[:-1, :] != pid_grid[1:, :]
    for u, v in zip(pid_grid[:-1, :][diff_v].tolist(), pid_grid[1:, :][diff_v].tolist()):
        if u in land_pids and v in land_pids:
            adj[u].add(v)
            adj[v].add(u)

    return pid_grid, land_pids, adj


def sample_polyline(pts, step=1.0):
    """Densely sample a polyline in pixel coordinates."""
    if not pts:
        return []
    out = [pts[0]]
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        dist = math.hypot(x1 - x0, y1 - y0)
        n = max(1, int(math.ceil(dist / step)))
        for i in range(1, n + 1):
            t = i / n
            out.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
    return out


def bfs_short_path(start_p, end_p, adj, allowed_set, max_depth=6):
    q = deque([[start_p]])
    vis = {start_p}
    while q:
        path = q.popleft()
        if len(path) > max_depth + 1:
            return None
        cur = path[-1]
        if cur == end_p:
            return path
        for nb in sorted(adj.get(cur, ())):
            if nb in allowed_set and nb not in vis:
                vis.add(nb)
                q.append(path + [nb])
    return None


def polyline_to_otn_province_paths(pts, pid_grid, otn_provs, land_pids, adj):
    """
    Convert a single GeoJSON LineString into one or more clean 4-connected
    simple province paths inside OTN.
    """
    sampled = sample_polyline(pts, step=0.8)
    raw_runs = []
    cur_run = []
    for x, y in sampled:
        ix, iy = int(round(x)), int(round(y))
        if 0 <= ix < W and 0 <= iy < H:
            pid = int(pid_grid[iy, ix])
            if pid in otn_provs and pid in land_pids:
                if not cur_run or cur_run[-1] != pid:
                    cur_run.append(pid)
                continue
        if len(cur_run) >= 2:
            raw_runs.append(cur_run)
        cur_run = []
    if len(cur_run) >= 2:
        raw_runs.append(cur_run)

    clean_paths = []
    for run in raw_runs:
        full = [run[0]]
        for wp in run[1:]:
            if wp == full[-1]:
                continue
            if wp in adj[full[-1]]:
                full.append(wp)
            else:
                # Try bridging inside OTN first, then any land (max 4 hops)
                seg = bfs_short_path(full[-1], wp, adj, otn_provs, max_depth=4)
                if not seg:
                    seg = bfs_short_path(full[-1], wp, adj, land_pids, max_depth=3)
                if seg:
                    full.extend(seg[1:])
                else:
                    # Break into separate path
                    if len(full) >= 2:
                        clean_paths.append(full)
                    full = [wp]
        if len(full) >= 2:
            clean_paths.append(full)

    # Remove loops / self-intersections inside each path
    simple_paths = []
    for path in clean_paths:
        simple = []
        for p in path:
            if p in simple:
                simple = simple[: simple.index(p) + 1]
            else:
                simple.append(p)
        if len(simple) >= 2:
            simple_paths.append(simple)
    return simple_paths


def build_edge_graph_paths(paths, higher_edges):
    """
    Given raw simple paths of a road tier, extract unique undirected edges
    not already covered by a higher tier, then decompose into clean simple
    trails (no repeated vertices per line) for railways.txt.
    """
    edges = set()
    for path in paths:
        for u, v in zip(path[:-1], path[1:]):
            e = (min(u, v), max(u, v))
            if e not in higher_edges:
                edges.add(e)

    # Build adjacency for this tier's edges
    tier_adj = {}
    for u, v in edges:
        tier_adj.setdefault(u, set()).add(v)
        tier_adj.setdefault(v, set()).add(u)

    remaining = set(edges)
    trails = []

    while remaining:
        # Prefer starting from an odd-degree or degree-1 node
        deg = {}
        for u, v in remaining:
            deg[u] = deg.get(u, 0) + 1
            deg[v] = deg.get(v, 0) + 1
        odd_nodes = [n for n, d in deg.items() if d == 1]
        if not odd_nodes:
            odd_nodes = [n for n, d in deg.items() if d % 2 == 1]
        start = min(odd_nodes) if odd_nodes else min(deg.keys())

        trail = [start]
        visited_in_trail = {start}
        cur = start
        while True:
            cands = [
                nb for nb in sorted(tier_adj.get(cur, ()))
                if (min(cur, nb), max(cur, nb)) in remaining and nb not in visited_in_trail
            ]
            if not cands:
                break
            # Prefer continuing through degree-2 nodes to keep long smooth chains
            cands.sort(key=lambda nb: (deg.get(nb, 0) != 2, nb))
            nxt = cands[0]
            remaining.remove((min(cur, nxt), max(cur, nxt)))
            trail.append(nxt)
            visited_in_trail.add(nxt)
            cur = nxt

        if len(trail) >= 2:
            trails.append(trail)
        else:
            # Edge between two already-visited nodes in a triangle: emit as 2-node edge
            e = min(remaining)
            remaining.remove(e)
            trails.append([e[0], e[1]])

    return trails, edges


def draw_dashed_polyline(draw, pts, color, width, dash_len=4.0, gap_len=3.0):
    if len(pts) < 2:
        return
    accum = 0.0
    drawing = True
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        seg_len = math.hypot(x1 - x0, y1 - y0)
        if seg_len < 1e-6:
            continue
        dx = (x1 - x0) / seg_len
        dy = (y1 - y0) / seg_len
        pos = 0.0
        while pos < seg_len:
            limit = dash_len if drawing else gap_len
            step = min(limit - accum, seg_len - pos)
            if drawing:
                sx0, sy0 = x0 + dx * pos, y0 + dy * pos
                sx1, sy1 = x0 + dx * (pos + step), y0 + dy * (pos + step)
                draw.line([(sx0, sy0), (sx1, sy1)], fill=color, width=width)
            pos += step
            accum += step
            if accum >= limit - 1e-6:
                accum = 0.0
                drawing = not drawing


def main():
    # Backup clean base files on first run for idempotency
    if not os.path.exists(COLORMAP_BASE_BACKUP):
        shutil.copy2(COLORMAP_PATH, COLORMAP_BASE_BACKUP)
        print(f"Backed up base colormap to {COLORMAP_BASE_BACKUP}")
    if not os.path.exists(RAILWAYS_BASE_BACKUP):
        shutil.copy2(RAILWAYS_PATH, RAILWAYS_BASE_BACKUP)
        print(f"Backed up base railways.txt to {RAILWAYS_BASE_BACKUP}")

    otn_provs = load_otn_provinces()
    pid_grid, land_pids, adj = load_province_grid()
    print(f"Loaded {len(otn_provs)} OTN provinces, {len(land_pids)} total land provinces.")

    # Load base railway line (whole map) and upgrade to level 4
    base_rail_lines = []
    with open(RAILWAYS_BASE_BACKUP, encoding="utf-8") as f:
        for line in f:
            toks = [int(t) for t in line.strip().split() if t.isdigit()]
            if len(toks) >= 4:
                provs = toks[2:]
                base_rail_lines.append(provs)

    # Load GeoJSON roads
    with open(GEOJSON_PATH, encoding="utf-8") as f:
        feats = json.load(f).get("features", [])

    geo_lines = {
        "rail": [],
        "primary": [],
        "tertiary": [],
        "unclassified": [],
    }
    for ft in feats:
        geom = ft.get("geometry")
        props = ft.get("properties") or {}
        if not geom or geom["type"] != "LineString":
            continue
        pts = [lonlat_to_px(lon, lat) for lon, lat in geom["coordinates"]]
        if len(pts) < 2:
            continue
        if props.get("railway") == "rail":
            geo_lines["rail"].append(pts)
        hw = props.get("highway")
        if hw == "primary":
            geo_lines["primary"].append(pts)
        elif hw in ("tertiary", "tertiary_link"):
            geo_lines["tertiary"].append(pts)
        elif hw == "unclassified":
            geo_lines["unclassified"].append(pts)

    # 1. Build railways.txt entries (level 4 = rail, 3 = primary, 2 = tertiary, 1 = unclassified)
    higher_edges = set()
    final_railways = []

    # Level 4: Existing railway across the whole map
    for rprovs in base_rail_lines:
        final_railways.append((4, rprovs))
        for u, v in zip(rprovs[:-1], rprovs[1:]):
            higher_edges.add((min(u, v), max(u, v)))

    tier_specs = [
        ("primary", 3),
        ("tertiary", 2),
        ("unclassified", 1),
    ]
    tier_trails_map = {4: base_rail_lines}
    for cat, lvl in tier_specs:
        raw_paths = []
        for pts in geo_lines[cat]:
            raw_paths.extend(polyline_to_otn_province_paths(pts, pid_grid, otn_provs, land_pids, adj))
        trails, new_edges = build_edge_graph_paths(raw_paths, higher_edges)
        higher_edges.update(new_edges)
        tier_trails_map[lvl] = trails
        for tr in trails:
            final_railways.append((lvl, tr))
        print(f"Level {lvl} ({cat}): {len(trails)} lines, {len(new_edges)} unique province edges")

    # Validate every railway line before writing
    for idx, (lvl, provs) in enumerate(final_railways):
        assert 1 <= lvl <= 5, f"Invalid level {lvl}"
        assert len(provs) >= 2, f"Line {idx} too short"
        assert len(set(provs)) == len(provs), f"Line {idx} has duplicate province"
        for u, v in zip(provs[:-1], provs[1:]):
            assert u in land_pids and v in land_pids, f"Non-land province in line {idx}: {u}, {v}"
            assert v in adj[u], f"Non-adjacent provinces in line {idx}: {u} -> {v}"

    with open(RAILWAYS_PATH, "w", encoding="utf-8") as f:
        for lvl, provs in final_railways:
            f.write(f"{lvl} {len(provs)} " + " ".join(str(p) for p in provs) + " \n")
    print(f"Wrote {len(final_railways)} lines to {RAILWAYS_PATH} (all invariants verified).")

    # 2. Draw roads onto colormap_rgb_cityemissivemask_a.dds strictly within OTN
    base_cmap = read_dds_rgba(COLORMAP_BASE_BACKUP)
    base_arr = np.array(base_cmap)

    # Render roads at 2x supersampled resolution (2048x1024) on transparent overlay, then mask to OTN & downsample
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Draw from lowest to highest priority so higher roads stay crisp on top
    # Unclassified (inter-village): warm gravel/tan road with subtle dark casing
    for pts in geo_lines["unclassified"]:
        draw.line(pts, fill=(68, 60, 50, 190), width=4)
        draw.line(pts, fill=(192, 178, 150, 225), width=2)

    # Tertiary (local roads): golden-ochre paved road with subtle dark edge
    for pts in geo_lines["tertiary"]:
        draw.line(pts, fill=(75, 62, 42, 200), width=5)
        draw.line(pts, fill=(214, 174, 84, 235), width=3)

    # Primary (N-10 highway): bold terracotta-orange highway with dark casing
    for pts in geo_lines["primary"]:
        draw.line(pts, fill=(65, 32, 26, 230), width=7)
        draw.line(pts, fill=(216, 96, 62, 250), width=4)

    # Railway: dark charcoal track with light sleeper dashes
    for pts in geo_lines["rail"]:
        draw.line(pts, fill=(32, 36, 42, 245), width=5)
        draw_dashed_polyline(draw, pts, color=(200, 206, 214, 230), width=2, dash_len=5.0, gap_len=5.0)

    # Mask overlay strictly to OTN territory
    otn_mask_full = np.isin(pid_grid, list(otn_provs))
    ov_arr = np.array(overlay)
    ov_arr[~otn_mask_full] = (0, 0, 0, 0)
    overlay_masked = Image.fromarray(ov_arr, mode="RGBA").resize((HALF_W, HALF_H), Image.Resampling.LANCZOS)

    # Alpha-composite RGB onto base colormap while preserving original alpha (city emissive mask)
    ov_half = np.array(overlay_masked, dtype=np.float32)
    alpha = ov_half[:, :, 3:4] / 255.0
    out_arr = base_arr.copy()
    blended_rgb = base_arr[:, :, :3].astype(np.float32) * (1.0 - alpha) + ov_half[:, :, :3] * alpha
    out_arr[:, :, :3] = np.clip(blended_rgb, 0, 255).astype(np.uint8)
    # Keep original alpha channel intact (night city lights)
    out_arr[:, :, 3] = base_arr[:, :, 3]

    write_dds_rgba(COLORMAP_PATH, Image.fromarray(out_arr, mode="RGBA"))
    print(f"Updated {COLORMAP_PATH} with OTN road textures.")

    # 3. Save cropped side-by-side preview of OTN (colormap roads vs railways.txt province graph)
    ys, xs = np.where(otn_mask_full)
    pad = 24
    x0 = max(0, int(xs.min()) - pad)
    x1 = min(W, int(xs.max()) + pad)
    y0 = max(0, int(ys.min()) - pad)
    y1 = min(H, int(ys.max()) + pad)

    # Left panel: upscaled colormap crop
    cmap_full = Image.fromarray(out_arr[:, :, :3], mode="RGB").resize((W, H), Image.Resampling.BILINEAR)
    left_crop = cmap_full.crop((x0, y0, x1, y1))

    # Right panel: province centroids + railways.txt graph overlaid on dimmed colormap
    right_crop = left_crop.copy()
    right_arr = (np.array(right_crop, dtype=np.float32) * 0.65).astype(np.uint8)
    right_img = Image.fromarray(right_arr, mode="RGB")
    rdraw = ImageDraw.Draw(right_img)

    # Compute province centroids for OTN + rail provinces
    max_p = int(pid_grid.max()) + 1
    flat_p = pid_grid.ravel()
    yy, xx = np.mgrid[0:H, 0:W]
    cnt_p = np.bincount(flat_p, minlength=max_p)
    sum_x = np.bincount(flat_p, weights=xx.ravel(), minlength=max_p)
    sum_y = np.bincount(flat_p, weights=yy.ravel(), minlength=max_p)
    centroids = {}
    for p in land_pids:
        if cnt_p[p] > 0:
            centroids[p] = (sum_x[p] / cnt_p[p], sum_y[p] / cnt_p[p])

    lvl_colors = {
        1: ((190, 178, 150), 2),
        2: ((245, 200, 75), 3),
        3: ((240, 90, 60), 4),
        4: ((235, 240, 250), 4),
    }
    for lvl in (1, 2, 3, 4):
        col, lw = lvl_colors[lvl]
        for provs in tier_trails_map.get(lvl, []):
            pts = [(centroids[p][0] - x0, centroids[p][1] - y0) for p in provs if p in centroids]
            if len(pts) >= 2:
                rdraw.line(pts, fill=col, width=lw)

    cw, ch = left_crop.size
    preview = Image.new("RGB", (cw * 2 + 16, ch + 36), (24, 28, 34))
    preview.paste(left_crop, (0, 36))
    preview.paste(right_img, (cw + 16, 36))
    pdraw = ImageDraw.Draw(preview)
    pdraw.text((10, 10), "OTN Colormap Texture (colormap_rgb_cityemissivemask_a.dds)", fill=(235, 240, 245))
    pdraw.text((cw + 26, 10), "OTN railways.txt Graph (Lvl 4=Rail, 3=Primary, 2=Tertiary, 1=Unclassified)", fill=(235, 240, 245))
    preview.save(PREVIEW_PATH)
    print(f"Saved preview to {PREVIEW_PATH}")


if __name__ == "__main__":
    main()
