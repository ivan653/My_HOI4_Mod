#!/usr/bin/env python3
"""
Procedural 3D Model, PBR Texture, Skeleton & Animation Generator for HOI4:
"Podolian Partisan" (Подільський Партизан)

Outputs native HOI4 binary .mesh, 4 .anim files, 1024x1024 DDS textures
(diffuse, normal, specular), .gfx/.asset definitions, and a 3-view preview PNG.

Matches vanilla HOI4 eastern_european_infantry.mesh technical specifications:
- Paradox Y-up, facing -Z, +X = character's left
- Height: ~7.45 units (used with scale = 0.8 in .asset)
- Indexed shared vertices with smooth normals
- Skinning with bones = 4 (exact vanilla format)
- Shader: PdxMeshAdvanced
"""

import math
import os
import struct
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

MOD_DIR = r"C:\Users\vital\My_HOI4_Mod\mod"
INF_DIR = os.path.join(MOD_DIR, "gfx", "models", "units", "infantry")
ENT_DIR = os.path.join(MOD_DIR, "gfx", "entities")
PREVIEW_PATH = r"C:\Users\vital\.gemini\antigravity\brain\d64f008b-c4e0-45b6-9d2d-31ab6c2d72e6\scratch\podolian_partisan_preview.png"


# ---------------------------------------------------------------------------
# Paradox Binary Asset (@@b@) Writer
# ---------------------------------------------------------------------------
class PdxBinaryWriter:
    def __init__(self):
        self.buf = bytearray(b"@@b@")

    def begin_obj(self, depth: int, name: str):
        self.buf.extend(b"[" * depth)
        self.buf.extend(name.encode("latin1") + b"\x00")

    def prop_i(self, name: str, vals):
        nb = name.encode("latin1")
        self.buf.append(ord("!"))
        self.buf.append(len(nb))
        self.buf.extend(nb)
        self.buf.append(ord("i"))
        self.buf.extend(struct.pack("<I", len(vals)))
        self.buf.extend(struct.pack(f"<{len(vals)}i", *vals))

    def prop_f(self, name: str, vals):
        nb = name.encode("latin1")
        self.buf.append(ord("!"))
        self.buf.append(len(nb))
        self.buf.extend(nb)
        self.buf.append(ord("f"))
        self.buf.extend(struct.pack("<I", len(vals)))
        self.buf.extend(struct.pack(f"<{len(vals)}f", *vals))

    def prop_s(self, name: str, vals):
        nb = name.encode("latin1")
        self.buf.append(ord("!"))
        self.buf.append(len(nb))
        self.buf.extend(nb)
        self.buf.append(ord("s"))
        self.buf.extend(struct.pack("<I", len(vals)))
        for s in vals:
            sb = s.encode("latin1") + b"\x00"
            self.buf.extend(struct.pack("<I", len(sb)))
            self.buf.extend(sb)

    def write_file(self, path: str):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(self.buf)


# ---------------------------------------------------------------------------
# Skeleton Definition (Paradox Y-up, Height ~7.45, Facing -Z, +X = Left)
# ---------------------------------------------------------------------------
BONES = [
    # (name, parent_idx, world_pos_pdx)
    ("root",        None, ( 0.00, 0.00,  0.00)),
    ("pelvis",      0,    ( 0.00, 3.65,  0.00)),
    ("spine",       1,    ( 0.00, 4.10,  0.00)),
    ("head",        2,    ( 0.00, 5.95,  0.00)),
    ("thigh_L",     1,    ( 0.44, 3.55,  0.00)),
    ("shin_L",      4,    ( 0.48, 1.90,  0.00)),
    ("thigh_R",     1,    (-0.44, 3.55,  0.00)),
    ("shin_R",      6,    (-0.48, 1.90,  0.00)),
    ("upper_arm_L", 2,    ( 0.98, 5.60,  0.05)),
    ("forearm_L",   8,    ( 1.05, 4.45, -0.35)),
    ("upper_arm_R", 2,    (-0.98, 5.60,  0.05)),
    ("forearm_R",   10,   (-1.05, 4.45, -0.25)),
    ("weapon",      2,    (-0.35, 4.40, -0.82)),
]

BONE_IDX = {b[0]: i for i, b in enumerate(BONES)}


def bone_local_rest(idx: int):
    _, parent, wpos = BONES[idx]
    if parent is None:
        return wpos
    pw = BONES[parent][2]
    return (wpos[0] - pw[0], wpos[1] - pw[1], wpos[2] - pw[2])


# ---------------------------------------------------------------------------
# UV Atlas Regions (normalized [u0, v0, u1, v1] in image top-down coords)
# ---------------------------------------------------------------------------
# 4x4 grid of 256x256 tiles on 1024x1024 atlas (with 4px padding inside each)
def tile_uv(col, row):
    pad = 6.0 / 1024.0
    u0 = col * 0.25 + pad
    u1 = (col + 1) * 0.25 - pad
    v0 = row * 0.25 + pad
    v1 = (row + 1) * 0.25 - pad
    return (u0, v0, u1, v1)


UV_TUNIC      = tile_uv(0, 0)  # Olive-khaki wool tunic & sleeves
UV_TROUSERS   = tile_uv(1, 0)  # Slightly darker khaki trousers
UV_KEPTAR     = tile_uv(2, 0)  # Cream sheepskin vest with Podolian red/brown embroidery
UV_FUR_TRIM   = tile_uv(3, 0)  # Dark brown sheepskin fleece / papakha fur
UV_ARMBAND    = tile_uv(0, 1)  # Blue-and-yellow partisan armband
UV_SKIN_FACE  = tile_uv(1, 1)  # Tanned face with eyes, brows, mustache
UV_SKIN_HAND  = tile_uv(2, 1)  # Plain tanned skin for hands & neck
UV_BOOTS      = tile_uv(3, 1)  # Weathered dark brown leather jackboots
UV_LEATHER    = tile_uv(0, 2)  # Medium-dark brown leather (belt, bandolier, pouches)
UV_CANVAS     = tile_uv(1, 2)  # Khaki-tan canvas (haversack, canteen cover, sling)
UV_WOOD       = tile_uv(2, 2)  # Warm walnut wood (Mosin rifle stock)
UV_METAL      = tile_uv(3, 2)  # Dark blued gunmetal steel (barrel, receiver, bolt)
UV_BRASS      = tile_uv(0, 3)  # Red-gold cockade badge
UV_GRENADE    = tile_uv(1, 3)  # Dark olive cast-iron F-1 grenade
UV_BUCKLE     = tile_uv(2, 3)  # Pure antique brass belt buckle


