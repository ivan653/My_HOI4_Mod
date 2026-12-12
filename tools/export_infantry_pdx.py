#!/usr/bin/env python3
"""
Convert Pokuttia_Village_Infantry_HD (village_infantry_hd.obj) into native
Hearts of Iron IV binary .mesh and .anim files (PDX @@b@ format) and install
them into C:/Users/vital/Documents/Paradox Interactive/Hearts of Iron IV/mod/strupkiv/gfx/models/units/infantry/.
"""

import math
import os
import struct
import numpy as np

OBJ_PATH = (
    r"C:\Users\vital\.gemini\antigravity\brain\d64f008b-c4e0-45b6-9d2d-31ab6c2d72e6"
    r"\scratch\pokuttia_infantry\Pokuttia_Village_Infantry_HD\blender_source\village_infantry_hd.obj"
)
INF_DIR = r"C:\Users\vital\Documents\Paradox Interactive\Hearts of Iron IV\mod\strupkiv\gfx\models\units\infantry"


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


# Skeleton in Paradox Y-up space: (name, parent_idx, world_pos_pdx)
# Blender (x, y, z) -> Paradox (x, z, y)
BONES = [
    ("root",        None, ( 0.000, 0.000,  0.000)),
    ("pelvis",      0,    ( 0.000, 0.880,  0.000)),
    ("spine",       1,    ( 0.000, 1.000,  0.000)),
    ("head",        2,    ( 0.000, 1.480,  0.000)),
    ("thigh_L",     1,    ( 0.105, 0.850,  0.000)),
    ("shin_L",      4,    ( 0.105, 0.450,  0.000)),
    ("thigh_R",     1,    (-0.105, 0.850,  0.000)),
    ("shin_R",      6,    (-0.105, 0.450,  0.000)),
    ("upper_arm_L", 2,    ( 0.265, 1.390,  0.000)),
    ("forearm_L",   8,    ( 0.250, 1.140, -0.150)),
    ("upper_arm_R", 2,    (-0.265, 1.390,  0.000)),
    ("forearm_R",   10,   (-0.265, 1.130, -0.050)),
    ("weapon",      2,    (-0.180, 1.150, -0.340)),
]

BONE_NAME_TO_IDX = {b[0]: idx for idx, b in enumerate(BONES)}
SORTED_BONE_NAMES = sorted(BONE_NAME_TO_IDX.keys(), key=len, reverse=True)


def bone_local_rest(idx: int):
    _, parent, wpos = BONES[idx]
    if parent is None:
        return wpos
    pw = BONES[parent][2]
    return (wpos[0] - pw[0], wpos[1] - pw[1], wpos[2] - pw[2])


def obj_to_pdx_pos(v):
    return (v[0], v[2], v[1])


def parse_obj_with_groups(text: str):
    raw_v = []
    raw_vt = []
    faces = []  # (v0, v1, v2, bone_idx)
    cur_bone = BONE_NAME_TO_IDX["spine"]

    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if parts[0] in ("g", "o"):
            gname = parts[1] if len(parts) > 1 else "spine"
            cur_bone = BONE_NAME_TO_IDX["spine"]
            for bname in SORTED_BONE_NAMES:
                if bname in gname:
                    cur_bone = BONE_NAME_TO_IDX[bname]
                    break
        elif parts[0] == "v":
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
            for k in range(1, len(poly) - 1):
                faces.append((poly[0], poly[k], poly[k + 1], cur_bone))

    return raw_v, raw_vt, faces


