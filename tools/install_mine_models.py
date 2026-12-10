#!/usr/bin/env python3
"""
Convert the Mining Complex and Oil Pumpjack OBJ models from Моделі/ into
valid static HOI4 PDX .mesh files (Y-up, triangulated, no skin/skeleton),
install their DDS textures and .gfx/.asset definitions, and place them
in map/ambient_object.txt on all 12 mine states.
"""

from __future__ import annotations

import csv
import re
import shutil
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

from build_church_mod import PdxBinaryWriter

ROOT = Path(__file__).resolve().parent.parent
MOD_DIR = ROOT / "mod"
MAP_DIR = MOD_DIR / "map"
BLD_DIR = MOD_DIR / "gfx" / "models" / "buildings"
ENT_DIR = MOD_DIR / "gfx" / "entities"
STATES_DIR = MOD_DIR / "history" / "states"
MODELS_DIR = ROOT / "Моделі"


def load_obj_triangles(obj_path: Path) -> list[tuple[np.ndarray, np.ndarray, np.ndarray, tuple[float, float], tuple[float, float], tuple[float, float]]]:
    verts: list[tuple[float, float, float]] = []
    uvs: list[tuple[float, float]] = []
    tris: list[tuple[np.ndarray, np.ndarray, np.ndarray, tuple[float, float], tuple[float, float], tuple[float, float]]] = []

    def xform(x: float, y: float, z: float) -> np.ndarray:
        # Blender Z-up -> HOI4 Y-up: (x, y, z) -> (x, z, -y)
        return np.array([x, z, -y], dtype=np.float32)

    for line in obj_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("v "):
            p = line.split()
            verts.append((float(p[1]), float(p[2]), float(p[3])))
        elif line.startswith("vt "):
            p = line.split()
            # Flip V for DirectX/DDS top-down origin
            uvs.append((float(p[1]), 1.0 - float(p[2])))
        elif line.startswith("f "):
            tokens = line.split()[1:]
            face_v: list[int] = []
            face_vt: list[int] = []
            for tok in tokens:
                parts = tok.split("/")
                vi = int(parts[0]) - 1
                vti = (int(parts[1]) - 1) if len(parts) > 1 and parts[1] else -1
                face_v.append(vi)
                face_vt.append(vti)
            # Fan triangulate polygons (supports tris, quads, and ngons)
            for i in range(1, len(face_v) - 1):
                i0, i1, i2 = 0, i, i + 1
                p0 = xform(*verts[face_v[i0]])
                p1 = xform(*verts[face_v[i1]])
                p2 = xform(*verts[face_v[i2]])
                uv0 = uvs[face_vt[i0]] if face_vt[i0] >= 0 else (0.0, 0.0)
                uv1 = uvs[face_vt[i1]] if face_vt[i1] >= 0 else (0.0, 0.0)
                uv2 = uvs[face_vt[i2]] if face_vt[i2] >= 0 else (0.0, 0.0)
                tris.append((p0, p1, p2, uv0, uv1, uv2))
    return tris


def fix_inward_components(
    tris: list[tuple[np.ndarray, np.ndarray, np.ndarray, tuple[float, float], tuple[float, float], tuple[float, float]]]
) -> tuple[list[tuple[np.ndarray, np.ndarray, np.ndarray, tuple[float, float], tuple[float, float], tuple[float, float]]], int]:
    """Flip triangle winding for any closed mesh component with negative signed volume."""
    def q(p: np.ndarray) -> tuple[float, float, float]:
        return (round(float(p[0]), 4), round(float(p[1]), 4), round(float(p[2]), 4))

    v_to_t: dict[tuple[float, float, float], list[int]] = {}
    for ti, (p0, p1, p2, *_) in enumerate(tris):
        for p in (p0, p1, p2):
            v_to_t.setdefault(q(p), []).append(ti)

    seen: set[int] = set()
    flip_set: set[int] = set()
    flipped_comps = 0
    for start in range(len(tris)):
        if start in seen:
            continue
        comp: list[int] = []
        stack = [start]
        seen.add(start)
        while stack:
            u = stack.pop()
            comp.append(u)
            for p in tris[u][:3]:
                for nb in v_to_t[q(p)]:
                    if nb not in seen:
                        seen.add(nb)
                        stack.append(nb)
        vol = sum(float(np.dot(tris[ti][0], np.cross(tris[ti][1], tris[ti][2]))) / 6.0 for ti in comp)
        if vol < -1e-5:
            flipped_comps += 1
            flip_set.update(comp)

    out = []
    for ti, (p0, p1, p2, uv0, uv1, uv2) in enumerate(tris):
        if ti in flip_set:
            out.append((p0, p2, p1, uv0, uv2, uv1))
        else:
            out.append((p0, p1, p2, uv0, uv1, uv2))
    return out, flipped_comps


