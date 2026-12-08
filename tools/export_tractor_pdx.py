#!/usr/bin/env python3
"""
Convert SOV_Red_Tractor_HoI4_Mod.zip's red_tractor.obj + DDS textures into
native Hearts of Iron IV binary .mesh and .anim files (PDX @@b@ format)
and install them into mod/gfx/models/units/tanks/.
"""

import math
import os
import shutil
import struct
import zipfile
import numpy as np

PROJECT_DIR = "/home/ivan/ImportantFiles/My HOI4 Mod"
ZIP_PATH = os.path.join(PROJECT_DIR, "SOV_Red_Tractor_HoI4_Mod.zip")
TANKS_DIR = os.path.join(PROJECT_DIR, "mod", "gfx", "models", "units", "tanks")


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
# OBJ Parser & Geometry Processor (Blender Z-up -> Paradox Y-up)
# ---------------------------------------------------------------------------
def parse_obj_text(text: str):
    raw_v = []
    raw_vt = []
    faces = []  # list of [(vi, vti), ...]

    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if parts[0] == "v":
            raw_v.append((float(parts[1]), float(parts[2]), float(parts[3])))
        elif parts[0] == "vt":
            raw_vt.append((float(parts[1]), float(parts[2])))
        elif parts[0] == "f":
            poly = []
            for tok in parts[1:]:
                comps = tok.split("/")
                vi = int(comps[0]) - 1
                vti = int(comps[1]) - 1 if len(comps) > 1 and comps[1] else -1
                poly.append((vi, vti))
            # Fan-triangulate polygon
            for k in range(1, len(poly) - 1):
                faces.append((poly[0], poly[k], poly[k + 1]))

    return raw_v, raw_vt, faces


def assign_bone_blender(x: float, y: float, z: float) -> int:
    # Matches build_and_export_red_tractor.py bone order:
    # 0:root, 1:hull, 2:turret, 3:barrel, 4:wheel_FL, 5:wheel_FR, 6:wheel_RL, 7:wheel_RR
    if abs(y - (-1.18)) < 0.50 and z < 0.90 and abs(x) > 0.45:
        return 4 if x > 0 else 5
    elif abs(y - 0.72) < 0.85 and z < 1.50 and abs(x) > 0.45:
        return 6 if x > 0 else 7
    elif z > 2.18 and y < 0.48 and abs(x) < 0.16:
        return 3
    elif z > 0.86 and -0.22 <= y <= 1.18 and abs(x) <= 0.65:
        return 2
    else:
        return 1


def obj_to_pdx_pos(v):
    # Blender (x=left+, y=back+, z=up+) -> Paradox (X=left+, Y=up+, Z=back+)
    return (v[0], v[2], v[1])


