#!/usr/bin/env python3
"""
Builds a custom 3D Prykarpattia / Hutsul wooden church (modeled after the user's
reference photo) in Paradox .mesh format, generates DDS diffuse/normal/specular
textures, creates .gfx/.asset files, populates mod/map/ambient_object.txt for all
68 OSM churches/monasteries on the map, and renders a 3D preview image.
"""

import json
import math
import os
import struct
import numpy as np
from PIL import Image, ImageDraw

from export_tractor_pdx import PdxBinaryWriter

PROJECT_DIR = "/home/ivan/ImportantFiles/My HOI4 Mod"
MOD_DIR = os.path.join(PROJECT_DIR, "mod")
MAP_DIR = os.path.join(MOD_DIR, "map")
MODELS_DIR = os.path.join(MOD_DIR, "gfx", "models", "buildings")
ENTITIES_DIR = os.path.join(MOD_DIR, "gfx", "entities")
GEOJSON_PATH = os.path.join(PROJECT_DIR, "planet_24.675,48.609_25.060,48.775.osm.geojson")
PREVIEW_PATH = os.path.join(PROJECT_DIR, "church_model_preview.png")

LON_MIN, LAT_MIN = 24.675, 48.609
LON_MAX, LAT_MAX = 25.060, 48.775
W, H = 2048, 1024
RX0, RY0, RX1, RY1 = 374, 100, 1674, 924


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


# UV regions (u0, v0, u1, v1) in 512x512 atlas
UV_LOG = (0.02, 0.02, 0.48, 0.48)          # dark warm timber logs
UV_TIN = (0.52, 0.02, 0.98, 0.48)          # silvery-grey standing-seam tin
UV_TIN_WIN = (0.02, 0.52, 0.48, 0.98)      # tin wall with dark-framed window
UV_PORCH_DOOR = (0.52, 0.52, 0.73, 0.73)   # honey logs + white door
UV_GOLD = (0.77, 0.52, 0.98, 0.73)         # golden Orthodox crosses
UV_STONE = (0.52, 0.77, 0.98, 0.98)        # fieldstone foundation


