#!/usr/bin/env python3
"""
Update provinces and states from Історія і геймплей/countries_map_new.png,
enforcing strict province geometry constraints:
  1. Aspect ratio max(w/h, h/w) <= 3.0
  2. Bounding box width <= 40 px and height <= 40 px

Use --preview-only to generate previews/countries_map_new_provinces_preview.png
without modifying mod/ files.
"""

from __future__ import annotations

import argparse
import csv
import math
import re
from collections import Counter, deque
from pathlib import Path

import numpy as np
from PIL import Image

import apply_states_from_countries_map as apply_states
from apply_states_from_countries_map import (
    MAP_DIR,
    MOD_DIR,
    ROOT,
    SCALE,
    STATES_DIR,
    downsample_labels_2x_to_1x,
    fit_provinces_to_regions,
    get_ccl_lib,
)

CMAP_NEW_PATH = ROOT / "Історія і геймплей" / "countries_map_new.png"
PREVIEW_PATH = ROOT / "previews" / "countries_map_new_provinces_preview.png"


def get_bbox_stats(
    pgrid: np.ndarray, land_provs: set[int]
) -> dict[int, tuple[int, int, int, int, int, int, int]]:
    """Return {pid: (y0, y1, x0, x1, w, h, area)} for all land provinces present in pgrid."""
    ys, xs = np.nonzero(pgrid)
    ps = pgrid[ys, xs]
    order = np.argsort(ps, kind="mergesort")
    p_s = ps[order]
    y_s = ys[order]
    x_s = xs[order]
    splits = np.flatnonzero(np.diff(p_s)) + 1
    starts = np.concatenate(([0], splits))
    ends = np.concatenate((splits, [len(p_s)]))

    stats: dict[int, tuple[int, int, int, int, int, int, int]] = {}
    for s, e in zip(starts, ends):
        pid = int(p_s[s])
        if pid not in land_provs:
            continue
        y0, y1 = int(y_s[s:e].min()), int(y_s[s:e].max())
        x0, x1 = int(x_s[s:e].min()), int(x_s[s:e].max())
        stats[pid] = (y0, y1, x0, x1, x1 - x0 + 1, y1 - y0 + 1, int(e - s))
    return stats


def split_province_bfs(
    pgrid: np.ndarray,
    pid: int,
    bbox: tuple[int, int, int, int],
    k: int,
    alloc_pid_fn,
) -> list[int]:
    """Split a single 4-connected province into k compact 4-connected sub-provinces."""
    y0, y1, x0, x1 = bbox
    sub = pgrid[y0 : y1 + 1, x0 : x1 + 1]
    mask = sub == pid
    ys, xs = np.where(mask)
    n = len(ys)
    if n < k * 4 or k <= 1:
        return [pid]

    # Farthest-point seeding on the province's pixels
    pts = np.stack([ys, xs], axis=1).astype(np.float32)
    seeds = [0]
    min_d2 = np.full(n, 1e18, dtype=np.float32)
    for _ in range(k - 1):
        sy, sx = pts[seeds[-1]]
        d2 = (pts[:, 0] - sy) ** 2 + (pts[:, 1] - sx) ** 2
        np.minimum(min_d2, d2, out=min_d2)
        seeds.append(int(np.argmax(min_d2)))

    sh, sw = mask.shape
    lbl = np.zeros((sh, sw), dtype=np.int32)
    q: deque[tuple[int, int, int]] = deque()
    for idx, si in enumerate(seeds, start=1):
        py, px = int(ys[si]), int(xs[si])
        if lbl[py, px] == 0:
            lbl[py, px] = idx
            q.append((py, px, idx))

    while q:
        cy, cx, cid = q.popleft()
        if cx + 1 < sw and mask[cy, cx + 1] and lbl[cy, cx + 1] == 0:
            lbl[cy, cx + 1] = cid
            q.append((cy, cx + 1, cid))
        if cx - 1 >= 0 and mask[cy, cx - 1] and lbl[cy, cx - 1] == 0:
            lbl[cy, cx - 1] = cid
            q.append((cy, cx - 1, cid))
        if cy + 1 < sh and mask[cy + 1, cx] and lbl[cy + 1, cx] == 0:
            lbl[cy + 1, cx] = cid
            q.append((cy + 1, cx, cid))
        if cy - 1 >= 0 and mask[cy - 1, cx] and lbl[cy - 1, cx] == 0:
            lbl[cy - 1, cx] = cid
            q.append((cy - 1, cx, cid))

    used = sorted(int(v) for v in np.unique(lbl) if v > 0)
    if len(used) <= 1:
        return [pid]

    new_pids = [pid]
    lbl_to_pid = {used[0]: pid}
    for u in used[1:]:
        npid = alloc_pid_fn(pid)
        lbl_to_pid[u] = npid
        new_pids.append(npid)

    for u, npid in lbl_to_pid.items():
        if npid != pid:
            sub[lbl == u] = npid

    return new_pids