def build_mesh_arrays(raw_v, raw_vt, faces):
    """
    Build flat-shaded (sharp hard-surface) per-triangle vertex buffers in Paradox Y-up space,
    with proper outward winding, normals, tangents, UVs, and skin bone indices.
    """
    pos_list = []
    nrm_list = []
    tan_list = []
    uv_list = []
    tri_list = []
    bone_idx_list = []
    bone_w_list = []

    for tri in faces:
        # Reflection (x, y, z) -> (x, z, y) flips handedness, so swap (1, 2) to keep outward winding
        verts_obj = [tri[0], tri[2], tri[1]]
        p_pdx = [np.array(obj_to_pdx_pos(raw_v[vi]), dtype=np.float64) for vi, _ in verts_obj]
        uvs = []
        for _, vti in verts_obj:
            if 0 <= vti < len(raw_vt):
                u, v = raw_vt[vti]
                uvs.append((u, 1.0 - v))  # Flip V for DirectX/DDS
            else:
                uvs.append((0.0, 0.0))

        e1 = p_pdx[1] - p_pdx[0]
        e2 = p_pdx[2] - p_pdx[0]
        n = np.cross(e1, e2)
        nlen = np.linalg.norm(n)
        if nlen < 1e-8:
            continue
        n = n / nlen

        # Compute tangent vector
        du1 = uvs[1][0] - uvs[0][0]
        dv1 = uvs[1][1] - uvs[0][1]
        du2 = uvs[2][0] - uvs[0][0]
        dv2 = uvs[2][1] - uvs[0][1]
        det = du1 * dv2 - du2 * dv1
        if abs(det) > 1e-8:
            t = (e1 * dv2 - e2 * dv1) / det
            t = t - n * np.dot(n, t)
            tlen = np.linalg.norm(t)
            if tlen > 1e-8:
                t = t / tlen
            else:
                t = None
        else:
            t = None

        if t is None:
            ref = np.array([1.0, 0.0, 0.0]) if abs(n[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
            t = np.cross(ref, n)
            t = t / np.linalg.norm(t)

        base_idx = len(pos_list) // 3
        for k, (vi, _) in enumerate(verts_obj):
            bx, by, bz = raw_v[vi]
            b_ix = assign_bone_blender(bx, by, bz)
            pos_list.extend(p_pdx[k].tolist())
            nrm_list.extend(n.tolist())
            tan_list.extend([float(t[0]), float(t[1]), float(t[2]), 1.0])
            uv_list.extend([float(uvs[k][0]), float(uvs[k][1])])
            bone_idx_list.extend([b_ix, -1, -1, -1])
            bone_w_list.extend([1.0, 0.0, 0.0, 0.0])

        tri_list.extend([base_idx, base_idx + 1, base_idx + 2])

    pts_np = np.array(pos_list, dtype=np.float32).reshape((-1, 3))
    aabb_min = pts_np.min(axis=0).tolist()
    aabb_max = pts_np.max(axis=0).tolist()
    return pos_list, nrm_list, tan_list, uv_list, tri_list, bone_idx_list, bone_w_list, aabb_min, aabb_max


# Skeleton definition (world positions converted from Blender Z-up to Paradox Y-up)
BONES = [
    # (name, parent_idx, world_pos_pdx)
    ("root",     None, (0.0,  0.0,   0.0)),
    ("hull",     0,    (0.0,  0.85,  0.0)),
    ("turret",   1,    (0.0,  1.50,  0.45)),
    ("barrel",   2,    (0.0,  2.27, -0.45)),
    ("wheel_FL", 1,    (0.68, 0.42, -1.18)),
    ("wheel_FR", 1,    (-0.68, 0.42, -1.18)),
    ("wheel_RL", 1,    (0.74, 0.72,  0.72)),
    ("wheel_RR", 1,    (-0.74, 0.72, 0.72)),
]


def bone_local_rest(idx: int):
    _, parent, wpos = BONES[idx]
    if parent is None:
        return wpos
    pw = BONES[parent][2]
    return (wpos[0] - pw[0], wpos[1] - pw[1], wpos[2] - pw[2])


def write_tractor_mesh(out_path: str, arrays):
    pos_list, nrm_list, tan_list, uv_list, tri_list, bone_idx_list, bone_w_list, aabb_min, aabb_max = arrays
    w = PdxBinaryWriter()
    w.prop_i("pdxasset", [1, 0])

    w.begin_obj(1, "object")
    w.begin_obj(2, "red_tractorShape")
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
    w.prop_s("diff", ["red_tractor_diffuse.dds"])
    w.prop_s("n", ["red_tractor_normal.dds"])
    w.prop_s("spec", ["red_tractor_specular.dds"])

    w.begin_obj(4, "skin")
    w.prop_i("bones", [1])
    w.prop_i("ix", bone_idx_list)
    w.prop_f("w", bone_w_list)

    w.begin_obj(3, "skeleton")
    for idx, (bname, parent, wpos) in enumerate(BONES):
        w.begin_obj(4, bname)
        w.prop_i("ix", [idx])
        if parent is not None:
            w.prop_i("pa", [parent])
        # Inverse world bind matrix (identity rotation, -wpos translation)
        w.prop_f("tx", [
            1.0, 0.0, 0.0,
            0.0, 1.0, 0.0,
            0.0, 0.0, 1.0,
            -wpos[0], -wpos[1], -wpos[2],
        ])

    # Locators in parent-bone local space (Paradox Y-up)
    # Using vanilla HOI4 locator names so vanilla particles attach cleanly
    locators = [
        # (name, world_pos_pdx, parent_bone_idx)
        ("barrel",       (0.0,   2.27, -1.82), 3),  # muzzle tip on barrel bone
        ("exhaust",      (0.39,  2.18, -1.00), 1),  # exhaust pipe on hull
        ("left_tracks",  (0.74,  0.05,  0.72), 1),  # rear left wheel contact
        ("right_tracks", (-0.74, 0.05,  0.72), 1),  # rear right wheel contact
    ]
    w.begin_obj(1, "locator")
    for lname, wpos, pidx in locators:
        pb_name, _, pb_wpos = BONES[pidx]
        lpos = [wpos[0] - pb_wpos[0], wpos[1] - pb_wpos[1], wpos[2] - pb_wpos[2]]
        w.begin_obj(2, lname)
        w.prop_f("p", lpos)
        w.prop_f("q", [0.0, 0.0, 0.0, -1.0])
        w.prop_s("pa", [pb_name])

    w.write_file(out_path)


def quat_from_axis_angle(ax, ay, az, angle):
    half = angle * 0.5
    s = math.sin(half)
    c = math.cos(half)
    return (ax * s, ay * s, az * s, c)


def write_anim(out_path: str, fps: float, num_frames: int, frame_fn):
    """
    frame_fn(frame_idx, bone_idx) -> (t_tuple, q_tuple) in bone-local Paradox space.
    """
    # Determine which bones animate t or q
    t_anim = {}
    q_anim = {}
    rest_t = {}
    rest_q = {}
    for b_idx in range(len(BONES)):
        ts = []
        qs = []
        for f in range(num_frames):
            t, q = frame_fn(f, b_idx)
            ts.append(t)
            qs.append(q)
        rest_t[b_idx] = ts[0]
        rest_q[b_idx] = qs[0]
        t_varies = any(max(abs(a - b) for a, b in zip(t, ts[0])) > 1e-5 for t in ts[1:])
        q_varies = any(max(abs(a - b) for a, b in zip(q, qs[0])) > 1e-5 for q in qs[1:])
        if t_varies:
            t_anim[b_idx] = ts
        if q_varies:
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

    # Pack samples in frame-major order: for each frame, for each bone with 't'/'q'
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


def main():
    os.makedirs(TANKS_DIR, exist_ok=True)

    with zipfile.ZipFile(ZIP_PATH, "r") as zf:
        # 1. Copy DDS textures
        for tex in ("red_tractor_diffuse.dds", "red_tractor_normal.dds", "red_tractor_specular.dds"):
            src = f"SOV_Red_Tractor_Mod/gfx/models/units/tanks/{tex}"
            dst = os.path.join(TANKS_DIR, tex)
            with zf.open(src) as fin, open(dst, "wb") as fout:
                shutil.copyfileobj(fin, fout)
            print(f"Installed texture: {dst}")

        # 2. Parse OBJ & build .mesh
        obj_text = zf.read("SOV_Red_Tractor_Mod/blender_source/red_tractor.obj").decode("utf-8")

    raw_v, raw_vt, faces = parse_obj_text(obj_text)
    arrays = build_mesh_arrays(raw_v, raw_vt, faces)
    mesh_path = os.path.join(TANKS_DIR, "red_tractor.mesh")
    write_tractor_mesh(mesh_path, arrays)
    print(f"Exported {mesh_path}: {len(arrays[4]) // 3} triangles, AABB min={[round(v, 2) for v in arrays[7]]}, max={[round(v, 2) for v in arrays[8]]}")

    # 3. Export animations
    id_q = (0.0, 0.0, 0.0, 1.0)

    def idle_fn(f, b_idx):
        lt = bone_local_rest(b_idx)
        if b_idx == 1:  # hull subtle engine idle vibration
            dy = 0.015 * math.sin(2.0 * math.pi * f / 10.0)
            return ((lt[0], lt[1] + dy, lt[2]), id_q)
        return (lt, id_q)

    def move_fn(f, b_idx):
        lt = bone_local_rest(b_idx)
        t = f / 30.0
        if b_idx == 1:  # hull bounce
            dy = 0.025 * math.sin(4.0 * math.pi * t)
            return ((lt[0], lt[1] + dy, lt[2]), id_q)
        if b_idx in (4, 5):  # front wheels spin faster
            return (lt, quat_from_axis_angle(1.0, 0.0, 0.0, -2.0 * math.pi * 2.0 * t))
        if b_idx in (6, 7):  # rear wheels spin
            return (lt, quat_from_axis_angle(1.0, 0.0, 0.0, -2.0 * math.pi * t))
        return (lt, id_q)

    def attack_fn(f, b_idx):
        lt = bone_local_rest(b_idx)
        # Sharp recoil at frame 3..5, smooth recovery to frame 30
        if f <= 4:
            k = f / 4.0
        else:
            k = max(0.0, 1.0 - (f - 4) / 22.0) ** 2
        if b_idx == 3:  # barrel recoil backward (+Z)
            return ((lt[0], lt[1], lt[2] + 0.28 * k), id_q)
        if b_idx == 1:  # hull kick backward (+Z) and slight pitch
            return ((lt[0], lt[1], lt[2] + 0.06 * k), quat_from_axis_angle(1.0, 0.0, 0.0, -0.04 * k))
        return (lt, id_q)

    write_anim(os.path.join(TANKS_DIR, "red_tractor_idle.anim"), 30.0, 30, idle_fn)
    write_anim(os.path.join(TANKS_DIR, "red_tractor_move.anim"), 30.0, 30, move_fn)
    write_anim(os.path.join(TANKS_DIR, "red_tractor_attack.anim"), 30.0, 30, attack_fn)
    print("Exported red_tractor_idle.anim, red_tractor_move.anim, red_tractor_attack.anim")


if __name__ == "__main__":
    main()