def generate_textures(out_dir: str) -> None:
    os.makedirs(out_dir, exist_ok=True)
    S = 512
    diff = Image.new("RGBA", (S, S), (120, 120, 120, 255))
    spec = Image.new("RGBA", (S, S), (40, 40, 40, 255))
    nrm = Image.new("RGBA", (S, S), (128, 128, 255, 255))

    dd = ImageDraw.Draw(diff)
    sd = ImageDraw.Draw(spec)
    nd = ImageDraw.Draw(nrm)

    # 1. Warm dark-brown horizontal timber logs (0..256, 0..256)
    dd.rectangle([0, 0, 255, 255], fill=(92, 54, 28, 255))
    sd.rectangle([0, 0, 255, 255], fill=(35, 35, 35, 255))
    for y in range(0, 256, 16):
        # Log highlight & shadow
        dd.rectangle([0, y, 255, y + 3], fill=(118, 72, 38, 255))
        dd.rectangle([0, y + 4, 255, y + 11], fill=(96, 56, 29, 255))
        dd.rectangle([0, y + 12, 255, y + 15], fill=(54, 30, 14, 255))
        nd.rectangle([0, y, 255, y + 5], fill=(128, 165, 245, 255))
        nd.rectangle([0, y + 10, 255, y + 15], fill=(128, 90, 245, 255))

    # 2. Silvery-grey vertical standing-seam tin (256..512, 0..256)
    dd.rectangle([256, 0, 511, 255], fill=(176, 184, 190, 255))
    sd.rectangle([256, 0, 511, 255], fill=(175, 175, 175, 255))
    for x in range(256, 512, 12):
        dd.line([(x, 0), (x, 255)], fill=(138, 146, 152, 255), width=2)
        dd.line([(x + 2, 0), (x + 2, 255)], fill=(202, 210, 216, 255), width=1)
        nd.line([(x, 0), (x, 255)], fill=(95, 128, 245, 255), width=2)
        nd.line([(x + 2, 0), (x + 2, 255)], fill=(160, 128, 245, 255), width=1)

    # 3. Tin wall with dark church window (0..256, 256..512)
    dd.rectangle([0, 256, 255, 511], fill=(172, 180, 186, 255))
    sd.rectangle([0, 256, 255, 511], fill=(165, 165, 165, 255))
    for x in range(0, 256, 12):
        dd.line([(x, 256), (x, 511)], fill=(138, 146, 152, 255), width=2)
        dd.line([(x + 2, 256), (x + 2, 511)], fill=(198, 206, 212, 255), width=1)
    # Dark-framed window in center
    wx0, wy0, wx1, wy1 = 88, 326, 168, 442
    dd.rectangle([wx0 - 6, wy0 - 6, wx1 + 6, wy1 + 6], fill=(70, 74, 80, 255))
    dd.rectangle([wx0, wy0, wx1, wy1], fill=(38, 48, 62, 255))
    sd.rectangle([wx0, wy0, wx1, wy1], fill=(220, 220, 220, 255))
    # Window muntins (cross bars)
    dd.line([(128, wy0), (128, wy1)], fill=(190, 195, 200, 255), width=4)
    dd.line([(wx0, 384), (wx1, 384)], fill=(190, 195, 200, 255), width=4)

    # 4. Porch honey-brown logs + white door (256..384, 256..384)
    dd.rectangle([256, 256, 383, 383], fill=(168, 114, 58, 255))
    sd.rectangle([256, 256, 383, 383], fill=(45, 45, 45, 255))
    for y in range(256, 384, 12):
        dd.line([(256, y), (383, y)], fill=(115, 72, 32, 255), width=2)
    # White door
    dd.rectangle([296, 286, 344, 383], fill=(235, 236, 238, 255))
    dd.rectangle([304, 294, 336, 334], fill=(42, 52, 66, 255))

    # 5. Golden crosses (384..512, 256..384)
    dd.rectangle([384, 256, 511, 383], fill=(232, 184, 62, 255))
    sd.rectangle([384, 256, 511, 383], fill=(245, 230, 180, 255))

    # 6. Stone foundation plinth (256..512, 384..512)
    dd.rectangle([256, 384, 511, 511], fill=(98, 96, 90, 255))
    sd.rectangle([256, 384, 511, 511], fill=(30, 30, 30, 255))
    for y in range(384, 512, 16):
        dd.line([(256, y), (511, y)], fill=(68, 66, 62, 255), width=2)

    write_dds_rgba(os.path.join(out_dir, "prykarpattia_church_diffuse.dds"), diff)
    write_dds_rgba(os.path.join(out_dir, "prykarpattia_church_normal.dds"), nrm)
    write_dds_rgba(os.path.join(out_dir, "prykarpattia_church_specular.dds"), spec)


