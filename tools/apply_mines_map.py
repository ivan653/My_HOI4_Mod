#!/usr/bin/env python3
"""
Carve the 12 drawn mine provinces from Історія і геймплей/countries_mines_map.png
into mod/map/provinces.bmp, definition.csv, strategicregions, and unitstacks.txt,
then rebuild mod/history/states/, map/buildings.txt, map/supplyareas/, and
mine localisation.
"""

from __future__ import annotations

import csv
import random
import re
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
from apply_states_from_countries_map import get_ccl_lib

MINE_MARKER_RGB = (207, 123, 6)

MINES_POOL: list[tuple[int, str, int]] = [
    (1, "coal", 43),
    (2, "steel", 28),
    (3, "oil", 34),
    (4, "aluminium", 49),
    (5, "tungsten", 22),
    (6, "steel", 46),
    (7, "chromium", 31),
    (8, "coal", 25),
    (9, "aluminium", 39),
    (10, "oil", 41),
    (11, "tungsten", 47),
    (12, "chromium", 24),
    (13, "steel", 35),
]

RES_DISPLAY = {
    "coal": "Coal",
    "steel": "Steel",
    "oil": "Oil",
    "aluminium": "Aluminium",
    "tungsten": "Tungsten",
    "chromium": "Chromium",
}


def build_prov_adjacency(pgrid1x: np.ndarray) -> dict[int, set[int]]:
    adj: dict[int, set[int]] = {}
    dv = pgrid1x[:-1, :] != pgrid1x[1:, :]
    dh = pgrid1x[:, :-1] != pgrid1x[:, 1:]
    for a, b in zip(pgrid1x[:-1, :][dv].tolist(), pgrid1x[1:, :][dv].tolist()):
        if a > 0 and b > 0:
            adj.setdefault(a, set()).add(b)
            adj.setdefault(b, set()).add(a)
    for a, b in zip(pgrid1x[:, :-1][dh].tolist(), pgrid1x[:, 1:][dh].tolist()):
        if a > 0 and b > 0:
            adj.setdefault(a, set()).add(b)
            adj.setdefault(b, set()).add(a)
    return adj


def split_disconnected_provs(provs: list[int], adj: dict[int, set[int]]) -> list[list[int]]:
    pset = set(provs)
    visited: set[int] = set()
    comps: list[list[int]] = []
    for start in provs:
        if start in visited:
            continue
        comp: list[int] = []
        q = deque([start])
        visited.add(start)
        while q:
            u = q.popleft()
            comp.append(u)
            for nb in adj.get(u, ()):
                if nb in pset and nb not in visited:
                    visited.add(nb)
                    q.append(nb)
        comps.append(sorted(comp))
    return comps


def ensure_4connected_provs(
    pgrid1x: np.ndarray,
    affected_pids: set[int],
    land_provs: set[int],
    lib,
) -> None:
    """Ensure every province in affected_pids is a single 4-connected component."""
    h1, w1 = pgrid1x.shape
    for pid in sorted(affected_pids):
        if pid not in land_provs:
            continue
        mask = (pgrid1x == pid).astype(np.uint8)
        lbl = np.zeros((h1, w1), dtype=np.int32)
        n = lib.label_cc(mask.ctypes.data, lbl.ctypes.data, w1, h1)
        if n <= 1:
            continue
        sizes = np.bincount(lbl.ravel())
        sizes[0] = 0
        main_cc = int(np.argmax(sizes))
        for cc in range(1, n + 1):
            if cc == main_cc:
                continue
            ys, xs = np.where(lbl == cc)
            for y, x in zip(ys.tolist(), xs.tolist()):
                # Reassign to an adjacent land province
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < w1 and 0 <= ny < h1:
                        npid = int(pgrid1x[ny, nx])
                        if npid != pid and npid in land_provs:
                            pgrid1x[y, x] = npid
                            break


