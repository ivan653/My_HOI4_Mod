#!/usr/bin/env python3
"""
Procedural 3D Barrel-Plane ("Голова колгоспу") builder for Hearts of Iron IV.
Generates:
  - mod/gfx/models/units/planes/barrel_plane.mesh  (PDX @@b@ binary, rigged with spinning propeller bone)
  - mod/gfx/models/units/planes/barrel_plane_idle.anim (smooth 360-deg Z-axis rotor spin)
  - mod/gfx/models/units/planes/barrel_plane_diffuse.dds
  - mod/gfx/models/units/planes/barrel_plane_normal.dds
  - mod/gfx/models/units/planes/barrel_plane_specular.dds
"""

import math
import os
import random
import struct
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# ---------------------------------------------------------------------------
# Output directory
# ---------------------------------------------------------------------------
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SCRIPT_DIR)
PLANES_DIR = os.path.join(PROJECT_DIR, "mod", "gfx", "models", "units", "planes")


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
# Skeleton: 0 = root (body/wings/skis), 1 = propeller (spinning nose rotor)
# HOI4 plane coordinates: X = wingspan, Y = up, -Z = nose (forward)
# ---------------------------------------------------------------------------
BARREL_Y = 4.6
PROP_Z = -9.15

BONES = [
    ("root",      None, (0.0, 0.0, 0.0)),
    ("propeller", 0,    (0.0, BARREL_Y, PROP_Z)),
]