def build_smooth_mesh_arrays(raw_v, raw_vt, faces):
    # Accumulate smooth normals per (vertex_index, bone_idx)
    smooth_nrm = {}
    valid_tris = []

    for v0, v1, v2, bone_idx in faces:
        # Reflection (x, y, z) -> (x, z, y) flips handedness, so swap (1, 2)
        verts_obj = [v0, v2, v1]
        p_pdx = [np.array(obj_to_pdx_pos(raw_v[vi]), dtype=np.float64) for vi, _ in verts_obj]
        e1 = p_pdx[1] - p_pdx[0]
        e2 = p_pdx[2] - p_pdx[0]
        fn = np.cross(e1, e2)
        flen = np.linalg.norm(fn)
        if flen < 1e-8:
            continue
        for vi, _ in verts_obj:
            key = (vi, bone_idx)
            if key in smooth_nrm:
                smooth_nrm[key] += fn
            else:
                smooth_nrm[key] = fn.copy()
        valid_tris.append((verts_obj, p_pdx, fn / flen, bone_idx))

    for key, vec in smooth_nrm.items():
        nlen = np.linalg.norm(vec)
        if nlen > 1e-8:
            smooth_nrm[key] = vec / nlen
        else:
            smooth_nrm[key] = np.array([0.0, 1.0, 0.0])

    pos_list = []
    nrm_list = []
    tan_list = []
    uv_list = []
    tri_list = []
    bone_idx_list = []
    bone_w_list = []

    for verts_obj, p_pdx, face_n, bone_idx in valid_tris:
        uvs = []
        for _, vti in verts_obj:
            if 0 <= vti < len(raw_vt):
                u, v = raw_vt[vti]
                uvs.append((u, 1.0 - v))  # DirectX/DDS V-flip
            else:
                uvs.append((0.0, 0.0))

        e1 = p_pdx[1] - p_pdx[0]
        e2 = p_pdx[2] - p_pdx[0]
        du1 = uvs[1][0] - uvs[0][0]
        dv1 = uvs[1][1] - uvs[0][1]
        du2 = uvs[2][0] - uvs[0][0]
        dv2 = uvs[2][1] - uvs[0][1]
        det = du1 * dv2 - du2 * dv1
        t = None
        if abs(det) > 1e-8:
            t_raw = (e1 * dv2 - e2 * dv1) / det
            t_raw = t_raw - face_n * np.dot(face_n, t_raw)
            tlen = np.linalg.norm(t_raw)
            if tlen > 1e-8:
                t = t_raw / tlen
        if t is None:
            ref = np.array([1.0, 0.0, 0.0]) if abs(face_n[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
            t = np.cross(ref, face_n)
            t = t / np.linalg.norm(t)

        base_idx = len(pos_list) // 3
        for k, (vi, _) in enumerate(verts_obj):
            vn = smooth_nrm[(vi, bone_idx)]
            pos_list.extend(p_pdx[k].tolist())
            nrm_list.extend(vn.tolist())
            tan_list.extend([float(t[0]), float(t[1]), float(t[2]), 1.0])
            uv_list.extend([float(uvs[k][0]), float(uvs[k][1])])
            bone_idx_list.extend([bone_idx, -1, -1, -1])
            bone_w_list.extend([1.0, 0.0, 0.0, 0.0])

        tri_list.extend([base_idx, base_idx + 1, base_idx + 2])

    pts_np = np.array(pos_list, dtype=np.float32).reshape((-1, 3))
    aabb_min = pts_np.min(axis=0).tolist()
    aabb_max = pts_np.max(axis=0).tolist()
    return pos_list, nrm_list, tan_list, uv_list, tri_list, bone_idx_list, bone_w_list, aabb_min, aabb_max


def write_infantry_mesh(out_path: str, arrays):
    pos_list, nrm_list, tan_list, uv_list, tri_list, bone_idx_list, bone_w_list, aabb_min, aabb_max = arrays
    w = PdxBinaryWriter()
    w.prop_i("pdxasset", [1, 0])

    w.begin_obj(1, "object")
    w.begin_obj(2, "village_infantry_hdShape")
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
    w.prop_s("diff", ["village_infantry_hd_diffuse.dds"])
    w.prop_s("n", ["village_infantry_hd_normal.dds"])
    w.prop_s("spec", ["village_infantry_hd_specular.dds"])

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
        w.prop_f("tx", [
            1.0, 0.0, 0.0,
            0.0, 1.0, 0.0,
            0.0, 0.0, 1.0,
            -wpos[0], -wpos[1], -wpos[2],
        ])

    # Muzzle locator parented to 'weapon' bone
    weap_wpos = BONES[BONE_NAME_TO_IDX["weapon"]][2]
    muzzle_wpos = (-0.180, 1.170, -1.230)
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
        f0 = keyframes[i][0]
        f1 = keyframes[i + 1][0]
        if f0 <= f <= f1:
            alpha = (f - f0) / float(f1 - f0)
            v0 = keyframes[i][1:]
            v1 = keyframes[i + 1][1:]
            return tuple(a + (b - a) * alpha for a, b in zip(v0, v1))
    return keyframes[-1][1:]


def main():
    with open(OBJ_PATH, "r", encoding="utf-8") as fin:
        obj_text = fin.read()

    raw_v, raw_vt, faces = parse_obj_with_groups(obj_text)
    arrays = build_smooth_mesh_arrays(raw_v, raw_vt, faces)
    mesh_path = os.path.join(INF_DIR, "village_infantry_hd.mesh")
    write_infantry_mesh(mesh_path, arrays)
    print(
        f"Exported {mesh_path}: {len(arrays[4]) // 3} triangles, "
        f"AABB min={[round(v, 3) for v in arrays[7]]}, max={[round(v, 3) for v in arrays[8]]}"
    )

    id_q = (0.0, 0.0, 0.0, 1.0)
    idx = BONE_NAME_TO_IDX

    def idle_fn(f, b_idx):
        lt = bone_local_rest(b_idx)
        t = f / 30.0
        phase = 2.0 * math.pi * t
        breath = 0.025 * math.sin(phase)
        look_yaw = 0.22 * math.sin(phase)
        if b_idx == idx["spine"]:
            return (lt, quat_from_euler_xyz(breath, 0.0, 0.0))
        if b_idx == idx["head"]:
            return (lt, quat_from_euler_xyz(0.0, look_yaw, 0.0))
        if b_idx == idx["weapon"]:
            return (lt, quat_from_euler_xyz(-breath * 0.5, 0.0, 0.0))
        return (lt, id_q)

    def move_fn(f, b_idx):
        lt = bone_local_rest(b_idx)
        t = f / 30.0
        phase = 2.0 * math.pi * t
        s = math.sin(phase)
        if b_idx == idx["pelvis"]:
            return ((lt[0], lt[1] + 0.04 * abs(math.cos(phase)), lt[2]), id_q)
        if b_idx == idx["spine"]:
            return (lt, quat_from_euler_xyz(-0.12, -0.10 * s, 0.0))
        if b_idx == idx["thigh_L"]:
            return (lt, quat_from_euler_xyz(0.55 * s, 0.0, 0.0))
        if b_idx == idx["thigh_R"]:
            return (lt, quat_from_euler_xyz(-0.55 * s, 0.0, 0.0))
        # Knee bends backward (-X in Paradox Y-up)
        if b_idx == idx["shin_L"]:
            return (lt, quat_from_euler_xyz(-max(0.0, 0.65 * math.cos(phase - 0.5)), 0.0, 0.0))
        if b_idx == idx["shin_R"]:
            return (lt, quat_from_euler_xyz(-max(0.0, -0.65 * math.cos(phase - 0.5)), 0.0, 0.0))
        if b_idx == idx["upper_arm_L"]:
            return (lt, quat_from_euler_xyz(-0.10 * s, 0.0, 0.0))
        if b_idx == idx["upper_arm_R"]:
            return (lt, quat_from_euler_xyz(0.10 * s, 0.0, 0.0))
        return (lt, id_q)

    attack_kfs = [
        # (frame, spine_pitch, weap_back_z, weap_pitch, arm_kick)
        (0,  -0.08, 0.00,  0.00,  0.00),
        (5,  -0.08, 0.00, -0.05,  0.00),
        (8,   0.10, 0.16, -0.22,  0.14),
        (16, -0.04, 0.03, -0.08,  0.02),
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
        # (frame, drop_y, fall_pitch, limb_splay)
        (0,   0.00, 0.00, 0.00),
        (10, -0.35, 0.75, 0.25),
        (22, -0.78, 1.48, 0.45),
        (29, -0.78, 1.52, 0.48),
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

    write_anim(os.path.join(INF_DIR, "village_infantry_hd_idle.anim"),   30.0, 30, idle_fn)
    write_anim(os.path.join(INF_DIR, "village_infantry_hd_move.anim"),   30.0, 30, move_fn)
    write_anim(os.path.join(INF_DIR, "village_infantry_hd_attack.anim"), 30.0, 30, attack_fn)
    write_anim(os.path.join(INF_DIR, "village_infantry_hd_death.anim"),  30.0, 30, death_fn)
    print("Exported all 4 infantry animations.")


if __name__ == "__main__":
    main()
