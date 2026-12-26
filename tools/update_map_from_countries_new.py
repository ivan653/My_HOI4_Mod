#!/usr/bin/env python3
"""
Vanilla-HOI4-style province and state placement from Історія і геймплей/countries_map_new.png
and mod/map/rivers.bmp.

Algorithm:
- Respects exact state borders from countries_map_new.png and river divisions from rivers.bmp
- Uses Lloyd-relaxed Centroidal Voronoi Tessellation (CVT) per (state, river-bounded bank)
  to produce clean, compact, convex-ish vanilla-HOI4-style polygons
- Eliminates tiny slivers, huge blobs, and jagged complex geometry (soft biome-weighted
  density: urban ~200 px, plains ~260 px, forest ~310 px; terrain assigned by majority biome)
- Enforces w <= 40 px, h <= 40 px, aspect ratio <= 3:1, single 4-CC, 0 X-crossings, 0 black pixels

Modes:
  --preview-hls   : Generate high-res preview for Holoskiv (HLS) without modifying mod/ files
  --preview-only  : Generate full map preview without modifying mod/ files
  (default)       : Apply full update to mod/map/ and mod/history/states/
"""

from __future__ import annotations

import argparse
import csv
import math
import re
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import apply_states_from_countries_map as apply_states
from apply_countries_map import (
    COLOR_ALIASES,
    COLOR_TO_COUNTRY,
    IGNORE_COLORS,
    nearest_palette_color,
)
from apply_states_from_countries_map import (
    MAP_DIR,
    MOD_DIR,
    ROOT,
    SCALE,
    STATES_DIR,
    downsample_labels_2x_to_1x,
    get_ccl_lib,
)

CMAP_NEW_PATH = ROOT / "Історія і геймплей" / "countries_map_new.png"
PREVIEW_FULL_PATH = ROOT / "previews" / "countries_map_new_provinces_preview.png"
PREVIEW_HLS_PATH = ROOT / "previews" / "holoskiv_provinces_preview.png"

# Target areas (px at 1x 2048x1024) by biome — balanced for vanilla-HOI4 compactness
A_URBAN = 210.0
A_PLAINS = 270.0
A_FOREST = 320.0
MIN_BANK_SLIVER_PX = 20  # Priority 2: keep separate river banks down to 20px so provinces never straddle rivers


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


def _repair_connectivity_local(
    local_lbl: np.ndarray, mask: np.ndarray, k: int, lib
) -> np.ndarray:
    """Ensure every label 1..k in local_lbl is a single 4-connected component inside mask."""
    sh, sw = mask.shape
    out = local_lbl.copy()
    has_unassigned = False
    for cid in range(1, k + 1):
        m = (out == cid).astype(np.uint8)
        if not np.any(m):
            continue
        cc = np.zeros((sh, sw), dtype=np.int32)
        nc = lib.label_cc(m.ctypes.data, cc.ctypes.data, sw, sh)
        if nc > 1:
            csz = np.bincount(cc.ravel())
            main_c = int(np.argmax(csz[1:]) + 1)
            out[(cc > 0) & (cc != main_c)] = 0
            has_unassigned = True

    if has_unassigned:
        for _ in range(max(sh, sw)):
            uy, ux = np.where(mask & (out == 0))
            if len(uy) == 0:
                break
            progressed = False
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                ny, nx = uy + dy, ux + dx
                ok = (ny >= 0) & (ny < sh) & (nx >= 0) & (nx < sw)
                uy_o, ux_o, ny_o, nx_o = uy[ok], ux[ok], ny[ok], nx[ok]
                nb = out[ny_o, nx_o]
                valid = nb > 0
                if np.any(valid):
                    out[uy_o[valid], ux_o[valid]] = nb[valid]
                    progressed = True
                    break
            if not progressed:
                break
    return out


def _smooth_borders_local(local_lbl: np.ndarray, mask: np.ndarray, lib) -> np.ndarray:
    """Two gentle majority passes (3x3 + 4-neighbor) to remove 1-2px spurs/fingers while preserving connectivity."""
    sh, sw = mask.shape
    out = local_lbl.copy()
    ys, xs = np.where(mask)
    for _pass in range(2):
        changes: list[tuple[int, int, int]] = []
        for y, x in zip(ys.tolist(), xs.tolist()):
            cur = int(out[y, x])
            nbs = []
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dy == 0 and dx == 0:
                        continue
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < sh and 0 <= nx < sw and mask[ny, nx]:
                        v = int(out[ny, nx])
                        if v > 0:
                            nbs.append(v)
            if len(nbs) >= 5:
                most_v, most_c = Counter(nbs).most_common(1)[0]
                if most_v != cur and most_c >= 5:
                    changes.append((y, x, most_v))
        if not changes:
            break
        for y, x, v in changes:
            out[y, x] = v
        k = int(out.max())
        out = _repair_connectivity_local(out, mask, k, lib)
    return out


