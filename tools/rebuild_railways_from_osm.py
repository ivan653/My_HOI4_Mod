#!/usr/bin/env python3
"""
Generate clean, loop-free mod/map/railways.txt and mod/map/supply_nodes.txt directly from
OSM railway=rail + CAR_HIGHWAYS (supply road network) and railway=station features in the
active GeoJSON (3072x2048).

Guarantees:
  - Level 2: railway=rail, highway=primary/secondary (main rail & highways)
  - Level 1: highway=tertiary/tertiary_link/unclassified/residential (local supply roads)
  - Every consecutive pair (p[i], p[i+1]) is strictly adjacent in provinces.bmp OR
    connected by a designated crossing in mod/map/adjacencies.csv (5 Prut bridges)
  - Zero self-intersections / repeated provinces inside any route
"""

from __future__ import annotations

import csv
import json
import math
from collections import defaultdict, deque
from pathlib import Path

import numpy as np
from PIL import Image

import generate_geojson_map as ggm

ROOT = Path(__file__).resolve().parent.parent
MAP_DIR = ROOT / "mod" / "map"

W, H = ggm.W, ggm.H
RX0, RY0, RX1, RY1 = ggm.RX0, ggm.RY0, ggm.RX1, ggm.RY1
LON_MIN, LAT_MIN = ggm.LON_MIN, ggm.LAT_MIN
LON_MAX, LAT_MAX = ggm.LON_MAX, ggm.LAT_MAX
GEOJSON_PATH = Path(ggm.GEOJSON_PATH)

LVL2_HIGHWAYS = {"primary", "primary_link", "secondary", "secondary_link"}
LVL1_HIGHWAYS = {"tertiary", "tertiary_link", "unclassified", "residential"}


def lonlat_to_px(lon: float, lat: float) -> tuple[float, float]:
    x = RX0 + (lon - LON_MIN) / (LON_MAX - LON_MIN) * (RX1 - RX0)
    y = RY0 + (LAT_MAX - lat) / (LAT_MAX - LAT_MIN) * (RY1 - RY0)
    return x, y


def load_pgrid_and_land() -> tuple[np.ndarray, set[int]]:
    rows = [
        r
        for r in csv.reader((MAP_DIR / "definition.csv").open("r", encoding="utf-8"), delimiter=";")
        if len(r) >= 8 and r[0].isdigit()
    ]
    lut = np.zeros(1 << 24, dtype=np.int32)
    land: set[int] = set()
    for r in rows:
        pid = int(r[0])
        lut[(int(r[1]) << 16) | (int(r[2]) << 8) | int(r[3])] = pid
        if pid > 0 and r[4] == "land":
            land.add(pid)
    rgb = np.array(Image.open(MAP_DIR / "provinces.bmp").convert("RGB"), dtype=np.int32)
    pgrid = lut[(rgb[:, :, 0] << 16) | (rgb[:, :, 1] << 8) | rgb[:, :, 2]]
    return pgrid, land


def build_land_adj(pgrid: np.ndarray, land: set[int]) -> dict[int, set[int]]:
    adj: dict[int, set[int]] = defaultdict(set)
    dv = pgrid[:-1, :] != pgrid[1:, :]
    for a, b in zip(pgrid[:-1, :][dv].tolist(), pgrid[1:, :][dv].tolist()):
        if a in land and b in land:
            adj[a].add(b)
            adj[b].add(a)
    dh = pgrid[:, :-1] != pgrid[:, 1:]
    for a, b in zip(pgrid[:, :-1][dh].tolist(), pgrid[:, 1:][dh].tolist()):
        if a in land and b in land:
            adj[a].add(b)
            adj[b].add(a)
    adj_csv = MAP_DIR / "adjacencies.csv"
    if adj_csv.exists():
        for line in adj_csv.read_text(encoding="utf-8").splitlines()[1:]:
            parts = line.split(";")
            if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                a, b = int(parts[0]), int(parts[1])
                if a in land and b in land:
                    adj[a].add(b)
                    adj[b].add(a)
    return adj