def strip_ground_slab(
    tris: list[tuple[np.ndarray, np.ndarray, np.ndarray, tuple[float, float], tuple[float, float], tuple[float, float]]]
) -> list[tuple[np.ndarray, np.ndarray, np.ndarray, tuple[float, float], tuple[float, float], tuple[float, float]]]:
    """Remove the flat rectangular ground base slab and shift structures down to Y=0."""
    def q(p: np.ndarray) -> tuple[float, float, float]:
        return (round(float(p[0]), 4), round(float(p[1]), 4), round(float(p[2]), 4))

    v_to_t: dict[tuple[float, float, float], list[int]] = {}
    for ti, (p0, p1, p2, *_) in enumerate(tris):
        for p in (p0, p1, p2):
            v_to_t.setdefault(q(p), []).append(ti)

    seen: set[int] = set()
    remove_set: set[int] = set()
    slab_top_y = 0.0
    for start in range(len(tris)):
        if start in seen:
            continue
        comp: list[int] = []
        stack = [start]
        seen.add(start)
        while stack:
            u = stack.pop()
            comp.append(u)
            for p in tris[u][:3]:
                for nb in v_to_t[q(p)]:
                    if nb not in seen:
                        seen.add(nb)
                        stack.append(nb)
        pts = np.array([p for ti in comp for p in tris[ti][:3]])
        mn, mx = pts.min(axis=0), pts.max(axis=0)
        if (mx[0] - mn[0]) > 2.5 and (mx[2] - mn[2]) > 2.5 and mn[1] < 0.02 and mx[1] < 0.15:
            remove_set.update(comp)
            slab_top_y = max(slab_top_y, float(mx[1]))

    shift = np.array([0.0, slab_top_y, 0.0], dtype=np.float32)
    return [
        (p0 - shift, p1 - shift, p2 - shift, uv0, uv1, uv2)
        for ti, (p0, p1, p2, uv0, uv1, uv2) in enumerate(tris)
        if ti not in remove_set
    ]


def export_static_pdx_mesh(
    tris: list[tuple[np.ndarray, np.ndarray, np.ndarray, tuple[float, float], tuple[float, float], tuple[float, float]]],
    shape_name: str,
    diff_tex: str,
    norm_tex: str,
    spec_tex: str,
    out_path: Path,
) -> int:
    pos_list: list[float] = []
    nrm_list: list[float] = []
    tan_list: list[float] = []
    uv_list: list[float] = []
    tri_list: list[int] = []

    for p0, p1, p2, uv0, uv1, uv2 in tris:
        e1 = p1 - p0
        e2 = p2 - p0
        n = np.cross(e1, e2)
        nlen = float(np.linalg.norm(n))
        if nlen < 1e-8:
            continue
        n = n / nlen

        du1, dv1 = uv1[0] - uv0[0], uv1[1] - uv0[1]
        du2, dv2 = uv2[0] - uv0[0], uv2[1] - uv0[1]
        det = du1 * dv2 - du2 * dv1
        t = None
        if abs(det) > 1e-8:
            cand = (e1 * dv2 - e2 * dv1) / det
            cand = cand - n * np.dot(n, cand)
            tlen = float(np.linalg.norm(cand))
            if tlen > 1e-8:
                t = cand / tlen
        if t is None:
            ref = np.array([1.0, 0.0, 0.0], dtype=np.float32) if abs(n[0]) < 0.9 else np.array([0.0, 1.0, 0.0], dtype=np.float32)
            t = np.cross(ref, n)
            t = t / float(np.linalg.norm(t))

        base_idx = len(pos_list) // 3
        for p, uv in ((p0, uv0), (p1, uv1), (p2, uv2)):
            pos_list.extend([float(p[0]), float(p[1]), float(p[2])])
            nrm_list.extend([float(n[0]), float(n[1]), float(n[2])])
            tan_list.extend([float(t[0]), float(t[1]), float(t[2]), 1.0])
            uv_list.extend([float(uv[0]), float(uv[1])])
        tri_list.extend([base_idx, base_idx + 1, base_idx + 2])

    pts_np = np.array(pos_list, dtype=np.float32).reshape((-1, 3))
    aabb_min = pts_np.min(axis=0).tolist()
    aabb_max = pts_np.max(axis=0).tolist()

    w = PdxBinaryWriter()
    w.prop_i("pdxasset", [1, 0])
    w.begin_obj(1, "object")
    w.begin_obj(2, shape_name)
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
    w.prop_s("diff", [diff_tex])
    w.prop_s("n", [norm_tex])
    w.prop_s("spec", [spec_tex])

    out_path.parent.mkdir(parents=True, exist_ok=True)
    w.write_file(str(out_path))
    return len(tri_list) // 3