def lloyd_partition_component(
    mask: np.ndarray,
    k: int,
    lib,
    terr_sub: np.ndarray | None = None,
    n_iters: int = 8,
) -> np.ndarray:
    """
    Partition a single 4-connected boolean mask into k compact, vanilla-HOI4-style
    convex-ish cells using 2D-stratified seeding + biome-weighted Lloyd relaxation (CVT).
    Priority: 1) compact shape, 2) river-bounded bank, 3) soft biome affinity (0.76x).
    """
    sh, sw = mask.shape
    ys, xs = np.where(mask)
    n = len(ys)
    if k <= 1 or n < 12:
        out = np.zeros((sh, sw), dtype=np.int32)
        out[mask] = 1
        return out

    pts = np.stack([ys, xs], axis=1).astype(np.float32)  # (N, 2)
    pt_biomes = terr_sub[ys, xs] if terr_sub is not None else None
    rng = np.random.default_rng(10007 + sh * 31 + sw * 17 + k)

    # 1. Start first seed at pixel farthest from centroid (breaks symmetry), then farthest-point with tiny jitter
    cy0, cx0 = float(ys.mean()), float(xs.mean())
    d0 = (pts[:, 0] - cy0) ** 2 + (pts[:, 1] - cx0) ** 2
    first_idx = int(np.argmax(d0))
    seed_indices = [first_idx]

    min_d2 = np.full(n, 1e18, dtype=np.float32)
    for _ in range(k - 1):
        sy, sx = pts[seed_indices[-1]]
        d2 = (pts[:, 0] - sy) ** 2 + (pts[:, 1] - sx) ** 2
        np.minimum(min_d2, d2, out=min_d2)
        jitter = rng.uniform(0.97, 1.03, size=n).astype(np.float32)
        seed_indices.append(int(np.argmax(min_d2 * jitter)))

    seeds = pts[seed_indices].copy()  # (k, 2)
    seed_biomes = pt_biomes[seed_indices].copy() if pt_biomes is not None else None

    # 2. Lloyd relaxation iterations (with crisp biome affinity + biome-pure centroids in final passes)
    labels_1d = np.ones(n, dtype=np.int32)
    for it in range(n_iters):
        dy = pts[:, 0:1] - seeds[None, :, 0]
        dx = pts[:, 1:2] - seeds[None, :, 1]
        dist2 = dy * dy + dx * dx
        if pt_biomes is not None and seed_biomes is not None and it >= n_iters - 4:
            # Crisp biome affinity (0.53^2 = 0.28 on dist^2) snaps borders tightly onto urban/forest edges
            # while keeping compact convex shapes (smoothing + PCA bisection follow).
            same_b = pt_biomes[:, None] == seed_biomes[None, :]
            dist2 = np.where(same_b, dist2 * 0.28, dist2)
        labels_1d = (np.argmin(dist2, axis=1) + 1).astype(np.int32)

        if it < n_iters - 1:
            for cid in range(1, k + 1):
                cm = labels_1d == cid
                if not np.any(cm):
                    continue
                if pt_biomes is not None and seed_biomes is not None:
                    bvals, bcnts = np.unique(pt_biomes[cm], return_counts=True)
                    maj_b = bvals[int(np.argmax(bcnts))]
                    seed_biomes[cid - 1] = maj_b
                    # In final 3 passes, center each seed strictly on its majority-biome pixels
                    # so urban/forest seeds don't get pulled out into surrounding plains!
                    if it >= n_iters - 4:
                        cm_pure = cm & (pt_biomes == maj_b)
                        cpts = pts[cm_pure] if np.any(cm_pure) else pts[cm]
                    else:
                        cpts = pts[cm]
                else:
                    cpts = pts[cm]
                my, mx = float(cpts[:, 0].mean()), float(cpts[:, 1].mean())
                iy, ix = int(round(my)), int(round(mx))
                if 0 <= iy < sh and 0 <= ix < sw and mask[iy, ix]:
                    seeds[cid - 1] = (my, mx)
                else:
                    cd2 = (cpts[:, 0] - my) ** 2 + (cpts[:, 1] - mx) ** 2
                    seeds[cid - 1] = cpts[int(np.argmin(cd2))]

    local_lbl = np.zeros((sh, sw), dtype=np.int32)
    local_lbl[ys, xs] = labels_1d
    local_lbl = _repair_connectivity_local(local_lbl, mask, k, lib)

    # 3. Safe post-Lloyd biome-edge snap: cleanly trims 3-8px plains/forest/urban halos along
    #    existing province borders without shrinking any province < 90px or bloating > 420px / 39px bbox.
    if terr_sub is not None and k > 1:
        cell_maj = np.full(k + 1, -1, dtype=np.int16)
        cell_cnt = np.bincount(local_lbl.ravel(), minlength=k + 1).astype(np.int32)
        y_min = np.full(k + 1, sh, dtype=np.int32)
        y_max = np.full(k + 1, -1, dtype=np.int32)
        x_min = np.full(k + 1, sw, dtype=np.int32)
        x_max = np.full(k + 1, -1, dtype=np.int32)
        for cid in range(1, k + 1):
            if cell_cnt[cid] == 0:
                continue
            cy_c, cx_c = np.where(local_lbl == cid)
            y_min[cid], y_max[cid] = int(cy_c.min()), int(cy_c.max())
            x_min[cid], x_max[cid] = int(cx_c.min()), int(cx_c.max())
            tv = terr_sub[cy_c, cx_c]
            n_c = len(tv)
            if int(np.sum(tv == 13)) / n_c >= 0.35:
                cell_maj[cid] = 13
            elif int(np.sum(tv == 1)) / n_c >= 0.45:
                cell_maj[cid] = 1
            else:
                cell_maj[cid] = 0

        # Canonical biome map (13=urban, 1=forest, 0=plains)
        t_canon = np.where(terr_sub == 13, 13, np.where(terr_sub == 1, 1, 0)).astype(np.int16)
        for _ in range(6):
            mismatch = mask & (local_lbl > 0) & (cell_maj[local_lbl] != t_canon)
            if not np.any(mismatch):
                break
            my_arr, mx_arr = np.where(mismatch)
            changed_snap = False
            for py, px in zip(my_arr.tolist(), mx_arr.tolist()):
                cid = int(local_lbl[py, px])
                if cell_cnt[cid] <= 95:
                    continue
                tb = int(t_canon[py, px])
                best_nb = 0
                best_area = 999999
                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    ny, nx = py + dy, px + dx
                    if 0 <= ny < sh and 0 <= nx < sw:
                        ncid = int(local_lbl[ny, nx])
                        if ncid > 0 and ncid != cid and cell_maj[ncid] == tb and cell_cnt[ncid] < 415:
                            nw = max(x_max[ncid], px) - min(x_min[ncid], px) + 1
                            nh = max(y_max[ncid], py) - min(y_min[ncid], py) + 1
                            if nw <= 39 and nh <= 39 and cell_cnt[ncid] < best_area:
                                best_area = int(cell_cnt[ncid])
                                best_nb = ncid
                if best_nb > 0:
                    local_lbl[py, px] = best_nb
                    cell_cnt[cid] -= 1
                    cell_cnt[best_nb] += 1
                    if py < y_min[best_nb]: y_min[best_nb] = py
                    if py > y_max[best_nb]: y_max[best_nb] = py
                    if px < x_min[best_nb]: x_min[best_nb] = px
                    if px > x_max[best_nb]: x_max[best_nb] = px
                    changed_snap = True
            if not changed_snap:
                break
        local_lbl = _repair_connectivity_local(local_lbl, mask, k, lib)

    local_lbl = _smooth_borders_local(local_lbl, mask, lib)
    return local_lbl


def _pca_extent(ys: np.ndarray, xs: np.ndarray) -> tuple[float, float, np.ndarray]:
    """Return (oriented_length, oriented_width, principal_axis_unit_vec) via 2D PCA."""
    pts = np.stack([ys, xs], axis=1).astype(np.float64)
    mean = pts.mean(axis=0)
    centered = pts - mean
    cov = (centered.T @ centered) / max(1, len(pts))
    eigvals, eigvecs = np.linalg.eigh(cov)
    # eigvecs[:, 1] is principal axis (largest eigenvalue)
    v1 = eigvecs[:, 1]
    v2 = eigvecs[:, 0]
    p1 = centered @ v1
    p2 = centered @ v2
    l1 = float(p1.max() - p1.min()) + 1.0
    l2 = float(p2.max() - p2.min()) + 1.0
    return l1, l2, v1


