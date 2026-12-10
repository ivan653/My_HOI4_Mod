#!/usr/bin/env python3
"""
1. Generate 3D railway track meshes (L1/L2/L5/L10/L15) + matte textures +
   .gfx/.asset and place them along all OSM `railway=rail` polylines in
   mod/map/ambient_object.txt (matching the exact road-segment pipeline).
2. Generate mod/map/railways.txt along all car roads (primary, tertiary,
   unclassified, residential) and railways on the map, keeping vanilla
   railroad.dds invisible so supplies flow along roads without visual clutter.
"""

from __future__ import annotations

import csv
import json
import math
import re
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from build_3d_roads_test import (
    ENTITIES_DIR,
    GEOJSON_PATH,
    H,
    LAT_MAX,
    LAT_MIN,
    LENGTH_SPECS,
    LON_MAX,
    LON_MIN,
    MAP_DIR,
    MODELS_DIR,
    RX0,
    RX1,
    RY0,
    RY1,
    W,
    sample_polyline_adaptive,
    write_road_mesh,
)
from build_church_mod import write_dds_rgba

CAR_HIGHWAYS = {"primary", "secondary", "tertiary", "tertiary_link", "unclassified", "residential"}


def make_railway_textures(out_dir: Path) -> None:
    """Create crisp ballast + wooden sleepers + steel rails diffuse, flat normal, and matte specular."""
    out_dir.mkdir(parents=True, exist_ok=True)
    tw, th = 64, 128
    diff = Image.new("RGBA", (tw, th), (0, 0, 0, 255))
    d = ImageDraw.Draw(diff)

    # Dark gravel ballast bed + sloped verges
    d.rectangle([0, 0, tw - 1, th - 1], fill=(44, 40, 36, 255))
    d.rectangle([6, 0, tw - 7, th - 1], fill=(74, 68, 62, 255))

    # Deterministic ballast speckle
    rng = np.random.default_rng(1936)
    arr = np.array(diff, dtype=np.int16)
    noise = rng.integers(-10, 11, size=(th, tw, 1))
    arr[:, :, :3] = np.clip(arr[:, :, :3] + noise, 0, 255)
    diff = Image.fromarray(arr.astype(np.uint8), mode="RGBA")
    d = ImageDraw.Draw(diff)

    # Wooden sleepers / ties every 16px
    for y0 in range(4, th, 16):
        d.rectangle([12, y0, tw - 13, y0 + 5], fill=(68, 48, 34, 255))
        d.rectangle([12, y0, tw - 13, y0 + 1], fill=(82, 58, 42, 255))

    # Two steel rails
    for rx0, rx1 in ((18, 21), (tw - 22, tw - 19)):
        d.rectangle([rx0, 0, rx1, th - 1], fill=(135, 140, 148, 255))
        d.rectangle([rx0 + 1, 0, rx0 + 2, th - 1], fill=(185, 190, 198, 255))

    norm = Image.new("RGBA", (tw, th), (128, 128, 255, 255))
    spec = Image.new("RGBA", (tw, th), (0, 0, 0, 0))

    write_dds_rgba(str(out_dir / "road_railway_diffuse.dds"), diff)
    write_dds_rgba(str(out_dir / "road_railway_normal.dds"), norm)
    write_dds_rgba(str(out_dir / "road_railway_specular.dds"), spec)


def write_railway_gfx_and_asset() -> None:
    ENTITIES_DIR.mkdir(parents=True, exist_ok=True)
    gfx_lines = ["objectTypes = {"]
    asset_lines = []
    for len_tag, _, _ in LENGTH_SPECS:
        gfx_lines.extend([
            "\tpdxmesh = {",
            f'\t\tname = "prykarpattia_railway_{len_tag}_mesh"',
            f'\t\tfile = "gfx/models/roads/road_railway_{len_tag}.mesh"',
            "\t}",
        ])
        asset_lines.extend([
            "entity = {",
            f'\tname = "prykarpattia_railway_{len_tag}_entity"',
            f'\tpdxmesh = "prykarpattia_railway_{len_tag}_mesh"',
            "}",
        ])
    gfx_lines.append("}")
    (ENTITIES_DIR / "prykarpattia_railways.gfx").write_text("\n".join(gfx_lines) + "\n", encoding="utf-8")
    (ENTITIES_DIR / "prykarpattia_railways.asset").write_text("\n".join(asset_lines) + "\n", encoding="utf-8")