def compute_bboxes(pgrid1x: np.ndarray) -> dict[int, tuple[int, int, int, int]]:
    h1, w1 = pgrid1x.shape
    max_p = int(pgrid1x.max())
    xmin = np.full(max_p + 1, w1, dtype=np.int32)
    xmax = np.full(max_p + 1, -1, dtype=np.int32)
    ymin = np.full(max_p + 1, h1, dtype=np.int32)
    ymax = np.full(max_p + 1, -1, dtype=np.int32)
    ys, xs = np.nonzero(pgrid1x > 0)
    pids = pgrid1x[ys, xs]
    np.minimum.at(xmin, pids, xs)
    np.maximum.at(xmax, pids, xs)
    np.minimum.at(ymin, pids, ys)
    np.maximum.at(ymax, pids, ys)
    return {
        int(p): (int(xmin[p]), int(ymin[p]), int(xmax[p]), int(ymax[p]))
        for p in np.unique(pids).tolist()
    }


def fix_center_x_collisions(
    pgrid1x: np.ndarray, land_provs: set[int], affected_pids: set[int]
) -> int:
    """Resolve any adjacent provinces (involving affected_pids) sharing identical bbox center_x."""
    h1, w1 = pgrid1x.shape
    fixes = 0
    for _ in range(10):
        adj = build_prov_adjacency(pgrid1x)
        bbox_map = compute_bboxes(pgrid1x)
        cx_map = {p: (b[0] + b[2]) // 2 for p, b in bbox_map.items()}

        collisions = []
        for a in affected_pids:
            if a not in cx_map:
                continue
            for b in adj.get(a, ()):
                if b in cx_map and cx_map[a] == cx_map[b] and (a < b or b not in affected_pids):
                    collisions.append((a, b))
        if not collisions:
            break

        for a, b in collisions:
            target = a if a in affected_pids and a in land_provs else (b if b in land_provs else a)
            x0, y0, x1, y1 = bbox_map[target]
            nudged = False
            if x1 + 1 < w1:
                ys_edge = np.where(pgrid1x[y0 : y1 + 1, x1] == target)[0] + y0
                for y in ys_edge.tolist():
                    npid = int(pgrid1x[y, x1 + 1])
                    if npid in land_provs:
                        pgrid1x[y, x1 + 1] = target
                        nudged = True
                        break
            if not nudged and x0 - 1 >= 0:
                ys_edge = np.where(pgrid1x[y0 : y1 + 1, x0] == target)[0] + y0
                for y in ys_edge.tolist():
                    npid = int(pgrid1x[y, x0 - 1])
                    if npid in land_provs:
                        pgrid1x[y, x0 - 1] = target
                        nudged = True
                        break
            if nudged:
                fixes += 1
    return fixes


def main() -> None:
    map_path = ROOT / "Історія і геймплей" / "countries_mines_map.png"
    cmap = np.array(Image.open(map_path).convert("RGB"))
    h2, w2, _ = cmap.shape
    lib = get_ccl_lib()

    # 1. Load definition.csv and provinces.bmp
    rgb_to_prov: dict[tuple[int, int, int], int] = {}
    prov_to_rgb: dict[int, tuple[int, int, int]] = {}
    prov_meta: dict[int, tuple[str, str, str, str]] = {}
    land_provs: set[int] = set()
    sea_provs: set[int] = set()
    coastal_provs: set[int] = set()
    max_pid = 0
    with (MAP_DIR / "definition.csv").open("r", encoding="utf-8", errors="replace") as f:
        for row in csv.reader(f, delimiter=";"):
            if len(row) < 8:
                continue
            pid = int(row[0])
            max_pid = max(max_pid, pid)
            rgb = (int(row[1]), int(row[2]), int(row[3]))
            rgb_to_prov[rgb] = pid
            prov_to_rgb[pid] = rgb
            prov_meta[pid] = (row[4].strip(), row[5].strip(), row[6].strip(), row[7].strip())
            ptype = row[4].strip().lower()
            is_coastal = row[5].strip().lower() == "true"
            if ptype == "land" and pid > 0:
                land_provs.add(pid)
                if is_coastal:
                    coastal_provs.add(pid)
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
    pgrid1x = c2p[inv].reshape(h1, w1)

    # 2. Detect state/mine regions from countries_mines_map.png
    is_border = np.all(cmap < 40, axis=-1)
    is_water = np.all(cmap == (212, 235, 255), axis=-1)
    land = (~(is_border | is_water)).astype(np.uint8)

    labels = np.zeros((h2, w2), dtype=np.int32)
    lib.label_cc(land.ctypes.data, labels.ctypes.data, w2, h2)
    sizes = np.bincount(labels.ravel())
    valid_reg = sizes >= 50
    valid_reg[0] = False
    labels[~valid_reg[labels]] = 0

    # 3. Detect the 12 orange mine markers (207, 123, 6) and their drawn enclosing regions
    mine_mask = np.all(cmap == MINE_MARKER_RGB, axis=-1).astype(np.uint8)
    mine_lbl = np.zeros((h2, w2), dtype=np.int32)
    n_mines_cc = lib.label_cc(mine_mask.ctypes.data, mine_lbl.ctypes.data, w2, h2)
    mine_sizes = np.bincount(mine_lbl.ravel())

    mine_markers: list[tuple[int, int, int]] = []  # (cx2, cy2, reg_id)
    for cid in range(1, n_mines_cc + 1):
        if mine_sizes[cid] < 20:
            continue
        ys, xs = np.where(mine_lbl == cid)
        cx, cy = int(xs.mean()), int(ys.mean())
        rid = int(labels[cy, cx])
        if rid <= 0:
            raise RuntimeError(f"Mine marker {cid} at ({cx},{cy}) is not inside a valid region")
        mine_markers.append((cx, cy, rid))

    print(f"Detected {len(mine_markers)} drawn mine regions on countries_mines_map.png")

    # 4. Carve the 12 drawn mine regions into provinces.bmp + definition.csv
    # Check if already carved (e.g. if re-running): see if each mine region already has a dedicated 1x province
    affected_pids: set[int] = set()
    new_def_rows: list[str] = []
    new_pids: list[int] = []
    mine_reg_to_pid: dict[int, int] = {}

    rng_col = random.Random(998877)
    used_rgbs = set(rgb_to_prov.keys())

    def alloc_rgb() -> tuple[int, int, int]:
        while True:
            c = (rng_col.randint(30, 245), rng_col.randint(30, 245), rng_col.randint(30, 245))
            if c not in used_rgbs:
                used_rgbs.add(c)
                return c

    for cx, cy, rid in mine_markers:
        reg_mask_2x = (labels == rid).astype(np.uint8)
        # Downsample 2x -> 1x: >= 2 of 4 subpixels
        sub_sum = (
            reg_mask_2x[0::2, 0::2]
            + reg_mask_2x[0::2, 1::2]
            + reg_mask_2x[1::2, 0::2]
            + reg_mask_2x[1::2, 1::2]
        )
        carve_1x = sub_sum >= 2
        # Keep only pixels currently on land
        carve_1x &= np.isin(pgrid1x, list(land_provs))
        # Ensure single 4-connected component (keep largest)
        cc_lbl = np.zeros((h1, w1), dtype=np.int32)
        n_cc = lib.label_cc(carve_1x.astype(np.uint8).ctypes.data, cc_lbl.ctypes.data, w1, h1)
        if n_cc == 0:
            raise RuntimeError(f"Carved 1x mask empty for mine region {rid}")
        if n_cc > 1:
            cc_sizes = np.bincount(cc_lbl.ravel())
            cc_sizes[0] = 0
            carve_1x = cc_lbl == int(np.argmax(cc_sizes))

        # Check parent province at center to inherit terrain/continent
        parent_pid = int(pgrid1x[cy // SCALE, cx // SCALE])
        _, _, parent_terrain, parent_cont = prov_meta.get(parent_pid, ("land", "false", "plains", "1"))

        old_pids_here = set(np.unique(pgrid1x[carve_1x]).tolist())
        affected_pids |= old_pids_here

        # If any old province has <= 15 px left outside carve_1x, absorb it and reuse its ID
        almost_covered = [
            op for op in sorted(old_pids_here)
            if int(np.sum((pgrid1x == op) & (~carve_1x))) <= 15
        ]
        if almost_covered:
            npid = almost_covered[0]
            carve_1x = carve_1x | (pgrid1x == npid)
            pgrid1x[carve_1x] = npid
            affected_pids.add(npid)
            mine_reg_to_pid[rid] = npid
            print(f"  Reused prov {npid} ({int(carve_1x.sum())} px 1x) from {sorted(old_pids_here)}")
        else:
            max_pid += 1
            npid = max_pid
            rgb = alloc_rgb()
            prov_to_rgb[npid] = rgb
            rgb_to_prov[rgb] = npid
            prov_meta[npid] = ("land", "false", parent_terrain, parent_cont)
            land_provs.add(npid)
            pgrid1x[carve_1x] = npid
            affected_pids.add(npid)
            new_pids.append(npid)
            mine_reg_to_pid[rid] = npid
            new_def_rows.append(f"{npid};{rgb[0]};{rgb[1]};{rgb[2]};land;false;{parent_terrain};{parent_cont}")
            print(f"  Carved mine prov {npid} (RGB={rgb}, {int(carve_1x.sum())} px 1x) from {sorted(old_pids_here)}")

    ensure_4connected_provs(pgrid1x, affected_pids, land_provs, lib)
    fixes = fix_center_x_collisions(pgrid1x, land_provs, affected_pids)
    print(f"Verified 4-connectivity; center_x collisions fixed: {fixes}")

    # Save updated provinces.bmp
    out_prov = np.zeros((h1, w1, 3), dtype=np.uint8)
    for pid, rgb in prov_to_rgb.items():
        if pid > 0:
            m = pgrid1x == pid
            if np.any(m):
                out_prov[m] = rgb
    Image.fromarray(out_prov, mode="RGB").save(MAP_DIR / "provinces.bmp")

    # Append new rows to definition.csv
    def_txt = (MAP_DIR / "definition.csv").read_text(encoding="utf-8", errors="replace").rstrip("\n")
    (MAP_DIR / "definition.csv").write_text(def_txt + "\n" + "\n".join(new_def_rows) + "\n", encoding="utf-8")

    # Add new_pids to strategicregions/1-Prykarpattia.txt
    sr_path = MAP_DIR / "strategicregions" / "1-Prykarpattia.txt"
    sr_txt = sr_path.read_text(encoding="utf-8", errors="replace")
    sr_txt = re.sub(
        r"(provinces\s*=\s*\{[^}]*?)(\s*\})",
        lambda m: f"{m.group(1)} {' '.join(str(p) for p in new_pids)}{m.group(2)}",
        sr_txt,
        count=1,
        flags=re.S,
    )
    sr_path.write_text(sr_txt, encoding="utf-8")

    # Add unitstacks entries for new_pids
    us_path = MAP_DIR / "unitstacks.txt"
    us_lines = us_path.read_text(encoding="utf-8", errors="replace").rstrip("\n").splitlines()
    for npid in new_pids:
        ys, xs = np.where(pgrid1x == npid)
        cx1, cz1 = float(xs.mean()), float((h1 - 1) - ys.mean())
        us_lines.append(f"{npid};0;{cx1:.2f};10.50;{cz1:.2f};0.00;1.00")
    us_path.write_text("\n".join(us_lines) + "\n", encoding="utf-8")

    # 5. Map every land province to its majority region in countries_mines_map.png
    pgrid2x = np.repeat(np.repeat(pgrid1x, SCALE, axis=0), SCALE, axis=1)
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

    # Force each carved mine province to its exact mine region
    for rid, npid in mine_reg_to_pid.items():
        prov_to_reg[npid] = rid

    missing = sorted(land_provs - set(prov_to_reg.keys()))
    if missing:
        raise RuntimeError(f"Unassigned land provinces: {missing}")

    reg_to_provs: dict[int, list[int]] = {}
    for p in sorted(prov_to_reg):
        reg_to_provs.setdefault(prov_to_reg[p], []).append(p)

    # Determine region owner from majority color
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

    # Randomly assign 12 mines from MINES_POOL
    rng = random.Random(20261210)
    chosen_mines = rng.sample(MINES_POOL, len(mine_markers))
    mine_reg_info: dict[int, tuple[int, str, int]] = {
        rid: spec for (_, _, rid), spec in zip(mine_markers, chosen_mines)
    }

    # 6. Load old states, VPs, capitals, uprising-referenced states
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

    pairs = []
    for r, plist in reg_to_provs.items():
        if r in mine_reg_info:
            continue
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

    old_to_new: dict[int, int] = {}
    for r, osid in reg_to_old.items():
        old_to_new[osid] = reg_to_new_id[r]
    for osid, ometa in old_states.items():
        if osid not in old_to_new:
            reg_votes = Counter(
                prov_to_reg[p]
                for p in ometa["provs"]
                if p in prov_to_reg and prov_to_reg[p] not in mine_reg_info
            )
            if not reg_votes:
                reg_votes = Counter(prov_to_reg[p] for p in ometa["provs"] if p in prov_to_reg)
            if not reg_votes:
                continue
            best_r = reg_votes.most_common(1)[0][0]
            old_to_new[osid] = reg_to_new_id[best_r]

    # 7. Write state files
    for sf in STATES_DIR.glob("*.txt"):
        sf.unlink()

    used_stems: Counter[str] = Counter()
    state_provs_by_id: dict[int, list[int]] = {}
    mine_loc_lines = ["l_english:", ' mine_site:0 "Mine Site"']

    for r in sorted(reg_to_provs, key=lambda x: reg_to_new_id[x]):
        nid = reg_to_new_id[r]
        plist = reg_to_provs[r]
        state_provs_by_id[nid] = plist
        tag = reg_owner[r]

        if r in mine_reg_info:
            m_num, res_type, amount = mine_reg_info[r]
            stem_base = f"Mine_{m_num}_{RES_DISPLAY[res_type]}"
            cat = "mine_site"
            mp = 120
            infra = 2
            arms = 0
            ind = 0
            supplies = "0.0"
            res_block = f"\tresources = {{\n\t\t{res_type} = {amount}\n\t}}\n"
            mine_loc_lines.append(f' STATE_{nid}:0 "Mine #{m_num} ({RES_DISPLAY[res_type]})"')
        elif r in reg_to_old:
            base = old_states[reg_to_old[r]]
            stem_base = base["stem_name"]
            cat = base["cat"]
            mp = base["manpower"]
            infra = base["infra"]
            arms = base["arms"]
            ind = base["ind"]
            supplies = base["supplies"]
            res_block = ""
        else:
            ov = Counter(prov_to_old[p] for p in plist if p in prov_to_old)
            parent_sid = ov.most_common(1)[0][0]
            base = old_states[parent_sid]
            stem_base = f"{base['stem_name']}_Split"
            cat = "rural"
            mp = max(600, int(base["manpower"] * len(plist) / max(1, len(base["provs"]))))
            infra = min(2, base["infra"])
            arms = 0
            ind = 0
            supplies = base["supplies"]
            res_block = ""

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
            f"{res_block}"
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

    # 8. Compute 1x interior pixel for every province and regenerate buildings.txt
    interior_px: dict[int, tuple[float, float]] = {}
    for pid in sorted(land_provs):
        ys, xs = np.where(pgrid1x == pid)
        mx = int(round(float(xs.mean())))
        my = int(round(float(ys.mean())))
        if 0 <= mx < w1 and 0 <= my < h1 and pgrid1x[my, mx] == pid:
            interior_px[pid] = (float(mx), float((h1 - 1) - my))
        else:
            mid = len(xs) // 2
            interior_px[pid] = (float(xs[mid]), float((h1 - 1) - ys[mid]))

    prov_to_state = {p: sid for sid, plist in state_provs_by_id.items() for p in plist}

    west_ids = sorted(
        sid for sid in range(1, total_new + 1) if interior_px[state_provs_by_id[sid][0]][0] < 1024.0
    )
    east_ids = sorted(
        sid for sid in range(1, total_new + 1) if interior_px[state_provs_by_id[sid][0]][0] >= 1024.0
    )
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

    b_lines: list[str] = []
    for sid in range(1, total_new + 1):
        rep_pid = state_provs_by_id[sid][0]
        ix, iz = interior_px[rep_pid]
        b_lines.append(f"{sid};industrial_complex;{ix:.2f};10.50;{iz:.2f};0.00;0")
        b_lines.append(f"{sid};arms_factory;{ix:.2f};10.50;{iz:.2f};0.00;0")
        b_lines.append(f"{sid};air_base;{ix:.2f};10.50;{iz:.2f};0.00;0")
        b_lines.append(f"{sid};rocket_site_spawn;{ix:.2f};10.50;{iz:.2f};0.00;0")

    supply_nodes_path = MAP_DIR / "supply_nodes.txt"
    if supply_nodes_path.exists():
        for line in supply_nodes_path.read_text(encoding="utf-8", errors="replace").splitlines():
            parts = line.strip().split()
            if len(parts) >= 2 and parts[1].isdigit():
                hp = int(parts[1])
                if hp in prov_to_state and hp in interior_px:
                    ix, iz = interior_px[hp]
                    b_lines.append(f"{prov_to_state[hp]};supply_node;{ix:.2f};10.50;{iz:.2f};0.00;0")

    found_port: dict[int, tuple[int, int, int]] = {}
    for y in range(1, h1 - 1):
        for x in range(1, w1 - 1):
            pid = int(pgrid1x[y, x])
            if pid in coastal_provs and pid not in found_port:
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    npid = int(pgrid1x[ny, nx])
                    if npid in sea_provs:
                        found_port[pid] = (x, (h1 - 1) - y, npid)
                        break
    for pid in sorted(found_port):
        px_x, pz, sea_pid = found_port[pid]
        sid = prov_to_state[pid]
        b_lines.append(f"{sid};naval_base_spawn;{px_x:.2f};9.50;{pz:.2f};0.00;{sea_pid}")

    (MAP_DIR / "buildings.txt").write_text("\n".join(b_lines), encoding="utf-8")

    # 9. Write mine localisation (UTF-8 with BOM, zz_ prefix so it overrides TST_replace_l_english.yml)
    loc_dir = MOD_DIR / "localisation" / "english" / "replace"
    loc_dir.mkdir(parents=True, exist_ok=True)
    old_mine_loc = loc_dir / "mines_l_english.yml"
    if old_mine_loc.exists():
        old_mine_loc.unlink()
    (loc_dir / "zz_mines_l_english.yml").write_text("\n".join(mine_loc_lines) + "\n", encoding="utf-8-sig")

    # 10. Update HLS_uprisings.txt and country capitals
    if uprising_path.exists():
        utxt = uprising_path.read_text(encoding="utf-8", errors="replace")
        def repl_owns(m: re.Match[str]) -> str:
            return f"{m.group(1)}{old_to_new.get(int(m.group(2)), int(m.group(2)))}"
        def repl_block(m: re.Match[str]) -> str:
            return f"{m.group(1)}{old_to_new.get(int(m.group(2)), int(m.group(2)))}{m.group(3)}"
        utxt = re.sub(r"(owns_state\s*=\s*)(\d+)", repl_owns, utxt)
        utxt = re.sub(r"(\s)(\d+)(\s*=\s*\{\s*add_core_of)", repl_block, utxt)
        uprising_path.write_text(utxt, encoding="utf-8")

    for cf in (MOD_DIR / "history" / "countries").glob("*.txt"):
        txt = cf.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"(\bcapital\s*=\s*)(\d+)", txt)
        if m:
            osid = int(m.group(2))
            nsid = old_to_new.get(osid, osid)
            if nsid != osid:
                txt = re.sub(r"(\bcapital\s*=\s*)\d+", rf"\g<1>{nsid}", txt, count=1)
                cf.write_text(txt, encoding="utf-8")

    print(f"Rebuilt {total_new} states (including {len(mine_reg_info)} carved mine states):")
    for r in sorted(mine_reg_info, key=lambda x: reg_to_new_id[x]):
        nid = reg_to_new_id[r]
        m_num, res_type, amount = mine_reg_info[r]
        print(f"  State {nid:3d} ({reg_owner[r]}): prov={reg_to_provs[r][0]} -> Mine #{m_num} ({res_type} = {amount})")


if __name__ == "__main__":
    main()
