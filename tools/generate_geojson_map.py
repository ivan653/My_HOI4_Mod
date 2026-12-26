#!/usr/bin/env python3
"""
Generates a high-detail HOI4 1.20 custom map from OpenStreetMap GeoJSON data
(Prykarpattia / Otyniia region: 24.675..25.060, 48.609..48.775):
- Biome-pure provinces (no province mixes urban, forest, and plains)
- River-respecting provinces (no province crosses a river in rivers.bmp)
- Density ratio 1.0 (urban) : 0.75 (plains) : 0.50 (forest) for both provinces and states
- Multi-source geodesic BFS partitioning inside each biome+river-bounded component
  (guarantees 100% 4-connected provinces and natural lengthwise slicing of railway belts)
- Large settlements (Otyniia, large villages) subdivided into directional/functional states
  (e.g., Otyniia Center, North, South, West, East, Railway; separate Uhornyky, etc.)
- Admin-boundary-aware state naming and Victory Points for all 37 settlements
- Exact railway corridor routing + 100% HOI4 1.20 crash-prevention invariants
"""

import json
import math
import os
import shutil
import struct
from collections import deque
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

GAME_DIR = "/home/ivan/.local/share/Steam/steamapps/common/Hearts of Iron IV"
PROJECT_DIR = "/home/ivan/ImportantFiles/My HOI4 Mod"
GEOJSON_PATH = os.path.join(PROJECT_DIR, "planet_24.515,48.490_25.105,48.802.osm.geojson")
MOD_DIR = os.path.join(PROJECT_DIR, "mod")
MAP_DIR = os.path.join(MOD_DIR, "map")
TERRAIN_DIR = os.path.join(MAP_DIR, "terrain")
STRAT_DIR = os.path.join(MAP_DIR, "strategicregions")
SUPPLY_DIR = os.path.join(MAP_DIR, "supplyareas")
STATES_DIR = os.path.join(MOD_DIR, "history", "states")

LON_MIN, LAT_MIN = 24.515, 48.490
LON_MAX, LAT_MAX = 25.105, 48.802

W, H = 3072, 2048
HALF_W, HALF_H = W // 2, H // 2
TREE_W, TREE_H = 900, 600

RX0, RY0, RX1, RY1 = 546, 236, 2526, 1812

# Exact density ratio: urban = 1.0, plains = 0.75, forest = 0.50
# Target area in pixels per province = BASE / density (~2.5x denser -> ~3700 provinces)
A_URBAN = 200.0
A_PLAINS = A_URBAN / 0.75   # 266.7
A_FOREST = A_URBAN / 0.50   # 400.0

BIOME_SEA = 0
BIOME_WATER = 1
BIOME_URBAN = 2
BIOME_FOREST = 3
BIOME_PLAINS = 4

BIOME_TARGET_AREA = {
    BIOME_URBAN: A_URBAN,
    BIOME_PLAINS: A_PLAINS,
    BIOME_FOREST: A_FOREST,
}

MAJOR_WATERWAYS = {
    "Стримба", "Ворона", "Товмачик", "Чернява", "Добровідка",
    "Велесничка", "Коломийка", "Турка", "Полимський", "Опрашина", "Біленька",
    "Прут", "Бистриця Надвірнянська", "Бистриця Солотвинська", "Пістинька", "Лючка",
}


def lonlat_to_px(lon: float, lat: float):
    x = RX0 + (lon - LON_MIN) / (LON_MAX - LON_MIN) * (RX1 - RX0)
    y = RY0 + (LAT_MAX - lat) / (LAT_MAX - LAT_MIN) * (RY1 - RY0)
    return x, y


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


def save_indexed_bmp_vanilla_header(img: Image.Image, path: str) -> None:
    img.save(path, format="BMP")
    with open(path, "r+b") as f:
        f.seek(46)
        f.write(struct.pack("<II", 0, 0))


def get_vanilla_palette(filename: str):
    return Image.open(os.path.join(GAME_DIR, "map", filename)).getpalette()


def rasterize_polygons(features, predicate, w=W, h=H):
    mask = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(mask)
    for ft in features:
        geom = ft.get("geometry")
        props = ft.get("properties") or {}
        if not geom or not predicate(props, geom):
            continue
        gtype = geom["type"]
        polys = [geom["coordinates"]] if gtype == "Polygon" else (geom["coordinates"] if gtype == "MultiPolygon" else [])
        for poly in polys:
            if not poly or len(poly[0]) < 3:
                continue
            pts = [lonlat_to_px(lon, lat) for lon, lat in poly[0]]
            draw.polygon(pts, fill=255)
            for hole in poly[1:]:
                if len(hole) >= 3:
                    draw.polygon([lonlat_to_px(lon, lat) for lon, lat in hole], fill=0)
    return mask