def load_land_pgrid_and_adj() -> tuple[np.ndarray, set[int], dict[int, set[int]]]:
    rgb_to_prov: dict[tuple[int, int, int], int] = {}
    land_provs: set[int] = set()
    with (MAP_DIR / "definition.csv").open("r", encoding="utf-8", errors="replace") as f:
        for row in csv.reader(f, delimiter=";"):
            if len(row) < 5:
                continue
            pid = int(row[0])
            rgb_to_prov[(int(row[1]), int(row[2]), int(row[3]))] = pid
            if row[4].strip().lower() == "land" and pid > 0:
                land_provs.add(pid)

    prov_img = np.array(Image.open(MAP_DIR / "provinces.bmp").convert("RGB"))
    h1, w1, _ = prov_img.shape
    packed = (
        (prov_img[:, :, 0].astype(np.int32) << 16)
        | (prov_img[:, :, 1].astype(np.int32) << 8)
        | prov_img[:, :, 2].astype(np.int32)
    )
    ucols, inv = np.unique(packed, return_inverse=True)
    c2p = np.array(
        [rgb_to_prov.get(((c >> 16) & 255, (c >> 8) & 255, c & 255), 0) for c in ucols],
        dtype=np.int32,
    )
    pgrid = c2p[inv].reshape(h1, w1)

    adj: dict[int, set[int]] = {p: set() for p in land_provs}
    dv = pgrid[:-1, :] != pgrid[1:, :]
    dh = pgrid[:, :-1] != pgrid[:, 1:]
    for a, b in zip(pgrid[:-1, :][dv].tolist(), pgrid[1:, :][dv].tolist()):
        if a in land_provs and b in land_provs:
            adj[a].add(b)
            adj[b].add(a)
    for a, b in zip(pgrid[:, :-1][dh].tolist(), pgrid[:, 1:][dh].tolist()):
        if a in land_provs and b in land_provs:
            adj[a].add(b)
            adj[b].add(a)
    return pgrid, land_provs, adj


def bfs_path(adj: dict[int, set[int]], start: int, goal: int, max_steps: int = 12) -> list[int] | None:
    if goal in adj.get(start, ()):
        return [start, goal]
    q = deque([(start, [start])])
    seen = {start}
    while q:
        u, path = q.popleft()
        if len(path) > max_steps:
            continue
        for nb in adj.get(u, ()):
            if nb == goal:
                return path + [goal]
            if nb not in seen:
                seen.add(nb)
                q.append((nb, path + [nb]))
    return None