def fit_provinces_to_rivers(
    pgrid: np.ndarray,
    reg1x: np.ndarray,
    riv_mask: np.ndarray,
    land_provs: set[int],
    def_rows: list[list[str]],
    lib,
    min_split_px: int = 20,
) -> tuple[np.ndarray, list[list[str]], set[int]]:
    """
    Split any land province that crosses a river in rivers.bmp so every river runs
    strictly along province borders (just like vanilla HOI4).
    """
    h1, w1 = pgrid.shape
    pgrid = pgrid.copy()
    is_land = np.isin(pgrid, list(land_provs))
    orig_pgrid = pgrid.copy()

    row_by_pid = {int(r[0]): list(r) for r in def_rows}
    used_rgbs = {(int(r[1]), int(r[2]), int(r[3])) for r in def_rows}
    next_pid = max(row_by_pid.keys()) + 1

    def alloc_rgb() -> tuple[int, int, int]:
        for r in range(15, 245, 13):
            for g in range(15, 245, 19):
                for b in range(15, 245, 23):
                    if (r, g, b) not in used_rgbs:
                        used_rgbs.add((r, g, b))
                        return (r, g, b)
        raise RuntimeError("Out of RGB colors for new river-split provinces")

    def alloc_pid(parent_pid: int) -> int:
        nonlocal next_pid
        npid = next_pid
        next_pid += 1
        r, g, b = alloc_rgb()
        prow = row_by_pid[parent_pid]
        row_by_pid[npid] = [str(npid), str(r), str(g), str(b), "land", "false", prow[6], prow[7]]
        land_provs.add(npid)
        return npid

    # 1. Remove river pixels temporarily so rivers act as strict 1px walls
    non_riv_land = is_land & (~riv_mask)
    pgrid[is_land & riv_mask] = 0

    stats = get_bbox_stats(pgrid, land_provs)
    split_count = 0
    for pid, (y0, y1, x0, x1, _, _, _) in list(stats.items()):
        sub = pgrid[y0 : y1 + 1, x0 : x1 + 1]
        m = (sub == pid).astype(np.uint8)
        sh, sw = m.shape
        lbl = np.zeros((sh, sw), dtype=np.int32)
        nc = lib.label_cc(m.ctypes.data, lbl.ctypes.data, sw, sh)
        if nc <= 1:
            continue
        csz = np.bincount(lbl.ravel())
        comps = sorted([(int(csz[cid]), cid) for cid in range(1, nc + 1)], reverse=True)
        # Largest component keeps pid
        for sz, cid in comps[1:]:
            if sz >= min_split_px:
                npid = alloc_pid(pid)
                sub[lbl == cid] = npid
                split_count += 1
            else:
                sub[lbl == cid] = 0

    # 2. Absorb unassigned non-river slivers into adjacent same-state, non-river land provinces
    for _ in range(40):
        uy, ux = np.where(non_riv_land & (pgrid == 0))
        if len(uy) == 0:
            break
        progressed = False
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = uy + dy, ux + dx
            ok = (ny >= 0) & (ny < h1) & (nx >= 0) & (nx < w1)
            uy_o, ux_o, ny_o, nx_o = uy[ok], ux[ok], ny[ok], nx[ok]
            npid = pgrid[ny_o, nx_o]
            valid = (npid > 0) & non_riv_land[ny_o, nx_o] & (reg1x[ny_o, nx_o] == reg1x[uy_o, ux_o])
            if np.any(valid):
                pgrid[uy_o[valid], ux_o[valid]] = npid[valid]
                progressed = True
                break
        if not progressed:
            break

    # Any remaining unassigned non-river land pockets (completely trapped by rivers + state borders)
    rem = (non_riv_land & (pgrid == 0)).astype(np.uint8)
    if np.any(rem):
        rlbl = np.zeros((h1, w1), dtype=np.int32)
        nrem = lib.label_cc(rem.ctypes.data, rlbl.ctypes.data, w1, h1)
        rsz = np.bincount(rlbl.ravel())
        for cid in range(1, nrem + 1):
            cm = rlbl == cid
            ys_c, xs_c = np.where(cm)
            if int(rsz[cid]) < 6:
                # Too tiny to be its own province; will be absorbed with adjacent land below
                continue
            parent_pid = int(Counter(orig_pgrid[ys_c, xs_c].tolist()).most_common(1)[0][0])
            if parent_pid not in row_by_pid or row_by_pid[parent_pid][4] != "land":
                parent_pid = next(iter(land_provs))
            npid = alloc_pid(parent_pid)
            pgrid[cm] = npid
            split_count += 1

    # 3. Assign the 1px river pixels (and any <6px trapped pockets) to an adjacent land province
    #    (puts the province border edge directly along the river, leaving ZERO 0/black pixels!)
    for pass_idx in range(200):
        uy, ux = np.where(is_land & (pgrid == 0))
        if len(uy) == 0:
            break
        progressed = False
        # Prefer north/west bank consistently so river edge stays smooth
        for dy, dx in ((-1, 0), (0, -1), (1, 0), (0, 1)):
            ny, nx = uy + dy, ux + dx
            ok = (ny >= 0) & (ny < h1) & (nx >= 0) & (nx < w1)
            uy_o, ux_o, ny_o, nx_o = uy[ok], ux[ok], ny[ok], nx[ok]
            npid = pgrid[ny_o, nx_o]
            if pass_idx < 25:
                valid = (npid > 0) & is_land[ny_o, nx_o] & (reg1x[ny_o, nx_o] == reg1x[uy_o, ux_o])
            else:
                valid = (npid > 0) & is_land[ny_o, nx_o]
            if np.any(valid):
                pgrid[uy_o[valid], ux_o[valid]] = npid[valid]
                progressed = True
                break
        if not progressed:
            break
    assert not np.any(pgrid == 0), f"Unfilled black (0,0,0) pixels left: {int(np.sum(pgrid == 0))}"

    present_pids = set(np.unique(pgrid).tolist())
    new_def_rows = [
        row_by_pid[pid]
        for pid in sorted(row_by_pid)
        if pid == 0 or row_by_pid[pid][4] != "land" or pid in present_pids
    ]
    land_provs = {pid for pid in land_provs if pid in present_pids}
    print(f"Split provinces along rivers.bmp: created {split_count} new river-bounded provinces (total land: {len(land_provs)}).")
    return pgrid, new_def_rows, land_provs


