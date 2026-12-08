#!/usr/bin/env python3
"""
Export the FIXED Red Tractor model from SOV_Red_Tractor_FIX.zip (with exact OBJ group
vertex weighting and brighter DDS textures) as a separate entity (red_tractor_fix_entity)
so both models can be compared side-by-side in-game.
"""

import math
import os
import shutil
import zipfile
import numpy as np

from export_tractor_pdx import (
    BONES,
    PdxBinaryWriter,
    bone_local_rest,
    obj_to_pdx_pos,
    quat_from_axis_angle,
    write_anim,
)

PROJECT_DIR = "/home/ivan/ImportantFiles/My HOI4 Mod"
ORIG_ZIP = os.path.join(PROJECT_DIR, "SOV_Red_Tractor_HoI4_Mod.zip")
FIX_ZIP = "/home/ivan/.gemini/antigravity/brain/21c4943d-3dad-4148-9db0-da9d197a31f7/.user_uploaded/media_1796733342156_fed17318.zip"
TANKS_DIR = os.path.join(PROJECT_DIR, "mod", "gfx", "models", "units", "tanks")

BONE_NAME_TO_IDX = {b[0]: idx for idx, b in enumerate(BONES)}


def parse_obj_with_groups(text: str):
    raw_v = []
    raw_vt = []
    faces = []  # list of (v0, v1, v2, bone_idx)
    cur_bone = 1  # hull

    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if parts[0] == "g":
            gname = parts[1] if len(parts) > 1 else "hull"
            cur_bone = 1
            for bname, bidx in BONE_NAME_TO_IDX.items():
                if bname in gname:
                    cur_bone = bidx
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


def build_fix_mesh_arrays(raw_v, raw_vt, faces):
    pos_list = []
    nrm_list = []
    tan_list = []
    uv_list = []
    tri_list = []
    bone_idx_list = []
    bone_w_list = []

    for v0, v1, v2, bone_idx in faces:
        verts_obj = [v0, v2, v1]
        p_pdx = [np.array(obj_to_pdx_pos(raw_v[vi]), dtype=np.float64) for vi, _ in verts_obj]
        uvs = []
        for _, vti in verts_obj:
            if 0 <= vti < len(raw_vt):
                u, v = raw_vt[vti]
                uvs.append((u, 1.0 - v))
            else:
                uvs.append((0.0, 0.0))

        e1 = p_pdx[1] - p_pdx[0]
        e2 = p_pdx[2] - p_pdx[0]
        n = np.cross(e1, e2)
        nlen = np.linalg.norm(n)
        if nlen < 1e-8:
            continue
        n = n / nlen

        du1 = uvs[1][0] - uvs[0][0]
        dv1 = uvs[1][1] - uvs[0][1]
        du2 = uvs[2][0] - uvs[0][0]
        dv2 = uvs[2][1] - uvs[0][1]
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
            pos_list.extend(p_pdx[k].tolist())
            nrm_list.extend(n.tolist())
            tan_list.extend([float(t[0]), float(t[1]), float(t[2]), 1.0])
            uv_list.extend([float(uvs[k][0]), float(uvs[k][1])])
            bone_idx_list.extend([bone_idx, -1, -1, -1])
            bone_w_list.extend([1.0, 0.0, 0.0, 0.0])

        tri_list.extend([base_idx, base_idx + 1, base_idx + 2])

    pts_np = np.array(pos_list, dtype=np.float32).reshape((-1, 3))
    return (
        pos_list, nrm_list, tan_list, uv_list, tri_list,
        bone_idx_list, bone_w_list,
        pts_np.min(axis=0).tolist(), pts_np.max(axis=0).tolist(),
    )


