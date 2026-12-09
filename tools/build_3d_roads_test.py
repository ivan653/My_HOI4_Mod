#!/usr/bin/env python3
"""
Test version: 3D road segments (primary, tertiary/tertiary_link, unclassified)
for Republic of Otyniia (OTN) and Strupkiv (STR) using Paradox .mesh +
ambient_object.txt, and restoring clean colormap_base.dds.
"""

from __future__ import annotations

import glob
import json
import math
import os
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

SEG_STEP = 1.0  # 1 map pixel per segment (~1.0 world unit)


def make_road_textures(out_dir: Path, kind: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    tw, th = 64, 64
    diff = Image.new("RGBA", (tw, th), (0, 0, 0, 255))
    d = ImageDraw.Draw(diff)

    if kind == "primary":
        # Dark shoulder -> asphalt -> dashed white centerline
        d.rectangle([0, 0, tw - 1, th - 1], fill=(28, 30, 34, 255))
        d.rectangle([6, 0, tw - 7, th - 1], fill=(68, 72, 78, 255))
        # Subtle edge lines
        d.rectangle([8, 0, 9, th - 1], fill=(165, 168, 172, 255))
        d.rectangle([tw - 10, 0, tw - 9, th - 1], fill=(165, 168, 172, 255))
        # Center dashed line
        d.rectangle([30, 8, 33, 28], fill=(225, 228, 232, 255))
        d.rectangle([30, 40, 33, 59], fill=(225, 228, 232, 255))
    elif kind == "tertiary":
        d.rectangle([0, 0, tw - 1, th - 1], fill=(34, 36, 40, 255))
        d.rectangle([7, 0, tw - 8, th - 1], fill=(88, 92, 98, 255))
    else:  # unclassified
        d.rectangle([0, 0, tw - 1, th - 1], fill=(56, 50, 42, 255))
        d.rectangle([8, 0, tw - 9, th - 1], fill=(138, 126, 106, 255))

    # Flat normal & low specular
    norm = Image.new("RGBA", (tw, th), (128, 128, 255, 255))
    spec = Image.new("RGBA", (tw, th), (20, 20, 20, 255))

    write_dds_rgba(str(out_dir / f"road_{kind}_diffuse.dds"), diff)
    write_dds_rgba(str(out_dir / f"road_{kind}_normal.dds"), norm)
    write_dds_rgba(str(out_dir / f"road_{kind}_specular.dds"), spec)


def write_road_mesh(out_path: Path, kind: str, width: float, length: float = 1.12) -> None:
    """Create a flat road strip along +Z with slight skirt edges to prevent floating on slopes."""
    hw = width * 0.5
    hl = length * 0.5
    y_top = 0.07
    y_bot = -0.08

    # 3 quads: top road surface, left skirt, right skirt
    # Standard CCW outward winding: cross(p1 - p0, p2 - p0) points outward (+Y for top)
    quads = [
        # Top surface (u: 0..1 across width, v: 0..1 along length)
        ((-hw, y_top, -hl), (-hw, y_top, hl), (hw, y_top, hl), (hw, y_top, -hl), (0.0, 1.0, 0.0)),
        # Left skirt
        ((-hw * 1.15, y_bot, -hl), (-hw * 1.15, y_bot, hl), (-hw, y_top, hl), (-hw, y_top, -hl), (-0.7, 0.7, 0.0)),
        # Right skirt
        ((hw, y_top, -hl), (hw, y_top, hl), (hw * 1.15, y_bot, hl), (hw * 1.15, y_bot, -hl), (0.7, 0.7, 0.0)),
    ]

    pos_list: list[float] = []
    nrm_list: list[float] = []
    tan_list: list[float] = []
    uv_list: list[float] = []
    tri_list: list[int] = []
    bone_idx: list[int] = []
    bone_w: list[float] = []

    q_uvs = [
        ((0.1, 0.0), (0.1, 1.0), (0.9, 1.0), (0.9, 0.0)),
        ((0.0, 0.0), (0.0, 1.0), (0.1, 1.0), (0.1, 0.0)),
        ((0.9, 0.0), (0.9, 1.0), (1.0, 1.0), (1.0, 0.0)),
    ]

    for (p0, p1, p2, p3, n), (u0, u1, u2, u3) in zip(quads, q_uvs):
        for tri_pts, tri_uvs in (((p0, p1, p2), (u0, u1, u2)), ((p0, p2, p3), (u0, u2, u3))):
            base = len(pos_list) // 3
            for pt, uv in zip(tri_pts, tri_uvs):
                pos_list.extend(pt)
                nrm_list.extend(n)
                tan_list.extend([1.0, 0.0, 0.0, 1.0])
                uv_list.extend(uv)
                bone_idx.extend([0, -1, -1, -1])
                bone_w.extend([1.0, 0.0, 0.0, 0.0])
            tri_list.extend([base, base + 1, base + 2])

    pts_np = np.array(pos_list, dtype=np.float32).reshape((-1, 3))
    aabb_min = pts_np.min(axis=0).tolist()
    aabb_max = pts_np.max(axis=0).tolist()

    w = PdxBinaryWriter()
    w.prop_i("pdxasset", [1, 0])
    w.begin_obj(1, "object")
    w.begin_obj(2, f"road_{kind}Shape")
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

    w.begin_obj(4, "skin")
    w.prop_i("bones", [1])
    w.prop_i("ix", bone_idx)
    w.prop_f("w", bone_w)

    w.begin_obj(3, "skeleton")
    w.begin_obj(4, "root")
    w.prop_i("ix", [0])
    w.prop_f("tx", [
        1.0, 0.0, 0.0,
        0.0, 1.0, 0.0,
        0.0, 0.0, 1.0,
        0.0, 0.0, 0.0,
    ])
    w.write_file(str(out_path))


def write_gfx_and_asset() -> None:
    ENTITIES_DIR.mkdir(parents=True, exist_ok=True)
    gfx_lines = ["objectTypes = {"]
    asset_lines = []
    for kind in ("primary", "tertiary", "unclassified"):
        gfx_lines.extend([
            "\tpdxmesh = {",
            f'\t\tname = "prykarpattia_road_{kind}_mesh"',
            f'\t\tfile = "gfx/models/roads/road_{kind}.mesh"',
            "\t}",
        ])
        asset_lines.extend([
            "entity = {",
            f'\tname = "prykarpattia_road_{kind}_entity"',
            f'\tpdxmesh = "prykarpattia_road_{kind}_mesh"',
            "}",
        ])
    gfx_lines.append("}")
    (ENTITIES_DIR / "prykarpattia_roads.gfx").write_text("\n".join(gfx_lines) + "\n", encoding="utf-8")
    (ENTITIES_DIR / "prykarpattia_roads.asset").write_text("\n".join(asset_lines) + "\n", encoding="utf-8")


def load_target_provinces() -> set[int]:
    provs: set[int] = set()
    for sf in STATES_DIR.glob("*.txt"):
        txt = sf.read_text(encoding="utf-8", errors="replace")
        if re.search(r"\bowner\s*=\s*(?:OTN|STR)\b", txt):
            m = re.search(r"provinces\s*=\s*\{([^}]+)\}", txt)
            if m:
                for tok in m.group(1).split():
                    if tok.isdigit():
                        provs.add(int(tok))
    return provs


def load_province_grid() -> np.ndarray:
    import csv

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


def sample_polyline(pts: list[tuple[float, float]], step: float = SEG_STEP) -> list[tuple[float, float, float]]:
    """Return list of (mid_x, mid_y, yaw_rad) along polyline."""
    segs: list[tuple[float, float, float]] = []
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        dx = x1 - x0
        dy = y1 - y0
        dist = math.hypot(dx, dy)
        if dist < 0.15:
            continue
        n = max(1, int(math.ceil(dist / step)))
        # Map y increases southwards, HOI4 world +Z increases northwards: dz = -dy
        yaw = math.atan2(dx, -dy)
        for i in range(n):
            t = (i + 0.5) / n
            segs.append((x0 + dx * t, y0 + dy * t, yaw))
    return segs


def main() -> None:
    # 1. Restore clean base colormap (remove blurry painted roads)
    if COLORMAP_BASE_BACKUP.exists():
        shutil.copyfile(COLORMAP_BASE_BACKUP, COLORMAP_PATH)
        print(f"Restored clean base colormap from {COLORMAP_BASE_BACKUP}")

    # 2. Build 3 road meshes + textures + gfx/asset
    for kind, width in (("primary", 0.90), ("tertiary", 0.62), ("unclassified", 0.45)):
        make_road_textures(MODELS_DIR, kind)
        write_road_mesh(MODELS_DIR / f"road_{kind}.mesh", kind, width=width)
    write_gfx_and_asset()

    # 3. Extract primary, tertiary/tertiary_link, unclassified inside OTN + STR
    target_provs = load_target_provinces()
    pgrid = load_province_grid()
    hmap = np.array(Image.open(MAP_DIR / "heightmap.bmp"), dtype=np.float32)
    target_mask = np.isin(pgrid, list(target_provs))

    gj = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))
    segs_by_kind: dict[str, list[tuple[float, float, float]]] = {
        "primary": [],
        "tertiary": [],
        "unclassified": [],
    }
    for feat in gj.get("features", []):
        props = feat.get("properties") or {}
        hw = props.get("highway")
        if hw == "primary":
            kind = "primary"
        elif hw in ("tertiary", "tertiary_link"):
            kind = "tertiary"
        elif hw == "unclassified":
            kind = "unclassified"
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
            for mx, my, yaw in sample_polyline(pts, SEG_STEP):
                ix, iy = int(round(mx)), int(round(my))
                if 0 <= ix < W and 0 <= iy < H and target_mask[iy, ix]:
                    segs_by_kind[kind].append((mx, my, yaw))

    # 4. Write mod/map/ambient_object.txt
    out_lines: list[str] = []
    total = 0
    for kind in ("unclassified", "tertiary", "primary"):
        segs = segs_by_kind[kind]
        if not segs:
            continue
        out_lines.extend([
            "type={",
            f'\ttype="prykarpattia_road_{kind}_entity"',
            "\tuse_animation=no",
            "\tscale=1.000000",
            "\talways_visible=yes",
        ])
        for idx, (mx, my, yaw) in enumerate(segs, start=1):
            wx = mx
            ix, iy = max(0, min(W - 1, int(round(mx)))), max(0, min(H - 1, int(round(my))))
            wy = float(hmap[iy, ix]) * 0.1
            wz = float((H - 1) - my)
            out_lines.extend([
                "\tobject={",
                f'\t\tname="road_{kind}_{idx}"',
                "\t\tposition={",
                f"\t\t\t{wx:.2f} {wy:.2f} {wz:.2f} ",
                "\t\t}",
                "\t\trotation={",
                f"\t\t\t0 {yaw:.4f} 0 ",
                "\t\t}",
                "\t}",
            ])
        out_lines.append("}")
        total += len(segs)
        print(f"  {kind}: {len(segs)} 3D segments")

    (MAP_DIR / "ambient_object.txt").write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    print(f"Wrote {total} total 3D road segments to {MAP_DIR / 'ambient_object.txt'}.")


if __name__ == "__main__":
    main()
