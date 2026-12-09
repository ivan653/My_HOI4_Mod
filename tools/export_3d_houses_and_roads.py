#!/usr/bin/env python3
"""
Build 4 lightweight Galician 3D house .mesh models (matte, unskinned, pitched roof
with foundation skirt) and export BOTH 3D roads + 3D houses for OTN + STR into
mod/map/ambient_object.txt, while clearing vanilla cities.bmp in OTN + STR.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from build_church_mod import PdxBinaryWriter, write_dds_rgba
import build_3d_roads_test as road_builder
import house_generator as hgen

PROJECT_DIR = Path("/home/ivan/ImportantFiles/My HOI4 Mod")
MOD_DIR = PROJECT_DIR / "mod"
MAP_DIR = MOD_DIR / "map"
MODELS_DIR = MOD_DIR / "gfx" / "models" / "houses"
ENTITIES_DIR = MOD_DIR / "gfx" / "entities"

W, H = 2048, 1024

# (kind, len_along_road_Z, depth_X, wall_h, roof_h, wall_rgb, roof_rgb)
HOUSE_MESH_SPECS = [
    ("house_small", 0.72, 0.50, 0.28, 0.20, (212, 206, 192), (144, 72, 54)),
    ("house_med",   0.98, 0.64, 0.34, 0.24, (198, 188, 168), (92, 86, 82)),
    ("house_large", 1.42, 0.78, 0.52, 0.28, (186, 184, 178), (118, 62, 52)),
    ("barn",        0.56, 0.38, 0.22, 0.14, (134, 114, 90),  (98, 94, 88)),
]


def make_house_textures(out_dir: Path, kind: str, wall_rgb: tuple[int, int, int], roof_rgb: tuple[int, int, int]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    tw, th = 64, 64
    diff = Image.new("RGBA", (tw, th), (*wall_rgb, 255))
    d = ImageDraw.Draw(diff)
    # Bottom half (v in 0..0.5): walls with subtle dark window band
    d.rectangle([0, 0, tw - 1, 31], fill=(*wall_rgb, 255))
    # Subtle windows
    win_col = (54, 60, 68, 255)
    for wx in (8, 22, 36, 50):
        d.rectangle([wx, 10, wx + 6, 18], fill=win_col)
    # Foundation band at very bottom
    d.rectangle([0, 0, tw - 1, 4], fill=(92, 88, 84, 255))

    # Top half (v in 0.5..1.0): roof with subtle shingle lines
    d.rectangle([0, 32, tw - 1, th - 1], fill=(*roof_rgb, 255))
    dark_roof = (max(0, roof_rgb[0] - 18), max(0, roof_rgb[1] - 18), max(0, roof_rgb[2] - 18), 255)
    for ry in range(36, th, 6):
        d.line([(0, ry), (tw - 1, ry)], fill=dark_roof, width=1)

    norm = Image.new("RGBA", (tw, th), (128, 128, 255, 255))
    spec = Image.new("RGBA", (tw, th), (0, 0, 0, 0))  # 100% matte

    write_dds_rgba(str(out_dir / f"{kind}_diffuse.dds"), diff)
    write_dds_rgba(str(out_dir / f"{kind}_normal.dds"), norm)
    write_dds_rgba(str(out_dir / f"{kind}_specular.dds"), spec)


def write_house_mesh(
    out_path: Path,
    kind: str,
    len_z: float,
    dep_x: float,
    wall_h: float,
    roof_h: float,
) -> None:
    """Build a static (unskinned) pitched-roof house with length along +Z and depth along +X."""
    hx = dep_x * 0.5
    hz = len_z * 0.5
    y0 = -0.35          # deep foundation skirt so house never floats on slopes
    y1 = wall_h         # eaves
    y2 = wall_h + roof_h  # ridge along Z

    tris: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float],
                     tuple[float, float], tuple[float, float], tuple[float, float]]] = []

    def add_quad(p0, p1, p2, p3, u0, u1, u2, u3):
        # CCW outward: (p0, p1, p2) and (p0, p2, p3)
        tris.append((p0, p1, p2, u0, u1, u2))
        tris.append((p0, p2, p3, u0, u2, u3))

    # UV boxes: wall v in [0.05, 0.45], roof v in [0.55, 0.95]
    w0, w1, w2, w3 = (0.0, 0.05), (1.0, 0.05), (1.0, 0.45), (0.0, 0.45)
    r0, r1, r2, r3 = (0.0, 0.55), (1.0, 0.55), (1.0, 0.95), (0.0, 0.95)

    # 4 vertical walls (outward normals: +X, -X, +Z, -Z)
    # +X wall
    add_quad((hx, y0, -hz), (hx, y1, -hz), (hx, y1, hz), (hx, y0, hz), w0, w3, w2, w1)
    # -X wall
    add_quad((-hx, y0, hz), (-hx, y1, hz), (-hx, y1, -hz), (-hx, y0, -hz), w0, w3, w2, w1)
    # +Z wall
    add_quad((hx, y0, hz), (hx, y1, hz), (-hx, y1, hz), (-hx, y0, hz), w0, w3, w2, w1)
    # -Z wall
    add_quad((-hx, y0, -hz), (-hx, y1, -hz), (hx, y1, -hz), (hx, y0, -hz), w0, w3, w2, w1)

    # 2 gable triangles (+Z and -Z)
    tris.append(((hx, y1, hz), (0.0, y2, hz), (-hx, y1, hz), (0.0, 0.05), (0.5, 0.45), (1.0, 0.05)))
    tris.append(((-hx, y1, -hz), (0.0, y2, -hz), (hx, y1, -hz), (0.0, 0.05), (0.5, 0.45), (1.0, 0.05)))

    # 2 pitched roof slopes (+X slope and -X slope, slightly overhanging)
    ox = hx * 1.08
    oz = hz * 1.06
    # +X roof slope (outward normal +X, +Y)
    add_quad((ox, y1, -oz), (0.0, y2, -oz), (0.0, y2, oz), (ox, y1, oz), r0, r3, r2, r1)
    # -X roof slope (outward normal -X, +Y)
    add_quad((-ox, y1, oz), (0.0, y2, oz), (0.0, y2, -oz), (-ox, y1, -oz), r0, r3, r2, r1)

    pos_list: list[float] = []
    nrm_list: list[float] = []
    tan_list: list[float] = []
    uv_list: list[float] = []
    tri_list: list[int] = []

    for p0, p1, p2, uv0, uv1, uv2 in tris:
        v0, v1, v2 = np.array(p0), np.array(p1), np.array(p2)
        n = np.cross(v1 - v0, v2 - v0)
        nlen = float(np.linalg.norm(n))
        if nlen < 1e-8:
            continue
        n = n / nlen
        ref = np.array([1.0, 0.0, 0.0]) if abs(n[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
        t = np.cross(ref, n)
        t = t / np.linalg.norm(t)

        base = len(pos_list) // 3
        for pt, uv in ((p0, uv0), (p1, uv1), (p2, uv2)):
            pos_list.extend(pt)
            nrm_list.extend(n.tolist())
            tan_list.extend([float(t[0]), float(t[1]), float(t[2]), 1.0])
            uv_list.extend(uv)
        tri_list.extend([base, base + 1, base + 2])

    pts_np = np.array(pos_list, dtype=np.float32).reshape((-1, 3))
    aabb_min = pts_np.min(axis=0).tolist()
    aabb_max = pts_np.max(axis=0).tolist()

    w = PdxBinaryWriter()
    w.prop_i("pdxasset", [1, 0])
    w.begin_obj(1, "object")
    w.begin_obj(2, f"{kind}Shape")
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
    w.prop_s("diff", [f"{kind}_diffuse.dds"])
    w.prop_s("n", [f"{kind}_normal.dds"])
    w.prop_s("spec", [f"{kind}_specular.dds"])

    w.write_file(str(out_path))


def write_house_gfx_and_asset() -> None:
    ENTITIES_DIR.mkdir(parents=True, exist_ok=True)
    gfx_lines = ["objectTypes = {"]
    asset_lines = []
    for kind, *_ in HOUSE_MESH_SPECS:
        gfx_lines.extend([
            "\tpdxmesh = {",
            f'\t\tname = "prykarpattia_{kind}_mesh"',
            f'\t\tfile = "gfx/models/houses/{kind}.mesh"',
            "\t}",
        ])
        asset_lines.extend([
            "entity = {",
            f'\tname = "prykarpattia_{kind}_entity"',
            f'\tpdxmesh = "prykarpattia_{kind}_mesh"',
            "}",
        ])
    gfx_lines.append("}")
    (ENTITIES_DIR / "prykarpattia_houses.gfx").write_text("\n".join(gfx_lines) + "\n", encoding="utf-8")
    (ENTITIES_DIR / "prykarpattia_houses.asset").write_text("\n".join(asset_lines) + "\n", encoding="utf-8")


def main() -> None:
    # 1. Build 3D roads first (writes roads to mod/map/ambient_object.txt)
    road_builder.main()

    # 2. Build 4 Galician house .mesh models + matte textures + gfx/asset
    for kind, lz, dx, wh, rh, wrgb, rrgb in HOUSE_MESH_SPECS:
        make_house_textures(MODELS_DIR, kind, wrgb, rrgb)
        write_house_mesh(MODELS_DIR / f"{kind}.mesh", kind, lz, dx, wh, rh)
    write_house_gfx_and_asset()

    # 3. Clear ALL vanilla procedural cities.bmp inside OTN + STR so ONLY our 3D houses appear there
    target_provs = road_builder.load_target_provinces()
    pgrid = road_builder.load_province_grid()
    target_mask = np.isin(pgrid, list(target_provs))

    cities_path = MAP_DIR / "cities.bmp"
    cities_img = Image.open(cities_path)
    cities_pal = cities_img.getpalette()
    cities_arr = np.full((H, W), 15, dtype=np.uint8)
    cities_arr[target_mask] = 0
    new_cities = Image.fromarray(cities_arr, mode="P")
    if cities_pal:
        new_cities.putpalette(cities_pal)
    new_cities.save(cities_path, format="BMP")
    cb = bytearray(cities_path.read_bytes())
    cb[46:54] = b"\x00" * 8
    cities_path.write_bytes(cb)
    print(f"Cleared vanilla procedural city blocks inside OTN + STR in {cities_path}.")

    # 4. Generate realistic Galician houses inside OTN + STR
    terrain_arr = np.array(Image.open(MAP_DIR / "terrain.bmp"))
    rivers_arr = np.array(Image.open(MAP_DIR / "rivers.bmp"))
    hmap = np.array(Image.open(MAP_DIR / "heightmap.bmp"), dtype=np.float32)
    roads, rails = hgen.load_roads_and_rails()

    houses = hgen.generate_houses(roads, rails, terrain_arr, rivers_arr, region_mask=target_mask, seed=42)
    by_kind: dict[str, list[hgen.House]] = {}
    for h in houses:
        by_kind.setdefault(h.kind, []).append(h)

    # 5. Append houses to mod/map/ambient_object.txt
    amb_path = MAP_DIR / "ambient_object.txt"
    out_lines = [amb_path.read_text(encoding="utf-8").rstrip()]
    for kind, *_ in HOUSE_MESH_SPECS:
        hlist = by_kind.get(kind, [])
        if not hlist:
            continue
        out_lines.extend([
            "type={",
            f'\ttype="prykarpattia_{kind}_entity"',
            "\tuse_animation=no",
            "\tscale=1.000000",
            "\talways_visible=yes",
        ])
        for idx, h in enumerate(hlist, start=1):
            ix = max(1, min(W - 2, int(round(h.x))))
            iy = max(1, min(H - 2, int(round(h.y))))
            wy = float(hmap[iy - 1 : iy + 2, ix - 1 : ix + 2].max()) * 0.1 + 0.02
            wz = float((H - 1) - h.y)
            out_lines.extend([
                "\tobject={",
                f'\t\tname="{kind}_{idx}"',
                "\t\tposition={",
                f"\t\t\t{h.x:.2f} {wy:.2f} {wz:.2f} ",
                "\t\t}",
                "\t\trotation={",
                f"\t\t\t0 {h.yaw_deg:.2f} 0 ",
                "\t\t}",
                "\t}",
            ])
        out_lines.append("}")
        print(f"  {kind:12s}: {len(hlist):4d} 3D houses")

    amb_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    print(f"Exported {len(houses)} 3D houses + roads to {amb_path}.")


if __name__ == "__main__":
    main()