# ---------------------------------------------------------------------------
# Texture Atlas Generator (1024x1024)
# UV layout (DirectX V=0 at top, V=1 at bottom):
#   [0.00..1.00, 0.00..0.50] -> Barrel side wrap (top=blue, bottom=yellow, text "Голова колгоспу")
#   [0.00..0.50, 0.50..1.00] -> Weathered wooden planks (wings, skis, propeller blades)
#   [0.50..0.75, 0.50..0.75] -> Barrel end-cap (off-white rusted metal)
#   [0.75..1.00, 0.50..0.75] -> Dark iron / struts / hub / cockpit rim
#   [0.50..1.00, 0.75..1.00] -> Dark cockpit interior
# ---------------------------------------------------------------------------
def generate_textures(out_dir: str):
    os.makedirs(out_dir, exist_ok=True)
    rng = random.Random(42)
    W, H = 1024, 1024
    img = Image.new("RGBA", (W, H), (80, 80, 80, 255))
    draw = ImageDraw.Draw(img)

    # 1. Barrel side wrap: y in [0..512]
    # Angle theta around barrel: 0 = top (+Y), pi/2 = right (+X), pi = bottom (-Y), 3pi/2 = left (-X)
    # Wait: let's map u in [0..1] along Z (nose -> tail), v in [0..0.5] around circumference:
    # v=0.00 -> top (+Y), v=0.125 -> right (+X), v=0.25 -> bottom (-Y), v=0.375 -> left (-X), v=0.50 -> top (+Y)
    # So upper half is v in [0.00..0.125] and [0.375..0.50] (BLUE)
    # Lower half is v in [0.125..0.375] (YELLOW)
    blue = (48, 108, 168, 255)
    yellow = (212, 174, 42, 255)
    draw.rectangle([0, 0, W, 128], fill=blue)
    draw.rectangle([0, 128, W, 384], fill=yellow)
    draw.rectangle([0, 384, W, 512], fill=blue)

    # Subtle grime & rust speckles on barrel
    for _ in range(1800):
        x = rng.randint(0, W - 1)
        y = rng.randint(0, 511)
        r = rng.randint(1, 5)
        rust = (rng.randint(90, 130), rng.randint(55, 78), rng.randint(28, 42), 140)
        draw.ellipse([x - r, y - r, x + r, y + r], fill=rust)

    # Darker seam lines along the blue/yellow transition & barrel ribs
    for seam_y in (128, 384):
        draw.line([(0, seam_y), (W, seam_y)], fill=(70, 58, 38, 255), width=3)
    for rib_x in (int(W * 0.34), int(W * 0.66)):
        draw.rectangle([rib_x - 8, 0, rib_x + 8, 511], fill=(55, 50, 44, 110))

    # Paint "Голова колгоспу" on both left & right sides (near the blue/yellow line, in blue zone)
    font = None
    for fpath in [
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\calibrib.ttf",
        r"C:\Windows\Fonts\verdanab.ttf",
    ]:
        if os.path.exists(fpath):
            font = ImageFont.truetype(fpath, 58)
            break
    if font is None:
        font = ImageFont.load_default()

    label = "Голова колгоспу"
    # Right side (v ~ 0.08..0.12 -> y ~ 68..124)
    draw.text((190, 62), label, fill=(242, 240, 232, 255), font=font)
    # Left side (v ~ 0.38..0.44 -> y ~ 390..450, mirrored so readable from left side)
    txt_img = Image.new("RGBA", (680, 90), (0, 0, 0, 0))
    td = ImageDraw.Draw(txt_img)
    td.text((10, 10), label, fill=(242, 240, 232, 255), font=font)
    txt_img = txt_img.transpose(Image.Transpose.FLIP_TOP_BOTTOM).transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    img.alpha_composite(txt_img, (170, 392))

    # 2. Wooden planks region: x in [0..512], y in [512..1024]
    draw.rectangle([0, 512, 512, 1024], fill=(138, 100, 62, 255))
    for i in range(0, 512, 8):
        shade = rng.randint(-16, 16)
        col = (
            max(0, min(255, 134 + shade)),
            max(0, min(255, 96 + shade)),
            max(0, min(255, 58 + shade)),
            255,
        )
        draw.rectangle([0, 512 + i, 511, 512 + i + 6], fill=col)
    for plank_y in (640, 768, 896):
        draw.line([(0, plank_y), (511, plank_y)], fill=(62, 42, 24, 255), width=4)

    # 3. Barrel end-cap: x in [512..768], y in [512..768]
    draw.rectangle([512, 512, 768, 768], fill=(214, 210, 198, 255))
    for _ in range(400):
        x = rng.randint(516, 764)
        y = rng.randint(516, 764)
        r = rng.randint(1, 4)
        draw.ellipse([x - r, y - r, x + r, y + r], fill=(140, 92, 52, 120))
    # Cap ring detail
    draw.ellipse([524, 524, 756, 756], outline=(95, 86, 76, 255), width=6)
    # Small bung hole near bottom of cap
    draw.ellipse([624, 694, 656, 726], fill=(150, 144, 132, 255), outline=(72, 64, 58, 255), width=4)

    # 4. Dark iron / struts / hub: x in [768..1024], y in [512..768]
    draw.rectangle([768, 512, 1024, 768], fill=(64, 62, 60, 255))
    for _ in range(250):
        x = rng.randint(770, 1020)
        y = rng.randint(514, 764)
        draw.rectangle([x, y, x + 3, y + 3], fill=(92, 68, 48, 120))

    # 5. Dark cockpit interior: x in [512..1024], y in [768..1024]
    draw.rectangle([512, 768, 1024, 1024], fill=(32, 30, 28, 255))

    diff_path = os.path.join(out_dir, "barrel_plane_diffuse.dds")
    img.save(diff_path)

    # Neutral normal map
    nrm = Image.new("RGBA", (256, 256), (128, 128, 255, 255))
    nrm.save(os.path.join(out_dir, "barrel_plane_normal.dds"))

    # Specular map (HOI4 PdxMeshAdvanced: R=AO/spec, G=gloss, B=metalness)
    spec = Image.new("RGBA", (256, 256), (90, 90, 60, 255))
    sd = ImageDraw.Draw(spec)
    # Matte wood region
    sd.rectangle([0, 128, 128, 256], fill=(50, 35, 15, 255))
    # Shinier metal barrel & hub
    sd.rectangle([0, 0, 256, 128], fill=(120, 110, 95, 255))
    sd.rectangle([192, 128, 256, 192], fill=(130, 120, 110, 255))
    spec.save(os.path.join(out_dir, "barrel_plane_specular.dds"))