def enforce_province_constraints(
    pgrid: np.ndarray,
    reg1x: np.ndarray,
    land_provs: set[int],
    def_rows: list[list[str]],
    lib,
    riv_mask: np.ndarray | None = None,
    max_dim: int = 40,
    max_ratio: float = 3.0,
) -> tuple[np.ndarray, list[list[str]], set[int]]:
    """
    Enforce w <= max_dim, h <= max_dim, max(w/h, h/w) <= max_ratio,
    and single 4-connected component for every land province.
    """
    h1, w1 = pgrid.shape
    row_by_pid = {int(r[0]): list(r) for r in def_rows}
    used_rgbs = {(int(r[1]), int(r[2]), int(r[3])) for r in def_rows}
    next_pid = max(row_by_pid.keys()) + 1

    def alloc_rgb() -> tuple[int, int, int]:
        for r in range(15, 245, 13):
            for g in range(15, 245, 19):
                for b in range(15, 245, 23):
                    if (r, g, b) not in used_rgbs:
                        used_rgbs.add((r, g, b))
                        return (r, g, b)
        raise RuntimeError("Out of RGB colors for new provinces")

    def alloc_pid(parent_pid: int) -> int:
        nonlocal next_pid
        npid = next_pid
        next_pid += 1
        r, g, b = alloc_rgb()
        prow = row_by_pid[parent_pid]
        row_by_pid[npid] = [str(npid), str(r), str(g), str(b), "land", "false", prow[6], prow[7]]
        land_provs.add(npid)
        return npid

    # Map each land province to its state region
    terr = np.array(Image.open(MAP_DIR / "terrain.bmp"))

    for iteration in range(20):
        stats = get_bbox_stats(pgrid, land_provs)
        changed = False

        # 1. Ensure single 4-CC for every land province
        for pid, (y0, y1, x0, x1, w, h, area) in list(stats.items()):
            sub = pgrid[y0 : y1 + 1, x0 : x1 + 1]
            m = (sub == pid).astype(np.uint8)
            sh, sw = m.shape
            lbl = np.zeros((sh, sw), dtype=np.int32)
            nc = lib.label_cc(m.ctypes.data, lbl.ctypes.data, sw, sh)
            if nc > 1:
                changed = True
                csz = np.bincount(lbl.ravel())
                main_cid = int(np.argmax(csz[1:]) + 1)
                for cid in range(1, nc + 1):
                    if cid != main_cid:
                        sub[lbl == cid] = 0

        if changed:
            # Absorb 0-pixels (that were land) into adjacent same-state land provinces
            is_land_mask = (pgrid == 0) & (reg1x > 0)
            for _ in range(30):
                uy, ux = np.where((pgrid == 0) & (reg1x > 0))
                if len(uy) == 0:
                    break
                progressed = False
                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    ny, nx = uy + dy, ux + dx
                    ok = (ny >= 0) & (ny < h1) & (nx >= 0) & (nx < w1)
                    uy_o, ux_o, ny_o, nx_o = uy[ok], ux[ok], ny[ok], nx[ok]
                    npid = pgrid[ny_o, nx_o]
                    same_r = (npid > 0) & (reg1x[ny_o, nx_o] == reg1x[uy_o, ux_o])
                    # filter land only
                    is_l = np.array([int(p) in land_provs for p in npid], dtype=bool)
                    valid = same_r & is_l
                    if np.any(valid):
                        pgrid[uy_o[valid], ux_o[valid]] = npid[valid]
                        progressed = True
                        break
                if not progressed:
                    break
            stats = get_bbox_stats(pgrid, land_provs)

        # 2. Split oversized provinces (w > max_dim or h > max_dim)
        split_any = False
        for pid, (y0, y1, x0, x1, w, h, area) in sorted(stats.items()):
            if w > max_dim or h > max_dim:
                k = max(2, math.ceil(w / 30), math.ceil(h / 30))
                res = split_province_bfs(pgrid, pid, (y0, y1, x0, x1), k, alloc_pid)
                if len(res) > 1:
                    split_any = True
        if split_any:
            continue

        # 3. Handle aspect ratio > max_ratio
        ratio_fixed = False
        for pid, (y0, y1, x0, x1, w, h, area) in sorted(stats.items()):
            ratio = max(w / h, h / w)
            if ratio <= max_ratio:
                continue

            # If big enough, split along long axis
            if area >= 36 and max(w, h) >= 12:
                k = max(2, min(4, math.ceil(ratio / 2.0)))
                res = split_province_bfs(pgrid, pid, (y0, y1, x0, x1), k, alloc_pid)
                if len(res) > 1:
                    ratio_fixed = True
                    continue

            # Otherwise merge into best adjacent same-state land province
            sub_y0, sub_y1 = max(0, y0 - 1), min(h1 - 1, y1 + 1)
            sub_x0, sub_x1 = max(0, x0 - 1), min(w1 - 1, x1 + 1)
            sub_p = pgrid[sub_y0 : sub_y1 + 1, sub_x0 : sub_x1 + 1]
            sub_r = reg1x[sub_y0 : sub_y1 + 1, sub_x0 : sub_x1 + 1]
            pmask = sub_p == pid
            my_regs = sub_r[pmask]
            my_reg = int(Counter(my_regs[my_regs > 0].tolist()).most_common(1)[0][0]) if np.any(my_regs > 0) else 0

            # Find 4-adjacent neighbors (tracking whether they share a non-river edge = same bank)
            nb_pids: set[int] = set()
            same_bank_nbs: set[int] = set()
            sub_riv = riv_mask[sub_y0 : sub_y1 + 1, sub_x0 : sub_x1 + 1] if riv_mask is not None else None
            py_loc, px_loc = np.where(pmask)
            sh, sw = sub_p.shape
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                ny, nx = py_loc + dy, px_loc + dx
                ok = (ny >= 0) & (ny < sh) & (nx >= 0) & (nx < sw)
                for py_i, px_i, ny_i, nx_i in zip(py_loc[ok].tolist(), px_loc[ok].tolist(), ny[ok].tolist(), nx[ok].tolist()):
                    npid = int(sub_p[ny_i, nx_i])
                    nreg = int(sub_r[ny_i, nx_i])
                    if npid != pid and npid in land_provs and (my_reg == 0 or nreg == my_reg):
                        nb_pids.add(npid)
                        if sub_riv is None or (not sub_riv[py_i, px_i] and not sub_riv[ny_i, nx_i]):
                            same_bank_nbs.add(npid)

            if nb_pids:
                # Pick neighbor minimizing river-crossing, then over_dim, then resulting bbox ratio
                best_nb = None
                best_score = (999, 999, 999.0)
                for npid in nb_pids:
                    if npid not in stats:
                        continue
                    ny0, ny1, nx0, nx1, _, _, _ = stats[npid]
                    cw = max(x1, nx1) - min(x0, nx0) + 1
                    ch = max(y1, ny1) - min(y0, ny0) + 1
                    cratio = max(cw / ch, ch / cw)
                    over_dim = 1 if (cw > max_dim or ch > max_dim) else 0
                    crosses_river = 0 if npid in same_bank_nbs else 1
                    score = (crosses_river, over_dim, cratio)
                    if score < best_score:
                        best_score = score
                        best_nb = npid
                if best_nb is not None:
                    sub_p[pmask] = best_nb
                    land_provs.discard(pid)
                    ratio_fixed = True

        if not ratio_fixed and not changed:
            break

    # Prune unused land rows
    present_pids = set(np.unique(pgrid).tolist())
    new_def_rows = [
        row_by_pid[pid]
        for pid in sorted(row_by_pid)
        if pid == 0 or row_by_pid[pid][4] != "land" or pid in present_pids
    ]
    land_provs = {pid for pid in land_provs if pid in present_pids}
    return pgrid, new_def_rows, land_provs