def main() -> None:
    pgrid, land_provs, adj = load_land_pgrid_and_adj()
    hmap = np.array(Image.open(MAP_DIR / "heightmap.bmp"), dtype=np.float32)
    gj = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))

    # 1. Build 3D railway meshes & textures
    make_railway_textures(MODELS_DIR)
    for len_tag, _, mesh_len in LENGTH_SPECS:
        write_road_mesh(
            MODELS_DIR / f"road_railway_{len_tag}.mesh",
            "railway",
            len_tag,
            width=0.44,
            length=mesh_len,
        )
    write_railway_gfx_and_asset()

    # 2. Sample 3D railway segments + trace all roads & railways into province edges
    rail_segs: dict[str, list[tuple[float, float, float, float]]] = {}
    edge_level: dict[tuple[int, int], int] = {}

    for feat in gj.get("features", []):
        props = feat.get("properties") or {}
        is_rail = props.get("railway") == "rail"
        hw = props.get("highway")
        is_car = hw in CAR_HIGHWAYS
        if not (is_rail or is_car):
            continue

        lvl = 2 if (is_rail or hw == "primary") else 1
        geom = feat.get("geometry") or {}
        gtype = geom.get("type")
        coords = geom.get("coordinates") or []
        lines = [coords] if gtype == "LineString" else (coords if gtype == "MultiLineString" else [])

        for line in lines:
            if len(line) < 2:
                continue
            pts = [
                (
                    RX0 + (lon - LON_MIN) / (LON_MAX - LON_MIN) * (RX1 - RX0),
                    RY0 + (LAT_MAX - lat) / (LAT_MAX - LAT_MIN) * (RY1 - RY0),
                )
                for lon, lat in line
            ]

            # 3D railway segments for railway=rail
            if is_rail:
                for len_tag, mx, my, wy, yaw in sample_polyline_adaptive(pts, hmap):
                    ix, iy = int(round(mx)), int(round(my))
                    if 0 <= ix < W and 0 <= iy < H and int(pgrid[iy, ix]) in land_provs:
                        rail_segs.setdefault(len_tag, []).append((mx, my, wy, yaw))

            # Trace province sequence for railways.txt
            raw_seq: list[int] = []
            for i in range(len(pts) - 1):
                x0, y0 = pts[i]
                x1, y1 = pts[i + 1]
                dist = math.hypot(x1 - x0, y1 - y0)
                n_steps = max(1, int(math.ceil(dist / 0.4)))
                for s in range(n_steps + 1):
                    t = s / n_steps
                    ix = int(round(x0 + (x1 - x0) * t))
                    iy = int(round(y0 + (y1 - y0) * t))
                    if 0 <= ix < W and 0 <= iy < H:
                        pid = int(pgrid[iy, ix])
                        if pid in land_provs and (not raw_seq or raw_seq[-1] != pid):
                            raw_seq.append(pid)

            for i in range(len(raw_seq) - 1):
                a, b = raw_seq[i], raw_seq[i + 1]
                if a == b:
                    continue
                path = bfs_path(adj, a, b)
                if path:
                    for j in range(len(path) - 1):
                        u, v = path[j], path[j + 1]
                        e = (u, v) if u < v else (v, u)
                        if edge_level.get(e, 0) < lvl:
                            edge_level[e] = lvl

    # 3. Update mod/map/ambient_object.txt with 3D railway blocks
    ao_path = MAP_DIR / "ambient_object.txt"
    ao_txt = ao_path.read_text(encoding="utf-8", errors="replace")
    ao_txt = re.sub(
        r'type=\{\s*type="prykarpattia_railway_L\d+_entity"[\s\S]*?\n\}\s*',
        "",
        ao_txt,
    ).rstrip() + "\n"

    rail_blocks: list[str] = []
    total_rail_segs = 0
    for len_tag, _, _ in LENGTH_SPECS:
        segs = rail_segs.get(len_tag, [])
        if not segs:
            continue
        total_rail_segs += len(segs)
        rail_blocks.extend([
            "type={",
            f'\ttype="prykarpattia_railway_{len_tag}_entity"',
            "\tuse_animation=no",
            "\tscale=1.000000",
            "\talways_visible=yes",
        ])
        for idx, (mx, my, wy, yaw) in enumerate(segs, start=1):
            wx = mx
            wz = float((H - 1) - my)
            rail_blocks.extend([
                "\tobject={",
                f'\t\tname="railway_{len_tag}_{idx}"',
                "\t\tposition={",
                f"\t\t\t{wx:.2f} {wy:.2f} {wz:.2f} ",
                "\t\t}",
                "\t\trotation={",
                f"\t\t\t0 {yaw:.4f} 0 ",
                "\t\t}",
                "\t}",
            ])
        rail_blocks.append("}")

    ao_path.write_text(ao_txt + "\n".join(rail_blocks) + "\n", encoding="utf-8")
    print(f"Placed {total_rail_segs} 3D railway track segments in ambient_object.txt.")

    # 4. Decompose edge_level into clean non-overlapping paths for mod/map/railways.txt
    rail_lines: list[str] = []
    for lvl in (2, 1):
        sub_adj: dict[int, set[int]] = {}
        edges_left: set[tuple[int, int]] = set()
        for e, elvl in edge_level.items():
            if elvl == lvl:
                u, v = e
                sub_adj.setdefault(u, set()).add(v)
                sub_adj.setdefault(v, set()).add(u)
                edges_left.add(e)

        while edges_left:
            # Prefer starting at an odd-degree or degree-1 node
            start = next((n for n, nbs in sub_adj.items() if len(nbs) == 1), None)
            if start is None:
                u, v = next(iter(edges_left))
                start = u
            path = [start]
            cur = start
            while sub_adj.get(cur):
                nxt = next(iter(sub_adj[cur]))
                sub_adj[cur].remove(nxt)
                sub_adj[nxt].remove(cur)
                e = (cur, nxt) if cur < nxt else (nxt, cur)
                edges_left.discard(e)
                if not sub_adj[cur]:
                    del sub_adj[cur]
                if not sub_adj[nxt]:
                    del sub_adj[nxt]
                path.append(nxt)
                cur = nxt
                # Stop if we hit a node already in path (avoid self-intersecting loops)
                if cur in path[:-1]:
                    break
            if len(path) >= 2:
                rail_lines.append(f"{lvl} {len(path)} " + " ".join(str(p) for p in path) + " ")

    (MAP_DIR / "railways.txt").write_text("\n".join(rail_lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(rail_lines)} supply-railway routes ({len(edge_level)} edges) to {MAP_DIR / 'railways.txt'}.")


if __name__ == "__main__":
    main()
