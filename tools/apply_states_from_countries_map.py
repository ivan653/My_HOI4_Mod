#!/usr/bin/env python3
"""
Rebuild mod/history/states/ (and dependent map/event/unit references) directly
from the state borders and country colors in Історія і геймплей/countries_map.png.
"""

from __future__ import annotations

import csv
import ctypes
import re
import subprocess
from collections import Counter, deque
from pathlib import Path

import numpy as np
from PIL import Image

from apply_countries_map import (
    COLOR_ALIASES,
    COLOR_TO_COUNTRY,
    IGNORE_COLORS,
    MAP_DIR,
    MOD_DIR,
    ROOT,
    SCALE,
    STATES_DIR,
    nearest_palette_color,
)

CCL_C = """
#include <stdint.h>
#include <stdlib.h>

int label_cc(const uint8_t* mask, int32_t* labels, int w, int h) {
    int n = w * h;
    int* q = (int*)malloc(sizeof(int) * n);
    int cur_label = 0;
    for (int i = 0; i < n; i++) labels[i] = 0;
    for (int i = 0; i < n; i++) {
        if (!mask[i] || labels[i] != 0) continue;
        cur_label++;
        labels[i] = cur_label;
        int head = 0, tail = 0;
        q[tail++] = i;
        while (head < tail) {
            int p = q[head++];
            int y = p / w;
            int x = p % w;
            if (x > 0) { int np = p - 1; if (mask[np] && !labels[np]) { labels[np] = cur_label; q[tail++] = np; } }
            if (x + 1 < w) { int np = p + 1; if (mask[np] && !labels[np]) { labels[np] = cur_label; q[tail++] = np; } }
            if (y > 0) { int np = p - w; if (mask[np] && !labels[np]) { labels[np] = cur_label; q[tail++] = np; } }
            if (y + 1 < h) { int np = p + w; if (mask[np] && !labels[np]) { labels[np] = cur_label; q[tail++] = np; } }
        }
    }
    free(q);
    return cur_label;
}
"""


def get_ccl_lib() -> ctypes.CDLL:
    so_path = Path("/tmp/ccl.so")
    if not so_path.exists():
        c_path = Path("/tmp/ccl.c")
        c_path.write_text(CCL_C, encoding="utf-8")
        subprocess.run(["gcc", "-O3", "-shared", "-fPIC", str(c_path), "-o", str(so_path)], check=True)
    lib = ctypes.CDLL(str(so_path))
    lib.label_cc.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
    lib.label_cc.restype = ctypes.c_int
    return lib


def downsample_labels_2x_to_1x(labels: np.ndarray, is_water: np.ndarray, h1: int, w1: int) -> np.ndarray:
    """Fill thin border lines in 2x labels and downsample to 1x by 2x2 mode."""
    filled = labels.copy()
    non_water = ~is_water
    for _ in range(4):
        holes = (filled == 0) & non_water
        if not np.any(holes):
            break
        nb = np.zeros_like(filled)
        for src, dst in (
            (filled[:-1, :], nb[1:, :]),
            (filled[1:, :], nb[:-1, :]),
            (filled[:, :-1], nb[:, 1:]),
            (filled[:, 1:], nb[:, :-1]),
        ):
            m = (dst == 0) & (src > 0)
            dst[m] = src[m]
        filled[holes] = nb[holes]

    blk = filled.reshape(h1, 2, w1, 2).transpose(0, 2, 1, 3).reshape(h1, w1, 4)
    out = blk[:, :, 0].copy()
    same_all = (blk[:, :, 0] == blk[:, :, 1]) & (blk[:, :, 0] == blk[:, :, 2]) & (blk[:, :, 0] == blk[:, :, 3]) & (blk[:, :, 0] > 0)
    ys, xs = np.where(~same_all)
    for y, x in zip(ys.tolist(), xs.tolist()):
        vals = [int(v) for v in blk[y, x] if v > 0]
        if vals:
            out[y, x] = Counter(vals).most_common(1)[0][0]
        else:
            out[y, x] = 0
    return out