def main() -> None:
    tmp_dir = Path("/tmp/models_extract")
    tmp_dir.mkdir(parents=True, exist_ok=True)
    for zname in ("SOV_Mining_Complex_HoI4.zip", "SOV_Oil_Pumpjack_HoI4.zip"):
        with zipfile.ZipFile(MODELS_DIR / zname, "r") as zf:
            zf.extractall(tmp_dir)

    # 1. Convert OBJs to static PDX .mesh files and copy DDS textures
    specs = [
        (
            "mining_complex",
            tmp_dir / "SOV_Mining_Complex_HoI4" / "blender_source" / "mining_complex.obj",
            tmp_dir / "SOV_Mining_Complex_HoI4" / "gfx" / "models" / "buildings",
        ),
        (
            "oil_pumpjack",
            tmp_dir / "SOV_Oil_Pumpjack_HoI4" / "blender_source" / "oil_pumpjack.obj",
            tmp_dir / "SOV_Oil_Pumpjack_HoI4" / "gfx" / "models" / "buildings",
        ),
    ]
    BLD_DIR.mkdir(parents=True, exist_ok=True)
    for name, obj_path, tex_dir in specs:
        tris = load_obj_triangles(obj_path)
        tris = strip_ground_slab(tris)
        tris, n_flipped = fix_inward_components(tris)
        ntri = export_static_pdx_mesh(
            tris,
            f"{name}Shape",
            f"{name}_diffuse.dds",
            f"{name}_normal.dds",
            f"{name}_specular.dds",
            BLD_DIR / f"{name}.mesh",
        )
        for suffix in ("diffuse", "normal", "specular"):
            dst = BLD_DIR / f"{name}_{suffix}.dds"
            shutil.copy2(tex_dir / f"{name}_{suffix}.dds", dst)
            raw = bytearray(dst.read_bytes())
            if suffix == "specular":
                # Zero out RGB and alpha gloss (0,0,0,0) so PdxMeshAdvanced doesn't mirror-reflect the blue skybox
                raw[128:] = b"\x00" * (len(raw) - 128)
            elif suffix == "normal":
                # Clean flat tangent-space normal (BGRA: 255, 128, 128, 255) like working houses
                px = np.frombuffer(raw[128:], dtype=np.uint8).reshape(-1, 4).copy()
                px[:, 0] = 255
                px[:, 1] = 128
                px[:, 2] = 128
                px[:, 3] = 255
                raw[128:] = px.tobytes()
            elif suffix == "diffuse":
                px = np.frombuffer(raw[128:], dtype=np.uint8).reshape(-1, 4).astype(np.float32)
                if name == "mining_complex":
                    px[:, :3] = np.clip(55.0 + px[:, :3] * 0.85, 0, 255)
                else:
                    px[:, :3] = np.clip(35.0 + px[:, :3] * 0.90, 0, 255)
                raw[128:] = px.astype(np.uint8).tobytes()
            dst.write_bytes(bytes(raw))
        print(f"Exported {name}.mesh ({ntri} tris, flipped {n_flipped} inward components) + 3 DDS textures")

    # 2. Write proper separated .gfx and .asset files
    ENT_DIR.mkdir(parents=True, exist_ok=True)
    (ENT_DIR / "prykarpattia_mines.gfx").write_text(
        'objectTypes = {\n'
        '\tpdxmesh = {\n'
        '\t\tname = "mining_complex_mesh"\n'
        '\t\tfile = "gfx/models/buildings/mining_complex.mesh"\n'
        '\t\tscale = 0.85\n'
        '\t}\n'
        '\tpdxmesh = {\n'
        '\t\tname = "oil_pumpjack_mesh"\n'
        '\t\tfile = "gfx/models/buildings/oil_pumpjack.mesh"\n'
        '\t\tscale = 0.85\n'
        '\t}\n'
        '}\n',
        encoding="utf-8",
    )
    (ENT_DIR / "prykarpattia_mines.asset").write_text(
        'entity = {\n'
        '\tname = "mining_complex_entity"\n'
        '\tpdxmesh = "mining_complex_mesh"\n'
        '}\n'
        'entity = {\n'
        '\tname = "oil_pumpjack_entity"\n'
        '\tpdxmesh = "oil_pumpjack_mesh"\n'
        '}\n',
        encoding="utf-8",
    )

    # 3. Locate the 12 mine states and compute exact world coordinates
    rgb_to_prov: dict[tuple[int, int, int], int] = {}
    with (MAP_DIR / "definition.csv").open("r", encoding="utf-8", errors="replace") as f:
        for row in csv.reader(f, delimiter=";"):
            if len(row) >= 5:
                rgb_to_prov[(int(row[1]), int(row[2]), int(row[3]))] = int(row[0])

    prov_img = np.array(Image.open(MAP_DIR / "provinces.bmp").convert("RGB"))
    h1, w1, _ = prov_img.shape
    packed = (
        (prov_img[:, :, 0].astype(np.int32) << 16)
        | (prov_img[:, :, 1].astype(np.int32) << 8)
        | prov_img[:, :, 2].astype(np.int32)
    )
    ucols, inv = np.unique(packed, return_inverse=True)
    c2p = np.array([rgb_to_prov.get(((c >> 16) & 255, (c >> 8) & 255, c & 255), 0) for c in ucols], dtype=np.int32)
    pgrid1x = c2p[inv].reshape(h1, w1)
    h_arr = np.array(Image.open(MAP_DIR / "heightmap.bmp"), dtype=np.float32)

    mining_objs: list[tuple[str, float, float, float, float]] = []
    pumpjack_objs: list[tuple[str, float, float, float, float]] = []

    for sf in sorted(STATES_DIR.glob("*-Mine_*.txt")):
        txt = sf.read_text(encoding="utf-8", errors="replace")
        if "state_category = mine_site" not in txt or "resources =" not in txt:
            continue
        sid = int(re.search(r"\bid\s*=\s*(\d+)", txt).group(1))
        pid = int(re.search(r"provinces\s*=\s*\{\s*(\d+)", txt).group(1))
        is_oil = bool(re.search(r"\boil\s*=", txt))

        ys, xs = np.where(pgrid1x == pid)
        mx = int(round(float(xs.mean())))
        my = int(round(float(ys.mean())))
        if not (0 <= mx < w1 and 0 <= my < h1 and pgrid1x[my, mx] == pid):
            mid = len(xs) // 2
            mx, my = int(xs[mid]), int(ys[mid])

        wx = float(mx)
        wz = float((h1 - 1) - my)
        wy = float(h_arr[my, mx]) * 0.1
        yaw = float((sid * 37) % 360)
        entry = (f"mine_state_{sid}", wx, wy, wz, yaw)
        if is_oil:
            pumpjack_objs.append(entry)
        else:
            mining_objs.append(entry)

    # 4. Update map/ambient_object.txt (remove any previous mining_complex_entity / oil_pumpjack_entity blocks)
    ao_path = MAP_DIR / "ambient_object.txt"
    ao_txt = ao_path.read_text(encoding="utf-8", errors="replace")
    ao_txt = re.sub(
        r'type=\{\s*type="(?:mining_complex_entity|oil_pumpjack_entity)"[\s\S]*?\n\}\s*',
        "",
        ao_txt,
    ).rstrip() + "\n"

    def format_type_block(entity_name: str, objs: list[tuple[str, float, float, float, float]]) -> str:
        lines = [
            "type={",
            f'\ttype="{entity_name}"',
            "\tuse_animation=no",
            "\tscale=1.000000",
            "\talways_visible=yes",
        ]
        for obj_name, wx, wy, wz, yaw in objs:
            lines.extend([
                "\tobject={",
                f'\t\tname="{obj_name}"',
                "\t\tposition={",
                f"\t\t\t{wx:.2f} {wy:.2f} {wz:.2f} ",
                "\t\t}",
                "\t\trotation={",
                f"\t\t\t0 {yaw:.2f} 0 ",
                "\t\t}",
                "\t}",
            ])
        lines.append("}")
        return "\n".join(lines) + "\n"

    ao_txt += format_type_block("mining_complex_entity", mining_objs)
    ao_txt += format_type_block("oil_pumpjack_entity", pumpjack_objs)
    ao_path.write_text(ao_txt, encoding="utf-8")

    print(f"Placed {len(mining_objs)} mining complexes and {len(pumpjack_objs)} oil pumpjacks in ambient_object.txt.")


if __name__ == "__main__":
    main()