def split_elongated_cells_local(
    local_lbl: np.ndarray, mask: np.ndarray, lib, max_dim: int = 38, max_ratio: float = 2.6
) -> np.ndarray:
    """
    Priority 1: bisect any cell that is too long or elongated along ANY angle (including 45-deg
    diagonal ribbons along rivers!) perpendicular to its PCA principal axis.
    """
    out = local_lbl.copy()
    next_cid = int(out.max()) + 1
    yy_grid, xx_grid = np.indices(out.shape)
    for _ in range(5):
        changed = False
        for cid in sorted(int(v) for v in np.unique(out) if v > 0):
            cm = out == cid
            ys, xs = np.where(cm)
            area = len(xs)
            if area < 70:
                continue
            w = int(xs.max() - xs.min() + 1)
            h = int(ys.max() - ys.min() + 1)
            l1, l2, v1 = _pca_extent(ys, xs)
            o_ratio = l1 / max(1.0, l2)
            a_ratio = max(w / h, h / w)
            if w > 40 or h > 40 or l1 > max_dim or o_ratio > max_ratio or a_ratio > 2.8:
                my, mx = float(ys.mean()), float(xs.mean())
                proj_all = (yy_grid - my) * v1[0] + (xx_grid - mx) * v1[1]
                med = float(np.median(proj_all[cm]))
                half2 = cm & (proj_all > med)
                if np.sum(half2) >= 25 and np.sum(cm & (~half2)) >= 25:
                    out[half2] = next_cid
                    next_cid += 1
                    changed = True
        if not changed:
            break
        out = _repair_connectivity_local(out, mask, next_cid - 1, lib)
    out = _smooth_borders_local(out, mask, lib)
    return out


def check_local_constraints(
    local_lbl: np.ndarray, max_dim: int = 40, max_ratio: float = 2.8, max_area: int = 440
) -> tuple[bool, int, int, float, float]:
    """Return (all_ok, worst_dim, worst_area, worst_ratio, min_fill) for labels > 0 in local_lbl."""
    worst_dim = 0
    worst_area = 0
    worst_ratio = 1.0
    min_fill = 1.0
    for cid in np.unique(local_lbl):
        if cid <= 0:
            continue
        ys, xs = np.where(local_lbl == cid)
        area = len(xs)
        if area == 0:
            continue
        w = int(xs.max() - xs.min() + 1)
        h = int(ys.max() - ys.min() + 1)
        ratio = max(w / h, h / w)
        fill = area / float(w * h)
        worst_dim = max(worst_dim, w, h)
        worst_area = max(worst_area, area)
        worst_ratio = max(worst_ratio, ratio)
        if area >= 140:
            min_fill = min(min_fill, fill)
    ok = (worst_dim <= max_dim) and (worst_ratio <= max_ratio) and (worst_area <= max_area) and (min_fill >= 0.38)
    return ok, worst_dim, worst_area, worst_ratio, min_fill