def write_fix_mesh(out_path: str, arrays):
    pos_list, nrm_list, tan_list, uv_list, tri_list, bone_idx_list, bone_w_list, aabb_min, aabb_max = arrays
    w = PdxBinaryWriter()
    w.prop_i("pdxasset", [1, 0])

    w.begin_obj(1, "object")
    w.begin_obj(2, "red_tractor_fixShape")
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
    w.prop_s("diff", ["red_tractor_fix_diffuse.dds"])
    w.prop_s("n", ["red_tractor_fix_normal.dds"])
    w.prop_s("spec", ["red_tractor_fix_specular.dds"])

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

    locators = [
        ("barrel",       (0.0,   2.27, -1.82), 3),
        ("exhaust",      (0.39,  2.18, -1.00), 1),
        ("left_tracks",  (0.74,  0.05,  0.72), 1),
        ("right_tracks", (-0.74, 0.05,  0.72), 1),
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


def main():
    os.makedirs(TANKS_DIR, exist_ok=True)

    with zipfile.ZipFile(FIX_ZIP, "r") as zfix:
        for base in ("diffuse", "normal", "specular"):
            src = f"SOV_Red_Tractor_Mod/gfx/models/units/tanks/red_tractor_{base}.dds"
            dst = os.path.join(TANKS_DIR, f"red_tractor_fix_{base}.dds")
            with zfix.open(src) as fin, open(dst, "wb") as fout:
                shutil.copyfileobj(fin, fout)
            print(f"Installed FIX texture: {dst}")

    with zipfile.ZipFile(ORIG_ZIP, "r") as zorig:
        obj_text = zorig.read("SOV_Red_Tractor_Mod/blender_source/red_tractor.obj").decode("utf-8")

    raw_v, raw_vt, faces = parse_obj_with_groups(obj_text)
    arrays = build_fix_mesh_arrays(raw_v, raw_vt, faces)
    mesh_path = os.path.join(TANKS_DIR, "red_tractor_fix.mesh")
    write_fix_mesh(mesh_path, arrays)
    print(f"Exported {mesh_path}: {len(arrays[4]) // 3} triangles")

    id_q = (0.0, 0.0, 0.0, 1.0)

    def idle_fn(f, b_idx):
        lt = bone_local_rest(b_idx)
        if b_idx == 1:
            dy = 0.012 * math.sin(2.0 * math.pi * f / 10.0)
            return ((lt[0], lt[1] + dy, lt[2]), id_q)
        return (lt, id_q)

    def move_fn(f, b_idx):
        lt = bone_local_rest(b_idx)
        t = f / 30.0
        if b_idx == 1:
            dy = 0.02 * abs(math.sin(4.0 * math.pi * t))
            return ((lt[0], lt[1] + dy, lt[2]), id_q)
        if b_idx in (4, 5):
            return (lt, quat_from_axis_angle(1.0, 0.0, 0.0, -4.0 * math.pi * t))
        if b_idx in (6, 7):
            return (lt, quat_from_axis_angle(1.0, 0.0, 0.0, -2.0 * math.pi * t))
        return (lt, id_q)

    def attack_fn(f, b_idx):
        lt = bone_local_rest(b_idx)
        k = (f / 4.0) if f <= 4 else (max(0.0, 1.0 - (f - 4) / 22.0) ** 2)
        if b_idx == 3:
            return ((lt[0], lt[1], lt[2] + 0.28 * k), id_q)
        if b_idx == 1:
            return ((lt[0], lt[1], lt[2] + 0.06 * k), quat_from_axis_angle(1.0, 0.0, 0.0, -0.04 * k))
        return (lt, id_q)

    write_anim(os.path.join(TANKS_DIR, "red_tractor_fix_idle.anim"), 30.0, 30, idle_fn)
    write_anim(os.path.join(TANKS_DIR, "red_tractor_fix_move.anim"), 30.0, 30, move_fn)
    write_anim(os.path.join(TANKS_DIR, "red_tractor_fix_attack.anim"), 30.0, 30, attack_fn)
    print("Exported red_tractor_fix_*.anim")


if __name__ == "__main__":
    main()
