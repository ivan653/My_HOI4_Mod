#!/usr/bin/env python3
"""
3D road segments (primary, tertiary/tertiary_link, unclassified, residential)
for Republic of Otyniia (OTN) and Strupkiv (STR) using Paradox .mesh +
ambient_object.txt:
- Matte specular texture (0, 0, 0, 0) to eliminate road glare.
- 5 length variants per road type: 1/5 (1.0), 2/5 (2.0), 1x (5.0), 2x (10.0), 3x (15.0).
- Curvature-aware greedy fitting along each OSM polyline.
"""

from __future__ import annotations

import csv
import json
import math
import re
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from build_church_mod import PdxBinaryWriter, write_dds_rgba

PROJECT_DIR = Path("/home/ivan/ImportantFiles/My HOI4 Mod")
GEOJSON_PATH = PROJECT_DIR / "planet_24.675,48.609_25.060,48.775.osm.geojson"
MOD_DIR = PROJECT_DIR / "mod"
MAP_DIR = MOD_DIR / "map"
TERRAIN_DIR = MAP_DIR / "terrain"
STATES_DIR = MOD_DIR / "history" / "states"
MODELS_DIR = MOD_DIR / "gfx" / "models" / "roads"
ENTITIES_DIR = MOD_DIR / "gfx" / "entities"

COLORMAP_PATH = TERRAIN_DIR / "colormap_rgb_cityemissivemask_a.dds"
COLORMAP_BASE_BACKUP = PROJECT_DIR / "tools" / "colormap_base.dds"

LON_MIN, LAT_MIN = 24.675, 48.609
LON_MAX, LAT_MAX = 25.060, 48.775
W, H = 2048, 1024
RX0, RY0, RX1, RY1 = 374, 100, 1674, 924

# 5 length variants: 1/5, 2/5, 1x, 2x, 3x of base 5.0
LENGTH_SPECS = [
    ("L1", 1.0, 1.15),
    ("L2", 2.0, 2.20),
    ("L5", 5.0, 5.25),
    ("L10", 10.0, 10.30),
    ("L15", 15.0, 15.35),
]

ROAD_SPECS = [
    ("residential", 0.32),
    ("unclassified", 0.45),
    ("tertiary", 0.62),
    ("primary", 0.90),
]