class MeshBuilder:
    def __init__(self):
        self.tris = []  # list of (p0, p1, p2, uv0, uv1, uv2)

    def add_tri(self, p0, p1, p2, uv0, uv1, uv2):
        self.tris.append((
            np.array(p0, dtype=np.float64),
            np.array(p1, dtype=np.float64),
            np.array(p2, dtype=np.float64),
            uv0, uv1, uv2,
        ))

    def add_quad(self, p0, p1, p2, p3, uv_box):
        u0, v0, u1, v1 = uv_box
        self.add_tri(p0, p1, p2, (u0, v1), (u1, v1), (u1, v0))
        self.add_tri(p0, p2, p3, (u0, v1), (u1, v0), (u0, v0))

    def add_box(self, x0, y0, z0, x1, y1, z1, uv_sides, uv_top=None, uv_front=None):
        uv_top = uv_top or uv_sides
        uv_front = uv_front or uv_sides
        # Front (+Z)
        self.add_quad((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1), uv_front)
        # Back (-Z)
        self.add_quad((x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0), uv_sides)
        # Right (+X)
        self.add_quad((x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1), uv_sides)
        # Left (-X)
        self.add_quad((x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0), uv_sides)
        # Top (+Y)
        self.add_quad((x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (x0, y1, z0), uv_top)

    def add_gable_roof(self, x0, x1, z0, z1, y_base, y_peak, ridge_axis, uv_roof, uv_gable):
        """Adds a pitched gable roof along 'z' or 'x' axis."""
        u0, v0, u1, v1 = uv_gable
        um = (u0 + u1) * 0.5
        if ridge_axis == "z":
            xm = (x0 + x1) * 0.5
            # Left slope (-X)
            self.add_quad((x0, y_base, z0), (x0, y_base, z1), (xm, y_peak, z1), (xm, y_peak, z0), uv_roof)
            # Right slope (+X)
            self.add_quad((x1, y_base, z1), (x1, y_base, z0), (xm, y_peak, z0), (xm, y_peak, z1), uv_roof)
            # Front gable triangle (+Z)
            self.add_tri((x0, y_base, z1), (x1, y_base, z1), (xm, y_peak, z1), (u0, v1), (u1, v1), (um, v0))
            # Back gable triangle (-Z)
            self.add_tri((x1, y_base, z0), (x0, y_base, z0), (xm, y_peak, z0), (u0, v1), (u1, v1), (um, v0))
        else:
            zm = (z0 + z1) * 0.5
            # Front slope (+Z)
            self.add_quad((x0, y_base, z1), (x1, y_base, z1), (x1, y_peak, zm), (x0, y_peak, zm), uv_roof)
            # Back slope (-Z)
            self.add_quad((x1, y_base, z0), (x0, y_base, z0), (x0, y_peak, zm), (x1, y_peak, zm), uv_roof)
            # Right gable triangle (+X)
            self.add_tri((x1, y_base, z1), (x1, y_base, z0), (x1, y_peak, zm), (u0, v1), (u1, v1), (um, v0))
            # Left gable triangle (-X)
            self.add_tri((x0, y_base, z0), (x0, y_base, z1), (x0, y_peak, zm), (u0, v1), (u1, v1), (um, v0))

    def add_skirt(self, x0, x1, z0, z1, y_low, y_high, overhang, uv_roof):
        """Adds sloped overhanging skirt eaves (опасання) around a rectangle."""
        ox0, ox1 = x0 - overhang, x1 + overhang
        oz0, oz1 = z0 - overhang, z1 + overhang
        self.add_quad((ox0, y_low, oz1), (ox1, y_low, oz1), (x1, y_high, z1), (x0, y_high, z1), uv_roof)
        self.add_quad((ox1, y_low, oz0), (ox0, y_low, oz0), (x0, y_high, z0), (x1, y_high, z0), uv_roof)
        self.add_quad((ox1, y_low, oz1), (ox1, y_low, oz0), (x1, y_high, z0), (x1, y_high, z1), uv_roof)
        self.add_quad((ox0, y_low, oz0), (ox0, y_low, oz1), (x0, y_high, z1), (x0, y_high, z0), uv_roof)

    def add_lathe(self, cx, cz, profile, sides, uv_box):
        """profile = list of (radius, y). Builds a smooth rotational drum/cupola."""
        u0, v0, u1, v1 = uv_box
        for i in range(len(profile) - 1):
            r0, y0 = profile[i]
            r1, y1 = profile[i + 1]
            for s in range(sides):
                a0 = 2.0 * math.pi * s / sides
                a1 = 2.0 * math.pi * (s + 1) / sides
                c0, s0 = math.cos(a0), math.sin(a0)
                c1, s1 = math.cos(a1), math.sin(a1)
                p00 = (cx + r0 * c0, y0, cz + r0 * s0)
                p10 = (cx + r0 * c1, y0, cz + r0 * s1)
                p11 = (cx + r1 * c1, y1, cz + r1 * s1)
                p01 = (cx + r1 * c0, y1, cz + r1 * s0)
                if r1 < 1e-4:
                    self.add_tri(p10, p00, p01, (u1, v1), (u0, v1), ((u0 + u1) * 0.5, v0))
                elif r0 < 1e-4:
                    self.add_tri(p00, p01, p11, ((u0 + u1) * 0.5, v1), (u0, v0), (u1, v0))
                else:
                    self.add_quad(p10, p00, p01, p11, uv_box)

    def add_cross(self, cx, y_base, cz, height, uv_gold):
        """Adds a 3D golden Orthodox cross."""
        t = height * 0.09
        # Vertical post
        self.add_box(cx - t, y_base, cz - t, cx + t, y_base + height, cz + t, uv_gold)
        # Main crossbar
        w1 = height * 0.36
        y1 = y_base + height * 0.68
        self.add_box(cx - w1, y1 - t, cz - t, cx + w1, y1 + t, cz + t, uv_gold)
        # Upper small bar
        w2 = height * 0.20
        y2 = y_base + height * 0.86
        self.add_box(cx - w2, y2 - t * 0.8, cz - t, cx + w2, y2 + t * 0.8, cz + t, uv_gold)


def build_church_geometry() -> MeshBuilder:
    m = MeshBuilder()

    # 1. Stone foundation plinth extending below ground (y = -0.60..0.08) so it never floats on hills
    m.add_box(-0.82, -0.60, -1.42, 0.82, 0.08, 1.42, UV_STONE)
    m.add_box(-1.26, -0.60, -0.72, 1.26, 0.08, 0.72, UV_STONE)
    m.add_box(-0.48, -0.60, 1.32, 0.48, 0.08, 1.92, UV_STONE)

    # 2. Cruciform lower dark-brown timber log base (зруб)
    m.add_box(-0.76, 0.08, -1.36, 0.76, 0.96, 1.36, UV_LOG)
    m.add_box(-1.20, 0.08, -0.66, 1.20, 0.96, 0.66, UV_LOG)

    # 3. Overhanging silver-grey tin skirt eaves (опасання)
    m.add_skirt(-0.72, 0.72, -1.32, 1.32, 0.82, 1.12, 0.34, UV_TIN)
    m.add_skirt(-1.16, 1.16, -0.62, 0.62, 0.82, 1.12, 0.34, UV_TIN)

    # 4. Front wooden porch (притвор / ґанок) with white door & mini gable roof
    m.add_box(-0.42, 0.08, 1.36, 0.42, 0.96, 1.88, UV_LOG, uv_front=UV_PORCH_DOOR)
    m.add_gable_roof(-0.52, 0.52, 1.32, 1.98, 0.94, 1.42, "z", UV_TIN, UV_TIN)

    # 5. Upper tin-clad cruciform walls with windows
    m.add_box(-0.68, 1.06, -1.24, 0.68, 2.02, 1.24, UV_TIN_WIN, uv_top=UV_TIN)
    m.add_box(-1.08, 1.06, -0.56, 1.08, 2.02, 0.56, UV_TIN_WIN, uv_top=UV_TIN)

    # 6. Cruciform pitched gable roofs
    m.add_gable_roof(-0.78, 0.78, -1.34, 1.34, 1.96, 2.74, "z", UV_TIN, UV_TIN)
    m.add_gable_roof(-1.18, 1.18, -0.66, 0.66, 1.96, 2.66, "x", UV_TIN, UV_TIN)

    # 7. Central octagonal tin drum (восьмерик)
    drum_profile = [
        (0.64, 2.20),
        (0.64, 3.04),
        (0.70, 3.12),  # cornice lip
    ]
    m.add_lathe(0.0, 0.0, drum_profile, sides=8, uv_box=UV_TIN_WIN)

    # 8. Central pear/onion cupola (баня) in silver-grey tin
    cupola_profile = [
        (0.70, 3.12),
        (0.72, 3.28),
        (0.62, 3.48),
        (0.42, 3.68),
        (0.18, 3.86),
        (0.08, 3.96),
    ]
    m.add_lathe(0.0, 0.0, cupola_profile, sides=12, uv_box=UV_TIN)

    # 9. Main lantern turret (маківка) + golden cross
    turret_profile = [
        (0.08, 3.96),
        (0.13, 4.08),
        (0.16, 4.20),
        (0.10, 4.30),
        (0.00, 4.38),
    ]
    m.add_lathe(0.0, 0.0, turret_profile, sides=8, uv_box=UV_TIN)
    m.add_cross(0.0, 4.34, 0.0, 0.48, UV_GOLD)

    # 10. Front & Rear ridge mini-turrets (маківки) + golden crosses
    for z_pos in (1.02, -1.02):
        mini_profile = [
            (0.07, 2.68),
            (0.07, 2.86),
            (0.13, 2.98),
            (0.09, 3.08),
            (0.00, 3.16),
        ]
        m.add_lathe(0.0, z_pos, mini_profile, sides=8, uv_box=UV_TIN)
        m.add_cross(0.0, 3.12, z_pos, 0.36, UV_GOLD)

    return m


def export_pdx_mesh(builder: MeshBuilder, out_path: str) -> int:
    pos_list = []
    nrm_list = []
    tan_list = []
    uv_list = []
    tri_list = []
    bone_idx_list = []
    bone_w_list = []

    for p0, p1, p2, uv0, uv1, uv2 in builder.tris:
        # Standard CCW outward winding: cross(p1 - p0, p2 - p0) points outward
        pts = [p0, p1, p2]
        uvs = [uv0, uv1, uv2]
        e1 = pts[1] - pts[0]
        e2 = pts[2] - pts[0]
        n = np.cross(e1, e2)
        nlen = np.linalg.norm(n)
        if nlen < 1e-8:
            continue
        n = n / nlen

        du1, dv1 = uvs[1][0] - uvs[0][0], uvs[1][1] - uvs[0][1]
        du2, dv2 = uvs[2][0] - uvs[0][0], uvs[2][1] - uvs[0][1]
        det = du1 * dv2 - du2 * dv1
        t = None
        if abs(det) > 1e-8:
            cand = (e1 * dv2 - e2 * dv1) / det
            cand = cand - n * np.dot(n, cand)
            tlen = np.linalg.norm(cand)
            if tlen > 1e-8:
                t = cand / tlen
        if t is None:
            ref = np.array([1.0, 0.0, 0.0]) if abs(n[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
            t = np.cross(ref, n)
            t = t / np.linalg.norm(t)

        base_idx = len(pos_list) // 3
        for k in range(3):
            pos_list.extend(pts[k].tolist())
            nrm_list.extend(n.tolist())
            tan_list.extend([float(t[0]), float(t[1]), float(t[2]), 1.0])
            uv_list.extend([float(uvs[k][0]), float(uvs[k][1])])
            bone_idx_list.extend([0, -1, -1, -1])
            bone_w_list.extend([1.0, 0.0, 0.0, 0.0])
        tri_list.extend([base_idx, base_idx + 1, base_idx + 2])

    pts_np = np.array(pos_list, dtype=np.float32).reshape((-1, 3))
    aabb_min = pts_np.min(axis=0).tolist()
    aabb_max = pts_np.max(axis=0).tolist()

    w = PdxBinaryWriter()
    w.prop_i("pdxasset", [1, 0])

    w.begin_obj(1, "object")
    w.begin_obj(2, "prykarpattia_churchShape")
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
    w.prop_s("diff", ["prykarpattia_church_diffuse.dds"])
    w.prop_s("n", ["prykarpattia_church_normal.dds"])
    w.prop_s("spec", ["prykarpattia_church_specular.dds"])

    w.begin_obj(4, "skin")
    w.prop_i("bones", [1])
    w.prop_i("ix", bone_idx_list)
    w.prop_f("w", bone_w_list)

    w.begin_obj(3, "skeleton")
    w.begin_obj(4, "root")
    w.prop_i("ix", [0])
    w.prop_f("tx", [
        1.0, 0.0, 0.0,
        0.0, 1.0, 0.0,
        0.0, 0.0, 1.0,
        0.0, 0.0, 0.0,
    ])

    w.write_file(out_path)
    return len(tri_list) // 3


def write_gfx_and_asset() -> None:
    os.makedirs(ENTITIES_DIR, exist_ok=True)
    gfx_path = os.path.join(ENTITIES_DIR, "prykarpattia_churches.gfx")
    asset_path = os.path.join(ENTITIES_DIR, "prykarpattia_churches.asset")

    with open(gfx_path, "w", encoding="utf-8") as f:
        f.write(
            'objectTypes = {\n'
            '\tpdxmesh = {\n'
            '\t\tname = "prykarpattia_church_mesh"\n'
            '\t\tfile = "gfx/models/buildings/prykarpattia_church.mesh"\n'
            '\t}\n'
            '}\n'
        )

    with open(asset_path, "w", encoding="utf-8") as f:
        f.write(
            'entity = {\n'
            '\tname = "prykarpattia_church_entity"\n'
            '\tpdxmesh = "prykarpattia_church_mesh"\n'
            '}\n'
        )


def populate_ambient_objects() -> int:
    h_arr = np.array(Image.open(os.path.join(MAP_DIR, "heightmap.bmp")), dtype=np.float32)
    t_arr = np.array(Image.open(os.path.join(MAP_DIR, "terrain.bmp")))

    with open(GEOJSON_PATH, encoding="utf-8") as f:
        gj = json.load(f)

    # Deduplicate churches that appear as both Point and Polygon within ~2px
    churches = []
    for feat in gj["features"]:
        p = feat.get("properties", {})
        if p.get("amenity") not in ("place_of_worship", "monastery"):
            continue
        g = feat["geometry"]
        coords = g["coordinates"]
        if g["type"] == "Point":
            lon, lat = coords[0], coords[1]
        elif g["type"] == "Polygon":
            pts = coords[0]
            lon = sum(c[0] for c in pts) / len(pts)
            lat = sum(c[1] for c in pts) / len(pts)
        elif g["type"] == "MultiPolygon":
            pts = coords[0][0]
            lon = sum(c[0] for c in pts) / len(pts)
            lat = sum(c[1] for c in pts) / len(pts)
        else:
            continue

        if not (LON_MIN <= lon <= LON_MAX and LAT_MIN <= lat <= LAT_MAX):
            continue

        px = RX0 + (lon - LON_MIN) / (LON_MAX - LON_MIN) * (RX1 - RX0)
        py = RY0 + (LAT_MAX - lat) / (LAT_MAX - LAT_MIN) * (RY1 - RY0)
        ix, iy = int(round(px)), int(round(py))
        if not (0 <= ix < W and 0 <= iy < H) or t_arr[iy, ix] in (14, 15):
            continue

        # Merge duplicate OSM node+way within 2.5 map pixels
        if any(math.hypot(px - cx, py - cy) < 2.5 for cx, cy, _ in churches):
            continue

        churches.append((px, py, p.get("name", "Church")))

    lines = [
        "type={",
        '\ttype="prykarpattia_church_entity"',
        "\tuse_animation=no",
        "\tscale=0.450000",
        "\talways_visible=no",
    ]
    for idx, (px, py, _name) in enumerate(churches, start=1):
        wx = px
        wy = 0.0
        wz = float(H - py)
        # Slight deterministic yaw variation so churches look natural
        rot_y = ((idx * 37) % 360) * math.pi / 180.0
        lines.extend([
            "\tobject={",
            f'\t\tname="prykarpattia_church_{idx}"',
            "\t\tposition={",
            f"\t\t\t{wx:.2f} {wy:.2f} {wz:.2f} ",
            "\t\t}",
            "\t\trotation={",
            f"\t\t\t0 {rot_y:.3f} 0 ",
            "\t\t}",
            "\t}",
        ])
    lines.append("}")

    amb_path = os.path.join(MAP_DIR, "ambient_object.txt")
    with open(amb_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return len(churches)


def render_3d_preview(builder: MeshBuilder, out_path: str) -> None:
    """Renders a clean isometric software preview of the 3D church mesh."""
    W_IMG, H_IMG = 900, 560
    img = Image.new("RGB", (W_IMG, H_IMG), (34, 42, 54))
    draw = ImageDraw.Draw(img)

    # Sample flat colors per UV region for fast painter's algorithm preview
    def uv_to_color(u, v):
        if u < 0.5 and v < 0.5:
            return (104, 62, 32)   # timber logs
        if u >= 0.5 and v < 0.5:
            return (182, 190, 196) # silver tin
        if u < 0.5 and v >= 0.5:
            return (162, 172, 180) # tin + windows
        if u < 0.75 and v < 0.75:
            return (176, 122, 66)  # porch door
        if u >= 0.75 and v < 0.75:
            return (238, 192, 66)  # gold crosses
        return (96, 94, 88)        # stone plinth

    light = np.array([0.55, 0.75, 0.45])
    light = light / np.linalg.norm(light)

    views = [
        ("Front-Left 3/4", math.radians(-38), math.radians(22), 240, 405, 88),
        ("Rear-Right 3/4", math.radians(142), math.radians(24), 660, 405, 88),
    ]

    for title, yaw, pitch, ox, oy, scale in views:
        cy, sy = math.cos(yaw), math.sin(yaw)
        cp, sp = math.cos(pitch), math.sin(pitch)
        ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
        rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
        rot = rx @ ry

        projected = []
        for p0, p1, p2, uv0, uv1, uv2 in builder.tris:
            n = np.cross(p1 - p0, p2 - p0)
            nlen = np.linalg.norm(n)
            if nlen < 1e-8:
                continue
            n = n / nlen
            q0, q1, q2 = rot @ p0, rot @ p1, rot @ p2
            qn = rot @ n
            if qn[2] < -0.05:
                continue
            depth = (q0[2] + q1[2] + q2[2]) / 3.0
            um = (uv0[0] + uv1[0] + uv2[0]) / 3.0
            vm = (uv0[1] + uv1[1] + uv2[1]) / 3.0
            base_c = np.array(uv_to_color(um, vm), dtype=np.float64)
            lit = 0.42 + 0.58 * max(0.0, float(np.dot(n, light)))
            col = tuple(int(np.clip(c * lit, 0, 255)) for c in base_c)
            poly = [
                (ox + q0[0] * scale, oy - q0[1] * scale),
                (ox + q1[0] * scale, oy - q1[1] * scale),
                (ox + q2[0] * scale, oy - q2[1] * scale),
            ]
            projected.append((depth, poly, col))

        projected.sort(key=lambda item: item[0])
        for _, poly, col in projected:
            draw.polygon(poly, fill=col, outline=(30, 34, 40))

    img.save(out_path)


def main():
    os.makedirs(MODELS_DIR, exist_ok=True)
    generate_textures(MODELS_DIR)
    builder = build_church_geometry()
    mesh_path = os.path.join(MODELS_DIR, "prykarpattia_church.mesh")
    n_tris = export_pdx_mesh(builder, mesh_path)
    write_gfx_and_asset()
    n_churches = populate_ambient_objects()
    render_3d_preview(builder, PREVIEW_PATH)
    print(f"Exported {mesh_path}: {n_tris} triangles")
    print(f"Placed {n_churches} churches in mod/map/ambient_object.txt")
    print(f"Rendered 3D preview to {PREVIEW_PATH}")


if __name__ == "__main__":
    main()