def generate_vanilla_provinces(
    reg1x: np.ndarray,
    water_pgrid: np.ndarray,
    water_def_rows: list[list[str]],
    riv_mask: np.ndarray,
    terr: np.ndarray,
    lib,
    only_regs: set[int] | None = None,
) -> tuple[np.ndarray, list[list[str]], set[int]]:
    """
    Build clean, vanilla-HOI4-style Lloyd-relaxed provinces inside every (state, river-bank).
    Preserves all sea/lake provinces from water_pgrid unchanged.
    """
    h1, w1 = reg1x.shape
    pgrid = water_pgrid.copy()
    is_water = water_pgrid > 0
    is_land = ~is_water

    # Fill any land pixels where reg1x == 0 (e.g. near water edges) from nearest land reg1x > 0
    treg = reg1x.copy()
    treg[is_water] = 0
    for _ in range(15):
        holes = is_land & (treg == 0)
        if not np.any(holes):
            break
        nb = np.zeros_like(treg)
        for src, dst in (
            (treg[:-1, :], nb[1:, :]),
            (treg[1:, :], nb[:-1, :]),
            (treg[:, :-1], nb[:, 1:]),
            (treg[:, 1:], nb[:, :-1]),
        ):
            m = (dst == 0) & (src > 0)
            dst[m] = src[m]
        treg[holes] = nb[holes]

    # Allocate unique RGBs (avoiding water RGBs and (0,0,0))
    used_rgbs: set[tuple[int, int, int]] = {(0, 0, 0)}
    row_by_pid: dict[int, list[str]] = {}
    for row in water_def_rows:
        pid = int(row[0])
        row_by_pid[pid] = list(row)
        used_rgbs.add((int(row[1]), int(row[2]), int(row[3])))

    # Generate plenty of visually distinct RGBs (33^3 = 35,937 unique colors for large maps)
    rgb_pool: list[tuple[int, int, int]] = []
    for r in range(15, 246, 7):
        for g in range(15, 246, 7):
            for b in range(15, 246, 7):
                if (r, g, b) not in used_rgbs:
                    rgb_pool.append((r, g, b))
    rng = np.random.default_rng(42)
    rng.shuffle(rgb_pool)
    rgb_idx = 0

    next_pid = max(row_by_pid.keys()) + 1
    land_provs: set[int] = set()

    def alloc_land_pid(terrain_name: str) -> int:
        nonlocal next_pid, rgb_idx
        while next_pid in row_by_pid:
            next_pid += 1
        pid = next_pid
        next_pid += 1
        r, g, b = rgb_pool[rgb_idx]
        rgb_idx += 1
        row_by_pid[pid] = [str(pid), str(r), str(g), str(b), "land", "false", terrain_name, "1"]
        land_provs.add(pid)
        return pid

    def majority_terrain(terr_vals: np.ndarray) -> str:
        n = len(terr_vals)
        if n == 0:
            return "plains"
        n_urb = int(np.sum(terr_vals == 13))
        n_for = int(np.sum(terr_vals == 1))
        if n_urb / n >= 0.35:
            return "urban"
        if n_for / n >= 0.45:
            return "forest"
        return "plains"

    # Pre-index land pixels by state region for O(N) slicing
    ys_all, xs_all = np.where(is_land & (treg > 0))
    r_all = treg[ys_all, xs_all]
    order = np.argsort(r_all, kind="mergesort")
    r_s = r_all[order]
    y_s = ys_all[order]
    x_s = xs_all[order]
    splits = np.flatnonzero(np.diff(r_s)) + 1
    starts = np.concatenate(([0], splits))
    ends = np.concatenate((splits, [len(r_s)]))

    for s, e in zip(starts, ends):
        reg_id = int(r_s[s])
        if only_regs is not None and reg_id not in only_regs:
            continue
        y0, y1 = int(y_s[s:e].min()), int(y_s[s:e].max())
        x0, x1 = int(x_s[s:e].min()), int(x_s[s:e].max())
        sh, sw = y1 - y0 + 1, x1 - x0 + 1

        sub_state = (treg[y0 : y1 + 1, x0 : x1 + 1] == reg_id) & is_land[y0 : y1 + 1, x0 : x1 + 1]
        sub_riv = riv_mask[y0 : y1 + 1, x0 : x1 + 1]
        sub_terr = terr[y0 : y1 + 1, x0 : x1 + 1]
        sub_out = np.zeros((sh, sw), dtype=np.int32)

        # Split state by rivers into river-bounded banks (keep u8 buffer alive for ctypes!)
        non_riv_u8 = np.ascontiguousarray(sub_state & (~sub_riv), dtype=np.uint8)
        lbl_cc = np.zeros((sh, sw), dtype=np.int32)
        nc = lib.label_cc(non_riv_u8.ctypes.data, lbl_cc.ctypes.data, sw, sh)
        if nc == 0:
            # Entire tiny state sits on river pixels
            pid = alloc_land_pid(majority_terrain(sub_terr[sub_state]))
            sub_out[sub_state] = pid
            pgrid[y0 : y1 + 1, x0 : x1 + 1][sub_state] = pid
            continue

        csz = np.bincount(lbl_cc.ravel())
        # Keep real banks (>= MIN_BANK_SLIVER_PX), or the largest bank if all are small
        major_banks = [cid for cid in range(1, nc + 1) if int(csz[cid]) >= MIN_BANK_SLIVER_PX]
        if not major_banks:
            major_banks = [int(np.argmax(csz[1:]) + 1)]

        # Partition EVERY river-bounded bank directly using biome-weighted Lloyd-Voronoi + PCA bisection.
        # Priority 1: compact vanilla shape & size (0 thin fingers, 0 diagonal sausages)
        # Priority 2: strict river separation (MIN_BANK_SLIVER_PX=20)
        # Priority 3: gentle biome affinity (0.76x distance snaps borders onto smooth forest/urban edges)
        for cid in major_banks:
            bmask = lbl_cc == cid
            area = int(csz[cid])
            by, bx = np.where(bmask)
            bw = int(bx.max() - bx.min() + 1)
            bh = int(by.max() - by.min() + 1)
            l1, l2, _ = _pca_extent(by, bx)

            tvals = sub_terr[bmask]
            n_urb = int(np.sum(tvals == 13))
            n_for = int(np.sum(tvals == 1))
            n_pln = area - n_urb - n_for
            a_target = (n_urb * A_URBAN + n_pln * A_PLAINS + n_for * A_FOREST) / max(1, area)
            k = max(1, int(round(area / a_target)))
            if bw > 38 or bh > 38 or l1 > 38:
                k = max(k, math.ceil(l1 / 32))

            best_local = None
            for _ in range(5):
                cand = lloyd_partition_component(bmask, k, lib, terr_sub=sub_terr, n_iters=8)
                ok, w_dim, w_area, w_ratio, m_fill = check_local_constraints(cand, max_dim=40, max_ratio=2.8, max_area=440)
                best_local = cand
                if ok or area < 140:
                    break
                if w_dim > 40 or w_area > 440 or w_ratio > 2.8 or m_fill < 0.38:
                    k += 1
                else:
                    break

            assert best_local is not None
            best_local = split_elongated_cells_local(best_local, bmask, lib, max_dim=38, max_ratio=2.6)
            for sub_cid in np.unique(best_local):
                if sub_cid <= 0:
                    continue
                cm = best_local == sub_cid
                tname = majority_terrain(sub_terr[cm])
                pid = alloc_land_pid(tname)
                sub_out[cm] = pid

        # Fill 1px river pixels and tiny (< MIN_BANK_SLIVER_PX) river-clipped corners inside this state
        for _ in range(max(sh, sw) + 10):
            uy, ux = np.where(sub_state & (sub_out == 0))
            if len(uy) == 0:
                break
            progressed = False
            for dy, dx in ((-1, 0), (0, -1), (1, 0), (0, 1)):
                ny, nx = uy + dy, ux + dx
                ok = (ny >= 0) & (ny < sh) & (nx >= 0) & (nx < sw)
                uy_o, ux_o, ny_o, nx_o = uy[ok], ux[ok], ny[ok], nx[ok]
                nb = sub_out[ny_o, nx_o]
                valid = nb > 0
                if np.any(valid):
                    sub_out[uy_o[valid], ux_o[valid]] = nb[valid]
                    progressed = True
                    break
            if not progressed:
                break

        pgrid[y0 : y1 + 1, x0 : x1 + 1][sub_state] = sub_out[sub_state]

    # Ensure zero unfilled land pixels in full-map mode
    if only_regs is None:
        while True:
            uy, ux = np.where(is_land & (pgrid == 0))
            if len(uy) == 0:
                break
            filled = False
            for dy, dx in ((-1, 0), (0, -1), (1, 0), (0, 1)):
                ny, nx = uy + dy, ux + dx
                ok = (ny >= 0) & (ny < h1) & (nx >= 0) & (nx < w1)
                uy_o, ux_o, ny_o, nx_o = uy[ok], ux[ok], ny[ok], nx[ok]
                nb = pgrid[ny_o, nx_o]
                valid = np.isin(nb, list(land_provs)) if len(uy_o) < 5000 else (nb > 0) & (~is_water[ny_o, nx_o])
                if np.any(valid):
                    pgrid[uy_o[valid], ux_o[valid]] = nb[valid]
                    filled = True
                    break
            if not filled:
                break

    new_def_rows = [row_by_pid[pid] for pid in sorted(row_by_pid)]
    return pgrid, new_def_rows, land_provs