def generate_distinct_colors(n: int):
    colors = []
    used = {(0, 0, 0), (20, 60, 180), (20, 80, 200), (40, 70, 190), (40, 90, 210)}
    for i in range(n):
        hue = (i * 0.618033988749895) % 1.0
        sat = 0.40 + 0.45 * ((i % 5) / 4.0)
        val = 0.40 + 0.50 * (((i // 5) % 5) / 4.0)
        c = val * sat
        x = c * (1 - abs((hue * 6) % 2 - 1))
        m = val - c
        h6 = hue * 6
        if h6 < 1: r, g, b = c, x, 0
        elif h6 < 2: r, g, b = x, c, 0
        elif h6 < 3: r, g, b = 0, c, x
        elif h6 < 4: r, g, b = 0, x, c
        elif h6 < 5: r, g, b = x, 0, c
        else: r, g, b = c, 0, x
        rgb = (int((r + m) * 255), int((g + m) * 255), int((b + m) * 255))
        while rgb in used or (rgb[0] < 15 and rgb[1] < 15 and rgb[2] < 15):
            rgb = ((rgb[0] + 19) % 235 + 15, (rgb[1] + 37) % 235 + 15, (rgb[2] + 29) % 235 + 15)
        used.add(rgb)
        colors.append(rgb)
    return colors


def find_connected_components_mask(bin_arr: np.ndarray):
    h, w = bin_arr.shape
    visited = np.zeros((h, w), dtype=np.uint8)
    ys, xs = np.nonzero(bin_arr)
    comps = []
    for sy, sx in zip(ys.tolist(), xs.tolist()):
        if visited[sy, sx]:
            continue
        q = deque([(sx, sy)])
        visited[sy, sx] = 1
        comp = []
        while q:
            cx, cy = q.popleft()
            comp.append((cx, cy))
            if cx + 1 < w and not visited[cy, cx + 1] and bin_arr[cy, cx + 1]:
                visited[cy, cx + 1] = 1
                q.append((cx + 1, cy))
            if cx - 1 >= 0 and not visited[cy, cx - 1] and bin_arr[cy, cx - 1]:
                visited[cy, cx - 1] = 1
                q.append((cx - 1, cy))
            if cy + 1 < h and not visited[cy + 1, cx] and bin_arr[cy + 1, cx]:
                visited[cy + 1, cx] = 1
                q.append((cx, cy + 1))
            if cy - 1 >= 0 and not visited[cy - 1, cx] and bin_arr[cy - 1, cx]:
                visited[cy - 1, cx] = 1
                q.append((cx, cy - 1))
        comps.append(comp)
    return comps


def stitch_polylines(polylines, snap_dist=5.0):
    remaining = [list(p) for p in polylines if len(p) >= 2]
    stitched = []
    while remaining:
        cur = remaining.pop(0)
        changed = True
        while changed:
            changed = False
            for i, cand in enumerate(remaining):
                d_ee = math.hypot(cur[-1][0] - cand[0][0], cur[-1][1] - cand[0][1])
                d_er = math.hypot(cur[-1][0] - cand[-1][0], cur[-1][1] - cand[-1][1])
                d_se = math.hypot(cur[0][0] - cand[-1][0], cur[0][1] - cand[-1][1])
                d_sr = math.hypot(cur[0][0] - cand[0][0], cur[0][1] - cand[0][1])
                best = min(d_ee, d_er, d_se, d_sr)
                if best <= snap_dist:
                    if best == d_ee: cur = cur + cand[1:]
                    elif best == d_er: cur = cur + list(reversed(cand))[1:]
                    elif best == d_se: cur = cand[:-1] + cur
                    else: cur = list(reversed(cand))[:-1] + cur
                    remaining.pop(i)
                    changed = True
                    break
        stitched.append(cur)
    return stitched


def poly_len(pts):
    return sum(math.hypot(pts[i+1][0] - pts[i][0], pts[i+1][1] - pts[i][1]) for i in range(len(pts) - 1))


def partition_component_bfs(comp, k, pid_grid, start_pid):
    """
    Partition a 4-connected component `comp` (list of (x, y)) into `k` balanced,
    strictly 4-connected sub-provinces using farthest-point seeding + multi-source BFS.
    """
    if k <= 1 or len(comp) < 2:
        for cx, cy in comp:
            pid_grid[cy, cx] = start_pid
        return start_pid + 1

    # Build local membership set / bounding box array for fast BFS
    xs = [p[0] for p in comp]
    ys = [p[1] for p in comp]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    lw, lh = x1 - x0 + 1, y1 - y0 + 1
    in_comp = np.zeros((lh, lw), dtype=np.uint8)
    for cx, cy in comp:
        in_comp[cy - y0, cx - x0] = 1

    # Subsample points for fast farthest-point seeding (ensure >= 4*k candidates)
    step = max(1, len(comp) // max(600, k * 4))
    sample = comp[::step]
    seeds = [sample[0]]
    min_d2 = np.full(len(sample), 1e18, dtype=np.float64)
    sx_arr = np.array([p[0] for p in sample], dtype=np.float64)
    sy_arr = np.array([p[1] for p in sample], dtype=np.float64)

    for _ in range(k - 1):
        lx, ly = seeds[-1]
        d2 = (sx_arr - lx) ** 2 + (sy_arr - ly) ** 2
        np.minimum(min_d2, d2, out=min_d2)
        best_i = int(np.argmax(min_d2))
        seeds.append(sample[best_i])

    # For large k (> 25), vectorized NumPy nearest-seed inside comp is 100x faster than Python BFS
    if k > 25:
        pts_arr = np.array(comp, dtype=np.float32)  # (M, 2)
        s_arr = np.array(seeds, dtype=np.float32)   # (k, 2)
        labels = np.zeros(len(comp), dtype=np.int32)
        for i0 in range(0, len(comp), 8192):
            i1 = min(len(comp), i0 + 8192)
            dx = pts_arr[i0:i1, 0:1] - s_arr[None, :, 0]
            dy = pts_arr[i0:i1, 1:2] - s_arr[None, :, 1]
            labels[i0:i1] = np.argmin(dx * dx + dy * dy, axis=1) + 1
        used_lbls = sorted(int(v) for v in np.unique(labels) if v > 0)
        lbl_to_pid = {lbl: start_pid + i for i, lbl in enumerate(used_lbls)}
        lut = np.zeros(k + 2, dtype=np.int32)
        for lbl, p_id in lbl_to_pid.items():
            lut[lbl] = p_id
        ys_c = np.array(ys, dtype=np.int32)
        xs_c = np.array(xs, dtype=np.int32)
        pid_grid[ys_c, xs_c] = lut[labels]
        return start_pid + len(used_lbls)

    # For k <= 25 (urban towns, narrow forest belts), 1-pass multi-source BFS guarantees strict geodesic connectivity
    local_label = np.zeros((lh, lw), dtype=np.int32)
    q = deque()
    for idx, (sx, sy) in enumerate(seeds):
        lbl = idx + 1
        if in_comp[sy - y0, sx - x0] and local_label[sy - y0, sx - x0] == 0:
            local_label[sy - y0, sx - x0] = lbl
            q.append((sx - x0, sy - y0, lbl))
    while q:
        cx, cy, lbl = q.popleft()
        if cx + 1 < lw and in_comp[cy, cx + 1] and local_label[cy, cx + 1] == 0:
            local_label[cy, cx + 1] = lbl; q.append((cx + 1, cy, lbl))
        if cx - 1 >= 0 and in_comp[cy, cx - 1] and local_label[cy, cx - 1] == 0:
            local_label[cy, cx - 1] = lbl; q.append((cx - 1, cy, lbl))
        if cy + 1 < lh and in_comp[cy + 1, cx] and local_label[cy + 1, cx] == 0:
            local_label[cy + 1, cx] = lbl; q.append((cx, cy + 1, lbl))
        if cy - 1 >= 0 and in_comp[cy - 1, cx] and local_label[cy - 1, cx] == 0:
            local_label[cy - 1, cx] = lbl; q.append((cx, cy - 1, lbl))

    used_lbls = sorted(int(v) for v in np.unique(local_label) if v > 0)
    lbl_to_pid = {lbl: start_pid + i for i, lbl in enumerate(used_lbls)}
    for cx, cy in comp:
        lbl = int(local_label[cy - y0, cx - x0])
        pid_grid[cy, cx] = lbl_to_pid[lbl]
    return start_pid + len(used_lbls)


def main():
    for d in [MAP_DIR, TERRAIN_DIR, STRAT_DIR, SUPPLY_DIR, STATES_DIR]:
        os.makedirs(d, exist_ok=True)
    for d in [STRAT_DIR, SUPPLY_DIR, STATES_DIR]:
        for fn in os.listdir(d):
            os.remove(os.path.join(d, fn))

    print("Loading GeoJSON:", GEOJSON_PATH)
    with open(GEOJSON_PATH, "r", encoding="utf-8") as f:
        feats = json.load(f)["features"]

    # 1. Extract all 37 settlements
    settlements = []
    for ft in feats:
        geom = ft.get("geometry")
        props = ft.get("properties") or {}
        if geom and geom["type"] == "Point" and props.get("place") in ("city", "town", "village"):
            lon, lat = geom["coordinates"][:2]
            px, py = lonlat_to_px(lon, lat)
            px = max(RX0 + 6, min(RX1 - 7, px))
            py = max(RY0 + 6, min(RY1 - 7, py))
            name_uk = props.get("name") or props.get("name:uk") or "Settlement"
            name_en = props.get("name:en") or name_uk
            try:
                pop = int(str(props.get("population", "200")).replace(" ", "").replace(",", ""))
            except ValueError:
                pop = 200
            settlements.append({
                "place": props["place"],
                "name_uk": name_uk,
                "name_en": name_en,
                "pop": pop,
                "lon": lon,
                "lat": lat,
                "px": px,
                "py": py,
            })
    settlements.sort(key=lambda s: (0 if s["place"] in ("city", "town") else 1, -s["pop"], s["name_en"]))
    print(f"Found {len(settlements)} settlements; capital: {settlements[0]['name_en']} ({settlements[0]['pop']})")

    # 2. Rasterize OSM settlement/administrative boundaries into settlement_admin_grid (-1 = none)
    def norm_uk(name: str) -> str:
        return name.replace("’", "'").replace("`", "'").replace("ʼ", "'").strip().lower()

    uk_to_st_idx = {norm_uk(st["name_uk"]): i for i, st in enumerate(settlements)}
    st_admin_feats = []
    for ft in feats:
        geom = ft.get("geometry")
        props = ft.get("properties") or {}
        if not geom or geom["type"] not in ("Polygon", "MultiPolygon"):
            continue
        if props.get("place") in ("city", "town", "village") or props.get("boundary") == "administrative":
            nm = norm_uk(props.get("name") or props.get("name:uk") or "")
            if nm in uk_to_st_idx:
                st_admin_feats.append((uk_to_st_idx[nm], geom))

    # Rasterize settlement polygons (largest first so smaller villages win any overlap)
    settlement_admin_grid = np.full((H, W), -1, dtype=np.int16)
    poly_masks = []
    for st_idx, geom in st_admin_feats:
        m_img = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(m_img)
        polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
        for poly in polys:
            if not poly or len(poly[0]) < 3:
                continue
            d.polygon([lonlat_to_px(lon, lat) for lon, lat in poly[0]], fill=255)
            for hole in poly[1:]:
                if len(hole) >= 3:
                    d.polygon([lonlat_to_px(lon, lat) for lon, lat in hole], fill=0)
        m_arr = np.array(m_img) > 0
        area = int(m_arr.sum())
        if area > 0:
            poly_masks.append((area, st_idx, m_arr))
    poly_masks.sort(key=lambda x: -x[0])
    for _, st_idx, m_arr in poly_masks:
        settlement_admin_grid[m_arr] = st_idx
    print(f"Rasterized {len(poly_masks)} real settlement boundary polygons.")

    # 3. Rasterize cohesive biomes FIRST (faithful to real landuse=residential & forest polygons)
    print("Rasterizing cohesive biomes (urban, forest, farmland, water, marsh)...")
    yy, xx = np.mgrid[0:H, 0:W]
    in_land = (xx >= RX0) & (xx < RX1) & (yy >= RY0) & (yy < RY1)

    res_img = rasterize_polygons(
        feats, lambda p, g: p.get("landuse") in ("residential", "industrial", "commercial", "retail")
    )
    # Gentle 1px closing fuses tiny street slivers inside residential blocks without bloating borders
    res_closed = np.array(res_img.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))) > 0

    raw_bldg_img = rasterize_polygons(feats, lambda p, g: bool(p.get("building")))
    bldg_tight = np.array(raw_bldg_img.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(3))) > 0

    # Fallback for villages mapped only with highway=residential/living_street (no landuse=residential or buildings in OSM)
    res_road_img = Image.new("L", (W, H), 0)
    res_road_dr = ImageDraw.Draw(res_road_img)
    for feat in feats:
        fp = feat.get("properties") or {}
        if fp.get("highway") not in ("residential", "living_street"):
            continue
        fg = feat.get("geometry") or {}
        fgt = fg.get("type")
        fc = fg.get("coordinates") or []
        flines = [fc] if fgt == "LineString" else (fc if fgt == "MultiLineString" else [])
        for fl in flines:
            if len(fl) >= 2:
                res_road_dr.line([lonlat_to_px(lon, lat) for lon, lat in fl], fill=255, width=9)
    res_road_mask = np.array(res_road_img.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))) > 0

    raw_forest_img = rasterize_polygons(
        feats, lambda p, g: p.get("natural") == "wood" or p.get("landuse") == "forest"
    )
    closed_forest = raw_forest_img.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))
    forest_mask = np.array(closed_forest) > 0

    # Real residential/commercial footprint + tight building & residential-street fallback outside forests
    urban_mask = res_closed | ((bldg_tight | res_road_mask) & (~forest_mask))

    farmland_mask = np.array(rasterize_polygons(
        feats, lambda p, g: p.get("landuse") in ("farmland", "meadow", "orchard") or p.get("natural") == "grassland"
    )) > 0
    water_mask = np.array(rasterize_polygons(
        feats, lambda p, g: p.get("natural") == "water" or p.get("water") in ("lake", "pond", "reservoir", "basin")
    )) > 0
    marsh_mask = np.array(rasterize_polygons(
        feats, lambda p, g: p.get("natural") == "wetland" or "wetland" in p
    )) > 0

    water_mask &= in_land
    urban_mask &= in_land & (~water_mask)
    forest_mask &= in_land & (~water_mask) & (~urban_mask)
    farmland_mask &= in_land & (~water_mask)
    marsh_mask &= in_land & (~water_mask)

    # Build clean biome_grid (0=sea, 1=water, 2=urban, 3=forest, 4=plains)
    biome_grid = np.zeros((H, W), dtype=np.uint8)
    biome_grid[in_land] = BIOME_PLAINS
    biome_grid[forest_mask] = BIOME_FOREST
    biome_grid[urban_mask] = BIOME_URBAN
    biome_grid[water_mask] = BIOME_WATER

    # Remove only tiny isolated biome specks (< 25 px for urban, < 100 px for forest)
    for b_code, min_sz in ((BIOME_URBAN, 25), (BIOME_FOREST, 100)):
        comps = find_connected_components_mask(biome_grid == b_code)
        for comp in comps:
            if len(comp) < min_sz:
                for cx, cy in comp:
                    biome_grid[cy, cx] = BIOME_PLAINS
    # Re-sync masks after speck cleanup
    urban_mask = (biome_grid == BIOME_URBAN)
    forest_mask = (biome_grid == BIOME_FOREST)

    # 4. Paint rivers.bmp BEFORE provinces so rivers act as strict province boundaries!
    # Only outer sea (~in_land) and real large lakes (>= 250 px, which become lake provinces)
    # should be 254 (water) in rivers.bmp; tiny ponds stay 255 so rivers never get chopped!
    print("Tracing major rivers and small streams...")
    real_lake_mask = np.zeros((H, W), dtype=bool)
    for wcomp in find_connected_components_mask(water_mask):
        if len(wcomp) >= 250:
            for wx, wy in wcomp:
                real_lake_mask[wy, wx] = True
    rivers_arr = np.full((H, W), 254, dtype=np.uint8)
    rivers_arr[in_land & (~real_lake_mask)] = 255

    major_raw, small_raw = [], []
    for ft in feats:
        geom = ft.get("geometry")
        props = ft.get("properties") or {}
        if not geom or geom["type"] != "LineString":
            continue
        ww = props.get("waterway")
        name = props.get("name", "")
        if ww not in ("river", "stream", "canal", "drain"):
            continue
        pts = [lonlat_to_px(lon, lat) for lon, lat in geom["coordinates"]]
        inside = [(x, y) for (x, y) in pts if RX0 <= x < RX1 and RY0 <= y < RY1]
        if len(inside) < 2:
            continue
        if ww == "river" or name in MAJOR_WATERWAYS:
            major_raw.append(inside)
        else:
            small_raw.append(inside)

    major_stitched = sorted(stitch_polylines(major_raw, snap_dist=6.0), key=poly_len, reverse=True)
    small_stitched = sorted(stitch_polylines(small_raw, snap_dist=6.0), key=poly_len, reverse=True)

    def make_4conn_path(pts_px, min_step=4.0):
        simp = [pts_px[0]]
        for pt in pts_px[1:-1]:
            if math.hypot(pt[0] - simp[-1][0], pt[1] - simp[-1][1]) >= min_step:
                simp.append(pt)
        simp.append(pts_px[-1])
        path, seen = [], set()
        for i in range(len(simp) - 1):
            x0, y0 = int(round(simp[i][0])), int(round(simp[i][1]))
            x1, y1 = int(round(simp[i + 1][0])), int(round(simp[i + 1][1]))
            cx, cy = x0, y0
            if not path:
                path.append((cx, cy))
                seen.add((cx, cy))
            while (cx, cy) != (x1, y1):
                if abs(x1 - cx) >= abs(y1 - cy):
                    cx += 1 if x1 > cx else -1
                else:
                    cy += 1 if y1 > cy else -1
                if (cx, cy) not in seen:
                    path.append((cx, cy))
                    seen.add((cx, cy))
        return path

    def border_dist(pt):
        x, y = pt
        return min(x - RX0, RX1 - 1 - x, y - RY0, RY1 - 1 - y)

    def find_nearest_water_or_river(ex, ey, max_r=35):
        import heapq
        pq = [(0.0, ex, ey)]
        parent = {(ex, ey): None}
        best_g = {(ex, ey): 0.0}
        while pq:
            _, cx, cy = heapq.heappop(pq)
            if math.hypot(cx - ex, cy - ey) > max_r:
                continue
            for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                if not (0 <= nx < W and 0 <= ny < H):
                    continue
                v = rivers_arr[ny, nx]
                if v == 254 or (3 <= v <= 11):
                    tail = []
                    p = (cx, cy)
                    while p is not None:
                        tail.append(p)
                        p = parent[p]
                    tail.reverse()
                    return tail, ("water" if v == 254 else "river")
                if v == 255:
                    # Slight penalty for keeping straight vs diagonal gives natural gentle curves
                    ng = best_g[(cx, cy)] + 1.0 + 0.001 * abs(abs(nx - ex) - abs(ny - ey))
                    if ng < best_g.get((nx, ny), 1e9):
                        best_g[(nx, ny)] = ng
                        parent[(nx, ny)] = (cx, cy)
                        heapq.heappush(pq, (ng, nx, ny))
        return None, None

    def try_paint_river(pts, is_major=True, _allow_reverse=True):
        if poly_len(pts) < (20.0 if is_major else 12.0):
            return False
        raw_path = make_4conn_path(pts, min_step=4.5 if is_major else 3.5)
        if len(raw_path) < 6:
            return False

        # Trim leading pixels that already touch water or an existing river so source (index 0) is cleanly on land
        start_trim = 0
        while start_trim < len(raw_path) - 6:
            tx, ty = raw_path[start_trim]
            if not (0 <= tx < W and 0 <= ty < H) or rivers_arr[ty, tx] != 255 or any(
                0 <= tx + dx < W and 0 <= ty + dy < H and rivers_arr[ty + dy, tx + dx] != 255
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
            ):
                start_trim += 1
            else:
                break
        raw_path = raw_path[start_trim:]
        if len(raw_path) < 6:
            return False

        # Build strictly 4-connected, loop-free path with zero 2x2 blocks via self-shortcutting
        clean_path = []
        clean_idx = {}
        hit_type = None

        for (px_x, px_y) in raw_path:
            if not (0 <= px_x < W and 0 <= px_y < H):
                break
            cur = rivers_arr[px_y, px_x]
            if cur == 254:
                hit_type = "water"
                break
            if 3 <= cur <= 11:
                hit_type = "river"
                break
            if cur != 255:
                break

            # If this pixel is already adjacent to an earlier pixel of our own path, shortcut the tiny loop!
            if clean_path:
                adj_earlier = [
                    clean_idx[(px_x + dx, px_y + dy)]
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                    if (px_x + dx, px_y + dy) in clean_idx and clean_idx[(px_x + dx, px_y + dy)] < len(clean_path) - 1
                ]
                if adj_earlier:
                    keep_k = min(adj_earlier)
                    for rm_pt in clean_path[keep_k + 1:]:
                        del clean_idx[rm_pt]
                    clean_path = clean_path[:keep_k + 1]

            if (px_x, px_y) in clean_idx:
                continue
            if clean_path and abs(px_x - clean_path[-1][0]) + abs(px_y - clean_path[-1][1]) != 1:
                break

            # Check if adding (px_x, px_y) would form a 2x2 block with existing rivers
            forms_2x2 = False
            for ox in (0, -1):
                for oy in (0, -1):
                    x0, y0 = px_x + ox, px_y + oy
                    if 0 <= x0 < W - 1 and 0 <= y0 < H - 1:
                        cnt = sum(
                            1 for dx in (0, 1) for dy in (0, 1)
                            if ((x0+dx == px_x and y0+dy == px_y) or (x0+dx, y0+dy) in clean_idx or rivers_arr[y0+dy, x0+dx] <= 11)
                        )
                        if cnt == 4:
                            forms_2x2 = True
                            break
                if forms_2x2:
                    break
            if forms_2x2:
                # If we're right next to an existing river, terminate cleanly here as a merge!
                if any(0 <= px_x+dx < W and 0 <= px_y+dy < H and (3 <= rivers_arr[px_y+dy, px_x+dx] <= 11)
                       for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                    hit_type = "river"
                break

            clean_idx[(px_x, px_y)] = len(clean_path)
            clean_path.append((px_x, px_y))

            # If we just stepped adjacent to water or an existing river (after enough length), finish cleanly!
            if len(clean_path) >= 6:
                if any(0 <= px_x+dx < W and 0 <= px_y+dy < H and rivers_arr[px_y+dy, px_x+dx] == 254
                       for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                    hit_type = "water"
                    break
                if any(0 <= px_x+dx < W and 0 <= px_y+dy < H and (3 <= rivers_arr[px_y+dy, px_x+dx] <= 11)
                       for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                    hit_type = "river"
                    break

        if len(clean_path) < 6:
            return try_paint_river(list(reversed(pts)), is_major=is_major, _allow_reverse=False) if _allow_reverse else False

        clean_set = set(clean_path)
        if hit_type is None:
            ex, ey = clean_path[-1]
            tail, ttype = find_nearest_water_or_river(ex, ey, max_r=120 if (is_major or poly_len(pts) >= 200.0) else 55)
            if tail is None:
                return try_paint_river(list(reversed(pts)), is_major=is_major, _allow_reverse=False) if _allow_reverse else False
            hit_type = ttype
            for (tx, ty) in tail[1:]:
                if (tx, ty) in clean_set:
                    return False
                for ox in (0, -1):
                    for oy in (0, -1):
                        x0, y0 = tx + ox, ty + oy
                        if 0 <= x0 < W - 1 and 0 <= y0 < H - 1:
                            cnt = sum(
                                1 for dx in (0, 1) for dy in (0, 1)
                                if ((x0+dx == tx and y0+dy == ty) or (x0+dx, y0+dy) in clean_set or rivers_arr[y0+dy, x0+dx] <= 11)
                            )
                            if cnt == 4:
                                return False
                if abs(tx - clean_path[-1][0]) + abs(ty - clean_path[-1][1]) != 1:
                    return False
                clean_path.append((tx, ty))
                clean_set.add((tx, ty))

        sx0, sy0 = clean_path[0]
        if any(0 <= sx0+dx < W and 0 <= sy0+dy < H and rivers_arr[sy0+dy, sx0+dx] != 255
               for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            return False

        ex, ey = clean_path[-1]
        if hit_type == "water":
            if not any(0 <= ex+dx < W and 0 <= ey+dy < H and rivers_arr[ey+dy, ex+dx] == 254
                       for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                return False
        else:
            if not any(0 <= ex+dx < W and 0 <= ey+dy < H and (3 <= rivers_arr[ey+dy, ex+dx] <= 11)
                       for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                return False

        n = len(clean_path)
        for idx, (px_x, px_y) in enumerate(clean_path):
            if idx == 0:
                rivers_arr[px_y, px_x] = 0
            elif idx == n - 1 and hit_type == "river":
                rivers_arr[px_y, px_x] = 1
            else:
                if not is_major:
                    rivers_arr[px_y, px_x] = 3
                else:
                    frac = idx / max(1, n - 1)
                    rivers_arr[px_y, px_x] = 3 if frac < 0.3 else (4 if frac < 0.65 else 5)
        return True

    major_cnt = sum(1 for pts in major_stitched if try_paint_river(pts, is_major=True))
    small_cnt = 0
    painted_small = set()
    # Up to 12 passes so deep tributary chains (e.g. Vorona -> Bilenka -> Oprashyna/Chornyi/Babianka) connect cleanly
    for _pass in range(12):
        added_this_pass = 0
        for i_s, pts in enumerate(small_stitched):
            if i_s in painted_small:
                continue
            if try_paint_river(pts, is_major=False):
                painted_small.add(i_s)
                small_cnt += 1
                added_this_pass += 1
        if added_this_pass == 0:
            break
    print(f"Painted {major_cnt} major rivers + {small_cnt} small streams/canals.")
    rivers_img = Image.fromarray(rivers_arr, mode="P")
    rivers_img.putpalette(get_vanilla_palette("rivers.bmp"))
    save_indexed_bmp_vanilla_header(rivers_img, os.path.join(MAP_DIR, "rivers.bmp"))

    # 5. Partition land into biome-pure, river-respecting provinces!
    print("Partitioning biome-pure, river-bounded provinces (1.0 : 0.75 : 0.50 density)...")
    pid_grid = np.zeros((H, W), dtype=np.int32)
    sea_split_hi = int(W * 0.73)
    sea_split_lo = int(W * 0.27)
    pid_grid[(~in_land) & (yy < RY0) & (xx < sea_split_hi)] = 1
    pid_grid[(~in_land) & (yy >= RY1) & (xx > sea_split_lo)] = 2
    pid_grid[(~in_land) & ((xx < RX0) | ((yy >= RY1) & (xx <= sea_split_lo)))] = 3
    pid_grid[(~in_land) & ((xx >= RX1) | ((yy < RY0) & (xx >= sea_split_hi)))] = 4

    river_barrier = (rivers_arr <= 11)
    next_pid = 5
    pid_biome = {}  # pid -> BIOME_*

    # Partition each land biome separately with river_barrier as strict wall
    # For BIOME_URBAN, also respect real OSM settlement_admin_grid boundaries!
    for b_code in (BIOME_URBAN, BIOME_FOREST, BIOME_PLAINS):
        target_a = BIOME_TARGET_AREA[b_code]
        mask_b = (biome_grid == b_code) & (~river_barrier)
        if b_code == BIOME_URBAN:
            comps = []
            for adm_id in np.unique(settlement_admin_grid[mask_b]).tolist():
                comps.extend(find_connected_components_mask(mask_b & (settlement_admin_grid == adm_id)))
        else:
            comps = find_connected_components_mask(mask_b)
        for comp in comps:
            if len(comp) < 40:
                continue  # tiny slivers absorbed in next pass
            k = max(1, int(round(len(comp) / target_a)))
            old_next = next_pid
            next_pid = partition_component_bfs(comp, k, pid_grid, next_pid)
            for p in range(old_next, next_pid):
                pid_biome[p] = b_code

    # Promote largest interior lakes (>= 250 px) to real lake provinces
    lake_ids = []
    water_comps = sorted(find_connected_components_mask(water_mask), key=len, reverse=True)
    for comp in water_comps:
        if len(comp) < 250 or len(lake_ids) >= 6:
            break
        xs_c = [c[0] for c in comp]
        ys_c = [c[1] for c in comp]
        if min(xs_c) <= RX0 + 4 or max(xs_c) >= RX1 - 5 or min(ys_c) <= RY0 + 4 or max(ys_c) >= RY1 - 5:
            continue
        for cx, cy in comp:
            pid_grid[cy, cx] = next_pid
        pid_biome[next_pid] = BIOME_WATER
        lake_ids.append(next_pid)
        next_pid += 1

    # Fill remaining unassigned land/river/small-pond pixels via BFS from assigned land provinces
    q_fill = deque()
    ys_u, xs_u = np.nonzero((pid_grid == 0) & in_land)
    # Seed BFS from boundary of assigned land provinces
    assigned_land = (pid_grid >= 5) & (~np.isin(pid_grid, lake_ids))
    # Find assigned pixels adjacent to unassigned
    pad = np.pad(pid_grid == 0, 1, mode="constant", constant_values=False)
    has_unassigned_nb = pad[:-2, 1:-1] | pad[2:, 1:-1] | pad[1:-1, :-2] | pad[1:-1, 2:]
    sy_f, sx_f = np.nonzero(assigned_land & has_unassigned_nb)
    for y_i, x_i in zip(sy_f.tolist(), sx_f.tolist()):
        q_fill.append((x_i, y_i, int(pid_grid[y_i, x_i])))

    while q_fill:
        cx, cy, pid = q_fill.popleft()
        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            if RX0 <= nx < RX1 and RY0 <= ny < RY1 and pid_grid[ny, nx] == 0:
                pid_grid[ny, nx] = pid
                q_fill.append((nx, ny, pid))

    # If any pixel is completely enclosed inside a lake, fill it from any adjacent non-zero province
    if int((pid_grid == 0).sum()) > 0:
        q_rem = deque()
        pad2 = np.pad(pid_grid == 0, 1, mode="constant", constant_values=False)
        has_u2 = pad2[:-2, 1:-1] | pad2[2:, 1:-1] | pad2[1:-1, :-2] | pad2[1:-1, 2:]
        sy2, sx2 = np.nonzero((pid_grid > 0) & has_u2)
        for y_i, x_i in zip(sy2.tolist(), sx2.tolist()):
            q_rem.append((x_i, y_i, int(pid_grid[y_i, x_i])))
        while q_rem:
            cx, cy, pid = q_rem.popleft()
            for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                if 0 <= nx < W and 0 <= ny < H and pid_grid[ny, nx] == 0:
                    pid_grid[ny, nx] = pid
                    q_rem.append((nx, ny, pid))

    assert int((pid_grid == 0).sum()) == 0, "Unassigned pixels remain!"

    # Absorb any tiny provinces (< 50 px) into a same-biome neighbor (or any land neighbor)
    lake_set = set(lake_ids)
    sea_set = {1, 2, 3, 4}

    def compact_and_clean():
        # 1. Resolve X-crossings
        for _ in range(6):
            tl, tr = pid_grid[:-1, :-1], pid_grid[:-1, 1:]
            bl, br = pid_grid[1:, :-1], pid_grid[1:, 1:]
            xcross = (tl != tr) & (tl != bl) & (tl != br) & (tr != bl) & (tr != br) & (bl != br)
            ys_x, xs_x = np.nonzero(xcross)
            if len(ys_x) == 0:
                break
            for yx, xx_i in zip(ys_x.tolist(), xs_x.tolist()):
                pid_grid[yx, xx_i] = pid_grid[yx, xx_i + 1]

        # 2. Fast O(W*H) single-pass connected components per province to absorb disconnected fragments
        visited = np.zeros((H, W), dtype=np.uint8)
        comps_by_pid = {}
        for y in range(RY0, RY1):
            for x in range(RX0, RX1):
                if visited[y, x]:
                    continue
                pid = int(pid_grid[y, x])
                q = deque([(x, y)])
                visited[y, x] = 1
                comp = []
                while q:
                    cx, cy = q.popleft()
                    comp.append((cx, cy))
                    if cx + 1 < RX1 and not visited[cy, cx + 1] and pid_grid[cy, cx + 1] == pid:
                        visited[cy, cx + 1] = 1; q.append((cx + 1, cy))
                    if cx - 1 >= RX0 and not visited[cy, cx - 1] and pid_grid[cy, cx - 1] == pid:
                        visited[cy, cx - 1] = 1; q.append((cx - 1, cy))
                    if cy + 1 < RY1 and not visited[cy + 1, cx] and pid_grid[cy + 1, cx] == pid:
                        visited[cy + 1, cx] = 1; q.append((cx, cy + 1))
                    if cy - 1 >= RY0 and not visited[cy - 1, cx] and pid_grid[cy - 1, cx] == pid:
                        visited[cy - 1, cx] = 1; q.append((cx, cy - 1))
                comps_by_pid.setdefault(pid, []).append(comp)

        for pid, clist in comps_by_pid.items():
            if len(clist) > 1:
                clist.sort(key=len, reverse=True)
                for small_c in clist[1:]:
                    # Find majority adjacent pid
                    nb_pid = None
                    for cx, cy in small_c:
                        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                            if 0 <= nx < W and 0 <= ny < H and pid_grid[ny, nx] != pid:
                                nb_pid = int(pid_grid[ny, nx])
                                break
                        if nb_pid is not None:
                            break
                    if nb_pid is not None:
                        for cx, cy in small_c:
                            pid_grid[cy, cx] = nb_pid

    compact_and_clean()

    # Re-index provinces cleanly 1..N (1..4 sea, 5..M land, M+1..N lakes)
    present_pids = sorted(int(v) for v in np.unique(pid_grid))
    old_to_new = {1: 1, 2: 2, 3: 3, 4: 4}
    new_pid_biome = {1: BIOME_SEA, 2: BIOME_SEA, 3: BIOME_SEA, 4: BIOME_SEA}
    cur_new = 5
    new_lake_ids = []
    for old_p in present_pids:
        if old_p in sea_set:
            continue
        if old_p in lake_set:
            continue
        old_to_new[old_p] = cur_new
        new_pid_biome[cur_new] = pid_biome.get(old_p, BIOME_PLAINS)
        cur_new += 1
    for old_p in present_pids:
        if old_p in lake_set:
            old_to_new[old_p] = cur_new
            new_pid_biome[cur_new] = BIOME_WATER
            new_lake_ids.append(cur_new)
            cur_new += 1

    remap_lut = np.zeros(max(present_pids) + 1, dtype=np.int32)
    for k, v in old_to_new.items():
        remap_lut[k] = v
    pid_grid = remap_lut[pid_grid]
    lake_ids = new_lake_ids
    lake_set = set(lake_ids)
    pid_biome = new_pid_biome
    all_pids = sorted(int(v) for v in np.unique(pid_grid))
    land_pids = [p for p in all_pids if p not in sea_set and p not in lake_set]

    # Fast vectorized O(W*H) bounding-box computation for all provinces at once!
    def get_boxes():
        max_p = int(pid_grid.max()) + 1
        x_min = np.full(max_p, W, dtype=np.int32)
        x_max = np.full(max_p, -1, dtype=np.int32)
        y_min = np.full(max_p, H, dtype=np.int32)
        y_max = np.full(max_p, -1, dtype=np.int32)
        flat_p = pid_grid.ravel()
        flat_x = xx.ravel()
        flat_y = yy.ravel()
        np.minimum.at(x_min, flat_p, flat_x)
        np.maximum.at(x_max, flat_p, flat_x)
        np.minimum.at(y_min, flat_p, flat_y)
        np.maximum.at(y_max, flat_p, flat_y)
        boxes = {}
        for pid in all_pids:
            if x_max[pid] >= 0:
                x0, x1 = int(x_min[pid]), int(x_max[pid])
                y0, y1 = int(y_min[pid]), int(y_max[pid])
                boxes[pid] = (x0, y0, x1, y1, x0 + (x1 - x0 + 1) // 2)
        return boxes

    for _ in range(40):
        boxes = get_boxes()
        # Check ONLY adjacent province pairs for duplicate center_x (prevents HOI4 SIGFPE)
        diff_h = pid_grid[:, :-1] != pid_grid[:, 1:]
        diff_v = pid_grid[:-1, :] != pid_grid[1:, :]
        adj_pairs = set()
        for u, v in zip(pid_grid[:, :-1][diff_h].tolist(), pid_grid[:, 1:][diff_h].tolist()):
            if u < v: adj_pairs.add((u, v))
            else: adj_pairs.add((v, u))
        for u, v in zip(pid_grid[:-1, :][diff_v].tolist(), pid_grid[1:, :][diff_v].tolist()):
            if u < v: adj_pairs.add((u, v))
            else: adj_pairs.add((v, u))

        dups = set()
        for u, v in adj_pairs:
            if u in boxes and v in boxes and boxes[u][4] == boxes[v][4]:
                # Pick the land province to nudge
                target = v if (v >= 5 and v not in lake_set) else u
                if target >= 5 and target not in lake_set:
                    dups.add(target)
        if not dups:
            break
        for pid in dups:
            x0, y0, x1, y1, cx = boxes[pid]
            nudged = False
            ys_edge = np.nonzero(pid_grid[y0:y1+1, x1] == pid)[0] + y0
            if len(ys_edge) > 0 and x1 + 2 < RX1:
                ymid = int(ys_edge[len(ys_edge) // 2])
                if pid_grid[ymid, x1 + 1] >= 5 and pid_grid[ymid, x1 + 2] >= 5:
                    pid_grid[ymid, x1 + 1] = pid
                    pid_grid[ymid, x1 + 2] = pid
                    nudged = True
            if not nudged:
                ys_edge = np.nonzero(pid_grid[y0:y1+1, x0] == pid)[0] + y0
                if len(ys_edge) > 0 and x0 - 2 > RX0:
                    ymid = int(ys_edge[len(ys_edge) // 2])
                    if pid_grid[ymid, x0 - 1] >= 5 and pid_grid[ymid, x0 - 2] >= 5:
                        pid_grid[ymid, x0 - 1] = pid
                        pid_grid[ymid, x0 - 2] = pid

    compact_and_clean()
    all_pids = sorted(int(v) for v in np.unique(pid_grid))
    land_pids = [p for p in all_pids if p not in sea_set and p not in lake_set]
    boxes = get_boxes()
    print(f"Total provinces: {len(all_pids)} (urban={sum(1 for p in land_pids if pid_biome[p]==BIOME_URBAN)}, "
          f"plains={sum(1 for p in land_pids if pid_biome[p]==BIOME_PLAINS)}, "
          f"forest={sum(1 for p in land_pids if pid_biome[p]==BIOME_FOREST)}, lakes={len(lake_ids)}, sea=4)")

    # 6. Save provinces.bmp, heightmap.bmp, terrain.bmp, cities.bmp, trees.bmp, world_normal.bmp, DDS colormaps
    sea_colors = {1: (20, 60, 180), 2: (20, 80, 200), 3: (40, 70, 190), 4: (40, 90, 210)}
    other_pids = [p for p in all_pids if p not in sea_colors]
    palette_rgb = generate_distinct_colors(len(other_pids))
    pid_to_rgb = dict(sea_colors)
    for pid, rgb in zip(other_pids, palette_rgb):
        pid_to_rgb[pid] = rgb
    rgb_lut = np.zeros((max(all_pids) + 1, 3), dtype=np.uint8)
    for pid, rgb in pid_to_rgb.items():
        rgb_lut[pid] = rgb
    Image.fromarray(rgb_lut[pid_grid], mode="RGB").save(os.path.join(MAP_DIR, "provinces.bmp"), format="BMP")

    terrain_arr = np.full((H, W), 15, dtype=np.uint8)
    terrain_arr[in_land] = 0
    terrain_arr[forest_mask] = 1
    terrain_arr[marsh_mask] = 9
    terrain_arr[urban_mask] = 13
    terrain_arr[water_mask] = 14
    terrain_img = Image.fromarray(terrain_arr, mode="P")
    terrain_img.putpalette(get_vanilla_palette("terrain.bmp"))
    save_indexed_bmp_vanilla_header(terrain_img, os.path.join(MAP_DIR, "terrain.bmp"))

    dem_cache_path = os.path.join(PROJECT_DIR, "tools", "dem_cache.npy")
    if os.path.exists(dem_cache_path):
        from fetch_heightmap import build_heightmap_and_normals
        build_heightmap_and_normals(dem_cache_path)
    else:
        height_arr = np.full((H, W), 85, dtype=np.uint8)
        height_arr[in_land & (~water_mask)] = 110
        Image.fromarray(height_arr, mode="L").save(os.path.join(MAP_DIR, "heightmap.bmp"), format="BMP")
        Image.new("RGB", (HALF_W, HALF_H), (128, 128, 255)).save(os.path.join(MAP_DIR, "world_normal.bmp"), format="BMP")

    cities_arr = np.full((H, W), 15, dtype=np.uint8)
    cities_arr[in_land] = 0
    cities_arr[urban_mask] = 13
    cities_img = Image.fromarray(cities_arr, mode="P")
    cities_img.putpalette(get_vanilla_palette("cities.bmp"))
    save_indexed_bmp_vanilla_header(cities_img, os.path.join(MAP_DIR, "cities.bmp"))

    forest_small = np.array(
        Image.fromarray((forest_mask.astype(np.uint8) * 255), mode="L").resize((TREE_W, TREE_H), Image.NEAREST)
    ) > 0
    trees_arr = np.zeros((TREE_H, TREE_W), dtype=np.uint8)
    ty, tx = np.mgrid[0:TREE_H, 0:TREE_W]
    trees_arr[forest_small & (((tx + ty) % 2) == 0)] = 4
    trees_arr[forest_small & (((tx + ty) % 2) == 1)] = 7
    trees_img = Image.fromarray(trees_arr, mode="P")
    trees_img.putpalette(get_vanilla_palette("trees.bmp"))
    save_indexed_bmp_vanilla_header(trees_img, os.path.join(MAP_DIR, "trees.bmp"))

    def down2(m):
        return np.array(Image.fromarray((m.astype(np.uint8) * 255), mode="L").resize((HALF_W, HALF_H), Image.NEAREST)) > 0

    cmap_arr = np.zeros((HALF_H, HALF_W, 4), dtype=np.uint8)
    cmap_arr[:, :] = (28, 60, 108, 0)
    cmap_arr[down2(in_land)] = (92, 128, 64, 0)
    cmap_arr[down2(farmland_mask)] = (114, 138, 72, 0)
    cmap_arr[down2(marsh_mask)] = (72, 96, 58, 0)
    cmap_arr[down2(forest_mask)] = (44, 82, 40, 0)
    cmap_arr[down2(urban_mask)] = (142, 134, 118, 35)
    cmap_arr[down2(water_mask)] = (38, 92, 144, 0)
    write_dds_rgba(os.path.join(TERRAIN_DIR, "colormap_rgb_cityemissivemask_a.dds"), Image.fromarray(cmap_arr, mode="RGBA"))
    write_dds_rgba(os.path.join(TERRAIN_DIR, "colormap_water_0.dds"), Image.new("RGBA", (HALF_W, HALF_H), (28, 74, 122, 255)))
    write_dds_rgba(os.path.join(TERRAIN_DIR, "fow_rgb_waterspec_a.dds"), Image.new("RGBA", (HALF_W, HALF_H), (90, 100, 110, 128)))

    # 7. Compute province adjacency & centroids
    adj = {pid: set() for pid in all_pids}
    diff_h = pid_grid[:, :-1] != pid_grid[:, 1:]
    for u, v in zip(pid_grid[:, :-1][diff_h].tolist(), pid_grid[:, 1:][diff_h].tolist()):
        adj[u].add(v); adj[v].add(u)
    diff_v = pid_grid[:-1, :] != pid_grid[1:, :]
    for u, v in zip(pid_grid[:-1, :][diff_v].tolist(), pid_grid[1:, :][diff_v].tolist()):
        adj[u].add(v); adj[v].add(u)

    max_p = int(pid_grid.max()) + 1
    flat_p = pid_grid.ravel()
    cnt_p = np.bincount(flat_p, minlength=max_p)
    sum_x = np.bincount(flat_p, weights=xx.ravel(), minlength=max_p)
    sum_y = np.bincount(flat_p, weights=yy.ravel(), minlength=max_p)
    centroids = {}
    centroids_px = {}
    for pid in all_pids:
        mx = float(sum_x[pid] / max(1, cnt_p[pid]))
        my = float(sum_y[pid] / max(1, cnt_p[pid]))
        centroids_px[pid] = (mx, my)
        centroids[pid] = (mx, float((H - 1) - my))

    # 8. Write definition.csv
    def_lines = ["0;0;0;0;land;false;unknown;0"]
    for pid in all_pids:
        r, g, b = pid_to_rgb[pid]
        if pid in sea_set:
            coastal = "true" if any(nb in land_pids for nb in adj[pid]) else "false"
            def_lines.append(f"{pid};{r};{g};{b};sea;{coastal};ocean;0")
        elif pid in lake_set:
            def_lines.append(f"{pid};{r};{g};{b};lake;false;lakes;1")
        else:
            coastal = "true" if any(nb in sea_set for nb in adj[pid]) else "false"
            b_code = pid_biome[pid]
            terr = "urban" if b_code == BIOME_URBAN else ("forest" if b_code == BIOME_FOREST else "plains")
            def_lines.append(f"{pid};{r};{g};{b};land;{coastal};{terr};1")
    with open(os.path.join(MAP_DIR, "definition.csv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(def_lines) + "\n")

    # 9. Extract railway track & map to provinces
    rail_raw = []
    for ft in feats:
        geom = ft.get("geometry")
        props = ft.get("properties") or {}
        if geom and geom["type"] == "LineString" and props.get("railway") == "rail":
            pts = [lonlat_to_px(lon, lat) for lon, lat in geom["coordinates"]]
            inside = [(x, y) for (x, y) in pts if RX0 + 2 <= x < RX1 - 2 and RY0 + 2 <= y < RY1 - 2]
            if len(inside) >= 2:
                rail_raw.append(inside)
    rail_stitched = sorted(stitch_polylines(rail_raw, snap_dist=8.0), key=poly_len, reverse=True)
    main_rail_pts = rail_stitched[0] if rail_stitched else []
    if main_rail_pts and main_rail_pts[0][0] > main_rail_pts[-1][0]:
        main_rail_pts = list(reversed(main_rail_pts))

    rail_provs_set = set()
    rail_seq_raw = []
    for (rx, ry) in main_rail_pts:
        ix, iy = int(round(rx)), int(round(ry))
        if RX0 <= ix < RX1 and RY0 <= iy < RY1:
            pid = int(pid_grid[iy, ix])
            if pid in land_pids:
                rail_provs_set.add(pid)
                if not rail_seq_raw or rail_seq_raw[-1] != pid:
                    rail_seq_raw.append(pid)

    land_set = set(land_pids)
    def bfs_land(start_p, end_p):
        q = deque([[start_p]])
        vis = {start_p}
        while q:
            path = q.popleft()
            if path[-1] == end_p:
                return path
            for nb in sorted(adj[path[-1]]):
                if nb in land_set and nb not in vis:
                    vis.add(nb)
                    q.append(path + [nb])
        return None

    clean_rail = []
    if len(rail_seq_raw) >= 2:
        full_rail = [rail_seq_raw[0]]
        for wp in rail_seq_raw[1:]:
            if wp == full_rail[-1]:
                continue
            if wp in adj[full_rail[-1]]:
                full_rail.append(wp)
            else:
                seg = bfs_land(full_rail[-1], wp)
                if seg:
                    full_rail.extend(seg[1:])
        for p in full_rail:
            if p in clean_rail:
                clean_rail = clean_rail[: clean_rail.index(p) + 1]
            else:
                clean_rail.append(p)

    # 10. Map each settlement STRICTLY to its urban province (within 45px) if one exists!
    settlement_pid = {}
    used_vp_pids = set()
    for idx, st in enumerate(settlements):
        ix, iy = int(round(st["px"])), int(round(st["py"]))
        cand = int(pid_grid[iy, ix])
        if cand in land_set and pid_biome[cand] == BIOME_URBAN and cand not in used_vp_pids:
            settlement_pid[idx] = cand
            used_vp_pids.add(cand)
            continue
        # Search nearest unused urban province within 45px first
        urban_cands = [
            p for p in land_pids
            if pid_biome[p] == BIOME_URBAN and p not in used_vp_pids
            and math.hypot(centroids_px[p][0] - st["px"], centroids_px[p][1] - st["py"]) <= 45.0
        ]
        if urban_cands:
            urban_cands.sort(key=lambda p: math.hypot(centroids_px[p][0] - st["px"], centroids_px[p][1] - st["py"]))
            cand = urban_cands[0]
        else:
            cands = [p for p in land_pids if p not in used_vp_pids]
            cands.sort(key=lambda p: math.hypot(centroids_px[p][0] - st["px"], centroids_px[p][1] - st["py"]))
            cand = cands[0]
        settlement_pid[idx] = cand
        used_vp_pids.add(cand)
    otyniia_pid = settlement_pid[0]

    # 11. Build Biome-Pure, Admin-Aware States with 1.0 : 0.75 : 0.50 density
    #     + Subdivide large settlements (Otyniia -> Center/North/South/West/East/Railway; big villages -> districts)
    # Assign each land province to its real OSM settlement polygon FIRST, falling back to nearest settlement point
    prov_nearest_st = {}
    for pid in land_pids:
        x0, y0, x1, y1, _ = boxes[pid]
        sub_pid = pid_grid[y0:y1+1, x0:x1+1] == pid
        admin_vals = settlement_admin_grid[y0:y1+1, x0:x1+1][sub_pid]
        valid_admin = admin_vals[admin_vals >= 0]
        if len(valid_admin) > 0:
            vals, cnts = np.unique(valid_admin, return_counts=True)
            prov_nearest_st[pid] = int(vals[np.argmax(cnts)])
        else:
            cx, cy = centroids_px[pid]
            best_i = min(range(len(settlements)), key=lambda i: math.hypot(cx - settlements[i]["px"], cy - settlements[i]["py"]))
            prov_nearest_st[pid] = best_i

    states = []  # list of dicts: {"name": str, "biome": int, "provs": list[int]}
    assigned_to_state = set()

    # 11a. Subdivide Otyniia's urban provinces into named districts (Center, Railway, North, South, West, East)
    ot_st = settlements[0]
    ot_urban = [p for p in land_pids if pid_biome[p] == BIOME_URBAN and prov_nearest_st[p] == 0]
    if len(ot_urban) >= 4:
        ot_groups = {"Center": [], "Railway": [], "North": [], "South": [], "West": [], "East": []}
        for p in ot_urban:
            cx, cy = centroids_px[p]
            dx, dy = cx - ot_st["px"], cy - ot_st["py"]
            if p == otyniia_pid:
                ot_groups["Center"].append(p)
            elif p in rail_provs_set:
                ot_groups["Railway"].append(p)
            elif math.hypot(dx, dy) < 28:
                ot_groups["Center"].append(p)
            elif abs(dy) >= abs(dx):
                ot_groups["North" if dy < 0 else "South"].append(p)
            else:
                ot_groups["West" if dx < 0 else "East"].append(p)
        # Put Otyniia Center FIRST so it becomes State 1 (Capital!)
        for gname in ("Center", "Railway", "North", "South", "West", "East"):
            if ot_groups[gname]:
                states.append({"name": f"Otyniia {gname}", "biome": BIOME_URBAN, "provs": ot_groups[gname]})
                assigned_to_state.update(ot_groups[gname])
    else:
        states.append({"name": "Otyniia", "biome": BIOME_URBAN, "provs": ot_urban if ot_urban else [otyniia_pid]})
        assigned_to_state.update(states[-1]["provs"])

    # 11b. Group remaining urban provinces by settlement (subdividing large villages with >= 5 urban provs)
    for idx in range(1, len(settlements)):
        st = settlements[idx]
        u_provs = [p for p in land_pids if p not in assigned_to_state and pid_biome[p] == BIOME_URBAN and prov_nearest_st[p] == idx]
        if not u_provs:
            continue
        if len(u_provs) >= 5:
            # Split into North/South or West/East depending on spread
            xs_u = [centroids_px[p][0] for p in u_provs]
            ys_u = [centroids_px[p][1] for p in u_provs]
            if (max(xs_u) - min(xs_u)) >= (max(ys_u) - min(ys_u)):
                mid = sum(xs_u) / len(xs_u)
                g1 = [p for p in u_provs if centroids_px[p][0] < mid]
                g2 = [p for p in u_provs if centroids_px[p][0] >= mid]
                if g1: states.append({"name": f"{st['name_en']} West", "biome": BIOME_URBAN, "provs": g1})
                if g2: states.append({"name": f"{st['name_en']} East", "biome": BIOME_URBAN, "provs": g2})
            else:
                mid = sum(ys_u) / len(ys_u)
                g1 = [p for p in u_provs if centroids_px[p][1] < mid]
                g2 = [p for p in u_provs if centroids_px[p][1] >= mid]
                if g1: states.append({"name": f"{st['name_en']} North", "biome": BIOME_URBAN, "provs": g1})
                if g2: states.append({"name": f"{st['name_en']} South", "biome": BIOME_URBAN, "provs": g2})
        else:
            states.append({"name": st["name_en"], "biome": BIOME_URBAN, "provs": u_provs})
        assigned_to_state.update(u_provs)

    # 11c. Group Forest and Plains provinces into compact, well-shaped pure-biome states (~7-8 provs per state)
    # Uses farthest-point seeding + simultaneous multi-source BFS on the province adjacency graph
    # so large shapeless fields between settlements split into 2-3 clean, compact states!
    def adj_connected_components(prov_list):
        pset = set(prov_list)
        vis_l = set()
        out = []
        for sp in prov_list:
            if sp in vis_l:
                continue
            c = []
            ql = deque([sp])
            vis_l.add(sp)
            while ql:
                u = ql.popleft()
                c.append(u)
                for nb in adj[u]:
                    if nb in pset and nb not in vis_l:
                        vis_l.add(nb)
                        ql.append(nb)
            out.append(c)
        return out

    def group_biome_into_states(b_code, suffix, target_provs_per_state=8):
        rem = [p for p in land_pids if p not in assigned_to_state and pid_biome[p] == b_code]
        name_counts = {}
        for comp in adj_connected_components(rem):
            n_c = len(comp)
            k = max(1, int(round(n_c / float(target_provs_per_state))))
            if k == 1:
                chunks = [comp]
            else:
                # Farthest-point seeding inside comp
                seeds = [min(comp, key=lambda p: (centroids_px[p][1], centroids_px[p][0]))]
                min_d = {p: math.hypot(centroids_px[p][0] - centroids_px[seeds[0]][0],
                                       centroids_px[p][1] - centroids_px[seeds[0]][1]) for p in comp}
                for _ in range(1, k):
                    nxt = max(comp, key=lambda p: min_d[p])
                    seeds.append(nxt)
                    sx, sy = centroids_px[nxt]
                    for p in comp:
                        d = math.hypot(centroids_px[p][0] - sx, centroids_px[p][1] - sy)
                        if d < min_d[p]:
                            min_d[p] = d
                # Simultaneous multi-source BFS guarantees every chunk is connected & compact
                comp_set = set(comp)
                owner_ch = {}
                q_ms = deque()
                for ci, sp in enumerate(seeds):
                    owner_ch[sp] = ci
                    q_ms.append((sp, ci))
                while q_ms:
                    u, ci = q_ms.popleft()
                    sx, sy = centroids_px[seeds[ci]]
                    nbs = [nb for nb in adj[u] if nb in comp_set and nb not in owner_ch]
                    nbs.sort(key=lambda nb: math.hypot(centroids_px[nb][0] - sx, centroids_px[nb][1] - sy))
                    for nb in nbs:
                        owner_ch[nb] = ci
                        q_ms.append((nb, ci))
                raw_chunks = [[] for _ in range(k)]
                for p, ci in owner_ch.items():
                    raw_chunks[ci].append(p)
                chunks = [ch for ch in raw_chunks if ch]

            for chunk in chunks:
                for sub_ch in adj_connected_components(chunk):
                    st_votes = {}
                    for p in sub_ch:
                        si = prov_nearest_st[p]
                        st_votes[si] = st_votes.get(si, 0) + 1
                    top_si = max(st_votes.items(), key=lambda kv: kv[1])[0]
                    base_name = f"{settlements[top_si]['name_en']} {suffix}"
                    name_counts[base_name] = name_counts.get(base_name, 0) + 1
                    final_name = base_name if name_counts[base_name] == 1 else f"{base_name} {name_counts[base_name]}"
                    states.append({"name": final_name, "biome": b_code, "provs": sub_ch})
                    assigned_to_state.update(sub_ch)

    group_biome_into_states(BIOME_FOREST, "Forest", target_provs_per_state=8)
    group_biome_into_states(BIOME_PLAINS, "Fields", target_provs_per_state=7)

    # 11d. ZERO-ENCLAVE GUARANTEE: ensure EVERY state (urban, forest, plains) is a single connected component!
    # If an urban state (like Sidlyshche North) was split across fields/rivers into disconnected islands,
    # create a separate district state for each disconnected island so NO enclaves exist.
    used_state_names = set()
    clean_states = []
    for st_obj in states:
        comps = adj_connected_components(st_obj["provs"])
        # Sort so the component containing otyniia_pid (or largest component) stays first
        comps.sort(key=lambda c: (0 if otyniia_pid in c else 1, -len(c)))
        base_nm = st_obj["name"]
        for ci, comp in enumerate(comps):
            if ci == 0 and base_nm not in used_state_names:
                nm = base_nm
            else:
                suffix_n = 2
                nm = f"{base_nm} {suffix_n}"
                while nm in used_state_names:
                    suffix_n += 1
                    nm = f"{base_nm} {suffix_n}"
            used_state_names.add(nm)
            clean_states.append({"name": nm, "biome": st_obj["biome"], "provs": comp})
    states = clean_states

    # Safety: assign any leftover land province to an ADJACENT existing state (never creating an enclave)
    prov_to_state_tmp = {p: i for i, s in enumerate(states) for p in s["provs"]}
    for p in land_pids:
        if p not in prov_to_state_tmp:
            nb_states = [prov_to_state_tmp[nb] for nb in adj[p] if nb in prov_to_state_tmp]
            target_idx = nb_states[0] if nb_states else 0
            states[target_idx]["provs"].append(p)
            prov_to_state_tmp[p] = target_idx
            assigned_to_state.add(p)

    prov_to_state = {}
    for sid_idx, st_obj in enumerate(states, start=1):
        for p in st_obj["provs"]:
            prov_to_state[p] = sid_idx

    print(f"Built {len(states)} states: urban={sum(1 for s in states if s['biome']==BIOME_URBAN)}, "
          f"plains={sum(1 for s in states if s['biome']==BIOME_PLAINS)}, "
          f"forest={sum(1 for s in states if s['biome']==BIOME_FOREST)}")

    # 12. Supply hubs & railways.txt
    station_names = {"Otyniia", "Korshiv", "Holoskiv", "Kaminne", "Cheremkhiv"}
    supply_hubs = {otyniia_pid}
    for idx, st in enumerate(settlements):
        if st["name_en"] in station_names:
            supply_hubs.add(settlement_pid[idx])
    if clean_rail:
        supply_hubs.add(clean_rail[0])
        supply_hubs.add(clean_rail[-1])

    with open(os.path.join(MAP_DIR, "supply_nodes.txt"), "w", encoding="utf-8") as f:
        for hp in sorted(supply_hubs):
            f.write(f"1 {hp} \n")
    with open(os.path.join(MAP_DIR, "railways.txt"), "w", encoding="utf-8") as f:
        if len(clean_rail) >= 2:
            f.write(f"2 {len(clean_rail)} " + " ".join(str(p) for p in clean_rail) + " \n")
    print(f"Generated exact railway ({len(clean_rail)} provinces) + {len(supply_hubs)} supply hubs.")

    # 13. unitstacks.txt, buildings.txt (all states + all coastal ports), weatherpositions.txt
    with open(os.path.join(MAP_DIR, "unitstacks.txt"), "w", encoding="utf-8") as f:
        for pid in all_pids:
            cx, cz = centroids[pid]
            wy = 9.50 if (pid in sea_set or pid in lake_set) else 10.50
            f.write(f"{pid};0;{cx:.2f};{wy:.2f};{cz:.2f};0.00;1.00\n")

    # Find a guaranteed interior pixel for every province (so building spawns NEVER fall outside!)
    interior_px = {}
    for pid in all_pids:
        x0, y0, x1, y1, _ = boxes[pid]
        mx, my = int(round(centroids_px[pid][0])), int(round(centroids_px[pid][1]))
        if 0 <= mx < W and 0 <= my < H and pid_grid[my, mx] == pid:
            interior_px[pid] = (float(mx), float((H - 1) - my))
        else:
            sub = pid_grid[y0:y1+1, x0:x1+1] == pid
            ry, rx = np.nonzero(sub)
            mid_i = len(rx) // 2
            interior_px[pid] = (float(rx[mid_i] + x0), float((H - 1) - (ry[mid_i] + y0)))

    b_lines = []
    for sid in range(1, len(states) + 1):
        rep_pid = states[sid - 1]["provs"][0]
        ix, iz = interior_px[rep_pid]
        b_lines.append(f"{sid};industrial_complex;{ix:.2f};10.50;{iz:.2f};0.00;0")
        b_lines.append(f"{sid};arms_factory;{ix:.2f};10.50;{iz:.2f};0.00;0")
        b_lines.append(f"{sid};air_base;{ix:.2f};10.50;{iz:.2f};0.00;0")
        b_lines.append(f"{sid};rocket_site_spawn;{ix:.2f};10.50;{iz:.2f};0.00;0")
    for hp in sorted(supply_hubs):
        sid = prov_to_state[hp]
        ix, iz = interior_px[hp]
        b_lines.append(f"{sid};supply_node;{ix:.2f};10.50;{iz:.2f};0.00;0")

    coastal_land_pids = [p for p in land_pids if any(nb in sea_set for nb in adj[p])]
    found_port = {}
    for y in range(1, H - 1):
        for x in range(1, W - 1):
            pid = int(pid_grid[y, x])
            if pid in coastal_land_pids and pid not in found_port:
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    npid = int(pid_grid[ny, nx])
                    if npid in sea_set:
                        found_port[pid] = (x, (H - 1) - y, npid)
                        break
    assert len(found_port) == len(coastal_land_pids), "Missing naval_base_spawn!"
    for pid in sorted(found_port):
        px_x, pz, sea_pid = found_port[pid]
        sid = prov_to_state[pid]
        b_lines.append(f"{sid};naval_base_spawn;{px_x:.2f};9.50;{pz:.2f};0.00;{sea_pid}")

    with open(os.path.join(MAP_DIR, "buildings.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(b_lines))

    with open(os.path.join(MAP_DIR, "weatherpositions.txt"), "w", encoding="utf-8") as f:
        f.write(f"1;{HALF_W:.2f};10.00;{HALF_H:.2f};small\n")

    # 14. default.map, continent.txt, adjacencies.csv, empty files, vanilla copies
    with open(os.path.join(MAP_DIR, "default.map"), "w", encoding="utf-8") as f:
        f.write(
            'definitions = "definition.csv"\n'
            'provinces = "provinces.bmp"\n'
            'positions = "positions.txt"\n'
            'terrain = "terrain.bmp"\n'
            'rivers = "rivers.bmp"\n'
            'heightmap = "heightmap.bmp"\n'
            'tree_definition = "trees.bmp"\n'
            'continent = "continent.txt"\n'
            'adjacency_rules = "adjacency_rules.txt"\n'
            'adjacencies = "adjacencies.csv"\n'
            'ambient_object = "ambient_object.txt"\n'
            'seasons = "seasons.txt"\n'
            'tree = { 3 4 7 10 }\n'
        )
    with open(os.path.join(MAP_DIR, "continent.txt"), "w", encoding="utf-8") as f:
        f.write("continents = {\n\tmain_continent\n}\n")
    with open(os.path.join(MAP_DIR, "adjacencies.csv"), "w", encoding="utf-8") as f:
        f.write("From;To;Type;Through;start_x;start_y;stop_x;stop_y;adjacency_rule_name;Comment\n")
        f.write("-1;-1;;-1;-1;-1;-1;-1;-1 \n")
    for empty_fn in ["adjacency_rules.txt", "ambient_object.txt", "positions.txt"]:
        with open(os.path.join(MAP_DIR, empty_fn), "w", encoding="utf-8") as f:
            f.write("")
    for copy_fn in ["seasons.txt", "cities.txt", "colors.txt"]:
        shutil.copy2(os.path.join(GAME_DIR, "map", copy_fn), os.path.join(MAP_DIR, copy_fn))

    # 15. Strategic Regions & Supply Areas
    weather_block = """\tweather={
\t\tperiod={
\t\t\tbetween={ 0.0 30.11 }
\t\t\ttemperature={ 8.0 22.0 }
\t\t\tno_phenomenon=0.750
\t\t\train_light=0.250
\t\t\train_heavy=0.000
\t\t\tsnow=0.000
\t\t\tblizzard=0.000
\t\t\tarctic_water=0.000
\t\t\tmud=0.000
\t\t\tsandstorm=0.000
\t\t\tmin_snow_level=0.000
\t\t}
\t}"""
    mainland_provs = sorted(land_pids + lake_ids)
    with open(os.path.join(STRAT_DIR, "1-Prykarpattia.txt"), "w", encoding="utf-8") as f:
        f.write("strategic_region={\n\tid=1\n\tname=\"STRATEGICREGION_1\"\n\tprovinces={\n\t\t"
                + " ".join(str(p) for p in mainland_provs) + f"\n\t}}\n{weather_block}\n}}\n")
    with open(os.path.join(STRAT_DIR, "2-Border Sea.txt"), "w", encoding="utf-8") as f:
        f.write("strategic_region={\n\tid=2\n\tname=\"STRATEGICREGION_2\"\n\tnaval_terrain=water_deep_ocean\n\tprovinces={\n\t\t1 2 3 4\n\t}\n"
                + f"{weather_block}\n}}\n")

    mid_sid = len(states) // 2
    with open(os.path.join(SUPPLY_DIR, "1-West Prykarpattia.txt"), "w", encoding="utf-8") as f:
        f.write("supply_area={\n\tid=1\n\tname=\"SUPPLYAREA_1\"\n\tvalue=20\n\tstates={\n\t\t"
                + " ".join(str(s) for s in range(1, mid_sid + 1)) + "\n\t}\n}\n")
    with open(os.path.join(SUPPLY_DIR, "2-East Prykarpattia.txt"), "w", encoding="utf-8") as f:
        f.write("supply_area={\n\tid=2\n\tname=\"SUPPLYAREA_2\"\n\tvalue=20\n\tstates={\n\t\t"
                + " ".join(str(s) for s in range(mid_sid + 1, len(states) + 1)) + "\n\t}\n}\n")

    # 16. Write all State files with separate victory_points blocks
    pid_to_settlement = {v: k for k, v in settlement_pid.items()}
    for sid, st_obj in enumerate(states, start=1):
        pids = st_obj["provs"]
        safe_name = "".join(c if c.isalnum() else "_" for c in st_obj["name"])[:32]
        fn = f"{sid}-{safe_name}.txt"
        b_code = st_obj["biome"]
        scat = "large_city" if sid == 1 else ("city" if b_code == BIOME_URBAN else ("rural" if b_code == BIOME_PLAINS else "pastoral"))
        manpower = 45000 if b_code == BIOME_URBAN else (18000 if b_code == BIOME_PLAINS else 8000)

        vp_blocks = []
        for p in pids:
            if p in pid_to_settlement:
                st = settlements[pid_to_settlement[p]]
                vp = 20 if p == otyniia_pid else (5 if st["pop"] >= 2000 else (3 if st["pop"] >= 1000 else (2 if st["pop"] >= 400 else 1)))
                vp_blocks.append(f"\t\tvictory_points = {{ {p} {vp} }} # {st['name_en']}")

        extra_b = "\t\t\tair_base = 1\n" if sid == 1 else ""
        first_coastal = next((p for p in pids if p in found_port), None)
        if sid == 1 and first_coastal:
            extra_b += f"\t\t\t{first_coastal} = {{\n\t\t\t\tnaval_base = 1\n\t\t\t}}\n"

        with open(os.path.join(STATES_DIR, fn), "w", encoding="utf-8") as f:
            f.write(
                f"state = {{\n"
                f"\tid = {sid}\n"
                f'\tname = "STATE_{sid}"\n'
                f"\tstate_category = {scat}\n"
                f"\tmanpower = {manpower}\n"
                f"\thistory = {{\n"
                f"\t\towner = TST\n"
                f"\t\tadd_core_of = TST\n"
                f"\t\tbuildings = {{\n"
                f"\t\t\tinfrastructure = {4 if b_code == BIOME_URBAN else 2}\n"
                f"\t\t\tarms_factory = {2 if sid == 1 else (1 if b_code == BIOME_URBAN and sid <= 6 else 0)}\n"
                f"\t\t\tindustrial_complex = {4 if sid == 1 else (1 if b_code == BIOME_URBAN else 0)}\n"
                f"{extra_b}"
                f"\t\t}}\n"
                + ("\n".join(vp_blocks) + "\n" if vp_blocks else "")
                + "\t}\n"
                f"\tprovinces = {{\n\t\t"
                + " ".join(str(p) for p in pids)
                + "\n\t}\n"
                f"\tlocal_supplies = 0.0\n"
                f"}}\n"
            )

    # 17. Update TST_1936.txt division location to Otyniia
    with open(os.path.join(MOD_DIR, "history", "units", "TST_1936.txt"), "w", encoding="utf-8") as f:
        f.write(
            'division_template = {\n'
            '\tname = "Test Infantry Division"\n'
            '\tregiments = {\n'
            '\t\tinfantry = { x = 0 y = 0 }\n'
            '\t\tinfantry = { x = 0 y = 1 }\n'
            '\t\tinfantry = { x = 0 y = 2 }\n'
            '\t\tinfantry = { x = 1 y = 0 }\n'
            '\t\tinfantry = { x = 1 y = 1 }\n'
            '\t\tinfantry = { x = 1 y = 2 }\n'
            '\t}\n'
            '}\n\n'
            'units = {\n'
            '\tdivision = {\n'
            '\t\tname = "1st Otyniia Division"\n'
            f'\t\tlocation = {otyniia_pid}\n'
            '\t\tdivision_template = "Test Infantry Division"\n'
            '\t\tstart_experience_factor = 0.2\n'
            '\t\tstart_equipment_factor = 1.0\n'
            '\t}\n'
            '}\n'
        )

    # 18. Write localisation + replace overrides (UTF-8 BOM)
    loc_mod = [
        "l_english:",
        ' DEMO_BOOKMARK_NAME:0 "My HOI4 Mod — Prykarpattia"',
        ' DEMO_BOOKMARK_DESC:0 "A detailed regional map based on OpenStreetMap geodata around Otyniia with biome-pure, river-bounded provinces."',
        ' TST_DEMO_BOOKMARK_DESC:0 "The Test Republic controls the Otyniia region."',
        ' TST:0 "Test Republic"',
        ' TST_DEF:0 "the Test Republic"',
        ' TST_ADJ:0 "Test"',
        ' TST_democratic:0 "Test Republic"',
        ' TST_democratic_DEF:0 "the Test Republic"',
        ' TST_neutrality:0 "Test State"',
        ' TST_neutrality_DEF:0 "the Test State"',
        ' TST_communism:0 "Test People\'s Republic"',
        ' TST_communism_DEF:0 "the Test People\'s Republic"',
        ' TST_fascism:0 "Test Empire"',
        ' TST_fascism_DEF:0 "the Test Empire"',
        ' TST_test_leader:0 "Ivan Testov"',
        ' TST_demo_spirit:0 "Pioneer Spirit"',
        ' TST_demo_spirit_desc:0 "A test national spirit boosting political power gain, stability, and construction speed."',
        ' TST_test_focus:0 "Develop Otyniia"',
        ' TST_test_focus_desc:0 "A test national focus that grants political power and constructs two civilian factories in Otyniia."',
        ' TST_test_decision_category:0 "Test Republic Initiatives"',
        ' TST_test_decision_category_desc:0 "Experimental decisions for testing custom gameplay mechanics."',
        ' TST_test_decision:0 "Civic Mobilization"',
        ' TST_test_decision_desc:0 "Spend 25 Political Power to gain +5% Stability and +10,000 Manpower."',
        ' main_continent:0 "Prykarpattia"',
        ' main_continent_adj:0 "Prykarpattian"',
    ]

    loc_replace = [
        "l_english:",
        ' STRATEGICREGION_1:0 "Prykarpattia"',
        ' STRATEGICREGION_2:0 "Surrounding Waters"',
        ' SUPPLYAREA_1:0 "West Prykarpattia"',
        ' SUPPLYAREA_2:0 "East Prykarpattia"',
    ]
    for sid, st_obj in enumerate(states, start=1):
        sname = st_obj["name"].replace('"', "'")
        loc_replace.append(f' STATE_{sid}:0 "{sname}"')
    for idx, st in enumerate(settlements):
        pid = settlement_pid[idx]
        clean_name = st["name_en"].replace('"', "'")
        loc_replace.append(f' VICTORY_POINTS_{pid}:0 "{clean_name}"')

    loc_dir = os.path.join(MOD_DIR, "localisation", "english")
    loc_rep_dir = os.path.join(loc_dir, "replace")
    os.makedirs(loc_rep_dir, exist_ok=True)
    with open(os.path.join(loc_dir, "TST_l_english.yml"), "w", encoding="utf-8-sig", newline="\n") as f:
        f.write("\n".join(loc_mod) + "\n")
    with open(os.path.join(loc_rep_dir, "TST_replace_l_english.yml"), "w", encoding="utf-8-sig", newline="\n") as f:
        f.write("\n".join(loc_replace) + "\n")

    print("DONE! Biome-pure, river-bounded Prykarpattia map generated successfully.")


if __name__ == "__main__":
    main()