# ---------------------------------------------------------------------------
# Geometry Builder Helpers (Paradox Y-up, -Z forward, CCW outward)
# ---------------------------------------------------------------------------
class MeshBuilder:
    def __init__(self):
        self.pos = []
        self.nrm = []
        self.tan = []
        self.uv = []
        self.tri = []
        self.b_idx = []
        self.b_w = []

    def add_tri(self, p0, p1, p2, uv0, uv1, uv2, bone_idx=0):
        v0 = np.array(p0, dtype=np.float64)
        v1 = np.array(p1, dtype=np.float64)
        v2 = np.array(p2, dtype=np.float64)
        e1 = v1 - v0
        e2 = v2 - v0
        n = np.cross(e1, e2)
        nlen = np.linalg.norm(n)
        if nlen < 1e-8:
            return
        n = n / nlen

        du1, dv1 = uv1[0] - uv0[0], uv1[1] - uv0[1]
        du2, dv2 = uv2[0] - uv0[0], uv2[1] - uv0[1]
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

        base = len(self.pos) // 3
        for p, uv in ((v0, uv0), (v1, uv1), (v2, uv2)):
            self.pos.extend([float(p[0]), float(p[1]), float(p[2])])
            self.nrm.extend([float(n[0]), float(n[1]), float(n[2])])
            self.tan.extend([float(t[0]), float(t[1]), float(t[2]), 1.0])
            self.uv.extend([float(uv[0]), float(uv[1])])
            self.b_idx.extend([bone_idx, -1, -1, -1])
            self.b_w.extend([1.0, 0.0, 0.0, 0.0])
        self.tri.extend([base, base + 1, base + 2])

    def add_quad(self, p0, p1, p2, p3, uv0, uv1, uv2, uv3, bone_idx=0):
        self.add_tri(p0, p1, p2, uv0, uv1, uv2, bone_idx)
        self.add_tri(p0, p2, p3, uv0, uv2, uv3, bone_idx)

    def add_box(self, center, size, uv_rect, bone_idx=0, rot_x=0.0, rot_y=0.0, rot_z=0.0):
        cx, cy, cz = center
        hx, hy, hz = size[0] * 0.5, size[1] * 0.5, size[2] * 0.5
        u0, v0, u1, v1 = uv_rect

        # Local corners
        corners = [
            (-hx, -hy, -hz), ( hx, -hy, -hz), ( hx,  hy, -hz), (-hx,  hy, -hz),
            (-hx, -hy,  hz), ( hx, -hy,  hz), ( hx,  hy,  hz), (-hx,  hy,  hz),
        ]

        # Rotation matrix (Rx, Ry, Rz)
        def rot(p):
            x, y, z = p
            if rot_x:
                c, s = math.cos(rot_x), math.sin(rot_x)
                y, z = y * c - z * s, y * s + z * c
            if rot_y:
                c, s = math.cos(rot_y), math.sin(rot_y)
                x, z = x * c + z * s, -x * s + z * c
            if rot_z:
                c, s = math.cos(rot_z), math.sin(rot_z)
                x, y = x * c - y * s, x * s + y * c
            return (x + cx, y + cy, z + cz)

        pts = [rot(p) for p in corners]
        # 6 faces with outward CCW winding
        faces = [
            (0, 3, 2, 1),  # -Z (front)
            (4, 5, 6, 7),  # +Z (back)
            (0, 4, 7, 3),  # -X (left)
            (1, 2, 6, 5),  # +X (right)
            (3, 7, 6, 2),  # +Y (top)
            (0, 1, 5, 4),  # -Y (bottom)
        ]
        for a, b, c, d in faces:
            self.add_quad(
                pts[a], pts[b], pts[c], pts[d],
                (u0, v1), (u1, v1), (u1, v0), (u0, v0),
                bone_idx,
            )

    def add_cylinder_z(self, cx, cy, z0, z1, r0, r1, segs, uv_rect, bone_idx=0, cap0=True, cap1=True, cap_uv=None):
        u0, v0, u1, v1 = uv_rect
        for i in range(segs):
            a0 = 2.0 * math.pi * i / segs
            a1 = 2.0 * math.pi * (i + 1) / segs
            # a=0 at top (+Y), a=pi/2 at right (+X)
            s0, c0 = math.sin(a0), math.cos(a0)
            s1, c1 = math.sin(a1), math.cos(a1)

            p00 = (cx + r0 * s0, cy + r0 * c0, z0)
            p10 = (cx + r0 * s1, cy + r0 * c1, z0)
            p11 = (cx + r1 * s1, cy + r1 * c1, z1)
            p01 = (cx + r1 * s0, cy + r1 * c0, z1)

            va = v0 + (v1 - v0) * (i / segs)
            vb = v0 + (v1 - v0) * ((i + 1) / segs)
            # Outward winding (z0 < z1)
            self.add_quad(p00, p01, p11, p10, (u0, va), (u1, va), (u1, vb), (u0, vb), bone_idx)

        cu0, cv0, cu1, cv1 = cap_uv if cap_uv else uv_rect
        cuc, cvc = (cu0 + cu1) * 0.5, (cv0 + cv1) * 0.5
        cru, crv = (cu1 - cu0) * 0.46, (cv1 - cv0) * 0.46
        if cap0:
            center0 = (cx, cy, z0)
            for i in range(segs):
                a0 = 2.0 * math.pi * i / segs
                a1 = 2.0 * math.pi * (i + 1) / segs
                p0 = (cx + r0 * math.sin(a0), cy + r0 * math.cos(a0), z0)
                p1 = (cx + r0 * math.sin(a1), cy + r0 * math.cos(a1), z0)
                uv0 = (cuc + cru * math.sin(a0), cvc - crv * math.cos(a0))
                uv1 = (cuc + cru * math.sin(a1), cvc - crv * math.cos(a1))
                self.add_tri(center0, p0, p1, (cuc, cvc), uv0, uv1, bone_idx)
        if cap1:
            center1 = (cx, cy, z1)
            for i in range(segs):
                a0 = 2.0 * math.pi * i / segs
                a1 = 2.0 * math.pi * (i + 1) / segs
                p0 = (cx + r1 * math.sin(a0), cy + r1 * math.cos(a0), z1)
                p1 = (cx + r1 * math.sin(a1), cy + r1 * math.cos(a1), z1)
                uv0 = (cuc + cru * math.sin(a0), cvc - crv * math.cos(a0))
                uv1 = (cuc + cru * math.sin(a1), cvc - crv * math.cos(a1))
                self.add_tri(center1, p1, p0, (cuc, cvc), uv1, uv0, bone_idx)

    def add_strut(self, p_start, p_end, thickness, uv_rect, bone_idx=0):
        a = np.array(p_start, dtype=np.float64)
        b = np.array(p_end, dtype=np.float64)
        d = b - a
        L = np.linalg.norm(d)
        if L < 1e-5:
            return
        z_axis = d / L
        ref = np.array([0.0, 1.0, 0.0]) if abs(z_axis[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
        x_axis = np.cross(ref, z_axis)
        x_axis /= np.linalg.norm(x_axis)
        y_axis = np.cross(z_axis, x_axis)
        h = thickness * 0.5
        offsets = [
            -h * x_axis - h * y_axis,
             h * x_axis - h * y_axis,
             h * x_axis + h * y_axis,
            -h * x_axis + h * y_axis,
        ]
        u0, v0, u1, v1 = uv_rect
        for i in range(4):
            j = (i + 1) % 4
            self.add_quad(
                tuple(a + offsets[i]),
                tuple(b + offsets[i]),
                tuple(b + offsets[j]),
                tuple(a + offsets[j]),
                (u0, v0), (u1, v0), (u1, v1), (u0, v1),
                bone_idx,
            )


def build_barrel_plane_mesh() -> MeshBuilder:
    mb = MeshBuilder()

    UV_BARREL = (0.0, 0.0, 1.0, 0.5)
    UV_WOOD   = (0.02, 0.52, 0.48, 0.98)
    UV_CAP    = (0.50, 0.50, 0.75, 0.75)
    UV_METAL  = (0.77, 0.52, 0.98, 0.73)
    UV_DARK   = (0.52, 0.77, 0.98, 0.98)

    # 1. Main Barrel Fuselage (z from -8.5 nose to +8.8 tail, radius 4.4)
    z_nose, z_tail = -8.5, 8.8
    r_barrel = 4.4
    mb.add_cylinder_z(0.0, BARREL_Y, z_nose, z_tail, r_barrel, r_barrel, 28, UV_BARREL, bone_idx=0, cap0=True, cap1=True, cap_uv=UV_CAP)

    # Barrel raised hoops / ribs (2 structural ribs + front/rear rims)
    for rz, rw, rr in [
        (z_nose + 0.15, 0.35, r_barrel + 0.22),
        (-2.6,          0.45, r_barrel + 0.18),
        ( 3.0,          0.45, r_barrel + 0.18),
        (z_tail - 0.15, 0.35, r_barrel + 0.22),
    ]:
        mb.add_cylinder_z(0.0, BARREL_Y, rz - rw * 0.5, rz + rw * 0.5, rr, rr, 28, UV_METAL, bone_idx=0, cap0=True, cap1=True)

    # Open cockpit dark depression + metallic rim on upper-rear barrel
    mb.add_box((0.0, BARREL_Y + 4.15, 3.6), (3.8, 0.55, 6.2), UV_DARK, bone_idx=0)
    mb.add_box((-2.05, BARREL_Y + 4.35, 3.6), (0.35, 0.65, 6.6), UV_METAL, bone_idx=0)
    mb.add_box(( 2.05, BARREL_Y + 4.35, 3.6), (0.35, 0.65, 6.6), UV_METAL, bone_idx=0)
    mb.add_box((0.0, BARREL_Y + 4.45, 0.4), (4.4, 0.75, 0.45), UV_METAL, bone_idx=0)
    mb.add_box((0.0, BARREL_Y + 4.45, 6.8), (4.4, 0.75, 0.45), UV_METAL, bone_idx=0)

    # 2. Wooden Biplane Wings (2 planks each, upper and lower)
    # Upper wing
    mb.add_box((0.0, 9.25, -4.8), (27.0, 0.38, 1.85), UV_WOOD, bone_idx=0)
    mb.add_box((0.0, 9.25, -2.8), (27.0, 0.38, 1.85), UV_WOOD, bone_idx=0)
    # Lower wing
    mb.add_box((0.0, 1.45, -4.8), (25.5, 0.38, 1.85), UV_WOOD, bone_idx=0)
    mb.add_box((0.0, 1.45, -2.8), (25.5, 0.38, 1.85), UV_WOOD, bone_idx=0)

    # Small wooden tail stabilizer (helps plane silhouette in flight from top-down camera)
    mb.add_box((0.0, BARREL_Y + 1.5, 8.6), (9.5, 0.32, 2.2), UV_WOOD, bone_idx=0)
    mb.add_box((0.0, BARREL_Y + 3.2, 8.7), (0.32, 3.4, 2.2), UV_WOOD, bone_idx=0)

    # Vertical wing struts (left & right)
    for sx in (-9.0, 9.0):
        mb.add_strut((sx, 1.45, -4.7), (sx, 9.25, -4.7), 0.36, UV_METAL, bone_idx=0)
        mb.add_strut((sx, 1.45, -2.9), (sx, 9.25, -2.9), 0.36, UV_METAL, bone_idx=0)
    # Inner cabane struts to barrel
    for sx in (-4.4, 4.4):
        mb.add_strut((sx, BARREL_Y + 2.8, -3.8), (sx, 9.25, -3.8), 0.36, UV_METAL, bone_idx=0)

    # 3. Wooden Skis (Landing Gear) + Metal V-Struts
    for sx in (-4.8, 4.8):
        # Main flat ski runner
        mb.add_box((sx, 0.25, 0.0), (1.1, 0.28, 18.0), UV_WOOD, bone_idx=0)
        # Upturned ski tip at nose (-Z)
        mb.add_box((sx, 0.72, -9.8), (1.1, 0.28, 2.6), UV_WOOD, bone_idx=0, rot_x=0.38)
        # Front struts (ski -> lower wing)
        mb.add_strut((sx, 0.35, -5.2), (sx - 0.8 if sx > 0 else sx + 0.8, 1.45, -3.8), 0.30, UV_METAL, bone_idx=0)
        mb.add_strut((sx, 0.35, -2.4), (sx, 1.45, -3.8), 0.30, UV_METAL, bone_idx=0)
        # Rear struts (ski -> barrel bottom)
        mb.add_strut((sx, 0.35, 5.8), (sx * 0.65, BARREL_Y - 2.6, 5.2), 0.32, UV_METAL, bone_idx=0)
        mb.add_strut((sx, 0.35, 3.6), (sx * 0.65, BARREL_Y - 2.6, 5.2), 0.32, UV_METAL, bone_idx=0)

    # 4. Spinning 4-Blade Wooden Propeller (Bone 1: "propeller")
    # Center hub at (0, BARREL_Y, PROP_Z)
    mb.add_cylinder_z(0.0, BARREL_Y, PROP_Z - 0.85, PROP_Z + 0.70, 0.95, 1.15, 16, UV_METAL, bone_idx=1, cap0=True, cap1=True)

    # 4 wooden blades radiating at 0, 90, 180, 270 deg in XY plane
    blade_len = 5.4
    blade_w = 1.15
    blade_t = 0.28
    for k in range(4):
        ang = k * (math.pi * 0.5)
        # Blade center offset from hub
        dist = 0.7 + blade_len * 0.5
        bx = math.cos(ang) * dist
        by = BARREL_Y + math.sin(ang) * dist
        # Slight aerodynamic pitch (rot_x/rot_y) + radial angle (rot_z)
        mb.add_box(
            (bx, by, PROP_Z - 0.15),
            (blade_len, blade_w, blade_t),
            UV_WOOD,
            bone_idx=1,
            rot_x=0.22,
            rot_z=ang,
        )

    return mb


def write_mesh(out_path: str, mb: MeshBuilder):
    pts = np.array(mb.pos, dtype=np.float32).reshape((-1, 3))
    aabb_min = pts.min(axis=0).tolist()
    aabb_max = pts.max(axis=0).tolist()

    w = PdxBinaryWriter()
    w.prop_i("pdxasset", [1, 0])

    w.begin_obj(1, "object")
    w.begin_obj(2, "barrel_planeShape")
    w.begin_obj(3, "mesh")
    w.prop_f("p", mb.pos)
    w.prop_f("n", mb.nrm)
    w.prop_f("ta", mb.tan)
    w.prop_f("u0", mb.uv)
    w.prop_i("tri", mb.tri)

    w.begin_obj(4, "aabb")
    w.prop_f("min", aabb_min)
    w.prop_f("max", aabb_max)

    w.begin_obj(4, "material")
    w.prop_s("shader", ["PdxMeshAdvanced"])
    w.prop_s("diff", ["barrel_plane_diffuse.dds"])
    w.prop_s("n", ["barrel_plane_normal.dds"])
    w.prop_s("spec", ["barrel_plane_specular.dds"])

    w.begin_obj(4, "skin")
    w.prop_i("bones", [1])
    w.prop_i("ix", mb.b_idx)
    w.prop_f("w", mb.b_w)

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

    # Vanilla plane locators so muzzle flashes & crash explosions attach cleanly
    locators = [
        ("gun1", ( 7.5, 1.6, -5.8), "root"),
        ("gun2", (-7.5, 1.6, -5.8), "root"),
    ]
    w.begin_obj(1, "locator")
    for lname, lpos, parent_name in locators:
        w.begin_obj(2, lname)
        w.prop_f("p", list(lpos))
        w.prop_f("q", [0.0, 0.0, 0.0, -1.0])
        w.prop_s("pa", [parent_name])

    w.write_file(out_path)
    return len(mb.tri) // 3, aabb_min, aabb_max


def quat_from_axis_angle(ax, ay, az, angle):
    half = angle * 0.5
    s = math.sin(half)
    c = math.cos(half)
    return (ax * s, ay * s, az * s, c)


def write_propeller_anim(out_path: str, fps: float = 30.0, num_frames: int = 12):
    """
    Smooth 360-degree spin of bone 1 ('propeller') around Z axis (nose axis).
    """
    t_anim = {}
    q_anim = {}
    rest_t = {
        0: (0.0, 0.0, 0.0),
        1: (0.0, BARREL_Y, PROP_Z),
    }
    rest_q = {
        0: (0.0, 0.0, 0.0, 1.0),
        1: quat_from_axis_angle(0.0, 0.0, 1.0, 0.0),
    }

    q_samples_prop = []
    for f in range(num_frames):
        # Full 2*pi rotation across loop; keep quaternion hemisphere consistent
        angle = 2.0 * math.pi * (f / float(num_frames))
        q = quat_from_axis_angle(0.0, 0.0, 1.0, angle)
        q_samples_prop.append(q)
    q_anim[1] = q_samples_prop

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
    q_flat = []
    for f in range(num_frames):
        q_flat.extend(q_anim[1][f])
    w.prop_f("q", q_flat)

    w.write_file(out_path)


def main():
    os.makedirs(PLANES_DIR, exist_ok=True)
    generate_textures(PLANES_DIR)
    mb = build_barrel_plane_mesh()
    mesh_path = os.path.join(PLANES_DIR, "barrel_plane.mesh")
    tris, aabb_min, aabb_max = write_mesh(mesh_path, mb)
    anim_path = os.path.join(PLANES_DIR, "barrel_plane_idle.anim")
    write_propeller_anim(anim_path, fps=30.0, num_frames=12)

    print(f"Generated {mesh_path} ({tris} triangles)")
    print(f"  AABB min: {[round(x, 2) for x in aabb_min]}")
    print(f"  AABB max: {[round(x, 2) for x in aabb_max]}")
    print(f"Generated {anim_path}")


if __name__ == "__main__":
    main()