def bfs_shortest_path(adj: dict[int, set[int]], src: int, dst: int, max_hops: int = 5) -> list[int] | None:
    if src == dst:
        return [src]
    if dst in adj.get(src, ()):
        return [src, dst]
    q = deque([(src, [src])])
    seen = {src}
    while q:
        cur, path = q.popleft()
        if len(path) > max_hops:
            continue
        for nb in adj.get(cur, ()):
            if nb == dst:
                return path + [nb]
            if nb not in seen:
                seen.add(nb)
                q.append((nb, path + [nb]))
    return None


def nearest_land(pgrid: np.ndarray, land: set[int], x: float, y: float, rmax: int = 12) -> int | None:
    ix, iy = int(round(x)), int(round(y))
    if 0 <= iy < H and 0 <= ix < W and int(pgrid[iy, ix]) in land:
        return int(pgrid[iy, ix])
    for r in range(1, rmax + 1):
        for dy in range(-r, r + 1):
            for dx in (-r, r) if abs(dy) < r else range(-r, r + 1):
                ny, nx = iy + dy, ix + dx
                if 0 <= ny < H and 0 <= nx < W and int(pgrid[ny, nx]) in land:
                    return int(pgrid[ny, nx])
    return None


def decompose_edges_into_simple_paths(edges: set[tuple[int, int]]) -> list[list[int]]:
    """Decompose an undirected edge set into strictly loop-free edge-disjoint simple paths."""
    sub_adj: dict[int, set[int]] = defaultdict(set)
    for u, v in edges:
        sub_adj[u].add(v)
        sub_adj[v].add(u)

    visited_edges: set[tuple[int, int]] = set()
    paths: list[list[int]] = []

    def ek(u: int, v: int) -> tuple[int, int]:
        return (u, v) if u < v else (v, u)

    # First trace from all non-degree-2 vertices (endpoints & junctions)
    for start in sorted(v for v, nbs in sub_adj.items() if len(nbs) != 2):
        for nb in sorted(sub_adj[start]):
            e = ek(start, nb)
            if e in visited_edges:
                continue
            path = [start, nb]
            visited_edges.add(e)
            in_path = {start, nb}
            cur = nb
            while len(sub_adj[cur]) == 2:
                nexts = [x for x in sorted(sub_adj[cur]) if ek(cur, x) not in visited_edges]
                if not nexts:
                    break
                nxt = nexts[0]
                if nxt in in_path:
                    break
                visited_edges.add(ek(cur, nxt))
                path.append(nxt)
                in_path.add(nxt)
                cur = nxt
            if len(path) >= 2:
                paths.append(path)

    # Any remaining pure cycles -> open simple paths (never repeating start node)
    for u, v in sorted(edges):
        e = ek(u, v)
        if e in visited_edges:
            continue
        path = [u, v]
        visited_edges.add(e)
        in_path = {u, v}
        cur = v
        while True:
            nexts = [x for x in sorted(sub_adj[cur]) if ek(cur, x) not in visited_edges and x not in in_path]
            if not nexts:
                break
            nxt = nexts[0]
            visited_edges.add(ek(cur, nxt))
            path.append(nxt)
            in_path.add(nxt)
            cur = nxt
        if len(path) >= 2:
            paths.append(path)

    return paths