def render_preview(
    pgrid1x: np.ndarray,
    cmap2x: np.ndarray,
    reg1x: np.ndarray,
    land_provs: set[int],
    stats: dict[int, tuple[int, int, int, int, int, int, int]],
    out_path: Path,
) -> None:
    """Render a crisp 2x (4096x2048) preview showing countries, state borders, and new province borders."""
    h1, w1 = pgrid1x.shape
    pgrid2x = np.repeat(np.repeat(pgrid1x, SCALE, axis=0), SCALE, axis=1)
    is_land2x = np.isin(pgrid2x, list(land_provs))

    # Start with softened country colors from countries_map_new.png
    canvas = cmap2x.copy()

    # Draw province boundaries (1px at 2x scale, dark grey)
    prov_edge = np.zeros((h1 * SCALE, w1 * SCALE), dtype=bool)
    prov_edge[:, :-1] |= (pgrid2x[:, :-1] != pgrid2x[:, 1:]) & (is_land2x[:, :-1] | is_land2x[:, 1:])
    prov_edge[:-1, :] |= (pgrid2x[:-1, :] != pgrid2x[1:, :]) & (is_land2x[:-1, :] | is_land2x[1:, :])
    canvas[prov_edge] = (65, 65, 65)

    # Re-draw thicker state borders from countries_map_new.png on top so states stand out
    orig_border = np.all(cmap2x <= 70, axis=-1)
    canvas[orig_border] = (15, 15, 15)

    # Highlight any remaining violations in bright magenta (should be 0!)
    bad_pids = {
        pid
        for pid, (_, _, _, _, w, h, _) in stats.items()
        if w > 40 or h > 40 or max(w / h, h / w) > 3.0
    }
    if bad_pids:
        bad_mask = np.isin(pgrid2x, list(bad_pids))
        canvas[bad_mask] = (255, 0, 255)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(canvas, mode="RGB").save(out_path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview-only", action="store_true", help="Generate preview image without modifying mod/ files")
    args = parser.parse_args()

    cmap = np.array(Image.open(CMAP_NEW_PATH).convert("RGB"))
    h2, w2, _ = cmap.shape
    is_border = np.all(cmap <= 70, axis=-1)
    is_water = (cmap[:, :, 0] > 195) & (cmap[:, :, 1] > 220) & (cmap[:, :, 2] > 245)
    mask = (~is_border & ~is_water).astype(np.uint8)

    lib = get_ccl_lib()
    labels = np.zeros((h2, w2), dtype=np.int32)
    lib.label_cc(mask.ctypes.data, labels.ctypes.data, w2, h2)

    def_rows: list[list[str]] = []
    rgb_to_prov: dict[tuple[int, int, int], int] = {}
    land_provs: set[int] = set()
    sea_provs: set[int] = set()
    with (MAP_DIR / "definition.csv").open("r", encoding="utf-8", errors="replace") as f:
        for row in csv.reader(f, delimiter=";"):
            if len(row) < 8:
                continue
            def_rows.append(row)
            pid = int(row[0])
            ptype = row[4].strip().lower()
            rgb_to_prov[(int(row[1]), int(row[2]), int(row[3]))] = pid
            if ptype == "land" and pid > 0:
                land_provs.add(pid)
            elif ptype == "sea" and pid > 0:
                sea_provs.add(pid)

    prov_img = np.array(Image.open(MAP_DIR / "provinces.bmp").convert("RGB"))
    h1, w1, _ = prov_img.shape
    packed = (
        (prov_img[:, :, 0].astype(np.int32) << 16)
        | (prov_img[:, :, 1].astype(np.int32) << 8)
        | prov_img[:, :, 2].astype(np.int32)
    )
    ucols, inv = np.unique(packed, return_inverse=True)
    c2p = np.zeros(len(ucols), dtype=np.int32)
    for i, c in enumerate(ucols.tolist()):
        c2p[i] = rgb_to_prov.get(((c >> 16) & 255, (c >> 8) & 255, c & 255), 0)
    pgrid1x_orig = c2p[inv].reshape(h1, w1)

    reg1x = downsample_labels_2x_to_1x(labels, is_water, h1, w1)
    pgrid1x, new_def_rows, land_provs, _, _ = fit_provinces_to_regions(
        pgrid1x_orig, reg1x, land_provs, sea_provs, def_rows, lib
    )
    rivers_arr = np.array(Image.open(MAP_DIR / "rivers.bmp"))
    riv_mask = rivers_arr <= 11
    pgrid1x, new_def_rows, land_provs = fit_provinces_to_rivers(
        pgrid1x, reg1x, riv_mask, land_provs, new_def_rows, lib, min_split_px=20
    )
    pgrid1x, new_def_rows, land_provs = enforce_province_constraints(
        pgrid1x, reg1x, land_provs, new_def_rows, lib, riv_mask=riv_mask, max_dim=40, max_ratio=3.0
    )

    stats = get_bbox_stats(pgrid1x, land_provs)
    too_big = sum(1 for _, (_, _, _, _, w, h, _) in stats.items() if w > 40 or h > 40)
    bad_ratio = sum(1 for _, (_, _, _, _, w, h, _) in stats.items() if max(w / h, h / w) > 3.0)
    max_w = max(w for _, (_, _, _, _, w, _, _) in stats.items())
    max_h = max(h for _, (_, _, _, _, _, h, _) in stats.items())
    max_r = max(max(w / h, h / w) for _, (_, _, _, _, w, h, _) in stats.items())
    print(f"Total land provinces: {len(stats)}")
    print(f"Violations -> >40px: {too_big}, >3:1 ratio: {bad_ratio}")
    print(f"Max width: {max_w}px, max height: {max_h}px, max ratio: {max_r:.2f}:1")

    render_preview(pgrid1x, cmap, reg1x, land_provs, stats, PREVIEW_PATH)
    print(f"Saved preview to {PREVIEW_PATH}")

    if args.preview_only:
        return

    # Resolve identical center_x between adjacent land provinces (HOI4 1.20 SIGFPE guard)
    # BEFORE pruning & compacting PIDs so no 0-pixel provinces can ever remain!
    for _ in range(25):
        adj_pairs: set[tuple[int, int]] = set()
        dv = pgrid1x[:-1, :] != pgrid1x[1:, :]
        for a, b in zip(pgrid1x[:-1, :][dv].tolist(), pgrid1x[1:, :][dv].tolist()):
            if a in land_provs and b in land_provs:
                adj_pairs.add((min(a, b), max(a, b)))
        dh = pgrid1x[:, :-1] != pgrid1x[:, 1:]
        for a, b in zip(pgrid1x[:, :-1][dh].tolist(), pgrid1x[:, 1:][dh].tolist()):
            if a in land_provs and b in land_provs:
                adj_pairs.add((min(a, b), max(a, b)))

        cstats = get_bbox_stats(pgrid1x, land_provs)
        cx_map = {pid: x0 + (x1 - x0 + 1) // 2 for pid, (_, _, x0, x1, _, _, _) in cstats.items()}
        dups = {b for a, b in adj_pairs if a in cx_map and b in cx_map and cx_map[a] == cx_map[b]}
        if not dups:
            break
        for pid in sorted(dups):
            y0, y1, x0, x1, w, h, _ = cstats[pid]
            nudged = False
            if w <= 38 and x1 + 2 < w1:
                ys_edge = np.nonzero(pgrid1x[y0 : y1 + 1, x1] == pid)[0] + y0
                if len(ys_edge) > 0:
                    ymid = int(ys_edge[len(ys_edge) // 2])
                    if pgrid1x[ymid, x1 + 1] in land_provs and pgrid1x[ymid, x1 + 2] in land_provs:
                        pgrid1x[ymid, x1 + 1] = pid
                        pgrid1x[ymid, x1 + 2] = pid
                        nudged = True
            if not nudged and w <= 38 and x0 - 2 >= 0:
                ys_edge = np.nonzero(pgrid1x[y0 : y1 + 1, x0] == pid)[0] + y0
                if len(ys_edge) > 0:
                    ymid = int(ys_edge[len(ys_edge) // 2])
                    if pgrid1x[ymid, x0 - 1] in land_provs and pgrid1x[ymid, x0 - 2] in land_provs:
                        pgrid1x[ymid, x0 - 1] = pid
                        pgrid1x[ymid, x0 - 2] = pid

    # Resolve all 4-way X-crossings (HOI4 MAP_ERROR guard) before compacting PIDs
    for _ in range(10):
        a, b, c, d = pgrid1x[:-1, :-1], pgrid1x[:-1, 1:], pgrid1x[1:, :-1], pgrid1x[1:, 1:]
        xc = (a != b) & (a != c) & (a != d) & (b != c) & (b != d) & (c != d)
        ys_x, xs_x = np.where(xc)
        if len(ys_x) == 0:
            break
        for y, x in zip(ys_x.tolist(), xs_x.tolist()):
            vals = [int(pgrid1x[y, x]), int(pgrid1x[y, x + 1]), int(pgrid1x[y + 1, x]), int(pgrid1x[y + 1, x + 1])]
            if len(set(vals)) < 4:
                continue
            if vals[3] in land_provs and vals[2] in land_provs:
                pgrid1x[y + 1, x + 1] = vals[2]
            elif vals[1] in land_provs and vals[0] in land_provs:
                pgrid1x[y, x + 1] = vals[0]
            elif vals[2] in land_provs and vals[0] in land_provs:
                pgrid1x[y + 1, x] = vals[0]

    # Prune any land province that lost all pixels, then compact PIDs so definition.csv is strictly 0..max_pid
    present_on_grid = set(np.unique(pgrid1x).tolist())
    row_by_pid = {
        int(r[0]): list(r)
        for r in new_def_rows
        if int(r[0]) == 0 or r[4] != "land" or int(r[0]) in present_on_grid
    }
    land_provs = {p for p in land_provs if p in present_on_grid}
    max_existing = max(row_by_pid.keys())
    present = set(row_by_pid.keys())
    missing_slots = sorted(set(range(max_existing + 1)) - present)
    if missing_slots:
        # Move highest PIDs into missing slots so 0..N is contiguous
        high_pids = sorted((p for p in present if p > max_existing - len(missing_slots)), reverse=True)
        remap: dict[int, int] = {}
        for slot in missing_slots:
            while high_pids and high_pids[0] <= slot:
                high_pids.pop(0)
            if not high_pids:
                break
            src = high_pids.pop(0)
            remap[src] = slot
        if remap:
            for src, dst in remap.items():
                pgrid1x[pgrid1x == src] = dst
                row = row_by_pid.pop(src)
                row[0] = str(dst)
                row_by_pid[dst] = row
                if src in land_provs:
                    land_provs.discard(src)
                    land_provs.add(dst)

    # Recompute coastal flag for all land provinces
    coastal_set: set[int] = set()
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        src = pgrid1x[max(0, -dy) : h1 - max(0, dy), max(0, -dx) : w1 - max(0, dx)]
        nbr = pgrid1x[max(0, dy) : h1 - max(0, -dy), max(0, dx) : w1 - max(0, -dx)]
        mask_c = np.isin(src, list(land_provs)) & np.isin(nbr, list(sea_provs))
        coastal_set.update(int(p) for p in np.unique(src[mask_c]))

    final_rows: list[list[str]] = []
    max_pid = max(row_by_pid.keys())
    assert sorted(row_by_pid.keys()) == list(range(max_pid + 1)), "Non-contiguous PIDs!"
    lut = np.zeros((max_pid + 1, 3), dtype=np.uint8)
    for pid in range(max_pid + 1):
        row = row_by_pid[pid]
        if pid in land_provs:
            row[5] = "true" if pid in coastal_set else "false"
        final_rows.append(row)
        lut[pid] = (int(row[1]), int(row[2]), int(row[3]))

    # Write provinces.bmp and definition.csv (no trailing newline, matching vanilla HOI4)
    Image.fromarray(lut[pgrid1x], mode="RGB").save(MAP_DIR / "provinces.bmp")
    (MAP_DIR / "definition.csv").write_text(
        "\n".join(";".join(r) for r in final_rows), encoding="utf-8"
    )

    # Update strategicregions/1-Prykarpattia.txt (all non-sea provinces)
    non_sea_pids = sorted(pid for pid in range(1, max_pid + 1) if pid not in sea_provs)
    sr_path = MAP_DIR / "strategicregions" / "1-Prykarpattia.txt"
    sr_txt = sr_path.read_text(encoding="utf-8")
    sr_txt = re.sub(
        r"(provinces=\{\s*\n\t+)[^\n]+(\s*\n\t\})",
        r"\g<1>" + " ".join(str(p) for p in non_sea_pids) + r"\g<2>",
        sr_txt,
        count=1,
    )
    sr_path.write_text(sr_txt, encoding="utf-8")

    # Update unitstacks.txt (drop deleted PIDs, add new land PIDs)
    us_path = MAP_DIR / "unitstacks.txt"
    if us_path.exists():
        existing_us: dict[int, list[str]] = {}
        for line in us_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            parts = line.split(";")
            if parts[0].isdigit():
                pid = int(parts[0])
                if pid in land_provs:
                    existing_us.setdefault(pid, []).append(line)
        final_stats = get_bbox_stats(pgrid1x, land_provs)
        us_lines: list[str] = []
        for pid in sorted(land_provs):
            if pid in existing_us:
                us_lines.extend(existing_us[pid])
            elif pid in final_stats:
                y0, y1, x0, x1, _, _, _ = final_stats[pid]
                cx = 0.5 * (x0 + x1)
                cz = (h1 - 1) - 0.5 * (y0 + y1)
                us_lines.append(f"{pid};0;{cx:.2f};10.50;{cz:.2f};0.00;1.00")
        us_path.write_text("\n".join(us_lines) + "\n", encoding="utf-8")

    print(f"Applied provinces.bmp & definition.csv ({len(land_provs)} land provinces, 0..{max_pid}).")

    # Rebuild states, buildings, supplyareas, railways, OOBs, population from countries_map_new.png
    apply_states.main(CMAP_NEW_PATH)

    # Ensure localisation entries exist for all new states
    loc_path = MOD_DIR / "localisation" / "english" / "replace" / "TST_replace_l_english.yml"
    loc_txt = loc_path.read_text(encoding="utf-8-sig")
    existing_state_locs = {int(m.group(1)) for m in re.finditer(r"^\s*STATE_(\d+):0", loc_txt, re.M)}
    added_locs: list[str] = []
    for sf in sorted(STATES_DIR.glob("*.txt"), key=lambda p: int(p.stem.split("-", 1)[0])):
        sid = int(sf.stem.split("-", 1)[0])
        if sid not in existing_state_locs:
            stem_name = sf.stem.split("-", 1)[1].replace("_", " ")
            added_locs.append(f' STATE_{sid}:0 "{stem_name}"')
    if added_locs:
        loc_txt = loc_txt.rstrip("\n") + "\n" + "\n".join(added_locs) + "\n"
        loc_path.write_text(loc_txt, encoding="utf-8-sig")
        print(f"Added {len(added_locs)} state localisation entries to {loc_path.name}.")


if __name__ == "__main__":
    main()