# ---------------------------------------------------------------------------
# Procedural 1024x1024 PBR Texture Atlas Generator (Diffuse, Normal, Specular)
# ---------------------------------------------------------------------------
def generate_textures(out_dir: str):
    W = H = 1024
    rng = np.random.default_rng(42)

    diff = Image.new("RGBA", (W, H), (100, 100, 100, 255))
    height = Image.new("L", (W, H), 128)
    spec = Image.new("RGBA", (W, H), (35, 35, 35, 255))

    dd = ImageDraw.Draw(diff)
    hd = ImageDraw.Draw(height)
    sd = ImageDraw.Draw(spec)

    def fill_tile(col, row, base_rgb, noise_amp=10, spec_val=30, h_amp=14, weave=False):
        x0, y0 = col * 256, row * 256
        arr = np.zeros((256, 256, 4), dtype=np.uint8)
        n = rng.normal(0, noise_amp, (256, 256, 1))
        for c in range(3):
            arr[:, :, c] = np.clip(base_rgb[c] + n[:, :, 0], 0, 255).astype(np.uint8)
        if weave:
            yy, xx = np.mgrid[0:256, 0:256]
            wpat = (((xx // 2 + yy // 2) % 2) * 2 - 1) * 5
            for c in range(3):
                arr[:, :, c] = np.clip(arr[:, :, c].astype(np.int16) + wpat, 0, 255).astype(np.uint8)
        arr[:, :, 3] = 255
        diff.paste(Image.fromarray(arr, "RGBA"), (x0, y0))

        h_arr = np.clip(128 + rng.normal(0, h_amp, (256, 256)), 0, 255).astype(np.uint8)
        height.paste(Image.fromarray(h_arr, "L"), (x0, y0))

        s_arr = np.full((256, 256, 4), (spec_val, spec_val, spec_val, 255), dtype=np.uint8)
        spec.paste(Image.fromarray(s_arr, "RGBA"), (x0, y0))

    # (0,0) Olive-khaki military tunic
    fill_tile(0, 0, (112, 108, 72), noise_amp=7, spec_val=26, h_amp=10, weave=True)
    # Vertical seam & subtle folds
    for x in range(16, 256, 32):
        dd.line([(x, 0), (x, 255)], fill=(92, 88, 56, 255), width=2)

    # (1,0) Trousers (slightly deeper olive-brown)
    fill_tile(1, 0, (98, 94, 64), noise_amp=8, spec_val=24, h_amp=12, weave=True)

    # (2,0) Cream sheepskin Keptar vest with Podolian red/brown embroidery on FRONT (u=0.5 = center!)
    fill_tile(2, 0, (214, 202, 176), noise_amp=10, spec_val=22, h_amp=16, weave=False)
    kx0, ky0 = 2 * 256, 0
    kcx = kx0 + 128
    # Center front olive tunic strip peeking through open keptar front
    dd.rectangle([kcx - 12, ky0, kcx + 12, ky0 + 240], fill=(104, 100, 66, 255))
    # Dark brown fur trim along front opening & bottom hem
    dd.rectangle([kcx - 22, ky0, kcx - 12, ky0 + 240], fill=(72, 50, 34, 255))
    dd.rectangle([kcx + 12, ky0, kcx + 22, ky0 + 240], fill=(72, 50, 34, 255))
    dd.rectangle([kx0, ky0 + 236, kx0 + 255, ky0 + 255], fill=(72, 50, 34, 255))
    # Traditional Podolian red/brown geometric diamond embroidery bands flanking the front opening
    for bx in (kcx - 42, kcx + 26):
        dd.rectangle([bx, ky0 + 10, bx + 16, ky0 + 232], fill=(148, 42, 32, 255))
        for y in range(ky0 + 18, ky0 + 226, 18):
            dd.polygon([(bx + 8, y - 6), (bx + 14, y), (bx + 8, y + 6), (bx + 2, y)], fill=(58, 32, 24, 255))
            dd.ellipse([bx + 6, y - 2, bx + 10, y + 2], fill=(226, 200, 152, 255))
            hd.polygon([(bx + 8, y - 6), (bx + 14, y), (bx + 8, y + 6), (bx + 2, y)], fill=185)
    # Horizontal lower embroidery stripe around hem
    dd.rectangle([kx0, ky0 + 220, kx0 + 255, ky0 + 234], fill=(148, 42, 32, 255))
    for x in range(kx0 + 8, kx0 + 250, 16):
        dd.polygon([(x, ky0 + 221), (x + 6, ky0 + 227), (x, ky0 + 233), (x - 6, ky0 + 227)], fill=(58, 32, 24, 255))

    # (3,0) Dark charcoal-brown fur (papakha hat + keptar fleece trim)
    fill_tile(3, 0, (62, 48, 38), noise_amp=18, spec_val=20, h_amp=34, weave=False)
    fx0, fy0 = 3 * 256, 0
    for _ in range(900):
        rx = int(rng.integers(fx0 + 2, fx0 + 254))
        ry = int(rng.integers(fy0 + 2, fy0 + 254))
        c = int(rng.integers(38, 86))
        dd.line([(rx, ry), (rx + int(rng.integers(-3, 4)), ry + int(rng.integers(3, 9)))], fill=(c, int(c * 0.78), int(c * 0.62), 255), width=2)

    # (0,1) Blue-and-yellow partisan armband (upper blue, lower yellow)
    ax0, ay0 = 0, 256
    fill_tile(0, 1, (54, 118, 196), noise_amp=6, spec_val=28, h_amp=8, weave=True)
    # Lower half yellow
    y_arr = np.zeros((128, 256, 4), dtype=np.uint8)
    yn = rng.normal(0, 7, (128, 256))
    y_arr[:, :, 0] = np.clip(226 + yn, 0, 255)
    y_arr[:, :, 1] = np.clip(188 + yn, 0, 255)
    y_arr[:, :, 2] = np.clip(48 + yn, 0, 255)
    y_arr[:, :, 3] = 255
    diff.paste(Image.fromarray(y_arr, "RGBA"), (ax0, ay0 + 128))
    # Subtle dark stitched edge lines
    dd.line([(ax0, ay0 + 128), (ax0 + 255, ay0 + 128)], fill=(45, 55, 65, 255), width=2)
    dd.rectangle([ax0, ay0, ax0 + 255, ay0 + 8], fill=(38, 68, 118, 255))
    dd.rectangle([ax0, ay0 + 248, ax0 + 255, ay0 + 255], fill=(168, 138, 34, 255))

    # (1,1) Face skin (u=0.5 is front center of head, v goes top->bottom)
    fill_tile(1, 1, (198, 152, 122), noise_amp=6, spec_val=34, h_amp=6, weave=False)
    scx, scy = 256 + 128, 256 + 128
    # Hair/sideburns on outer edges of UV wrap
    dd.rectangle([256, 256, 256 + 52, 256 + 195], fill=(64, 44, 30, 255))
    dd.rectangle([256 + 204, 256, 256 + 255, 256 + 195], fill=(64, 44, 30, 255))
    # Shadow under brow & jaw
    dd.ellipse([scx - 42, scy - 26, scx + 42, scy + 52], fill=(192, 144, 114, 255))
    # Eyebrows
    dd.line([(scx - 32, scy - 18), (scx - 8, scy - 14)], fill=(62, 42, 28, 255), width=5)
    dd.line([(scx + 8, scy - 14), (scx + 32, scy - 18)], fill=(62, 42, 28, 255), width=5)
    # Eyes
    dd.ellipse([scx - 28, scy - 10, scx - 12, scy + 1], fill=(235, 228, 220, 255))
    dd.ellipse([scx + 12, scy - 10, scx + 28, scy + 1], fill=(235, 228, 220, 255))
    dd.ellipse([scx - 23, scy - 8, scx - 16, scy - 1], fill=(55, 42, 32, 255))
    dd.ellipse([scx + 16, scy - 8, scx + 23, scy - 1], fill=(55, 42, 32, 255))
    # Nose bridge shadow
    dd.polygon([(scx - 5, scy - 8), (scx + 5, scy - 8), (scx + 8, scy + 16), (scx - 8, scy + 16)], fill=(172, 124, 96, 255))
    # Mustache (classic partisan mustache from reference)
    dd.polygon([(scx - 26, scy + 26), (scx - 4, scy + 19), (scx + 4, scy + 19), (scx + 26, scy + 26), (scx + 22, scy + 34), (scx, scy + 28), (scx - 22, scy + 34)], fill=(72, 48, 32, 255))
    # Mouth
    dd.line([(scx - 12, scy + 37), (scx + 12, scy + 37)], fill=(138, 86, 74, 255), width=3)

    # (2,1) Plain tanned skin (hands, neck, ears)
    fill_tile(2, 1, (194, 148, 118), noise_amp=5, spec_val=34, h_amp=5, weave=False)

    # (3,1) Tall dark brown weathered leather jackboots
    fill_tile(3, 1, (56, 44, 34), noise_amp=9, spec_val=82, h_amp=14, weave=False)
    bx0, by0 = 3 * 256, 256
    # Subtle muddy wear near bottom of tile
    dd.rectangle([bx0, by0 + 210, bx0 + 255, by0 + 255], fill=(68, 56, 44, 255))

    # (0,2) Leather gear (belt, bandolier, ammo pouches)
    fill_tile(0, 2, (94, 62, 38), noise_amp=8, spec_val=76, h_amp=12, weave=False)
    lx0, ly0 = 0, 512
    dd.rectangle([lx0 + 6, ly0 + 6, lx0 + 249, ly0 + 249], outline=(62, 38, 22, 255), width=4)

    # (1,2) Khaki-tan canvas (haversack, canteen pouch, rifle sling)
    fill_tile(1, 2, (148, 134, 96), noise_amp=9, spec_val=24, h_amp=12, weave=True)

    # (2,2) Walnut rifle wood stock
    fill_tile(2, 2, (124, 68, 36), noise_amp=8, spec_val=72, h_amp=10, weave=False)
    wx0, wy0 = 2 * 256, 512
    for y in range(wy0, wy0 + 256, 7):
        dd.line([(wx0, y), (wx0 + 255, y + int(rng.integers(-4, 5)))], fill=(96, 50, 24, 255), width=2)

    # (3,2) Blued gunmetal steel (barrel, receiver, bolt)
    fill_tile(3, 2, (58, 62, 66), noise_amp=6, spec_val=155, h_amp=6, weave=False)

    # (0,3) Brass / red-gold cockade & belt buckle
    fill_tile(0, 3, (196, 162, 72), noise_amp=6, spec_val=195, h_amp=8, weave=False)
    ccx, ccy = 128, 3 * 256 + 128
    dd.ellipse([ccx - 75, ccy - 75, ccx + 75, ccy + 75], fill=(168, 44, 34, 255), outline=(218, 184, 86, 255), width=14)
    dd.ellipse([ccx - 28, ccy - 28, ccx + 28, ccy + 28], fill=(224, 192, 92, 255))

    # (1,3) Dark olive F-1 fragmentation grenade (waffle grid)
    fill_tile(1, 3, (74, 84, 56), noise_amp=7, spec_val=68, h_amp=18, weave=False)
    gx0, gy0 = 256, 3 * 256
    for i in range(0, 256, 28):
        dd.line([(gx0 + i, gy0), (gx0 + i, gy0 + 255)], fill=(46, 54, 36, 255), width=4)
        dd.line([(gx0, gy0 + i), (gx0 + 255, gy0 + i)], fill=(46, 54, 36, 255), width=4)
        hd.line([(gx0 + i, gy0), (gx0 + i, gy0 + 255)], fill=70, width=4)
        hd.line([(gx0, gy0 + i), (gx0 + 255, gy0 + i)], fill=70, width=4)

    # (2,3) Pure antique brass belt buckle
    fill_tile(2, 3, (194, 158, 68), noise_amp=6, spec_val=190, h_amp=8, weave=False)
    dd.rectangle([512 + 24, 768 + 24, 512 + 232, 768 + 232], outline=(128, 98, 38, 255), width=12)

    # Convert heightmap -> tangent-space normal map
    h_np = np.array(height.filter(ImageFilter.GaussianBlur(radius=0.8)), dtype=np.float32) / 255.0
    gy_grad, gx_grad = np.gradient(h_np)
    strength = 3.0
    nx = -gx_grad * strength
    ny = -gy_grad * strength
    nz = np.ones_like(h_np)
    nlen = np.sqrt(nx * nx + ny * ny + nz * nz)
    norm_arr = np.zeros((H, W, 4), dtype=np.uint8)
    norm_arr[:, :, 0] = np.clip((nx / nlen * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    norm_arr[:, :, 1] = np.clip((ny / nlen * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    norm_arr[:, :, 2] = np.clip((nz / nlen * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    norm_arr[:, :, 3] = 255
    normal = Image.fromarray(norm_arr, "RGBA")

    os.makedirs(out_dir, exist_ok=True)
    diff.save(os.path.join(out_dir, "podolian_partisan_diffuse.dds"))
    normal.save(os.path.join(out_dir, "podolian_partisan_normal.dds"))
    spec.save(os.path.join(out_dir, "podolian_partisan_specular.dds"))
    return diff


# ---------------------------------------------------------------------------
# Procedural Indexed 3D Mesh Builder (Smooth Normals + Shared Vertices)
# ---------------------------------------------------------------------------
class MeshBuilder:
    def __init__(self):
        self.verts = []     # list of (x, y, z)
        self.uvs = []       # list of (u, v) in DirectX/DDS top-down coords
        self.bones = []     # list of bone_idx
        self.tris = []      # list of (i0, i1, i2) CCW outward in Paradox Y-up

    def add_lathe(self, rings, bone_name, uv_rect, segs=12, cap_bottom=True, cap_top=True,
                  center_offset=(0.0, 0.0, 0.0), rot_xyz=(0.0, 0.0, 0.0), flat_caps=True):
        """
        rings: list of (y, rx, rz, ox, oz) in local space (y up).
        Creates an indexed smooth tube/lathe oriented around local Y, then rotated & translated.
        """
        b_idx = BONE_IDX[bone_name]
        u0, v0, u1, v1 = uv_rect
        n_rings = len(rings)
        R = euler_matrix(*rot_xyz)
        cx, cy, cz = center_offset

        def xform(px, py, pz):
            v = R @ np.array([px, py, pz], dtype=np.float64)
            return (float(v[0] + cx), float(v[1] + cy), float(v[2] + cz))

        ring_indices = []
        for r_i, (y, rx, rz, ox, oz) in enumerate(rings):
            v_coord = v1 - (r_i / max(1, n_rings - 1)) * (v1 - v0)
            row = []
            for s in range(segs + 1):
                # angle 0 = -Z (front), goes CCW around +Y: (-sin(a), cos(a)) -> at a=0: (0, -rz)
                a = 2.0 * math.pi * (s / segs)
                # Map u=0.5 at front (-Z): a=0 at s=segs/2
                a_front = a - math.pi
                px = ox + rx * math.sin(a_front)
                pz = oz - rz * math.cos(a_front)
                u_coord = u0 + (s / segs) * (u1 - u0)
                idx = len(self.verts)
                self.verts.append(xform(px, y, pz))
                self.uvs.append((u_coord, v_coord))
                self.bones.append(b_idx)
                row.append(idx)
            ring_indices.append(row)

        for r_i in range(n_rings - 1):
            r0 = ring_indices[r_i]
            r1 = ring_indices[r_i + 1]
            for s in range(segs):
                a0, a1 = r0[s], r0[s + 1]
                b0, b1 = r1[s], r1[s + 1]
                # Outward CCW winding
                self.tris.append((a0, b0, b1))
                self.tris.append((a0, b1, a1))

        if cap_bottom and n_rings > 0:
            y, rx, rz, ox, oz = rings[0]
            c_idx = len(self.verts)
            self.verts.append(xform(ox, y, oz))
            self.uvs.append(((u0 + u1) * 0.5, v1))
            self.bones.append(b_idx)
            r0 = ring_indices[0]
            for s in range(segs):
                self.tris.append((c_idx, r0[s + 1], r0[s]))

        if cap_top and n_rings > 0:
            y, rx, rz, ox, oz = rings[-1]
            c_idx = len(self.verts)
            self.verts.append(xform(ox, y, oz))
            self.uvs.append(((u0 + u1) * 0.5, v0))
            self.bones.append(b_idx)
            rt = ring_indices[-1]
            for s in range(segs):
                self.tris.append((c_idx, rt[s], rt[s + 1]))

    def add_limb(self, p0, p1, r0, r1, bone_name, uv_rect, segs=10, mid_r=None, cap0=True, cap1=True):
        """Build a smooth cylindrical limb from 3D point p0 to p1."""
        p0 = np.array(p0, dtype=np.float64)
        p1 = np.array(p1, dtype=np.float64)
        axis = p1 - p0
        length = float(np.linalg.norm(axis))
        if length < 1e-5:
            return
        d = axis / length
        up_ref = np.array([0.0, 0.0, 1.0]) if abs(d[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
        side = np.cross(up_ref, d)
        side /= np.linalg.norm(side)
        fwd = np.cross(d, side)

        if mid_r is None:
            mid_r = (r0 + r1) * 0.5
        profile = [
            (0.0, r0),
            (0.25, r0 * 0.6 + mid_r * 0.4),
            (0.50, mid_r),
            (0.75, r1 * 0.6 + mid_r * 0.4),
            (1.0, r1),
        ]
        b_idx = BONE_IDX[bone_name]
        u0, v0, u1, v1 = uv_rect
        ring_indices = []
        for t, rad in profile:
            center = p0 + axis * t
            v_c = v0 + t * (v1 - v0)
            row = []
            for s in range(segs + 1):
                a = 2.0 * math.pi * (s / segs)
                pt = center + (math.cos(a) * side + math.sin(a) * fwd) * rad
                idx = len(self.verts)
                self.verts.append((float(pt[0]), float(pt[1]), float(pt[2])))
                self.uvs.append((u0 + (s / segs) * (u1 - u0), v_c))
                self.bones.append(b_idx)
                row.append(idx)
            ring_indices.append(row)

        for ri in range(len(profile) - 1):
            r_a = ring_indices[ri]
            r_b = ring_indices[ri + 1]
            for s in range(segs):
                self.tris.append((r_a[s], r_b[s], r_b[s + 1]))
                self.tris.append((r_a[s], r_b[s + 1], r_a[s + 1]))

        if cap0:
            c0 = len(self.verts)
            self.verts.append((float(p0[0]), float(p0[1]), float(p0[2])))
            self.uvs.append(((u0 + u1) * 0.5, v0))
            self.bones.append(b_idx)
            for s in range(segs):
                self.tris.append((c0, ring_indices[0][s + 1], ring_indices[0][s]))
        if cap1:
            c1 = len(self.verts)
            self.verts.append((float(p1[0]), float(p1[1]), float(p1[2])))
            self.uvs.append(((u0 + u1) * 0.5, v1))
            self.bones.append(b_idx)
            for s in range(segs):
                self.tris.append((c1, ring_indices[-1][s], ring_indices[-1][s + 1]))

    def add_box(self, center, size, bone_name, uv_rect, rot_xyz=(0.0, 0.0, 0.0)):
        """Add an oriented box (for pouches, buckle, rifle receiver, magazine, etc.)."""
        b_idx = BONE_IDX[bone_name]
        u0, v0, u1, v1 = uv_rect
        hx, hy, hz = size[0] * 0.5, size[1] * 0.5, size[2] * 0.5
        R = euler_matrix(*rot_xyz)
        cx, cy, cz = center

        corners = [
            (-hx, -hy, -hz), ( hx, -hy, -hz), ( hx,  hy, -hz), (-hx,  hy, -hz),
            (-hx, -hy,  hz), ( hx, -hy,  hz), ( hx,  hy,  hz), (-hx,  hy,  hz),
        ]
        # 6 faces with outward CCW winding
        face_defs = [
            (0, 3, 2, 1),  # -Z front
            (5, 6, 7, 4),  # +Z back
            (4, 7, 3, 0),  # -X right
            (1, 2, 6, 5),  # +X left
            (3, 7, 6, 2),  # +Y top
            (4, 0, 1, 5),  # -Y bottom
        ]
        f_uvs = [(u0, v1), (u0, v0), (u1, v0), (u1, v1)]
        for f in face_defs:
            base = len(self.verts)
            for k, ci in enumerate(f):
                v = R @ np.array(corners[ci], dtype=np.float64)
                self.verts.append((float(v[0] + cx), float(v[1] + cy), float(v[2] + cz)))
                self.uvs.append(f_uvs[k])
                self.bones.append(b_idx)
            self.tris.append((base, base + 1, base + 2))
            self.tris.append((base, base + 2, base + 3))

    def add_sphere(self, center, radii, bone_name, uv_rect, segs=12, rings=8):
        """Add an ellipsoid/sphere (for head, nose, grenade, hands, shoulders)."""
        rx, ry, rz = radii
        lathe_rings = []
        for i in range(rings + 1):
            phi = -math.pi * 0.5 + math.pi * (i / rings)
            y = math.sin(phi) * ry
            c = max(0.01, math.cos(phi))
            lathe_rings.append((y, rx * c, rz * c, 0.0, 0.0))
        self.add_lathe(lathe_rings, bone_name, uv_rect, segs=segs, cap_bottom=False, cap_top=False, center_offset=center)

    def finalize(self):
        n_verts = len(self.verts)
        pts = np.array(self.verts, dtype=np.float64)
        nrm_acc = np.zeros((n_verts, 3), dtype=np.float64)
        tan_acc = np.zeros((n_verts, 3), dtype=np.float64)
        valid_tris = []

        for i0, i1, i2 in self.tris:
            p0, p1, p2 = pts[i0], pts[i1], pts[i2]
            e1 = p1 - p0
            e2 = p2 - p0
            fn = np.cross(e1, e2)
            flen = np.linalg.norm(fn)
            if flen < 1e-8:
                continue
            nrm_acc[i0] += fn
            nrm_acc[i1] += fn
            nrm_acc[i2] += fn

            uv0, uv1, uv2 = self.uvs[i0], self.uvs[i1], self.uvs[i2]
            du1, dv1 = uv1[0] - uv0[0], uv1[1] - uv0[1]
            du2, dv2 = uv2[0] - uv0[0], uv2[1] - uv0[1]
            det = du1 * dv2 - du2 * dv1
            if abs(det) > 1e-8:
                t = (e1 * dv2 - e2 * dv1) / det
                tan_acc[i0] += t
                tan_acc[i1] += t
                tan_acc[i2] += t

            valid_tris.extend([i0, i1, i2])

        pos_list = []
        nrm_list = []
        tan_list = []
        uv_list = []
        bone_idx_list = []
        bone_w_list = []

        for i in range(n_verts):
            n = nrm_acc[i]
            nlen = np.linalg.norm(n)
            n = n / nlen if nlen > 1e-8 else np.array([0.0, 1.0, 0.0])

            t = tan_acc[i]
            t = t - n * np.dot(n, t)
            tlen = np.linalg.norm(t)
            if tlen > 1e-8:
                t = t / tlen
            else:
                ref = np.array([1.0, 0.0, 0.0]) if abs(n[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
                t = np.cross(ref, n)
                t /= np.linalg.norm(t)

            pos_list.extend(pts[i].tolist())
            nrm_list.extend(n.tolist())
            tan_list.extend([float(t[0]), float(t[1]), float(t[2]), 1.0])
            uv_list.extend([float(self.uvs[i][0]), float(self.uvs[i][1])])
            bone_idx_list.extend([self.bones[i], -1, -1, -1])
            bone_w_list.extend([1.0, 0.0, 0.0, 0.0])

        aabb_min = pts.min(axis=0).tolist()
        aabb_max = pts.max(axis=0).tolist()
        return pos_list, nrm_list, tan_list, uv_list, valid_tris, bone_idx_list, bone_w_list, aabb_min, aabb_max


def euler_matrix(rx, ry, rz):
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Rz @ Ry @ Rx


# ---------------------------------------------------------------------------
# Build the Podolian Partisan 3D Geometry
# ---------------------------------------------------------------------------
def build_podolian_partisan_mesh() -> MeshBuilder:
    m = MeshBuilder()

    # 1. LEGS & TALL LEATHER BOOTS (Height 0.0 -> 3.65)
    for side, sgn in (("L", 1.0), ("R", -1.0)):
        bx = 0.48 * sgn
        # Boot shaft (0.35 -> 1.88)
        boot_rings = [
            (0.32, 0.25, 0.30, bx,  0.04),
            (0.65, 0.27, 0.30, bx,  0.03),
            (1.25, 0.31, 0.33, bx,  0.02),
            (1.82, 0.35, 0.36, bx,  0.00),
            (1.90, 0.36, 0.37, bx,  0.00),
        ]
        m.add_lathe(boot_rings, f"shin_{side}", UV_BOOTS, segs=12)
        # Foot & rounded toe box (0.00 -> 0.38, pointing -Z)
        m.add_box((bx, 0.16, -0.22), (0.44, 0.28, 0.72), f"shin_{side}", UV_BOOTS)
        m.add_sphere((bx, 0.15, -0.56), (0.21, 0.14, 0.22), f"shin_{side}", UV_BOOTS, segs=10, rings=6)
        # Boot sole rim
        m.add_box((bx, 0.04, -0.22), (0.47, 0.08, 0.96), f"shin_{side}", UV_BOOTS)

        # Khaki military trousers / breeches (1.85 -> 3.62)
        thigh_rings = [
            (1.85, 0.34, 0.35, bx,         0.00),
            (2.10, 0.41, 0.41, bx,         0.00),
            (2.65, 0.46, 0.45, bx * 0.96,  0.00),
            (3.25, 0.48, 0.47, bx * 0.90,  0.00),
            (3.62, 0.44, 0.44, bx * 0.85,  0.00),
        ]
        m.add_lathe(thigh_rings, f"thigh_{side}", UV_TROUSERS, segs=12)

    # 2. PELVIS & LOWER TUNIC SKIRT (3.25 -> 4.18)
    pelvis_rings = [
        (3.22, 0.94, 0.62, 0.0, 0.02),
        (3.55, 0.90, 0.59, 0.0, 0.02),
        (3.90, 0.84, 0.55, 0.0, 0.02),
        (4.15, 0.82, 0.54, 0.0, 0.02),
    ]
    m.add_lathe(pelvis_rings, "pelvis", UV_TUNIC, segs=16)

    # Waist Leather Belt + Brass Buckle (3.86 -> 4.10)
    belt_rings = [
        (3.86, 0.88, 0.58, 0.0, 0.01),
        (4.10, 0.88, 0.58, 0.0, 0.01),
    ]
    m.add_lathe(belt_rings, "pelvis", UV_LEATHER, segs=16)
    m.add_box((0.0, 3.98, -0.59), (0.28, 0.24, 0.10), "pelvis", UV_BUCKLE)

    # Belt Gear: Right Hip Ammo Pouch + Canteen, Left Hip Canvas Haversack, Front F-1 Grenade
    m.add_box((-0.78, 3.85, -0.25), (0.24, 0.36, 0.40), "pelvis", UV_LEATHER)
    m.add_sphere((-0.94, 3.55, 0.12), (0.22, 0.30, 0.18), "pelvis", UV_CANVAS, segs=10, rings=6)
    m.add_box((0.86, 3.58, -0.05), (0.34, 0.52, 0.58), "pelvis", UV_CANVAS, rot_xyz=(0.0, 0.0, -0.10))
    # F-1 Fragmentation Grenade hanging on front-left of belt
    m.add_sphere((0.36, 3.68, -0.60), (0.14, 0.21, 0.14), "pelvis", UV_GRENADE, segs=10, rings=6)
    m.add_box((0.36, 3.92, -0.60), (0.08, 0.14, 0.08), "pelvis", UV_METAL)

    # 3. TORSO, OLIVE TUNIC & EMBROIDERED SHEEPSKIN KEPTAR VEST (4.05 -> 5.95)
    # Inner olive tunic torso
    torso_rings = [
        (4.05, 0.82, 0.54, 0.0, 0.02),
        (4.55, 0.88, 0.58, 0.0, 0.02),
        (5.15, 0.98, 0.62, 0.0, 0.02),
        (5.65, 1.02, 0.58, 0.0, 0.03),
        (5.90, 0.58, 0.44, 0.0, 0.02),
    ]
    m.add_lathe(torso_rings, "spine", UV_TUNIC, segs=16)

    # Tunic collar
    collar_rings = [
        (5.78, 0.42, 0.40, 0.0, 0.00),
        (6.05, 0.38, 0.36, 0.0, 0.00),
    ]
    m.add_lathe(collar_rings, "spine", UV_TUNIC, segs=12)

    # Cream Sheepskin Keptar Vest (slightly larger shell over torso)
    keptar_rings = [
        (4.12, 0.90, 0.60, 0.0, 0.02),
        (4.65, 0.95, 0.63, 0.0, 0.02),
        (5.25, 1.03, 0.66, 0.0, 0.02),
        (5.72, 1.01, 0.60, 0.0, 0.03),
    ]
    m.add_lathe(keptar_rings, "spine", UV_KEPTAR, segs=16)

    # Dark-brown fleece fur collar & hem trim on the Keptar
    fur_collar_rings = [
        (5.66, 0.58, 0.52, 0.0, -0.04),
        (5.92, 0.54, 0.48, 0.0, -0.04),
    ]
    m.add_lathe(fur_collar_rings, "spine", UV_FUR_TRIM, segs=14)
    fur_hem_rings = [
        (4.06, 0.93, 0.62, 0.0, 0.02),
        (4.22, 0.93, 0.62, 0.0, 0.02),
    ]
    m.add_lathe(fur_hem_rings, "spine", UV_FUR_TRIM, segs=16)

    # Diagonal Leather Ammo Bandolier across chest (from right shoulder to left waist)
    m.add_limb((-0.58, 5.72, -0.45), (0.62, 4.18, -0.56), 0.14, 0.14, "spine", UV_LEATHER, segs=8)
    m.add_limb((-0.58, 5.72,  0.46), (0.62, 4.18,  0.54), 0.12, 0.12, "spine", UV_LEATHER, segs=8)
    for k in range(4):
        t = 0.22 + k * 0.18
        px = -0.58 + t * (0.62 - (-0.58))
        py =  5.72 + t * (4.18 - 5.72)
        pz = -0.56 - 0.06 * math.sin(t * math.pi)
        m.add_box((px, py, pz), (0.20, 0.28, 0.16), "spine", UV_LEATHER, rot_xyz=(0.0, 0.0, 0.68))

    # 4. HEAD, FACE & FUR PAPAKHA / KUBANKA HAT (5.95 -> 7.45)
    # Neck
    m.add_limb((0.0, 5.88, 0.0), (0.0, 6.22, 0.0), 0.28, 0.26, "head", UV_SKIN_HAND, segs=10)
    # Head (slightly elongated oval, UV_SKIN_FACE maps front face to -Z)
    m.add_sphere((0.0, 6.56, -0.02), (0.42, 0.50, 0.46), "head", UV_SKIN_FACE, segs=16, rings=10)
    # Nose & Ears
    m.add_sphere((0.0, 6.52, -0.48), (0.08, 0.11, 0.09), "head", UV_SKIN_HAND, segs=8, rings=6)
    m.add_sphere(( 0.42, 6.56, 0.02), (0.08, 0.14, 0.09), "head", UV_SKIN_HAND, segs=8, rings=6)
    m.add_sphere((-0.42, 6.56, 0.02), (0.08, 0.14, 0.09), "head", UV_SKIN_HAND, segs=8, rings=6)

    # Fur Papakha / Kubanka Hat (6.80 -> 7.45, tilted slightly back)
    hat_rings = [
        (0.00, 0.48, 0.52, 0.0, 0.0),
        (0.18, 0.50, 0.54, 0.0, 0.0),
        (0.42, 0.49, 0.53, 0.0, 0.0),
        (0.58, 0.44, 0.48, 0.0, 0.0),
        (0.66, 0.22, 0.24, 0.0, 0.0),
    ]
    m.add_lathe(hat_rings, "head", UV_FUR_TRIM, segs=16, center_offset=(0.0, 6.80, 0.04), rot_xyz=(0.10, 0.0, 0.0))
    # Brass & Red Cockade Badge on front of Papakha
    m.add_sphere((0.0, 7.12, -0.50), (0.11, 0.11, 0.06), "head", UV_BRASS, segs=10, rings=6)

    # 5. ARMS, HANDS & BLUE-YELLOW PARTISAN ARMBAND
    # Left Arm (supports rifle fore-end across chest)
    sh_L = ( 0.98, 5.56,  0.04)
    el_L = ( 1.08, 4.46, -0.34)
    ha_L = ( 0.42, 4.30, -0.94)
    m.add_sphere(sh_L, (0.34, 0.34, 0.34), "upper_arm_L", UV_TUNIC, segs=10, rings=6)
    m.add_limb(sh_L, el_L, 0.30, 0.26, "upper_arm_L", UV_TUNIC, segs=10)
    # Raised Blue-and-Yellow Partisan Armband around upper_arm_L!
    ab_p0 = tuple(sh_L[i] * 0.68 + el_L[i] * 0.32 for i in range(3))
    ab_p1 = tuple(sh_L[i] * 0.34 + el_L[i] * 0.66 for i in range(3))
    m.add_limb(ab_p0, ab_p1, 0.32, 0.30, "upper_arm_L", UV_ARMBAND, segs=12, cap0=False, cap1=False)

    m.add_sphere(el_L, (0.25, 0.25, 0.25), "forearm_L", UV_TUNIC, segs=10, rings=6)
    m.add_limb(el_L, ha_L, 0.24, 0.19, "forearm_L", UV_TUNIC, segs=10)
    m.add_sphere(ha_L, (0.18, 0.17, 0.20), "forearm_L", UV_SKIN_HAND, segs=10, rings=6)

    # Right Arm (grips rifle stock / trigger)
    sh_R = (-0.98, 5.56,  0.04)
    el_R = (-1.12, 4.48, -0.22)
    ha_R = (-0.42, 4.52, -0.78)
    m.add_sphere(sh_R, (0.34, 0.34, 0.34), "upper_arm_R", UV_TUNIC, segs=10, rings=6)
    m.add_limb(sh_R, el_R, 0.30, 0.26, "upper_arm_R", UV_TUNIC, segs=10)
    m.add_sphere(el_R, (0.25, 0.25, 0.25), "forearm_R", UV_TUNIC, segs=10, rings=6)
    m.add_limb(el_R, ha_R, 0.24, 0.19, "forearm_R", UV_TUNIC, segs=10)
    m.add_sphere(ha_R, (0.18, 0.17, 0.20), "forearm_R", UV_SKIN_HAND, segs=10, rings=6)

    # 6. MOSIN-NAGANT RIFLE (held diagonally across chest, barrel forward-left -Z / +X)
    # Axis from buttstock (-1.10, 4.78, -0.58) to muzzle (+1.35, 3.88, -1.68)
    p_butt   = np.array([-1.10, 4.78, -0.58])
    p_wrist  = np.array([-0.42, 4.54, -0.82])
    p_recv   = np.array([-0.10, 4.42, -0.96])
    p_fore   = np.array([ 0.82, 4.08, -1.40])
    p_muzzle = np.array([ 1.48, 3.84, -1.72])

    # Buttstock & Wooden Body
    m.add_limb(p_butt, p_wrist, 0.16, 0.10, "weapon", UV_WOOD, segs=8)
    m.add_limb(p_wrist, p_fore, 0.11, 0.09, "weapon", UV_WOOD, segs=8)
    # Steel Receiver, Magazine Box & Bolt Handle
    m.add_limb(p_wrist + np.array([0.0, 0.06, 0.0]), p_recv + np.array([0.18, 0.06, -0.06]), 0.08, 0.08, "weapon", UV_METAL, segs=8)
    m.add_box(tuple(p_recv + np.array([0.08, -0.10, -0.04])), (0.10, 0.20, 0.22), "weapon", UV_METAL)
    # Bolt handle sticking out
    m.add_limb(p_recv + np.array([0.0, 0.08, 0.0]), p_recv + np.array([-0.08, 0.18, -0.14]), 0.03, 0.04, "weapon", UV_METAL, segs=6)
    # Blued Steel Barrel & Cleaning Rod
    m.add_limb(p_recv + np.array([0.0, 0.07, 0.0]), p_muzzle, 0.055, 0.045, "weapon", UV_METAL, segs=8)
    m.add_limb(p_fore + np.array([0.0, -0.06, 0.0]), p_muzzle + np.array([-0.08, -0.05, 0.04]), 0.025, 0.025, "weapon", UV_METAL, segs=6)
    # Front Sight Post
    m.add_box(tuple(p_muzzle + np.array([-0.08, 0.09, 0.04])), (0.04, 0.12, 0.06), "weapon", UV_METAL)
    # Hanging Leather Rifle Sling (2 segments forming a gentle curve under the rifle)
    p_sling_mid = (p_butt + p_fore) * 0.5 + np.array([0.0, -0.62, -0.08])
    m.add_limb(p_butt + np.array([0.15, -0.08, 0.0]), p_sling_mid, 0.035, 0.035, "weapon", UV_CANVAS, segs=6)
    m.add_limb(p_sling_mid, p_fore + np.array([-0.05, -0.06, 0.0]), 0.035, 0.035, "weapon", UV_CANVAS, segs=6)

    return m, tuple(p_muzzle.tolist())


# ---------------------------------------------------------------------------
# Export .mesh & .anim Files
# ---------------------------------------------------------------------------
def write_partisan_mesh(out_path: str, arrays, muzzle_wpos):
    pos_list, nrm_list, tan_list, uv_list, tri_list, bone_idx_list, bone_w_list, aabb_min, aabb_max = arrays
    w = PdxBinaryWriter()
    w.prop_i("pdxasset", [1, 0])

    w.begin_obj(1, "object")
    w.begin_obj(2, "podolian_partisanShape")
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
    w.prop_s("diff", ["podolian_partisan_diffuse.dds"])
    w.prop_s("n", ["podolian_partisan_normal.dds"])
    w.prop_s("spec", ["podolian_partisan_specular.dds"])

    w.begin_obj(4, "skin")
    w.prop_i("bones", [4])  # Exact vanilla HOI4 format (4 entries per vertex in ix/w)
    w.prop_i("ix", bone_idx_list)
    w.prop_f("w", bone_w_list)

    w.begin_obj(3, "skeleton")
    for idx, (bname, parent, wpos) in enumerate(BONES):
        w.begin_obj(4, bname)
        w.prop_i("ix", [idx])
        if parent is not None:
            w.prop_i("pa", [parent])
        w.prop_f("tx", [
            1.0, 0.0, 0.0,
            0.0, 1.0, 0.0,
            0.0, 0.0, 1.0,
            -wpos[0], -wpos[1], -wpos[2],
        ])

    weap_wpos = BONES[BONE_IDX["weapon"]][2]
    muzzle_lpos = [
        muzzle_wpos[0] - weap_wpos[0],
        muzzle_wpos[1] - weap_wpos[1],
        muzzle_wpos[2] - weap_wpos[2],
    ]
    w.begin_obj(1, "locator")
    w.begin_obj(2, "muzzle")
    w.prop_f("p", muzzle_lpos)
    w.prop_f("q", [0.0, 0.0, 0.0, -1.0])
    w.prop_s("pa", ["weapon"])

    w.write_file(out_path)


def quat_mul(q1, q2):
    x1, y1, z1, w1 = q1
    x2, y2, z2, w2 = q2
    return (
        w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
        w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
        w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2,
        w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2,
    )


def quat_from_euler_xyz(rx: float, ry: float, rz: float):
    qx = (math.sin(rx * 0.5), 0.0, 0.0, math.cos(rx * 0.5))
    qy = (0.0, math.sin(ry * 0.5), 0.0, math.cos(ry * 0.5))
    qz = (0.0, 0.0, math.sin(rz * 0.5), math.cos(rz * 0.5))
    return quat_mul(qz, quat_mul(qy, qx))


def write_anim(out_path: str, fps: float, num_frames: int, frame_fn):
    t_anim, q_anim, rest_t, rest_q = {}, {}, {}, {}
    for b_idx in range(len(BONES)):
        ts, qs = [], []
        for f in range(num_frames):
            t, q = frame_fn(f, b_idx)
            ts.append(t)
            qs.append(q)
        rest_t[b_idx] = ts[0]
        rest_q[b_idx] = qs[0]
        if any(max(abs(a - b) for a, b in zip(t, ts[0])) > 1e-5 for t in ts[1:]):
            t_anim[b_idx] = ts
        if any(max(abs(a - b) for a, b in zip(q, qs[0])) > 1e-5 for q in qs[1:]):
            q_anim[b_idx] = qs

    w = PdxBinaryWriter()
    w.prop_i("pdxasset", [1, 0])
    w.begin_obj(1, "info")
    w.prop_f("fps", [float(fps)])
    w.prop_i("sa", [num_frames])
    w.prop_i("j", [len(BONES)])

    for b_idx, (bname, _, _) in enumerate(BONES):
        sa_str = ("t" if b_idx in t_anim else "") + ("q" if b_idx in q_anim else "")
        w.begin_obj(2, bname)
        w.prop_s("sa", [sa_str])
        w.prop_f("t", list(rest_t[b_idx]))
        w.prop_f("q", list(rest_q[b_idx]))
        w.prop_f("s", [1.0])

    w.begin_obj(1, "samples")
    t_bones = sorted(t_anim.keys())
    q_bones = sorted(q_anim.keys())
    if t_bones:
        t_flat = []
        for f in range(num_frames):
            for b_idx in t_bones:
                t_flat.extend(t_anim[b_idx][f])
        w.prop_f("t", t_flat)
    if q_bones:
        q_flat = []
        for f in range(num_frames):
            for b_idx in q_bones:
                q_flat.extend(q_anim[b_idx][f])
        w.prop_f("q", q_flat)

    w.write_file(out_path)


def lerp_keyframes(keyframes, f):
    if f <= keyframes[0][0]:
        return keyframes[0][1:]
    if f >= keyframes[-1][0]:
        return keyframes[-1][1:]
    for i in range(len(keyframes) - 1):
        f0, f1 = keyframes[i][0], keyframes[i + 1][0]
        if f0 <= f <= f1:
            alpha = (f - f0) / float(f1 - f0)
            return tuple(a + (b - a) * alpha for a, b in zip(keyframes[i][1:], keyframes[i + 1][1:]))
    return keyframes[-1][1:]


# ---------------------------------------------------------------------------
# Software 3-View Preview Renderer (Front, 3/4 Side, Back)
# ---------------------------------------------------------------------------
def render_preview(mesh: MeshBuilder, diff_img: Image.Image, out_path: str):
    diff_np = np.array(diff_img.convert("RGB"), dtype=np.float32)
    pts = np.array(mesh.verts, dtype=np.float64)
    uvs = np.array(mesh.uvs, dtype=np.float64)
    tris = np.array(mesh.tris, dtype=np.int32)

    panel_w, panel_h = 420, 560
    canvas = Image.new("RGB", (panel_w * 3, panel_h), (28, 30, 34))
    cdraw = ImageDraw.Draw(canvas)

    views = [
        ("Front (-Z)", 0.0),
        ("3/4 View", 0.55),
        ("Back (+Z)", math.pi),
    ]

    for vi, (label, yaw) in enumerate(views):
        R = euler_matrix(0.08, yaw, 0.0)
        # Rotate around center (0, 3.7, 0)
        p_rot = (pts - np.array([0.0, 3.7, 0.0])) @ R.T

        # Project: x -> screen X, y -> screen Y (up), z -> depth (smaller z = closer to camera looking toward +Z)
        scale = 62.0
        ox = vi * panel_w + panel_w * 0.5
        oy = panel_h * 0.52

        # Painter's algorithm by average depth (farthest first: largest z first)
        tri_z = p_rot[tris, 2].mean(axis=1)
        order = np.argsort(-tri_z)

        light_dir = np.array([-0.35, 0.65, -0.68])
        light_dir /= np.linalg.norm(light_dir)

        for ti in order:
            i0, i1, i2 = tris[ti]
            q0, q1, q2 = p_rot[i0], p_rot[i1], p_rot[i2]
            fn = np.cross(q1 - q0, q2 - q0)
            flen = np.linalg.norm(fn)
            if flen < 1e-8:
                continue
            fn /= flen
            # Backface cull (camera looks from -Z toward +Z, so facing camera means fn[2] < 0)
            if fn[2] > 0.15:
                continue
            ndotl = max(0.0, float(np.dot(fn, light_dir)))
            shade = 0.42 + 0.62 * ndotl

            # Sample average UV color
            uv_m = (uvs[i0] + uvs[i1] + uvs[i2]) / 3.0
            tx = int(np.clip(uv_m[0] * 1023, 0, 1023))
            ty = int(np.clip(uv_m[1] * 1023, 0, 1023))
            col = np.clip(diff_np[ty, tx] * shade, 0, 255).astype(np.uint8)

            poly = [
                (ox + q0[0] * scale, oy - q0[1] * scale),
                (ox + q1[0] * scale, oy - q1[1] * scale),
                (ox + q2[0] * scale, oy - q2[1] * scale),
            ]
            cdraw.polygon(poly, fill=(int(col[0]), int(col[1]), int(col[2])))

        cdraw.text((vi * panel_w + 14, 14), f"Podolian Partisan - {label}", fill=(230, 230, 220))

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    canvas.save(out_path)


def write_gfx_and_asset():
    gfx_text = """# ==============================================================================
# Hearts of Iron IV - Podolian Partisan Infantry (Mesh)
# ==============================================================================

objectTypes = {
    pdxmesh = {
        name = "podolian_partisan_mesh"
        file = "gfx/models/units/infantry/podolian_partisan.mesh"

        animation = { id = "idle"   type = "podolian_partisan_idle_animation" }
        animation = { id = "move"   type = "podolian_partisan_move_animation" }
        animation = { id = "attack" type = "podolian_partisan_attack_animation" }
        animation = { id = "death"  type = "podolian_partisan_death_animation" }

        scale = 0.8
    }
}
"""
    asset_text = """# ==============================================================================
# Hearts of Iron IV - Podolian Partisan Infantry (Animations & Entities)
# ==============================================================================

animation = {
    name = "podolian_partisan_idle_animation"
    file = "../models/units/infantry/podolian_partisan_idle.anim"
}
animation = {
    name = "podolian_partisan_move_animation"
    file = "../models/units/infantry/podolian_partisan_move.anim"
}
animation = {
    name = "podolian_partisan_attack_animation"
    file = "../models/units/infantry/podolian_partisan_attack.anim"
}
animation = {
    name = "podolian_partisan_death_animation"
    file = "../models/units/infantry/podolian_partisan_death.anim"
}

entity = {
    name = "podolian_partisan_entity"
    pdxmesh = "podolian_partisan_mesh"

    default_state = "idle"
    state = { name = "idle"           animation = "idle"   animation_blend_time = 0.25 }
    state = { name = "training"       animation = "idle"   animation_blend_time = 0.25 }
    state = { name = "move"           animation = "move"   animation_blend_time = 0.25 }
    state = { name = "retreat"        animation = "move"   animation_blend_time = 0.25 }
    state = {
        name = "attack"
        animation = "attack"
        animation_blend_time = 0.15
        event = { time = 0.25 node = "muzzle" particle = "rifle_muzzle_particle" sound = { soundeffect = "infantry_rifle_fire" } }
    }
    state = {
        name = "defend"
        animation = "attack"
        animation_blend_time = 0.15
        event = { time = 0.25 node = "muzzle" particle = "rifle_muzzle_particle" sound = { soundeffect = "infantry_rifle_fire" } }
    }
    state = {
        name = "support_attack"
        animation = "attack"
        animation_blend_time = 0.15
        event = { time = 0.25 node = "muzzle" particle = "rifle_muzzle_particle" sound = { soundeffect = "infantry_rifle_fire" } }
    }
    state = {
        name = "death"
        animation = "death"
        animation_blend_time = 0.15
    }
}

# Replace vanilla minor / generic infantry entities
entity = { name = "infantry_entity" clone = "podolian_partisan_entity" }
entity = { name = "western_european_gfx_infantry_entity" clone = "podolian_partisan_entity" }
entity = { name = "generic_infantry_entity" clone = "podolian_partisan_entity" }
"""
    os.makedirs(ENT_DIR, exist_ok=True)
    with open(os.path.join(ENT_DIR, "zz_podolian_partisan.gfx"), "w", encoding="utf-8") as f:
        f.write(gfx_text)
    with open(os.path.join(ENT_DIR, "zz_podolian_partisan.asset"), "w", encoding="utf-8") as f:
        f.write(asset_text)


def main():
    diff_img = generate_textures(INF_DIR)
    mesh, muzzle_wpos = build_podolian_partisan_mesh()
    arrays = mesh.finalize()

    mesh_path = os.path.join(INF_DIR, "podolian_partisan.mesh")
    write_partisan_mesh(mesh_path, arrays, muzzle_wpos)
    print(
        f"Exported {mesh_path}: {len(arrays[0]) // 3} verts, {len(arrays[4]) // 3} tris, "
        f"AABB min={[round(v, 2) for v in arrays[7]]}, max={[round(v, 2) for v in arrays[8]]}"
    )

    id_q = (0.0, 0.0, 0.0, 1.0)
    idx = BONE_IDX

    def idle_fn(f, b_idx):
        lt = bone_local_rest(b_idx)
        phase = 2.0 * math.pi * (f / 30.0)
        breath = 0.025 * math.sin(phase)
        look_yaw = 0.20 * math.sin(phase)
        if b_idx == idx["spine"]:
            return (lt, quat_from_euler_xyz(breath, 0.0, 0.0))
        if b_idx == idx["head"]:
            return (lt, quat_from_euler_xyz(0.0, look_yaw, 0.0))
        if b_idx == idx["weapon"]:
            return (lt, quat_from_euler_xyz(-breath * 0.5, 0.0, 0.0))
        return (lt, id_q)

    def move_fn(f, b_idx):
        lt = bone_local_rest(b_idx)
        phase = 2.0 * math.pi * (f / 30.0)
        s = math.sin(phase)
        if b_idx == idx["pelvis"]:
            return ((lt[0], lt[1] + 0.16 * abs(math.cos(phase)), lt[2]), id_q)
        if b_idx == idx["spine"]:
            return (lt, quat_from_euler_xyz(-0.10, -0.09 * s, 0.0))
        if b_idx == idx["thigh_L"]:
            return (lt, quat_from_euler_xyz(0.52 * s, 0.0, 0.0))
        if b_idx == idx["thigh_R"]:
            return (lt, quat_from_euler_xyz(-0.52 * s, 0.0, 0.0))
        # Knees bend backward (-X in Paradox Y-up)
        if b_idx == idx["shin_L"]:
            return (lt, quat_from_euler_xyz(-max(0.0, 0.62 * math.cos(phase - 0.5)), 0.0, 0.0))
        if b_idx == idx["shin_R"]:
            return (lt, quat_from_euler_xyz(-max(0.0, -0.62 * math.cos(phase - 0.5)), 0.0, 0.0))
        if b_idx == idx["upper_arm_L"]:
            return (lt, quat_from_euler_xyz(-0.08 * s, 0.0, 0.0))
        if b_idx == idx["upper_arm_R"]:
            return (lt, quat_from_euler_xyz(0.08 * s, 0.0, 0.0))
        return (lt, id_q)

    attack_kfs = [
        (0,  -0.08, 0.00,  0.00,  0.00),
        (5,  -0.08, 0.00, -0.05,  0.00),
        (8,   0.09, 0.45, -0.20,  0.12),
        (16, -0.04, 0.10, -0.07,  0.02),
        (29, -0.08, 0.00,  0.00,  0.00),
    ]

    def attack_fn(f, b_idx):
        lt = bone_local_rest(b_idx)
        sp_pitch, w_back, w_pitch, arm_kick = lerp_keyframes(attack_kfs, f)
        if b_idx == idx["spine"]:
            return (lt, quat_from_euler_xyz(sp_pitch, 0.0, 0.0))
        if b_idx == idx["weapon"]:
            return ((lt[0], lt[1], lt[2] + w_back), quat_from_euler_xyz(w_pitch, 0.0, 0.0))
        if b_idx == idx["upper_arm_R"]:
            return (lt, quat_from_euler_xyz(arm_kick, 0.0, 0.0))
        if b_idx == idx["upper_arm_L"]:
            return (lt, quat_from_euler_xyz(arm_kick * 0.7, 0.0, 0.0))
        return (lt, id_q)

    death_kfs = [
        (0,   0.00, 0.00, 0.00),
        (10, -1.40, 0.75, 0.25),
        (22, -3.10, 1.48, 0.45),
        (29, -3.10, 1.52, 0.48),
    ]

    def death_fn(f, b_idx):
        lt = bone_local_rest(b_idx)
        drop_y, fall_pitch, limb_splay = lerp_keyframes(death_kfs, f)
        if b_idx == idx["pelvis"]:
            return ((lt[0], lt[1] + drop_y, lt[2]), quat_from_euler_xyz(fall_pitch, 0.0, 0.0))
        if b_idx == idx["spine"]:
            return (lt, quat_from_euler_xyz(0.12 * (fall_pitch / 1.5), 0.0, 0.0))
        if b_idx == idx["thigh_L"]:
            return (lt, quat_from_euler_xyz(-0.2 * limb_splay, 0.0, 0.25 * limb_splay))
        if b_idx == idx["thigh_R"]:
            return (lt, quat_from_euler_xyz(-0.15 * limb_splay, 0.0, -0.25 * limb_splay))
        if b_idx == idx["upper_arm_L"]:
            return (lt, quat_from_euler_xyz(0.4 * limb_splay, 0.0, 0.6 * limb_splay))
        if b_idx == idx["upper_arm_R"]:
            return (lt, quat_from_euler_xyz(0.3 * limb_splay, 0.0, -0.5 * limb_splay))
        return (lt, id_q)

    write_anim(os.path.join(INF_DIR, "podolian_partisan_idle.anim"),   30.0, 30, idle_fn)
    write_anim(os.path.join(INF_DIR, "podolian_partisan_move.anim"),   30.0, 30, move_fn)
    write_anim(os.path.join(INF_DIR, "podolian_partisan_attack.anim"), 30.0, 30, attack_fn)
    write_anim(os.path.join(INF_DIR, "podolian_partisan_death.anim"),  30.0, 30, death_fn)
    write_gfx_and_asset()
    render_preview(mesh, diff_img, PREVIEW_PATH)
    print(f"Saved preview to {PREVIEW_PATH}")


if __name__ == "__main__":
    main()