def make_gravel_texture(photo_path: Path, tw: int = 128, th: int = 256, gain: float = 0.82,
                        soil_rgb: tuple[int, int, int] = (58, 52, 44)) -> Image.Image:
    """Seamless-tiling gravel road texture from a real photo (1:2 aspect so gravel is not stretched along the road).
    Center 80% (u 0.1..0.9) is the road surface; outer 10% strips are darkened verge for the skirts."""
    im = Image.open(photo_path).convert("RGB")
    cw = im.height * tw // th
    left = (im.width - cw) // 2
    im = im.crop((left, 0, left + cw, im.height)).resize((tw, th), Image.Resampling.LANCZOS)
    a = np.asarray(im, dtype=np.float32)

    wy = 0.5 - 0.5 * np.cos(np.linspace(0, 2 * np.pi, th, endpoint=False))
    wx = 0.5 - 0.5 * np.cos(np.linspace(0, 2 * np.pi, tw, endpoint=False))
    mask = (wy[:, None] * wx[None, :])[..., None]
    rolled = np.roll(a, (th // 2, tw // 2), axis=(0, 1))
    tile = (a * mask + rolled * (1.0 - mask)) * gain

    soil = np.array(soil_rgb, dtype=np.float32)
    u = (np.arange(tw) + 0.5) / tw
    d_edge = np.minimum(u, 1.0 - u)
    edge = np.where(d_edge < 0.1, 0.35 + 0.5 * np.clip((0.1 - d_edge) / 0.1, 0, 1), 0.0)[None, :, None]
    tile = tile * (1.0 - edge) + soil * edge

    out = np.dstack([np.clip(tile, 0, 255).astype(np.uint8), np.full((th, tw), 255, np.uint8)])
    return Image.fromarray(out, mode="RGBA")


def make_road_textures(out_dir: Path, kind: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    tw, th = 64, 64
    diff = Image.new("RGBA", (tw, th), (0, 0, 0, 255))
    d = ImageDraw.Draw(diff)

    if kind == "primary":
        d.rectangle([0, 0, tw - 1, th - 1], fill=(28, 30, 34, 255))
        d.rectangle([6, 0, tw - 7, th - 1], fill=(68, 72, 78, 255))
        d.rectangle([8, 0, 9, th - 1], fill=(165, 168, 172, 255))
        d.rectangle([tw - 10, 0, tw - 9, th - 1], fill=(165, 168, 172, 255))
        d.rectangle([30, 8, 33, 28], fill=(225, 228, 232, 255))
        d.rectangle([30, 40, 33, 59], fill=(225, 228, 232, 255))
    elif kind == "tertiary":
        photo_path = PROJECT_DIR / "tools" / "textures" / "asphalt_road.jpg"
        if photo_path.exists():
            diff = make_gravel_texture(photo_path, 128, 208, gain=0.78, soil_rgb=(30, 32, 34))
            tw, th = diff.size
        else:
            d.rectangle([0, 0, tw - 1, th - 1], fill=(34, 36, 40, 255))
            d.rectangle([7, 0, tw - 8, th - 1], fill=(88, 92, 98, 255))
    elif kind == "unclassified":
        photo_path = PROJECT_DIR / "tools" / "textures" / "gravel_road.jpg"
        if photo_path.exists():
            diff = make_gravel_texture(photo_path, 128, 256)
            tw, th = diff.size
        else:
            d.rectangle([0, 0, tw - 1, th - 1], fill=(56, 50, 42, 255))
            d.rectangle([8, 0, tw - 9, th - 1], fill=(138, 126, 106, 255))
    else:  # residential: same gravel photo texture as unclassified (taller tile since the strip is narrower)
        photo_path = PROJECT_DIR / "tools" / "textures" / "gravel_road.jpg"
        if photo_path.exists():
            diff = make_gravel_texture(photo_path, 128, 400)
            tw, th = diff.size
        else:
            d.rectangle([0, 0, tw - 1, th - 1], fill=(42, 44, 48, 255))
            d.rectangle([8, 0, tw - 9, th - 1], fill=(104, 106, 112, 255))

    # Flat normal and completely matte specular (R=G=B=0, A=0 -> zero glare)
    norm = Image.new("RGBA", (tw, th), (128, 128, 255, 255))
    spec = Image.new("RGBA", (tw, th), (0, 0, 0, 0))

    write_dds_rgba(str(out_dir / f"road_{kind}_diffuse.dds"), diff)
    write_dds_rgba(str(out_dir / f"road_{kind}_normal.dds"), norm)
    write_dds_rgba(str(out_dir / f"road_{kind}_specular.dds"), spec)


def write_road_mesh(out_path: Path, kind: str, len_tag: str, width: float, length: float) -> None:
    """Create a static (unskinned) flat road strip along +Z with 2x height and deep embankment skirt."""
    hw = width * 0.5
    hl = length * 0.5
    y_top = 0.06
    y_bot = -0.35
    v_rep = length

    quads = [
        ((-hw, y_top, -hl), (-hw, y_top, hl), (hw, y_top, hl), (hw, y_top, -hl), (0.0, 1.0, 0.0)),
        ((-hw * 1.15, y_bot, -hl), (-hw * 1.15, y_bot, hl), (-hw, y_top, hl), (-hw, y_top, -hl), (-0.7, 0.7, 0.0)),
        ((hw, y_top, -hl), (hw, y_top, hl), (hw * 1.15, y_bot, hl), (hw * 1.15, y_bot, -hl), (0.7, 0.7, 0.0)),
    ]

    pos_list: list[float] = []
    nrm_list: list[float] = []
    tan_list: list[float] = []
    uv_list: list[float] = []
    tri_list: list[int] = []

    q_uvs = [
        ((0.1, 0.0), (0.1, v_rep), (0.9, v_rep), (0.9, 0.0)),
        ((0.0, 0.0), (0.0, v_rep), (0.1, v_rep), (0.1, 0.0)),
        ((0.9, 0.0), (0.9, v_rep), (1.0, v_rep), (1.0, 0.0)),
    ]

    for (p0, p1, p2, p3, n), (u0, u1, u2, u3) in zip(quads, q_uvs):
        for tri_pts, tri_uvs in (((p0, p1, p2), (u0, u1, u2)), ((p0, p2, p3), (u0, u2, u3))):
            base = len(pos_list) // 3
            for pt, uv in zip(tri_pts, tri_uvs):
                pos_list.extend(pt)
                nrm_list.extend(n)
                tan_list.extend([1.0, 0.0, 0.0, 1.0])
                uv_list.extend(uv)
            tri_list.extend([base, base + 1, base + 2])

    pts_np = np.array(pos_list, dtype=np.float32).reshape((-1, 3))
    aabb_min = pts_np.min(axis=0).tolist()
    aabb_max = pts_np.max(axis=0).tolist()

    w = PdxBinaryWriter()
    w.prop_i("pdxasset", [1, 0])
    w.begin_obj(1, "object")
    w.begin_obj(2, f"road_{kind}_{len_tag}Shape")
    w.begin_obj(3, "mesh")
    w.prop_f("p", pos_list)
    w.prop_f("n", nrm_list)
    w.prop_f("ta", tan_list)
    w.prop_f("u0", uv_list)
    w.prop_i("tri", tri_list)

    w.begin_obj(4, "aabb")
    w.prop_f("min", aabb_min)
    w.prop_f("max", aabb_max)

    w.begin_obj(4, "material")
    w.prop_s("shader", ["PdxMeshAdvanced"])
    w.prop_s("diff", [f"road_{kind}_diffuse.dds"])
    w.prop_s("n", [f"road_{kind}_normal.dds"])
    w.prop_s("spec", [f"road_{kind}_specular.dds"])

    w.write_file(str(out_path))


def write_gfx_and_asset() -> None:
    ENTITIES_DIR.mkdir(parents=True, exist_ok=True)
    gfx_lines = ["objectTypes = {"]
    asset_lines = []
    for kind, _ in ROAD_SPECS:
        for len_tag, _, _ in LENGTH_SPECS:
            gfx_lines.extend([
                "\tpdxmesh = {",
                f'\t\tname = "prykarpattia_road_{kind}_{len_tag}_mesh"',
                f'\t\tfile = "gfx/models/roads/road_{kind}_{len_tag}.mesh"',
                "\t}",
            ])
            asset_lines.extend([
                "entity = {",
                f'\tname = "prykarpattia_road_{kind}_{len_tag}_entity"',
                f'\tpdxmesh = "prykarpattia_road_{kind}_{len_tag}_mesh"',
                "}",
            ])
    gfx_lines.append("}")
    (ENTITIES_DIR / "prykarpattia_roads.gfx").write_text("\n".join(gfx_lines) + "\n", encoding="utf-8")
    (ENTITIES_DIR / "prykarpattia_roads.asset").write_text("\n".join(asset_lines) + "\n", encoding="utf-8")


def load_target_provinces() -> set[int]:
    """Return all land province IDs across the entire map."""
    import csv as _csv
    provs: set[int] = set()
    with (MAP_DIR / "definition.csv").open("r", encoding="utf-8", errors="replace") as f:
        for row in _csv.reader(f, delimiter=";"):
            if len(row) >= 5 and row[4].strip().lower() == "land":
                pid = int(row[0])
                if pid > 0:
                    provs.add(pid)
    return provs


def load_province_grid() -> np.ndarray:
    rgb_to_pid: dict[tuple[int, int, int], int] = {}
    with (MAP_DIR / "definition.csv").open("r", encoding="utf-8", errors="replace") as f:
        for row in csv.reader(f, delimiter=";"):
            if len(row) >= 5:
                rgb_to_pid[(int(row[1]), int(row[2]), int(row[3]))] = int(row[0])

    prov_img = np.array(Image.open(MAP_DIR / "provinces.bmp").convert("RGB"))
    packed = (
        (prov_img[:, :, 0].astype(np.int32) << 16)
        | (prov_img[:, :, 1].astype(np.int32) << 8)
        | prov_img[:, :, 2].astype(np.int32)
    )
    ucols, inv = np.unique(packed, return_inverse=True)
    c2p = np.zeros(len(ucols), dtype=np.int32)
    for i, c in enumerate(ucols.tolist()):
        c2p[i] = rgb_to_pid.get(((c >> 16) & 255, (c >> 8) & 255, c & 255), 0)
    return c2p[inv].reshape((H, W))


def point_seg_dist(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    d2 = dx * dx + dy * dy
    if d2 < 1e-9:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / d2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def sample_segment_heights(
    hmap: np.ndarray,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    n_samples: int = 7,
) -> tuple[float, float]:
    """Return (min_h, max_h) of heightmap along segment (x0,y0)->(x1,y1) including 1px neighborhood."""
    h_min = 999.0
    h_max = -999.0
    for i in range(n_samples):
        t = i / max(1, n_samples - 1)
        ix = max(1, min(W - 2, int(round(x0 + (x1 - x0) * t))))
        iy = max(1, min(H - 2, int(round(y0 + (y1 - y0) * t))))
        patch = hmap[iy - 1 : iy + 2, ix - 1 : ix + 2]
        pmin = float(patch.min())
        pmax = float(patch.max())
        if pmin < h_min:
            h_min = pmin
        if pmax > h_max:
            h_max = pmax
    return h_min, h_max


def sample_polyline_adaptive(
    pts: list[tuple[float, float]],
    hmap: np.ndarray,
    max_dev: float = 0.42,
    max_h_diff: float = 1.0,
) -> list[tuple[str, float, float, float, float]]:
    """
    Greedily fit the longest valid segment from (15.0, 10.0, 5.0, 2.0, 1.0)
    along the polyline while keeping lateral deviation <= max_dev AND
    terrain height variation <= max_h_diff.
    Returns list of (len_tag, mid_x, mid_y, wy, yaw_deg).
    """
    if len(pts) < 2:
        return []
    cum = [0.0]
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        cum.append(cum[-1] + math.hypot(x1 - x0, y1 - y0))
    total_len = cum[-1]
    if total_len < 0.45:
        return []

    def interp(s: float) -> tuple[float, float]:
        s = max(0.0, min(total_len, s))
        for i in range(len(cum) - 1):
            if cum[i + 1] >= s and cum[i + 1] > cum[i]:
                t = (s - cum[i]) / (cum[i + 1] - cum[i])
                return (
                    pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t,
                    pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t,
                )
        return pts[-1]

    desc_specs = list(reversed(LENGTH_SPECS))  # L15, L10, L5, L2, L1
    segs: list[tuple[str, float, float, float, float]] = []
    s = 0.0
    while s + 0.45 < total_len:
        rem = total_len - s
        chosen = None
        p0 = interp(s)
        for len_tag, step, _ in desc_specs:
            if step > rem + 0.35 and len_tag != "L1":
                continue
            s_end = min(total_len, s + step)
            p1 = interp(s_end)
            ok = True
            for k in range(len(cum)):
                if s < cum[k] < s_end:
                    if point_seg_dist(pts[k][0], pts[k][1], p0[0], p0[1], p1[0], p1[1]) > max_dev:
                        ok = False
                        break
            h_min, h_max = sample_segment_heights(hmap, p0[0], p0[1], p1[0], p1[1])
            if ok and len_tag != "L1" and (h_max - h_min) > max_h_diff:
                ok = False
            if ok or len_tag == "L1":
                chosen = (len_tag, step, s_end, p0, p1, h_max)
                break

        assert chosen is not None
        len_tag, step, s_end, p0, p1, h_max = chosen
        mx = 0.5 * (p0[0] + p1[0])
        my = 0.5 * (p0[1] + p1[1])
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]
        if math.hypot(dx, dy) >= 0.15:
            yaw_deg = -math.degrees(math.atan2(dx, -dy))
            wy = h_max * 0.1 - 0.01
            segs.append((len_tag, mx, my, wy, yaw_deg))
        s = s_end

    return segs


def main() -> None:
    if COLORMAP_BASE_BACKUP.exists():
        shutil.copyfile(COLORMAP_BASE_BACKUP, COLORMAP_PATH)

    # 1. Build 4 road types x 5 length variants = 20 meshes + matte textures
    for kind, width in ROAD_SPECS:
        make_road_textures(MODELS_DIR, kind)
        for len_tag, _, mesh_len in LENGTH_SPECS:
            write_road_mesh(MODELS_DIR / f"road_{kind}_{len_tag}.mesh", kind, len_tag, width=width, length=mesh_len)
    write_gfx_and_asset()

    # 2. Extract primary, tertiary/tertiary_link, unclassified, residential inside OTN + STR
    target_provs = load_target_provinces()
    pgrid = load_province_grid()
    hmap = np.array(Image.open(MAP_DIR / "heightmap.bmp"), dtype=np.float32)
    target_mask = np.isin(pgrid, list(target_provs))

    gj = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))
    grouped: dict[tuple[str, str], list[tuple[float, float, float, float]]] = {}
    road_clear_mask = Image.new("L", (W, H), 0)
    clear_draw = ImageDraw.Draw(road_clear_mask)
    clear_widths = {"primary": 9, "tertiary": 7, "unclassified": 5, "residential": 4}

    for feat in gj.get("features", []):
        props = feat.get("properties") or {}
        hw = props.get("highway")
        if hw == "primary":
            kind = "primary"
        elif hw in ("tertiary", "tertiary_link"):
            kind = "tertiary"
        elif hw == "unclassified":
            kind = "unclassified"
        elif hw == "residential":
            kind = "residential"
        else:
            continue

        geom = feat.get("geometry") or {}
        gtype = geom.get("type")
        coords = geom.get("coordinates") or []
        lines = [coords] if gtype == "LineString" else (coords if gtype == "MultiLineString" else [])
        for line in lines:
            pts = [
                (
                    RX0 + (lon - LON_MIN) / (LON_MAX - LON_MIN) * (RX1 - RX0),
                    RY0 + (LAT_MAX - lat) / (LAT_MAX - LAT_MIN) * (RY1 - RY0),
                )
                for lon, lat in line
            ]
            clear_draw.line(pts, fill=255, width=clear_widths[kind])
            for len_tag, mx, my, wy, yaw in sample_polyline_adaptive(pts, hmap):
                ix, iy = int(round(mx)), int(round(my))
                if 0 <= ix < W and 0 <= iy < H and target_mask[iy, ix]:
                    grouped.setdefault((kind, len_tag), []).append((mx, my, wy, yaw))

    # 3. Clear procedural city buildings from road corridors in mod/map/cities.bmp (strictly inside OTN + STR)
    cities_path = MAP_DIR / "cities.bmp"
    cities_img = Image.open(cities_path)
    cities_pal = cities_img.getpalette()
    cities_arr = np.full((H, W), 15, dtype=np.uint8)
    clear_arr = (np.array(road_clear_mask) > 0) & target_mask
    cities_arr[clear_arr] = 0
    new_cities = Image.fromarray(cities_arr, mode="P")
    if cities_pal:
        new_cities.putpalette(cities_pal)
    new_cities.save(cities_path, format="BMP")
    cb = bytearray(cities_path.read_bytes())
    cb[46:54] = b"\x00" * 8
    cities_path.write_bytes(cb)
    print(f"Cleared {int(clear_arr.sum())} pixels of road corridors in {cities_path} (no buildings clipping roads).")

    # 4. Write mod/map/ambient_object.txt
    out_lines: list[str] = []
    total = 0
    for kind, _ in ROAD_SPECS:
        kind_total = 0
        counts_by_len = {}
        for len_tag, _, _ in LENGTH_SPECS:
            segs = grouped.get((kind, len_tag), [])
            if not segs:
                continue
            counts_by_len[len_tag] = len(segs)
            kind_total += len(segs)
            out_lines.extend([
                "type={",
                f'\ttype="prykarpattia_road_{kind}_{len_tag}_entity"',
                "\tuse_animation=no",
                "\tscale=1.000000",
                "\talways_visible=yes",
            ])
            for idx, (mx, my, wy, yaw) in enumerate(segs, start=1):
                wx = mx
                wz = float((H - 1) - my)
                out_lines.extend([
                    "\tobject={",
                    f'\t\tname="road_{kind}_{len_tag}_{idx}"',
                    "\t\tposition={",
                    f"\t\t\t{wx:.2f} {wy:.2f} {wz:.2f} ",
                    "\t\t}",
                    "\t\trotation={",
                    f"\t\t\t0 {yaw:.4f} 0 ",
                    "\t\t}",
                    "\t}",
                ])
            out_lines.append("}")
        total += kind_total
        print(f"  {kind:12s}: {kind_total:4d} segments {counts_by_len}")

    (MAP_DIR / "ambient_object.txt").write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    print(f"Wrote {total} total 3D road segments to {MAP_DIR / 'ambient_object.txt'}.")


if __name__ == "__main__":
    main()