def render_hls_preview(
    pgrid1x: np.ndarray,
    cmap2x: np.ndarray,
    reg1x: np.ndarray,
    hls_regs: set[int],
    riv_mask: np.ndarray,
    terr: np.ndarray,
    land_provs: set[int],
    out_path: Path,
) -> None:
    """Render a crisp 4x zoomed-in preview of Holoskiv (HLS) states, new vanilla-style provinces, biomes, and rivers."""
    h1, w1 = pgrid1x.shape
    hls_mask1x = np.isin(reg1x, list(hls_regs))
    ys, xs = np.where(hls_mask1x)
    pad = 18
    y0, y1 = max(0, int(ys.min()) - pad), min(h1, int(ys.max()) + pad + 1)
    x0, x1 = max(0, int(xs.min()) - pad), min(w1, int(xs.max()) + pad + 1)

    sub_p = pgrid1x[y0:y1, x0:x1]
    sub_r = reg1x[y0:y1, x0:x1]
    sub_t = terr[y0:y1, x0:x1]
    sub_riv = riv_mask[y0:y1, x0:x1]
    sub_hls = hls_mask1x[y0:y1, x0:x1]

    # Build base RGB at 1x showing soft biome tint inside HLS + muted gray outside HLS
    base1x = np.full((y1 - y0, x1 - x0, 3), (225, 224, 218), dtype=np.uint8)
    # Outside HLS: muted neutral
    base1x[sub_t == 1] = (206, 218, 200)
    base1x[sub_t == 13] = (218, 212, 206)
    base1x[sub_t == 14] = (140, 200, 245)
    base1x[sub_t == 15] = (195, 224, 248)

    # Inside HLS: distinct soft pastel color per state so states & provinces are both crystal-clear,
    # subtly tinted by biome (forest slightly greener, urban slightly warmer)
    rng = np.random.default_rng(123)
    state_colors: dict[int, tuple[int, int, int]] = {}
    for rid in sorted(hls_regs):
        # Soft cyan-teal-mint-pastel palette evoking HLS while differentiating adjacent states
        h_val = float(rng.uniform(0.0, 1.0))
        # Generate bright pastel RGB
        c = np.array([
            int(175 + 60 * math.sin(h_val * 6.283 + 0.0)),
            int(185 + 55 * math.sin(h_val * 6.283 + 2.094)),
            int(185 + 55 * math.sin(h_val * 6.283 + 4.188)),
        ], dtype=np.int32)
        state_colors[rid] = (int(c[0]), int(c[1]), int(c[2]))

    for rid, col in state_colors.items():
        sm = sub_r == rid
        base1x[sm] = col
        # Subtle biome tint inside each state
        urb = sm & (sub_t == 13)
        for_m = sm & (sub_t == 1)
        if np.any(urb):
            base1x[urb] = np.clip(np.array(col) * np.array([1.06, 0.96, 0.90]), 0, 255).astype(np.uint8)
        if np.any(for_m):
            base1x[for_m] = np.clip(np.array(col) * np.array([0.86, 1.02, 0.84]), 0, 255).astype(np.uint8)

    # Upscale 4x for ultra-crisp borders & rivers
    Z = 4
    canvas = np.repeat(np.repeat(base1x, Z, axis=0), Z, axis=1)
    sp = np.repeat(np.repeat(sub_p, Z, axis=0), Z, axis=1)
    sr = np.repeat(np.repeat(sub_r, Z, axis=0), Z, axis=1)
    shls = np.repeat(np.repeat(sub_hls, Z, axis=0), Z, axis=1)
    sriv = np.repeat(np.repeat(sub_riv, Z, axis=0), Z, axis=1)

    # 1. Province borders (1px dark grey inside HLS)
    prov_edge = np.zeros(sp.shape, dtype=bool)
    prov_edge[:, :-1] |= (sp[:, :-1] != sp[:, 1:]) & (shls[:, :-1] | shls[:, 1:])
    prov_edge[:-1, :] |= (sp[:-1, :] != sp[1:, :]) & (shls[:-1, :] | shls[1:, :])
    canvas[prov_edge] = (70, 70, 75)

    # 2. State borders (2px bold black)
    st_edge = np.zeros(sr.shape, dtype=bool)
    st_edge[:, :-1] |= (sr[:, :-1] != sr[:, 1:]) & (shls[:, :-1] | shls[:, 1:])
    st_edge[:-1, :] |= (sr[:-1, :] != sr[1:, :]) & (shls[:-1, :] | shls[1:, :])
    # Thicken state border by 1px
    st_thick = st_edge.copy()
    st_thick[:, 1:] |= st_edge[:, :-1]
    st_thick[1:, :] |= st_edge[:-1, :]
    canvas[st_thick] = (18, 18, 22)

    # 3. Overlay rivers in clean blue (2px wide at 4x scale, centered on river pixels)
    riv_center = np.zeros(sriv.shape, dtype=bool)
    riv_ys, riv_xs = np.where(sub_riv)
    for ry, rx in zip(riv_ys.tolist(), riv_xs.tolist()):
        riv_center[ry * Z + 1 : ry * Z + 3, rx * Z + 1 : rx * Z + 3] = True
    canvas[riv_center] = (25, 115, 225)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(canvas, mode="RGB").save(out_path)