def fit_provinces_to_regions(
    pgrid1x: np.ndarray,
    reg1x: np.ndarray,
    land_provs: set[int],
    sea_provs: set[int],
    def_rows: list[list[str]],
    lib: ctypes.CDLL,
    min_split_px: int = 25,
) -> tuple[np.ndarray, list[list[str]], set[int], set[int], dict[int, int]]:
    """Split/adjust land provinces in pgrid1x so state borders match reg1x 1-to-1."""
    h1, w1 = pgrid1x.shape
    pgrid = pgrid1x.copy()
    is_land_px = np.isin(pgrid, list(land_provs))

    # Fill any land pixels where reg1x == 0 (e.g. near water edges) from nearest land reg1x > 0
    treg = reg1x.copy()
    treg[~is_land_px] = 0
    for _ in range(12):
        holes = is_land_px & (treg == 0)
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

    # Map existing definition rows and allocate unique RGBs
    row_by_pid: dict[int, list[str]] = {}
    used_rgbs: set[tuple[int, int, int]] = set()
    for row in def_rows:
        pid = int(row[0])
        row_by_pid[pid] = list(row)
        used_rgbs.add((int(row[1]), int(row[2]), int(row[3])))

    next_pid = max(row_by_pid.keys()) + 1

    def alloc_rgb() -> tuple[int, int, int]:
        for r in range(15, 245, 13):
            for g in range(15, 245, 19):
                for b in range(15, 245, 23):
                    if (r, g, b) not in used_rgbs:
                        used_rgbs.add((r, g, b))
                        return (r, g, b)
        raise RuntimeError("Out of RGB colors for new provinces")

    def add_new_prov(parent_pid: int) -> int:
        nonlocal next_pid
        npid = next_pid
        next_pid += 1
        r, g, b = alloc_rgb()
        prow = row_by_pid[parent_pid]
        row_by_pid[npid] = [str(npid), str(r), str(g), str(b), "land", "false", prow[6], prow[7]]
        land_provs.add(npid)
        split_parent[npid] = parent_pid
        return npid

    split_parent: dict[int, int] = {}
    prov_reg_assigned: dict[int, int] = {}

    # Find provinces that span multiple regions in treg
    ys_all, xs_all = np.where(is_land_px)
    p_all = pgrid[ys_all, xs_all]
    r_all = treg[ys_all, xs_all]
    order = np.argsort(p_all, kind="mergesort")
    p_s = p_all[order]
    r_s = r_all[order]
    y_s = ys_all[order]
    x_s = xs_all[order]

    # Precompute bounding boxes for fast slicing
    multi_pids: list[tuple[int, int, int, int, int]] = []
    idx, L = 0, len(p_s)
    while idx < L:
        pid = int(p_s[idx])
        end = idx + 1
        while end < L and p_s[end] == pid:
            end += 1
        regs = np.unique(r_s[idx:end])
        if len(regs) == 1:
            prov_reg_assigned[pid] = int(regs[0])
        else:
            y0, y1 = int(y_s[idx:end].min()), int(y_s[idx:end].max()) + 1
            x0, x1 = int(x_s[idx:end].min()), int(x_s[idx:end].max()) + 1
            multi_pids.append((pid, y0, y1, x0, x1))
        idx = end

    # Split multi-region provinces
    for pid, y0, y1, x0, x1 in multi_pids:
        sub_p = pgrid[y0:y1, x0:x1]
        sub_r = treg[y0:y1, x0:x1]
        pmask = sub_p == pid
        regs, rcnts = np.unique(sub_r[pmask], return_counts=True)
        # Collect all 4-CCs per region
        comps: list[tuple[int, int, np.ndarray]] = []
        sh, sw = sub_p.shape
        lbl = np.zeros((sh, sw), dtype=np.int32)
        for r in regs.tolist():
            m = (pmask & (sub_r == r)).astype(np.uint8)
            nc = lib.label_cc(m.ctypes.data, lbl.ctypes.data, sw, sh)
            csz = np.bincount(lbl.ravel())
            for cid in range(1, nc + 1):
                comps.append((int(csz[cid]), int(r), lbl == cid))
        comps.sort(key=lambda t: t[0], reverse=True)
        # Largest component keeps original pid
        _, main_r, _ = comps[0]
        prov_reg_assigned[pid] = main_r
        for sz, r, cmask in comps[1:]:
            if sz >= min_split_px:
                npid = add_new_prov(pid)
                prov_reg_assigned[npid] = r
                sub_p[cmask] = npid
            else:
                # Mark sliver as unassigned (0) to be absorbed into same-region neighbor
                sub_p[cmask] = 0

    # Absorb unassigned slivers (pgrid == 0 & is_land_px) into adjacent same-region provinces
    for _ in range(30):
        unassigned = is_land_px & (pgrid == 0)
        if not np.any(unassigned):
            break
        changed = False
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            uy, ux = np.where(is_land_px & (pgrid == 0))
            if len(uy) == 0:
                break
            ny, nx = uy + dy, ux + dx
            ok = (ny >= 0) & (ny < h1) & (nx >= 0) & (nx < w1)
            uy, ux, ny, nx = uy[ok], ux[ok], ny[ok], nx[ok]
            npid = pgrid[ny, nx]
            same_r = (npid > 0) & is_land_px[ny, nx] & (treg[ny, nx] == treg[uy, ux])
            if np.any(same_r):
                pgrid[uy[same_r], ux[same_r]] = npid[same_r]
                changed = True
        if not changed:
            break

    # Any remaining unassigned land pixels (isolated tiny region with no same-region neighbor)
    rem = (is_land_px & (pgrid == 0)).astype(np.uint8)
    if np.any(rem):
        rlbl = np.zeros((h1, w1), dtype=np.int32)
        nrem = lib.label_cc(rem.ctypes.data, rlbl.ctypes.data, w1, h1)
        rsz = np.bincount(rlbl.ravel())
        for cid in range(1, nrem + 1):
            cm = rlbl == cid
            ys_c, xs_c = np.where(cm)
            # Find any adjacent land province as fallback parent/absorber
            nb_pids: list[int] = []
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                ny, nx = ys_c + dy, xs_c + dx
                ok = (ny >= 0) & (ny < h1) & (nx >= 0) & (nx < w1)
                for v in pgrid[ny[ok], nx[ok]].tolist():
                    if v in land_provs:
                        nb_pids.append(v)
            fallback = Counter(nb_pids).most_common(1)[0][0]
            if int(rsz[cid]) >= 8:
                npid = add_new_prov(fallback)
                prov_reg_assigned[npid] = int(treg[ys_c[0], xs_c[0]])
                pgrid[cm] = npid
            else:
                pgrid[cm] = fallback

    # Resolve identical center_x between adjacent land provinces (x0 + (x1 - x0 + 1) // 2)
    for _ in range(25):
        adj_pairs: set[tuple[int, int]] = set()
        dv = pgrid[:-1, :] != pgrid[1:, :]
        for a, b in zip(pgrid[:-1, :][dv].tolist(), pgrid[1:, :][dv].tolist()):
            if a in land_provs and b in land_provs:
                adj_pairs.add((min(a, b), max(a, b)))
        dh = pgrid[:, :-1] != pgrid[:, 1:]
        for a, b in zip(pgrid[:, :-1][dh].tolist(), pgrid[:, 1:][dh].tolist()):
            if a in land_provs and b in land_provs:
                adj_pairs.add((min(a, b), max(a, b)))

        bbox: dict[int, tuple[int, int, int, int, int]] = {}
        ys_l, xs_l = np.where(np.isin(pgrid, list(land_provs)))
        pl_arr = pgrid[ys_l, xs_l]
        ord_l = np.argsort(pl_arr, kind="mergesort")
        pl_s, ys_s, xs_s = pl_arr[ord_l], ys_l[ord_l], xs_l[ord_l]
        i, LL = 0, len(pl_s)
        while i < LL:
            pid = int(pl_s[i])
            j = i + 1
            while j < LL and pl_s[j] == pid:
                j += 1
            x0, x1 = int(xs_s[i:j].min()), int(xs_s[i:j].max())
            y0, y1 = int(ys_s[i:j].min()), int(ys_s[i:j].max())
            bbox[pid] = (x0, y0, x1, y1, x0 + (x1 - x0 + 1) // 2)
            i = j

        dups = {b for a, b in adj_pairs if a in bbox and b in bbox and bbox[a][4] == bbox[b][4]}
        if not dups:
            break
        for pid in sorted(dups):
            x0, y0, x1, y1, _ = bbox[pid]
            nudged = False
            ys_edge = np.nonzero(pgrid[y0 : y1 + 1, x1] == pid)[0] + y0
            if len(ys_edge) > 0 and x1 + 2 < w1:
                ymid = int(ys_edge[len(ys_edge) // 2])
                if pgrid[ymid, x1 + 1] in land_provs and pgrid[ymid, x1 + 2] in land_provs:
                    pgrid[ymid, x1 + 1] = pid
                    pgrid[ymid, x1 + 2] = pid
                    nudged = True
            if not nudged:
                ys_edge = np.nonzero(pgrid[y0 : y1 + 1, x0] == pid)[0] + y0
                if len(ys_edge) > 0 and x0 - 2 >= 0:
                    ymid = int(ys_edge[len(ys_edge) // 2])
                    if pgrid[ymid, x0 - 1] in land_provs and pgrid[ymid, x0 - 2] in land_provs:
                        pgrid[ymid, x0 - 1] = pid
                        pgrid[ymid, x0 - 2] = pid

    # Ensure every land province is a single 4-connected component (after nudges)
    for pid in sorted(list(land_provs)):
        ys_p, xs_p = np.where(pgrid == pid)
        if len(ys_p) == 0:
            continue
        y0, y1 = int(ys_p.min()), int(ys_p.max()) + 1
        x0, x1 = int(xs_p.min()), int(xs_p.max()) + 1
        sub_p = pgrid[y0:y1, x0:x1]
        pm = (sub_p == pid).astype(np.uint8)
        sh, sw = pm.shape
        lbl = np.zeros((sh, sw), dtype=np.int32)
        nc = lib.label_cc(pm.ctypes.data, lbl.ctypes.data, sw, sh)
        if nc > 1:
            csz = np.bincount(lbl.ravel())
            csz[0] = 0
            main_c = int(np.argmax(csz))
            for cid in range(1, nc + 1):
                if cid == main_c:
                    continue
                cm = lbl == cid
                if int(csz[cid]) >= min_split_px:
                    npid = add_new_prov(pid)
                    sub_p[cm] = npid
                else:
                    cy, cx = np.where(cm)
                    nb_same: list[int] = []
                    nb_any: list[int] = []
                    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        ny, nx = y0 + cy + dy, x0 + cx + dx
                        ok = (ny >= 0) & (ny < h1) & (nx >= 0) & (nx < w1)
                        for ay, ax, yy, xx in zip(ny[ok], nx[ok], y0 + cy[ok], x0 + cx[ok]):
                            v = int(pgrid[ay, ax])
                            if v != pid and v in land_provs:
                                nb_any.append(v)
                                if treg[ay, ax] == treg[yy, xx]:
                                    nb_same.append(v)
                    target = Counter(nb_same or nb_any).most_common(1)[0][0]
                    sub_p[cm] = target

    # Resolve 4-way X-crossings
    for y in range(h1 - 1):
        row0 = pgrid[y]
        row1 = pgrid[y + 1]
        a, b = row0[:-1], row0[1:]
        c, d = row1[:-1], row1[1:]
        xs_x = np.where((a == d) & (b == c) & (a != b))[0]
        for x in xs_x.tolist():
            va, vb = int(pgrid[y, x]), int(pgrid[y, x + 1])
            if va in land_provs and vb in land_provs:
                pgrid[y, x + 1] = va

    # Recompute coastal_land_provs and update definition rows
    coastal_land_provs: set[int] = set()
    is_sea = np.isin(pgrid, list(sea_provs))
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        sy, sx = np.where(is_sea)
        ny, nx = sy + dy, sx + dx
        ok = (ny >= 0) & (ny < h1) & (nx >= 0) & (nx < w1)
        for v in np.unique(pgrid[ny[ok], nx[ok]]).tolist():
            if v in land_provs:
                coastal_land_provs.add(v)

    new_def_rows: list[list[str]] = []
    for pid in sorted(row_by_pid.keys()):
        row = row_by_pid[pid]
        if pid in land_provs:
            row[5] = "true" if pid in coastal_land_provs else "false"
        new_def_rows.append(row)

    return pgrid, new_def_rows, land_provs, coastal_land_provs, split_parent


def update_railways_connectivity(pgrid1x: np.ndarray, land_provs: set[int]) -> None:
    """Ensure every consecutive pair in railways.txt is 4-adjacent after province splits."""
    rail_path = MAP_DIR / "railways.txt"
    if not rail_path.exists():
        return
    adj: dict[int, set[int]] = {}
    dv = pgrid1x[:-1, :] != pgrid1x[1:, :]
    for a, b in zip(pgrid1x[:-1, :][dv].tolist(), pgrid1x[1:, :][dv].tolist()):
        if a in land_provs and b in land_provs:
            adj.setdefault(a, set()).add(b)
            adj.setdefault(b, set()).add(a)
    dh = pgrid1x[:, :-1] != pgrid1x[:, 1:]
    for a, b in zip(pgrid1x[:, :-1][dh].tolist(), pgrid1x[:, 1:][dh].tolist()):
        if a in land_provs and b in land_provs:
            adj.setdefault(a, set()).add(b)
            adj.setdefault(b, set()).add(a)

    def shortest_path(src: int, dst: int) -> list[int]:
        q = deque([(src, [src])])
        seen = {src}
        while q:
            u, path = q.popleft()
            if u == dst:
                return path
            for v in adj.get(u, ()):
                if v not in seen:
                    seen.add(v)
                    q.append((v, path + [v]))
        return [src, dst]

    new_lines: list[str] = []
    for line in rail_path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) < 4:
            if line.strip():
                new_lines.append(line)
            continue
        lvl = parts[0]
        provs = [int(x) for x in parts[2:]]
        fixed: list[int] = [provs[0]]
        for nxt in provs[1:]:
            cur = fixed[-1]
            if nxt == cur:
                continue
            if nxt in adj.get(cur, ()):
                fixed.append(nxt)
            else:
                fixed.extend(shortest_path(cur, nxt)[1:])
        new_lines.append(f"{lvl} {len(fixed)} " + " ".join(str(p) for p in fixed) + " ")
    rail_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def update_oob_locations(prov_owner: dict[int, str], pgrid1x: np.ndarray) -> None:
    """Move any division spawn whose province changed owner to the nearest province of its owner."""
    oob_dir = MOD_DIR / "history" / "units"
    if not oob_dir.exists():
        return
    centroids: dict[int, tuple[float, float]] = {}
    for uf in oob_dir.glob("*_1936.txt"):
        tag = uf.stem.split("_")[0]
        txt = uf.read_text(encoding="utf-8", errors="replace")
        owned_provs = [p for p, o in prov_owner.items() if o == tag]
        if not owned_provs:
            continue

        def get_c(pid: int) -> tuple[float, float]:
            if pid not in centroids:
                ys, xs = np.where(pgrid1x == pid)
                centroids[pid] = (float(xs.mean()), float(ys.mean())) if len(xs) else (0.0, 0.0)
            return centroids[pid]

        def repl_loc(m: re.Match[str]) -> str:
            loc = int(m.group(2))
            if prov_owner.get(loc) == tag:
                return m.group(0)
            lx, ly = get_c(loc)
            best = min(owned_provs, key=lambda p: (get_c(p)[0] - lx) ** 2 + (get_c(p)[1] - ly) ** 2)
            return f"{m.group(1)}{best}"

        new_txt = re.sub(r"(\blocation\s*=\s*)(\d+)", repl_loc, txt)
        if new_txt != txt:
            uf.write_text(new_txt, encoding="utf-8")


def main(map_path: Path | None = None) -> None:
    if map_path is None:
        map_path = ROOT / "Історія і геймплей" / "countries_map.png"
    cmap = np.array(Image.open(map_path).convert("RGB"))
    h2, w2, _ = cmap.shape

    is_border = np.all(cmap < 40, axis=-1)
    is_water = np.all(cmap == (212, 235, 255), axis=-1)
    land = (~(is_border | is_water)).astype(np.uint8)

    lib = get_ccl_lib()
    labels = np.zeros((h2, w2), dtype=np.int32)
    lib.label_cc(land.ctypes.data, labels.ctypes.data, w2, h2)
    sizes = np.bincount(labels.ravel())
    valid_reg = sizes >= 50
    valid_reg[0] = False
    labels[~valid_reg[labels]] = 0

    # Load definition.csv and provinces.bmp
    def_rows: list[list[str]] = []
    rgb_to_prov: dict[tuple[int, int, int], int] = {}
    land_provs: set[int] = set()
    sea_provs: set[int] = set()
    coastal_land_provs: set[int] = set()
    with (MAP_DIR / "definition.csv").open("r", encoding="utf-8", errors="replace") as f:
        for row in csv.reader(f, delimiter=";"):
            if len(row) < 8:
                continue
            def_rows.append(row)
            pid = int(row[0])
            ptype = row[4].strip().lower()
            is_coastal = row[5].strip().lower() == "true"
            rgb_to_prov[(int(row[1]), int(row[2]), int(row[3]))] = pid
            if ptype == "land" and pid > 0:
                land_provs.add(pid)
                if is_coastal:
                    coastal_land_provs.add(pid)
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

    # Fit provinces in provinces.bmp to state borders in countries_map.png
    reg1x = downsample_labels_2x_to_1x(labels, is_water, h1, w1)
    pgrid1x, new_def_rows, land_provs, coastal_land_provs, split_parent = fit_provinces_to_regions(
        pgrid1x_orig, reg1x, land_provs, sea_provs, def_rows, lib
    )
    if split_parent or not np.array_equal(pgrid1x, pgrid1x_orig):
        max_pid = max(int(r[0]) for r in new_def_rows)
        lut = np.zeros((max_pid + 1, 3), dtype=np.uint8)
        for r in new_def_rows:
            lut[int(r[0])] = (int(r[1]), int(r[2]), int(r[3]))
        Image.fromarray(lut[pgrid1x], mode="RGB").save(MAP_DIR / "provinces.bmp")
        (MAP_DIR / "definition.csv").write_text(
            "\n".join(";".join(r) for r in new_def_rows) + "\n", encoding="utf-8"
        )
        if split_parent:
            new_pids_sorted = sorted(split_parent.keys())
            sr_path = MAP_DIR / "strategicregions" / "1-Prykarpattia.txt"
            sr_txt = sr_path.read_text(encoding="utf-8")
            extra_str = " ".join(str(p) for p in new_pids_sorted)
            sr_txt = re.sub(r"(provinces=\{\s*\n\t+[^\n]+?)(\s*\n\t\})", rf"\1 {extra_str}\2", sr_txt, count=1)
            sr_path.write_text(sr_txt, encoding="utf-8")

            us_path = MAP_DIR / "unitstacks.txt"
            if us_path.exists():
                us_lines = us_path.read_text(encoding="utf-8").splitlines()
                for npid in new_pids_sorted:
                    ys_u, xs_u = np.where(pgrid1x == npid)
                    cx = float(xs_u.mean())
                    cz = float((h1 - 1) - ys_u.mean())
                    us_lines.append(f"{npid};0;{cx:.2f};10.50;{cz:.2f};0.00;1.00")
                us_path.write_text("\n".join(us_lines) + "\n", encoding="utf-8")

        update_railways_connectivity(pgrid1x, land_provs)
        print(f"Fitted provinces to state borders: added {len(split_parent)} split provinces (total land: {len(land_provs)}).")

    pgrid2x = np.repeat(np.repeat(pgrid1x, SCALE, axis=0), SCALE, axis=1)

    # Map each land province to majority region
    mask = (pgrid2x > 0) & (labels > 0)
    p_vals = pgrid2x[mask]
    r_vals = labels[mask]
    order = np.lexsort((r_vals, p_vals))
    p_s = p_vals[order]
    r_s = r_vals[order]
    prov_to_reg: dict[int, int] = {}
    idx, L = 0, len(p_s)
    while idx < L:
        pid = int(p_s[idx])
        end = idx + 1
        while end < L and p_s[end] == pid:
            end += 1
        if pid in land_provs:
            regs, cnts = np.unique(r_s[idx:end], return_counts=True)
            prov_to_reg[pid] = int(regs[np.argmax(cnts)])
        idx = end

    missing = sorted(land_provs - set(prov_to_reg.keys()))
    if missing:
        raise RuntimeError(f"Unassigned land provinces: {missing}")

    reg_to_provs: dict[int, list[int]] = {}
    for p in sorted(prov_to_reg):
        reg_to_provs.setdefault(prov_to_reg[p], []).append(p)

    # Determine region owner from majority color in countries_map.png
    reg_owner: dict[int, str] = {}
    for r in sorted(reg_to_provs):
        pixels = cmap[labels == r]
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
            reg_owner[r] = COLOR_TO_COUNTRY[rgb].tag
            break
        if r not in reg_owner:
            reg_owner[r] = "OKC"

    # Load existing states, VPs, capitals, and uprising-referenced states
    old_states: dict[int, dict] = {}
    prov_to_old: dict[int, int] = {}
    vp_by_prov: dict[int, tuple[int, str]] = {}
    for sf in sorted(STATES_DIR.glob("*.txt")):
        txt = sf.read_text(encoding="utf-8", errors="replace")
        sid = int(re.search(r"\bid\s*=\s*(\d+)", txt).group(1))  # type: ignore[union-attr]
        cat_m = re.search(r"state_category\s*=\s*(\S+)", txt)
        mp_m = re.search(r"manpower\s*=\s*(\d+)", txt)
        infra_m = re.search(r"infrastructure\s*=\s*(\d+)", txt)
        arms_m = re.search(r"arms_factory\s*=\s*(\d+)", txt)
        ind_m = re.search(r"industrial_complex\s*=\s*(\d+)", txt)
        sup_m = re.search(r"local_supplies\s*=\s*([0-9.]+)", txt)
        provs = [
            int(t)
            for t in re.search(r"provinces\s*=\s*\{([^}]*)\}", txt, re.S).group(1).split()  # type: ignore[union-attr]
            if t.isdigit()
        ]
        for vp_m in re.finditer(r"victory_points\s*=\s*\{\s*(\d+)\s+(\d+)\s*\}([^\n]*)", txt):
            vp_by_prov[int(vp_m.group(1))] = (int(vp_m.group(2)), vp_m.group(3).rstrip())

        stem_name = sf.stem.split("-", 1)[1] if "-" in sf.stem else sf.stem
        old_states[sid] = {
            "id": sid,
            "stem_name": stem_name,
            "cat": cat_m.group(1) if cat_m else "rural",
            "manpower": int(mp_m.group(1)) if mp_m else 18000,
            "infra": int(infra_m.group(1)) if infra_m else 2,
            "arms": int(arms_m.group(1)) if arms_m else 0,
            "ind": int(ind_m.group(1)) if ind_m else 0,
            "supplies": sup_m.group(1) if sup_m else "0.0",
            "provs": provs,
            "has_vp": "victory_points" in txt,
        }
        for p in provs:
            prov_to_old[p] = sid

    cap_sids: set[int] = set()
    for cf in (MOD_DIR / "history" / "countries").glob("*.txt"):
        m = re.search(r"\bcapital\s*=\s*(\d+)", cf.read_text(encoding="utf-8", errors="replace"))
        if m:
            cap_sids.add(int(m.group(1)))

    uprising_path = MOD_DIR / "events" / "HLS_uprisings.txt"
    uprising_sids: set[int] = set()
    if uprising_path.exists():
        utxt = uprising_path.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r"(?:owns_state\s*=\s*|^\t+)(\d+)\s*=", utxt, re.M):
            uprising_sids.add(int(m.group(1)))

    total_new = len(reg_to_provs)

    # Match regions 1-to-1 to old states
    pairs = []
    for r, plist in reg_to_provs.items():
        ov: Counter[int] = Counter()
        for p in plist:
            osid = prov_to_old.get(p)
            if osid:
                ov[osid] += 1
        for osid, cnt in ov.items():
            prio = (
                1 if osid in cap_sids else 0,
                1 if osid in uprising_sids else 0,
                1 if old_states[osid]["has_vp"] else 0,
                cnt,
                1 if osid <= total_new else 0,
            )
            pairs.append((prio, r, osid))

    pairs.sort(reverse=True)
    reg_to_old: dict[int, int] = {}
    used_old: set[int] = set()
    for _, r, osid in pairs:
        if r not in reg_to_old and osid not in used_old:
            reg_to_old[r] = osid
            used_old.add(osid)

    # Assign contiguous IDs 1..total_new
    reg_to_new_id: dict[int, int] = {}
    used_new_ids: set[int] = set()
    for r, osid in reg_to_old.items():
        if osid <= total_new:
            reg_to_new_id[r] = osid
            used_new_ids.add(osid)

    free_ids = sorted(set(range(1, total_new + 1)) - used_new_ids)
    remaining_regs = sorted(r for r in reg_to_provs if r not in reg_to_new_id)
    assert len(free_ids) == len(remaining_regs)
    for r, nid in zip(remaining_regs, free_ids):
        reg_to_new_id[r] = nid

    # Build old_sid -> new_sid mapping (for merged-away old states, pick region with max overlap)
    old_to_new: dict[int, int] = {}
    for r, osid in reg_to_old.items():
        old_to_new[osid] = reg_to_new_id[r]
    for osid, ometa in old_states.items():
        if osid not in old_to_new:
            reg_votes = Counter(prov_to_reg[p] for p in ometa["provs"] if p in prov_to_reg)
            best_r = reg_votes.most_common(1)[0][0]
            old_to_new[osid] = reg_to_new_id[best_r]

    # Clear old state files and write new 1..total_new state files
    for sf in STATES_DIR.glob("*.txt"):
        sf.unlink()

    used_stems: Counter[str] = Counter()
    new_state_mean_x: dict[int, float] = {}
    for r in sorted(reg_to_provs, key=lambda x: reg_to_new_id[x]):
        nid = reg_to_new_id[r]
        plist = reg_to_provs[r]
        tag = reg_owner[r]

        if r in reg_to_old:
            base = old_states[reg_to_old[r]]
            stem_base = base["stem_name"]
            cat = base["cat"]
            mp = base["manpower"]
            infra = base["infra"]
            arms = base["arms"]
            ind = base["ind"]
            supplies = base["supplies"]
        else:
            ov = Counter(prov_to_old[p] for p in plist if p in prov_to_old)
            if ov:
                parent_sid = ov.most_common(1)[0][0]
            else:
                parent_sid = next(iter(old_states))
            base = old_states[parent_sid]
            stem_base = f"{base['stem_name']}_Split"
            cat = "rural"
            mp = max(6000, int(base["manpower"] * len(plist) / max(1, len(base["provs"]))))
            infra = min(2, base["infra"])
            arms = 0
            ind = 0
            supplies = base["supplies"]

        used_stems[stem_base] += 1
        stem_final = stem_base if used_stems[stem_base] == 1 else f"{stem_base}_{used_stems[stem_base]}"

        vp_lines = []
        for p in plist:
            if p in vp_by_prov:
                val, comment = vp_by_prov[p]
                vp_lines.append(f"\t\tvictory_points = {{ {p} {val} }}{comment}")

        vp_block = ("\n" + "\n".join(vp_lines)) if vp_lines else ""
        prov_str = " ".join(str(p) for p in plist)
        content = (
            "state = {\n"
            f"\tid = {nid}\n"
            f'\tname = "STATE_{nid}"\n'
            f"\tstate_category = {cat}\n"
            f"\tmanpower = {mp}\n"
            "\thistory = {\n"
            f"\t\towner = {tag}\n"
            f"\t\tadd_core_of = {tag}\n"
            "\t\tbuildings = {\n"
            f"\t\t\tinfrastructure = {infra}\n"
            f"\t\t\tarms_factory = {arms}\n"
            f"\t\t\tindustrial_complex = {ind}\n"
            "\t\t}"
            f"{vp_block}\n"
            "\t}\n"
            "\tprovinces = {\n"
            f"\t\t{prov_str}\n"
            "\t}\n"
            f"\tlocal_supplies = {supplies}\n"
            "}\n"
        )
        (STATES_DIR / f"{nid}-{stem_final}.txt").write_text(content, encoding="utf-8")

        _, xs = np.where(labels == r)
        new_state_mean_x[nid] = float(xs.mean()) / SCALE if len(xs) else 1024.0

    # Update supplyareas
    west_ids = sorted(sid for sid in range(1, total_new + 1) if new_state_mean_x[sid] < 1024.0)
    east_ids = sorted(sid for sid in range(1, total_new + 1) if new_state_mean_x[sid] >= 1024.0)
    (MAP_DIR / "supplyareas" / "1-West Prykarpattia.txt").write_text(
        "supply_area={\n\tid=1\n\tname=\"SUPPLYAREA_1\"\n\tvalue=20\n\tstates={\n\t\t"
        + " ".join(str(s) for s in west_ids)
        + "\n\t}\n}\n",
        encoding="utf-8",
    )
    (MAP_DIR / "supplyareas" / "2-East Prykarpattia.txt").write_text(
        "supply_area={\n\tid=2\n\tname=\"SUPPLYAREA_2\"\n\tvalue=20\n\tstates={\n\t\t"
        + " ".join(str(s) for s in east_ids)
        + "\n\t}\n}\n",
        encoding="utf-8",
    )

    # Regenerate buildings.txt for all 1..total_new states and all coastal land provinces
    bldg_path = MAP_DIR / "buildings.txt"
    prov_to_new_sid = {
        p: reg_to_new_id[r]
        for r, plist in reg_to_provs.items()
        for p in plist
    }
    interior_px: dict[int, tuple[float, float]] = {}
    for nid_r in sorted(reg_to_provs, key=lambda x: reg_to_new_id[x]):
        nid = reg_to_new_id[nid_r]
        plist = reg_to_provs[nid_r]
        mask_state = np.isin(pgrid1x, plist)
        ys, xs = np.where(mask_state)
        mx, my = int(round(float(xs.mean()))), int(round(float(ys.mean())))
        if not (0 <= mx < w1 and 0 <= my < h1 and mask_state[my, mx]):
            mid = len(xs) // 2
            mx, my = int(xs[mid]), int(ys[mid])
        interior_px[nid] = (float(mx), float((h1 - 1) - my))

    new_bldg_lines: list[str] = []
    for nid in range(1, total_new + 1):
        bx, bz = interior_px[nid]
        for btype in ("industrial_complex", "arms_factory", "air_base", "rocket_site_spawn"):
            new_bldg_lines.append(f"{nid};{btype};{bx:.2f};10.50;{bz:.2f};0.00;0")

    found_port: dict[int, tuple[int, int, int]] = {}
    for y in range(1, h1 - 1):
        for x in range(1, w1 - 1):
            pid = int(pgrid1x[y, x])
            if pid in coastal_land_provs and pid not in found_port:
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    npid = int(pgrid1x[ny, nx])
                    if npid in sea_provs:
                        found_port[pid] = (x, (h1 - 1) - y, npid)
                        break
    for pid in sorted(found_port):
        px_x, pz, sea_pid = found_port[pid]
        sid = prov_to_new_sid[pid]
        new_bldg_lines.append(f"{sid};naval_base_spawn;{px_x:.2f};9.50;{pz:.2f};0.00;{sea_pid}")
    bldg_path.write_text("\n".join(new_bldg_lines), encoding="utf-8")

    # Update HLS_uprisings.txt if any referenced state ID changed
    if uprising_path.exists():
        utxt = uprising_path.read_text(encoding="utf-8", errors="replace")
        # Replace state IDs in owns_state = X and X = {
        def repl_owns(m: re.Match[str]) -> str:
            return f"{m.group(1)}{old_to_new.get(int(m.group(2)), int(m.group(2)))}"
        def repl_block(m: re.Match[str]) -> str:
            return f"{m.group(1)}{old_to_new.get(int(m.group(2)), int(m.group(2)))}{m.group(3)}"
        utxt = re.sub(r"(owns_state\s*=\s*)(\d+)", repl_owns, utxt)
        utxt = re.sub(r"(\s)(\d+)(\s*=\s*\{\s*add_core_of)", repl_block, utxt)
        # Deduplicate consecutive identical transfer lines
        dedup_lines = []
        seen_lines = set()
        for line in utxt.splitlines():
            if "transfer_state_to" in line:
                if line in seen_lines:
                    continue
                seen_lines.add(line)
            dedup_lines.append(line)
        uprising_path.write_text("\n".join(dedup_lines) + "\n", encoding="utf-8")

    # Update country capitals if any changed
    for cf in (MOD_DIR / "history" / "countries").glob("*.txt"):
        txt = cf.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"(\bcapital\s*=\s*)(\d+)", txt)
        if m:
            osid = int(m.group(2))
            nsid = old_to_new.get(osid, osid)
            if nsid != osid:
                txt = re.sub(r"(\bcapital\s*=\s*)\d+", rf"\g<1>{nsid}", txt, count=1)
                cf.write_text(txt, encoding="utf-8")

    prov_owner_new = {
        p: reg_owner[r]
        for r, plist in reg_to_provs.items()
        for p in plist
    }
    update_oob_locations(prov_owner_new, pgrid1x)

    print(f"Rebuilt {total_new} states from countries_map.png (covering {len(prov_to_reg)} land provinces).")

    import apply_real_population
    apply_real_population.main()


if __name__ == "__main__":
    main()