def rebuild_railways() -> None:
    pgrid, land = load_pgrid_and_land()
    land_adj = build_land_adj(pgrid, land)
    gj = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))

    edge_level: dict[tuple[int, int], int] = {}
    station_pids: set[int] = set()
    n_rail = 0
    n_road = 0

    for feat in gj["features"]:
        props = feat.get("properties") or {}
        geom = feat.get("geometry") or {}
        rw = props.get("railway")
        hw = props.get("highway")

        if rw in ("station", "halt") and geom.get("type") == "Point":
            x, y = lonlat_to_px(*geom["coordinates"][:2])
            if RX0 <= x < RX1 and RY0 <= y < RY1:
                pid = nearest_land(pgrid, land, x, y)
                if pid:
                    station_pids.add(pid)
            continue

        lvl = 0
        if rw == "rail" and props.get("service") not in ("siding", "yard", "spur", "crossover"):
            lvl = 2
            n_rail += 1
        elif hw in LVL2_HIGHWAYS:
            lvl = 2
            n_road += 1
        elif hw in LVL1_HIGHWAYS:
            lvl = 1
            n_road += 1
        else:
            continue

        gtype = geom.get("type")
        coords_raw = geom.get("coordinates") or []
        lines = [coords_raw] if gtype == "LineString" else (coords_raw if gtype == "MultiLineString" else [])

        for coords in lines:
            if len(coords) < 2:
                continue
            seq: list[int] = []
            for i in range(len(coords) - 1):
                x0, y0 = lonlat_to_px(*coords[i][:2])
                x1, y1 = lonlat_to_px(*coords[i + 1][:2])
                steps = max(1, int(math.hypot(x1 - x0, y1 - y0) * 1.25))
                for s in range(steps + 1):
                    t = s / steps
                    x = x0 + (x1 - x0) * t
                    y = y0 + (y1 - y0) * t
                    if not (RX0 <= x < RX1 and RY0 <= y < RY1):
                        continue
                    ix, iy = int(round(x)), int(round(y))
                    if 0 <= iy < H and 0 <= ix < W:
                        pid = int(pgrid[iy, ix])
                        if pid in land and (not seq or seq[-1] != pid):
                            seq.append(pid)
            for a, b in zip(seq, seq[1:]):
                if a == b:
                    continue
                sp = bfs_shortest_path(land_adj, a, b, max_hops=5)
                if sp:
                    for u, v in zip(sp, sp[1:]):
                        e = (u, v) if u < v else (v, u)
                        if edge_level.get(e, 0) < lvl:
                            edge_level[e] = lvl

    rw_lines: list[str] = []
    all_nodes: set[int] = set()
    for lvl in (2, 1):
        lvl_edges = {e for e, el in edge_level.items() if el == lvl}
        paths = decompose_edges_into_simple_paths(lvl_edges)
        for p in paths:
            assert len(p) == len(set(p)), f"Loop in railway path: {p}"
            for u, v in zip(p, p[1:]):
                assert v in land_adj[u], f"Non-adjacent step {u}->{v}"
            all_nodes.update(p)
            rw_lines.append(f"{lvl} {len(p)} " + " ".join(str(pid) for pid in p) + " ")

    (MAP_DIR / "railways.txt").write_text("\n".join(rw_lines) + "\n", encoding="utf-8")

    # Supply hubs at real stations + key towns (well-spaced so no adjacent hubs)
    hubs = {pid for pid in station_pids if pid in all_nodes}
    spaced_hubs: list[int] = []
    for h in sorted(hubs):
        if not any(h in land_adj.get(eh, ()) for eh in spaced_hubs):
            spaced_hubs.append(h)
    key_ll = [
        (24.855, 48.738),  # Otyniia
        (25.040, 48.530),  # Kolomyia
        (24.570, 48.633),  # Nadvirna
        (24.628, 48.526),  # Deliatyn
        (24.756, 48.549),  # Lanchyn
        (24.996, 48.672),  # Korshiv
        (24.832, 48.679),  # Holoskiv
        (24.996, 48.860),  # Tlumach edge
    ]
    for lon, lat in key_ll:
        pid = nearest_land(pgrid, land, *lonlat_to_px(lon, lat))
        if pid and not any(pid == eh or pid in land_adj.get(eh, ()) for eh in spaced_hubs):
            spaced_hubs.append(pid)

    (MAP_DIR / "supply_nodes.txt").write_text(
        "\n".join(f"1 {pid} " for pid in sorted(spaced_hubs)) + "\n",
        encoding="utf-8",
    )
    print(
        f"Rebuilt railways.txt from {n_rail} rail + {n_road} road ways -> {len(rw_lines)} clean routes "
        f"({len(edge_level)} edges, {len(all_nodes)} provinces, 0 loops) + {len(spaced_hubs)} supply hubs."
    )


if __name__ == "__main__":
    rebuild_railways()