def render_full_preview(
    pgrid1x: np.ndarray,
    cmap2x: np.ndarray,
    land_provs: set[int],
    out_path: Path,
) -> None:
    h1, w1 = pgrid1x.shape
    pgrid2x = np.repeat(np.repeat(pgrid1x, SCALE, axis=0), SCALE, axis=1)
    is_land2x = np.isin(pgrid2x, list(land_provs))
    canvas = cmap2x.copy()
    prov_edge = np.zeros((h1 * SCALE, w1 * SCALE), dtype=bool)
    prov_edge[:, :-1] |= (pgrid2x[:, :-1] != pgrid2x[:, 1:]) & (is_land2x[:, :-1] | is_land2x[:, 1:])
    prov_edge[:-1, :] |= (pgrid2x[:-1, :] != pgrid2x[1:, :]) & (is_land2x[:-1, :] | is_land2x[1:, :])
    canvas[prov_edge] = (65, 65, 65)
    orig_border = np.all(cmap2x <= 70, axis=-1)
    canvas[orig_border] = (15, 15, 15)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(canvas, mode="RGB").save(out_path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview-hls", action="store_true", help="Generate Holoskiv (HLS) preview only (fast)")
    parser.add_argument("--preview-only", action="store_true", help="Generate full map preview without modifying mod/")
    args = parser.parse_args()

    cmap = np.array(Image.open(CMAP_NEW_PATH).convert("RGB"))
    h2, w2, _ = cmap.shape
    is_border = np.all(cmap <= 70, axis=-1)
    is_water2x = (cmap[:, :, 0] > 195) & (cmap[:, :, 1] > 220) & (cmap[:, :, 2] > 245)
    mask = (~is_border & ~is_water2x).astype(np.uint8)

    lib = get_ccl_lib()
    labels = np.zeros((h2, w2), dtype=np.int32)
    lib.label_cc(mask.ctypes.data, labels.ctypes.data, w2, h2)

    # Load existing water (sea + lake) provinces from provinces.bmp + definition.csv
    water_def_rows: list[list[str]] = []
    water_rgb_to_pid: dict[tuple[int, int, int], int] = {}
    sea_provs: set[int] = set()
    with (MAP_DIR / "definition.csv").open("r", encoding="utf-8", errors="replace") as f:
        for row in csv.reader(f, delimiter=";"):
            if len(row) < 8 or not row[0].isdigit():
                continue
            pid = int(row[0])
            ptype = row[4].strip().lower()
            if pid == 0 or ptype in ("sea", "lake"):
                water_def_rows.append(row)
                water_rgb_to_pid[(int(row[1]), int(row[2]), int(row[3]))] = pid
                if ptype == "sea":
                    sea_provs.add(pid)

    prov_img = np.array(Image.open(MAP_DIR / "provinces.bmp").convert("RGB"))
    h1, w1, _ = prov_img.shape
    packed = (
        (prov_img[:, :, 0].astype(np.int32) << 16)
        | (prov_img[:, :, 1].astype(np.int32) << 8)
        | prov_img[:, :, 2].astype(np.int32)
    )
    lut_w = np.zeros(1 << 24, dtype=np.int32)
    for (r, g, b), pid in water_rgb_to_pid.items():
        lut_w[(r << 16) | (g << 8) | b] = pid
    water_pgrid = lut_w[packed]

    reg1x = downsample_labels_2x_to_1x(labels, is_water2x, h1, w1)
    rivers_arr = np.array(Image.open(MAP_DIR / "rivers.bmp"))
    riv_mask = rivers_arr <= 11
    terr = np.array(Image.open(MAP_DIR / "terrain.bmp"))

    if args.preview_hls:
        # Identify all state regions belonging to HLS (RGB (50, 217, 186) in countries_map_new.png)
        hls_regs: set[int] = set()
        for r in np.unique(reg1x):
            if r <= 0:
                continue
            pixels = cmap[labels == r]
            if len(pixels) == 0:
                continue
            p = (
                (pixels[:, 0].astype(np.int32) << 16)
                | (pixels[:, 1].astype(np.int32) << 8)
                | pixels[:, 2].astype(np.int32)
            )
            vals, cnts = np.unique(p, return_counts=True)
            for c_idx in np.argsort(-cnts):
                c = int(vals[c_idx])
                rgb = ((c >> 16) & 255, (c >> 8) & 255, c & 255)
                if rgb in IGNORE_COLORS:
                    continue
                rgb = COLOR_ALIASES.get(rgb, rgb)
                if rgb not in COLOR_TO_COUNTRY:
                    rgb = nearest_palette_color(rgb)
                if COLOR_TO_COUNTRY[rgb].tag == "HLS":
                    hls_regs.add(int(r))
                break

        pgrid1x, _, land_provs = generate_vanilla_provinces(
            reg1x, water_pgrid, water_def_rows, riv_mask, terr, lib, only_regs=hls_regs
        )
        stats = get_bbox_stats(pgrid1x, land_provs)
        areas = np.array([a for (_, _, _, _, _, _, a) in stats.values()])
        too_big = sum(1 for (_, _, _, _, w, h, _) in stats.values() if w > 40 or h > 40)
        bad_ratio = sum(1 for (_, _, _, _, w, h, _) in stats.values() if max(w / h, h / w) > 3.0)
        max_w = max(w for (_, _, _, _, w, _, _) in stats.values())
        max_h = max(h for (_, _, _, _, _, h, _) in stats.values())
        max_r = max(max(w / h, h / w) for (_, _, _, _, w, h, _) in stats.values())
        print(f"HLS preview ({len(hls_regs)} states): {len(stats)} provinces")
        print(f"  Area px -> min={areas.min()}, p10={np.percentile(areas, 10):.0f}, median={np.median(areas):.0f}, p90={np.percentile(areas, 90):.0f}, max={areas.max()}")
        print(f"  Tiny (<80px): {int(np.sum(areas < 80))}, Huge (>450px): {int(np.sum(areas > 450))}")
        print(f"  Violations -> >40px: {too_big} (max {max_w}x{max_h}), >3:1 ratio: {bad_ratio} (max {max_r:.2f}:1)")
        render_hls_preview(pgrid1x, cmap, reg1x, hls_regs, riv_mask, terr, land_provs, PREVIEW_HLS_PATH)
        print(f"Saved HLS preview to {PREVIEW_HLS_PATH}")
        return

    # Full map generation
    pgrid1x, new_def_rows, land_provs = generate_vanilla_provinces(
        reg1x, water_pgrid, water_def_rows, riv_mask, terr, lib, only_regs=None
    )

    stats = get_bbox_stats(pgrid1x, land_provs)
    areas = np.array([a for (_, _, _, _, _, _, a) in stats.values()])
    too_big = sum(1 for (_, _, _, _, w, h, _) in stats.values() if w > 40 or h > 40)
    bad_ratio = sum(1 for (_, _, _, _, w, h, _) in stats.values() if max(w / h, h / w) > 3.0)
    max_w = max(w for (_, _, _, _, w, _, _) in stats.values())
    max_h = max(h for (_, _, _, _, _, h, _) in stats.values())
    max_r = max(max(w / h, h / w) for (_, _, _, _, w, h, _) in stats.values())
    print(f"Total land provinces: {len(stats)}")
    print(f"  Area px -> min={areas.min()}, p10={np.percentile(areas, 10):.0f}, median={np.median(areas):.0f}, p90={np.percentile(areas, 90):.0f}, max={areas.max()}")
    print(f"  Violations -> >40px: {too_big} (max {max_w}x{max_h}), >3:1 ratio: {bad_ratio} (max {max_r:.2f}:1)")

    render_full_preview(pgrid1x, cmap, land_provs, PREVIEW_FULL_PATH)
    print(f"Saved preview to {PREVIEW_FULL_PATH}")
    if args.preview_only:
        return

    # Resolve identical center_x between adjacent land provinces (HOI4 1.20 SIGFPE guard)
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

    # Resolve all 4-way X-crossings
    cnts = np.bincount(pgrid1x.ravel(), minlength=max(int(r[0]) for r in new_def_rows) + 1)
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
            if vals[3] in land_provs and vals[2] in land_provs and cnts[vals[3]] > 5:
                pgrid1x[y + 1, x + 1] = vals[2]; cnts[vals[3]] -= 1; cnts[vals[2]] += 1
            elif vals[1] in land_provs and vals[0] in land_provs and cnts[vals[1]] > 5:
                pgrid1x[y, x + 1] = vals[0]; cnts[vals[1]] -= 1; cnts[vals[0]] += 1
            elif vals[2] in land_provs and vals[0] in land_provs and cnts[vals[2]] > 5:
                pgrid1x[y + 1, x] = vals[0]; cnts[vals[2]] -= 1; cnts[vals[0]] += 1

    # Prune 0-pixel land provinces and compact PIDs strictly 0..max_pid
    assert not np.any(pgrid1x == 0), f"Black (0,0,0) pixels present: {int(np.sum(pgrid1x == 0))}"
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
        high_pids = sorted((p for p in present if p > max_existing - len(missing_slots)), reverse=True)
        remap: dict[int, int] = {}
        for slot in missing_slots:
            while high_pids and high_pids[0] <= slot:
                high_pids.pop(0)
            if not high_pids:
                break
            src = high_pids.pop(0)
            remap[src] = slot
        for src, dst in remap.items():
            pgrid1x[pgrid1x == src] = dst
            row = row_by_pid.pop(src)
            row[0] = str(dst)
            row_by_pid[dst] = row
            if src in land_provs:
                land_provs.discard(src)
                land_provs.add(dst)

    # Recompute coastal flag
    coastal_set: set[int] = set()
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        src = pgrid1x[max(0, -dy) : h1 - max(0, dy), max(0, -dx) : w1 - max(0, dx)]
        nbr = pgrid1x[max(0, dy) : h1 - max(0, -dy), max(0, dx) : w1 - max(0, -dx)]
        mask_c = np.isin(src, list(land_provs)) & np.isin(nbr, list(sea_provs))
        coastal_set.update(int(p) for p in np.unique(src[mask_c]))

    max_pid = max(row_by_pid.keys())
    assert sorted(row_by_pid.keys()) == list(range(max_pid + 1)), "Non-contiguous PIDs!"
    lut = np.zeros((max_pid + 1, 3), dtype=np.uint8)
    final_rows: list[list[str]] = []
    for pid in range(max_pid + 1):
        row = row_by_pid[pid]
        if pid in land_provs:
            row[5] = "true" if pid in coastal_set else "false"
        final_rows.append(row)
        lut[pid] = (int(row[1]), int(row[2]), int(row[3]))

    # Snapshot old province centroids (x, y) BEFORE overwriting provinces.bmp so we can
    # remap Victory Points, supply_nodes.txt, railways.txt, and OOBs to exact geographic locations!
    old_defs = list(csv.reader((MAP_DIR / "definition.csv").open("r", encoding="utf-8"), delimiter=";"))
    old_lut = np.zeros(1 << 24, dtype=np.int32)
    for r in old_defs:
        if len(r) >= 4 and r[0].isdigit():
            old_lut[(int(r[1]) << 16) | (int(r[2]) << 8) | int(r[3])] = int(r[0])
    old_pgrid = old_lut[packed]
    old_ys, old_xs = np.nonzero(old_pgrid)
    old_ps = old_pgrid[old_ys, old_xs]
    old_ord = np.argsort(old_ps, kind="mergesort")
    old_ps, old_ys, old_xs = old_ps[old_ord], old_ys[old_ord], old_xs[old_ord]
    old_sp = np.flatnonzero(np.diff(old_ps)) + 1
    old_centroid: dict[int, tuple[int, int]] = {}
    for s_i, e_i in zip(np.concatenate(([0], old_sp)), np.concatenate((old_sp, [len(old_ps)]))):
        opid = int(old_ps[s_i])
        my = int(round(float(old_ys[s_i:e_i].mean())))
        mx = int(round(float(old_xs[s_i:e_i].mean())))
        if old_pgrid[my, mx] != opid:
            mid = (s_i + e_i) // 2
            my, mx = int(old_ys[mid]), int(old_xs[mid])
        old_centroid[opid] = (mx, my)

    def remap_old_pid(opid: int) -> int:
        if opid not in old_centroid:
            return opid
        mx, my = old_centroid[opid]
        npid = int(pgrid1x[my, mx])
        if npid in land_provs:
            return npid
        # Fallback: search 9x9 around (mx, my) for nearest land province
        for rad in range(1, 10):
            for dy in range(-rad, rad + 1):
                for dx in range(-rad, rad + 1):
                    ny, nx = my + dy, mx + dx
                    if 0 <= ny < h1 and 0 <= nx < w1 and int(pgrid1x[ny, nx]) in land_provs:
                        return int(pgrid1x[ny, nx])
        return opid

    # Remap supply_nodes.txt
    sn_path = MAP_DIR / "supply_nodes.txt"
    if sn_path.exists():
        sn_out = []
        for line in sn_path.read_text(encoding="utf-8").splitlines():
            toks = line.split()
            if len(toks) >= 2 and toks[1].isdigit():
                toks[1] = str(remap_old_pid(int(toks[1])))
                sn_out.append(" ".join(toks) + " ")
            elif line.strip():
                sn_out.append(line)
        sn_path.write_text("\n".join(sn_out) + "\n", encoding="utf-8")

    # Remap railways.txt (update_railways_connectivity inside apply_states will reconnect paths)
    rw_path = MAP_DIR / "railways.txt"
    if rw_path.exists():
        rw_out = []
        for line in rw_path.read_text(encoding="utf-8").splitlines():
            toks = line.split()
            if len(toks) >= 4 and toks[0].isdigit() and toks[1].isdigit():
                new_seq: list[int] = []
                for t in toks[2:]:
                    if t.isdigit():
                        npid = remap_old_pid(int(t))
                        if not new_seq or new_seq[-1] != npid:
                            new_seq.append(npid)
                if len(new_seq) >= 2:
                    rw_out.append(f"{toks[0]} {len(new_seq)} " + " ".join(str(p) for p in new_seq) + " ")
            elif line.strip():
                rw_out.append(line)
        rw_path.write_text("\n".join(rw_out) + "\n", encoding="utf-8")

    # Remap provinces = { ... } AND victory_points in existing states geographically
    # so apply_states matches every old state ID/name/capital to its EXACT geographic region!
    old_pid_to_sid: dict[int, int] = {}
    state_files_list = sorted(STATES_DIR.glob("*.txt"))
    for sf in state_files_list:
        txt = sf.read_text(encoding="utf-8", errors="replace")
        sid = int(re.search(r"\bid\s*=\s*(\d+)", txt).group(1))  # type: ignore[union-attr]
        pm = re.search(r"provinces\s*=\s*\{([^}]*)\}", txt, re.S)
        if pm:
            for t in pm.group(1).split():
                if t.isdigit():
                    old_pid_to_sid[int(t)] = sid

    max_old_pid = max(int(r[0]) for r in old_defs if r and r[0].isdigit())
    sid_lut = np.zeros(max_old_pid + 1, dtype=np.int32)
    for opid, osid in old_pid_to_sid.items():
        if opid <= max_old_pid:
            sid_lut[opid] = osid
    old_sid_grid = sid_lut[old_pgrid]

    # Map each NEW land province to its majority OLD state ID geographically
    new_sid_to_provs: dict[int, list[int]] = {}
    nys, nxs = np.where(np.isin(pgrid1x, list(land_provs)))
    nps = pgrid1x[nys, nxs]
    nos = old_sid_grid[nys, nxs]
    nord = np.argsort(nps, kind="mergesort")
    nps, nos = nps[nord], nos[nord]
    nsp = np.flatnonzero(np.diff(nps)) + 1
    for s_i, e_i in zip(np.concatenate(([0], nsp)), np.concatenate((nsp, [len(nps)]))):
        npid = int(nps[s_i])
        os_vals = nos[s_i:e_i]
        os_vals = os_vals[os_vals > 0]
        if len(os_vals) > 0:
            u, c = np.unique(os_vals, return_counts=True)
            best_osid = int(u[np.argmax(c)])
            new_sid_to_provs.setdefault(best_osid, []).append(npid)

    for sf in state_files_list:
        txt = sf.read_text(encoding="utf-8", errors="replace")
        sid = int(re.search(r"\bid\s*=\s*(\d+)", txt).group(1))  # type: ignore[union-attr]
        new_plist = sorted(new_sid_to_provs.get(sid, []))
        if new_plist:
            pstr = " ".join(str(p) for p in new_plist)
            txt = re.sub(
                r"(provinces\s*=\s*\{\s*)[^}]*(\s*\})",
                rf"\g<1>{pstr}\g<2>",
                txt,
                count=1,
                flags=re.S,
            )
        if "victory_points" in txt:
            txt = re.sub(
                r"(victory_points\s*=\s*\{\s*)(\d+)(\s+\d+\s*\})",
                lambda m: f"{m.group(1)}{remap_old_pid(int(m.group(2)))}{m.group(3)}",
                txt,
            )
        sf.write_text(txt, encoding="utf-8")

    # Remap OOB division locations geographically
    for uf in (MOD_DIR / "history" / "units").glob("*_1936.txt"):
        txt = uf.read_text(encoding="utf-8", errors="replace")
        new_txt = re.sub(
            r"(\blocation\s*=\s*)(\d+)",
            lambda m: f"{m.group(1)}{remap_old_pid(int(m.group(2)))}",
            txt,
        )
        if new_txt != txt:
            uf.write_text(new_txt, encoding="utf-8")

    # Remap VICTORY_POINTS_<pid> localisation keys
    for lf in (MOD_DIR / "localisation").rglob("*.yml"):
        ltxt = lf.read_text(encoding="utf-8-sig", errors="replace")
        if "VICTORY_POINTS_" in ltxt:
            new_ltxt = re.sub(
                r"(VICTORY_POINTS_)(\d+)(:\d+)",
                lambda m: f"{m.group(1)}{remap_old_pid(int(m.group(2)))}{m.group(3)}",
                ltxt,
            )
            if new_ltxt != ltxt:
                lf.write_text(new_ltxt, encoding="utf-8-sig")

    # Ensure railways.txt is strictly 4-adjacent on the new province grid
    apply_states.update_railways_connectivity(pgrid1x, land_provs)

    Image.fromarray(lut[pgrid1x], mode="RGB").save(MAP_DIR / "provinces.bmp")
    (MAP_DIR / "definition.csv").write_text(
        "\n".join(";".join(r) for r in final_rows), encoding="utf-8"
    )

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

    us_path = MAP_DIR / "unitstacks.txt"
    final_stats = get_bbox_stats(pgrid1x, land_provs)
    us_lines: list[str] = []
    for pid in sorted(land_provs):
        if pid in final_stats:
            y0, y1, x0, x1, _, _, _ = final_stats[pid]
            cx = 0.5 * (x0 + x1)
            cz = (h1 - 1) - 0.5 * (y0 + y1)
            us_lines.append(f"{pid};0;{cx:.2f};10.50;{cz:.2f};0.00;1.00")
    us_path.write_text("\n".join(us_lines) + "\n", encoding="utf-8")

    print(f"Applied vanilla-style provinces.bmp & definition.csv ({len(land_provs)} land provs, 0..{max_pid}).")
    apply_states.main(CMAP_NEW_PATH)

    # Final post-apply X-crossing cleanup (safe: only overwrites corners of provinces with >5 px)
    defs_post = list(csv.reader((MAP_DIR / "definition.csv").open("r", encoding="utf-8"), delimiter=";"))
    land_post = {int(r[0]) for r in defs_post if int(r[0]) > 0 and r[4] == "land"}
    lut_rgb_p = np.zeros((len(defs_post), 3), dtype=np.uint8)
    lut_pid_p = np.zeros(1 << 24, dtype=np.int32)
    for r in defs_post:
        pid = int(r[0])
        rgb = (int(r[1]), int(r[2]), int(r[3]))
        lut_rgb_p[pid] = rgb
        lut_pid_p[(rgb[0] << 16) | (rgb[1] << 8) | rgb[2]] = pid
    pimg_p = np.array(Image.open(MAP_DIR / "provinces.bmp").convert("RGB"))
    pg_p = lut_pid_p[
        (pimg_p[:, :, 0].astype(np.int32) << 16)
        | (pimg_p[:, :, 1].astype(np.int32) << 8)
        | pimg_p[:, :, 2].astype(np.int32)
    ]
    cnts_p = np.bincount(pg_p.ravel(), minlength=len(defs_post))
    fixed_xc = 0
    for _ in range(10):
        a, b, c, d = pg_p[:-1, :-1], pg_p[:-1, 1:], pg_p[1:, :-1], pg_p[1:, 1:]
        xc = (a != b) & (a != c) & (a != d) & (b != c) & (b != d) & (c != d)
        ys_x, xs_x = np.where(xc)
        if len(ys_x) == 0:
            break
        for y, x in zip(ys_x.tolist(), xs_x.tolist()):
            vals = [int(pg_p[y, x]), int(pg_p[y, x + 1]), int(pg_p[y + 1, x]), int(pg_p[y + 1, x + 1])]
            if len(set(vals)) < 4:
                continue
            if vals[3] in land_post and vals[2] in land_post and cnts_p[vals[3]] > 5:
                pg_p[y + 1, x + 1] = vals[2]; cnts_p[vals[3]] -= 1; cnts_p[vals[2]] += 1; fixed_xc += 1
            elif vals[1] in land_post and vals[0] in land_post and cnts_p[vals[1]] > 5:
                pg_p[y, x + 1] = vals[0]; cnts_p[vals[1]] -= 1; cnts_p[vals[0]] += 1; fixed_xc += 1
            elif vals[2] in land_post and vals[0] in land_post and cnts_p[vals[2]] > 5:
                pg_p[y + 1, x] = vals[0]; cnts_p[vals[2]] -= 1; cnts_p[vals[0]] += 1; fixed_xc += 1
    if fixed_xc > 0:
        Image.fromarray(lut_rgb_p[pg_p], mode="RGB").save(MAP_DIR / "provinces.bmp")
        print(f"Resolved {fixed_xc} post-apply X-crossings.")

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
        print(f"Added {len(added_locs)} state localisation entries.")


if __name__ == "__main__":
    main()
