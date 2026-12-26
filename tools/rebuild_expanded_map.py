#!/usr/bin/env python3
"""
Rebuild the expanded 3072x2048 Prykarpattia map combining:
  1. Continuous unbroken Prut lake barrier (terrain=14, heightmap=85, rivers=254)
     with 5 designated bridge crossings in map/adjacencies.csv
  2. Exact OLD state borders (1..592) projected by (lon, lat) from commit 7a7f090
     for the original region [24.675..25.060] x [48.609..48.775], merged with
     the newly expanded outer-ring states (593..N)
  3. Vanilla-HOI4-style Lloyd-relaxed CVT + 2D PCA bisection provinces strictly
     bounded by states and real rivers (mod/map/rivers.bmp)
  4. Full regeneration of definition.csv, buildings.txt, strategicregions/,
     supplyareas/, unitstacks.txt, supply_nodes.txt, railways.txt, OOBs, and loc
"""

from __future__ import annotations

import csv
import json
import math
import re
import shutil
import struct
import subprocess
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

import apply_states_from_countries_map as apply_states
import generate_geojson_map as ggm
import generate_real_rivers as gr
import seamless_outer_states as sos
import update_map_from_countries_new as um

ROOT = Path(__file__).resolve().parent.parent
MOD_DIR = ROOT / "mod"
MAP_DIR = MOD_DIR / "map"
STATES_DIR = MOD_DIR / "history" / "states"

# New expanded 3072x2048 projection (from generate_geojson_map.py)
W, H = ggm.W, ggm.H
RX0, RY0, RX1, RY1 = ggm.RX0, ggm.RY0, ggm.RX1, ggm.RY1
LON_MIN, LAT_MIN = ggm.LON_MIN, ggm.LAT_MIN
LON_MAX, LAT_MAX = ggm.LON_MAX, ggm.LAT_MAX

# Old 2048x1024 projection (from commit 7a7f090)
W_OLD, H_OLD = 2048, 1024
RX0_OLD, RY0_OLD, RX1_OLD, RY1_OLD = 374, 100, 1674, 924
LON_MIN_OLD, LAT_MIN_OLD = 24.675, 48.609
LON_MAX_OLD, LAT_MAX_OLD = 25.060, 48.775

# Exact tuned vanilla-HOI4 target areas (matching update_map_from_countries_new.py)
A_URBAN = 210.0
A_PLAINS = 270.0
A_FOREST = 320.0
MIN_BANK_SLIVER_PX = 20
MIN_PROVINCE_AREA_PX = 80

# Real OSM bridges across the Prut lake barrier (x, y, label)
PRUT_BRIDGES: list[tuple[int, int, str]] = [
    (881, 1744, "Prut Bridge H-09 Deliatyn"),
    (950, 1602, "Prut Bridge O090802 Dobrotiv"),
    (1018, 1577, "Prut Rail Bridge Lanchyn"),
    (1361, 1507, "Prut Bridge Sadzhavka"),
    (2224, 1648, "Prut Bridge P-24 Kolomyia"),
]


def old_px_to_new_px(x_old: float, y_old: float) -> tuple[int, int]:
    lon = LON_MIN_OLD + (x_old - RX0_OLD) / (RX1_OLD - RX0_OLD) * (LON_MAX_OLD - LON_MIN_OLD)
    lat = LAT_MAX_OLD - (y_old - RY0_OLD) / (RY1_OLD - RY0_OLD) * (LAT_MAX_OLD - LAT_MIN_OLD)
    xn = RX0 + (lon - LON_MIN) / (LON_MAX - LON_MIN) * (RX1 - RX0)
    yn = RY0 + (LAT_MAX - lat) / (LAT_MAX - LAT_MIN) * (RY1 - RY0)
    return int(round(max(0, min(W - 1, xn)))), int(round(max(0, min(H - 1, yn))))


def save_indexed_bmp_vanilla_header(img: Image.Image, path: Path) -> None:
    img.save(path, format="BMP")
    with path.open("r+b") as f:
        f.seek(46)
        f.write(struct.pack("<II", 0, 0))


def load_pgrid(prov_path: Path, def_path: Path) -> tuple[np.ndarray, list[list[str]], dict[int, list[str]]]:
    defs = [r for r in csv.reader(def_path.open("r", encoding="utf-8", errors="replace"), delimiter=";") if len(r) >= 8 and r[0].isdigit()]
    lut = np.zeros(1 << 24, dtype=np.int32)
    row_by_pid: dict[int, list[str]] = {}
    for r in defs:
        pid = int(r[0])
        row_by_pid[pid] = list(r)
        lut[(int(r[1]) << 16) | (int(r[2]) << 8) | int(r[3])] = pid
    pimg = np.array(Image.open(prov_path).convert("RGB"))
    pgrid = lut[(pimg[:, :, 0].astype(np.int32) << 16) | (pimg[:, :, 1].astype(np.int32) << 8) | pimg[:, :, 2].astype(np.int32)]
    return pgrid, defs, row_by_pid


def parse_states_dir(states_dir: Path) -> tuple[dict[int, dict], dict[int, int]]:
    states: dict[int, dict] = {}
    prov_to_sid: dict[int, int] = {}
    for sf in sorted(states_dir.glob("*.txt")):
        txt = sf.read_text(encoding="utf-8", errors="replace")
        sid_m = re.search(r"\bid\s*=\s*(\d+)", txt)
        pm = re.search(r"provinces\s*=\s*\{([^}]*)\}", txt, re.S)
        if not sid_m or not pm:
            continue
        sid = int(sid_m.group(1))
        ow_m = re.search(r"\bowner\s*=\s*(\w+)", txt)
        cat_m = re.search(r"state_category\s*=\s*(\S+)", txt)
        mp_m = re.search(r"\bmanpower\s*=\s*(\d+)", txt)
        inf_m = re.search(r"\binfrastructure\s*=\s*(\d+)", txt)
        arm_m = re.search(r"\barms_factory\s*=\s*(\d+)", txt)
        ind_m = re.search(r"\bindustrial_complex\s*=\s*(\d+)", txt)
        sup_m = re.search(r"local_supplies\s*=\s*([0-9.]+)", txt)
        provs = [int(t) for t in pm.group(1).split() if t.isdigit()]
        vps = [(int(m.group(1)), int(m.group(2)), m.group(3).rstrip()) for m in re.finditer(r"victory_points\s*=\s*\{\s*(\d+)\s+(\d+)\s*\}([^\n]*)", txt)]
        stem = sf.stem.split("-", 1)[1] if "-" in sf.stem else sf.stem
        states[sid] = {
            "id": sid,
            "stem": stem,
            "owner": ow_m.group(1) if ow_m else "OKC",
            "cat": cat_m.group(1) if cat_m else "rural",
            "manpower": int(mp_m.group(1)) if mp_m else 12000,
            "infra": int(inf_m.group(1)) if inf_m else 2,
            "arms": int(arm_m.group(1)) if arm_m else 0,
            "ind": int(ind_m.group(1)) if ind_m else 0,
            "supplies": sup_m.group(1) if sup_m else "0.0",
            "provs": provs,
            "vps": vps,
        }
        for p in provs:
            prov_to_sid[p] = sid
    return states, prov_to_sid


def compute_centroids(pgrid: np.ndarray) -> dict[int, tuple[int, int]]:
    ys, xs = np.nonzero(pgrid)
    ps = pgrid[ys, xs]
    ord_p = np.argsort(ps, kind="mergesort")
    ps, ys, xs = ps[ord_p], ys[ord_p], xs[ord_p]
    sp = np.flatnonzero(np.diff(ps)) + 1
    out: dict[int, tuple[int, int]] = {}
    for s, e in zip(np.concatenate(([0], sp)), np.concatenate((sp, [len(ps)]))):
        pid = int(ps[s])
        my = int(round(float(ys[s:e].mean())))
        mx = int(round(float(xs[s:e].mean())))
        if pgrid[my, mx] != pid:
            mid = (s + e) // 2
            my, mx = int(ys[mid]), int(xs[mid])
        out[pid] = (mx, my)
    return out


def nearest_land_pid(pgrid: np.ndarray, land_set: set[int], mx: int, my: int, max_r: int = 25) -> int:
    if 0 <= my < H and 0 <= mx < W and int(pgrid[my, mx]) in land_set:
        return int(pgrid[my, mx])
    for rad in range(1, max_r + 1):
        for dy in range(-rad, rad + 1):
            for dx in range(-rad, rad + 1):
                if abs(dy) != rad and abs(dx) != rad:
                    continue
                ny, nx = my + dy, mx + dx
                if 0 <= ny < H and 0 <= nx < W and int(pgrid[ny, nx]) in land_set:
                    return int(pgrid[ny, nx])
    return next(iter(land_set))


def main() -> None:
    lib = apply_states.get_ccl_lib()

    # 1. Extract old 2048x1024 baseline from commit 7a7f090 into /tmp/old_7a7
    old_dir = Path("/tmp/old_7a7")
    if old_dir.exists():
        shutil.rmtree(old_dir)
    old_dir.mkdir(parents=True)
    subprocess.run(
        "git archive 7a7f090 mod/map/provinces.bmp mod/map/definition.csv mod/map/supply_nodes.txt "
        "mod/history/states mod/history/units mod/history/countries "
        "mod/localisation/english/replace/TST_replace_l_english.yml | tar -x -C /tmp/old_7a7",
        shell=True,
        cwd=ROOT,
        check=True,
    )

    old_pgrid, _, _ = load_pgrid(old_dir / "mod/map/provinces.bmp", old_dir / "mod/map/definition.csv")
    old_states, old_p2s = parse_states_dir(old_dir / "mod/history/states")
    old_centroids = compute_centroids(old_pgrid)
    max_old_pid = int(old_pgrid.max())
    old_s_lut = np.zeros(max_old_pid + 1, dtype=np.int32)
    for p, s in old_p2s.items():
        if p <= max_old_pid:
            old_s_lut[p] = s
    old_state_grid = old_s_lut[old_pgrid]  # (1024, 2048), values 1..592 on old land

    # 2. Load current expanded 3072x2048 map & states
    cur_pgrid, cur_defs, cur_row_by_pid = load_pgrid(MAP_DIR / "provinces.bmp", MAP_DIR / "definition.csv")
    cur_states, cur_p2s = parse_states_dir(STATES_DIR)
    cur_centroids = compute_centroids(cur_pgrid)
    cur_s_lut = np.zeros(int(cur_pgrid.max()) + 1, dtype=np.int32)
    for p, s in cur_p2s.items():
        if p < len(cur_s_lut):
            cur_s_lut[p] = s
    cur_state_grid = cur_s_lut[cur_pgrid]

    # 3. Build continuous unbroken Prut lake barrier and update terrain.bmp & heightmap.bmp
    with Path(ggm.GEOJSON_PATH).open("r", encoding="utf-8") as f:
        feats = json.load(f)["features"]
    prut_mask = gr.build_continuous_prut_mask(feats)

    # Identify sea and lake provinces in current 3072x2048 map
    sea_pids = {int(r[0]) for r in cur_defs if int(r[0]) > 0 and r[4] == "sea"}
    lake_pids = {int(r[0]) for r in cur_defs if int(r[0]) > 0 and r[4] == "lake"}
    is_sea = np.isin(cur_pgrid, list(sea_pids))
    is_old_lake = np.isin(cur_pgrid, list(lake_pids))
    all_lake_mask = (is_old_lake | prut_mask) & (~is_sea)

    # Update terrain.bmp (14=lakes on all_lake_mask, 13=urban on highway=residential fallback) and heightmap.bmp (85 on prut_mask)
    from PIL import ImageDraw, ImageFilter
    terr_im = Image.open(MAP_DIR / "terrain.bmp")
    terr_pal = terr_im.getpalette()
    terr = np.array(terr_im)
    terr[prut_mask & (~is_sea)] = 14

    res_road_img = Image.new("L", (W, H), 0)
    res_road_dr = ImageDraw.Draw(res_road_img)
    for feat in feats:
        fp = feat.get("properties") or {}
        if fp.get("highway") not in ("residential", "living_street"):
            continue
        fg = feat.get("geometry") or {}
        fgt = fg.get("type")
        fc = fg.get("coordinates") or []
        flines = [fc] if fgt == "LineString" else (fc if fgt == "MultiLineString" else [])
        for fl in flines:
            if len(fl) >= 2:
                res_road_dr.line(
                    [
                        (
                            RX0 + (lon - LON_MIN) / (LON_MAX - LON_MIN) * (RX1 - RX0),
                            RY0 + (LAT_MAX - lat) / (LAT_MAX - LAT_MIN) * (RY1 - RY0),
                        )
                        for lon, lat in fl
                    ],
                    fill=255,
                    width=9,
                )
    res_road_mask = (np.array(res_road_img.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))) > 0) & (terr == 0)
    terr[res_road_mask] = 13

    # Sync urban tint into colormap_rgb_cityemissivemask_a.dds for newly restored villages
    cmap_dds_path = MAP_DIR / "terrain" / "colormap_rgb_cityemissivemask_a.dds"
    if cmap_dds_path.exists() and np.any(res_road_mask):
        with cmap_dds_path.open("rb") as cf:
            hdr = cf.read(128)
            raw = cf.read()
        _, _, _, ch, cw = struct.unpack_from("<4s4I", hdr, 0)
        bgra = np.frombuffer(raw, dtype=np.uint8).reshape((ch, cw, 4)).copy()
        down_urb = np.array(
            Image.fromarray((res_road_mask.astype(np.uint8) * 255), mode="L").resize((cw, ch), Image.NEAREST)
        ) > 0
        # Urban RGBA=(142, 134, 118, 35) -> BGRA=(118, 134, 142, 35)
        bgra[down_urb] = (118, 134, 142, 35)
        with cmap_dds_path.open("wb") as cf:
            cf.write(hdr)
            cf.write(bgra.tobytes())

    t_out = Image.fromarray(terr, mode="P")
    t_out.putpalette(terr_pal)
    save_indexed_bmp_vanilla_header(t_out, MAP_DIR / "terrain.bmp")

    h_im = Image.open(MAP_DIR / "heightmap.bmp")
    h_arr = np.array(h_im)
    h_arr[prut_mask & (~is_sea)] = 85
    Image.fromarray(h_arr, mode=h_im.mode).save(MAP_DIR / "heightmap.bmp")

    # Build clean water_pgrid: keep sea PIDs 1..32, label all 4-CCs of all_lake_mask as contiguous lake PIDs
    water_pgrid = np.zeros((H, W), dtype=np.int32)
    water_pgrid[is_sea] = cur_pgrid[is_sea]
    water_def_rows: list[list[str]] = [cur_row_by_pid[0]]
    for spid in sorted(sea_pids):
        water_def_rows.append(cur_row_by_pid[spid])

    all_lake_u8 = np.ascontiguousarray(all_lake_mask, dtype=np.uint8)
    lake_lbl = np.zeros((H, W), dtype=np.int32)
    n_lakes = lib.label_cc(all_lake_u8.ctypes.data, lake_lbl.ctypes.data, W, H)
    next_water_pid = max(sea_pids) + 1
    prut_lake_pid = 0
    best_prut_overlap = 0
    used_water_rgbs = {(int(r[1]), int(r[2]), int(r[3])) for r in water_def_rows}
    lake_pid_list: list[int] = []
    for lcid in range(1, n_lakes + 1):
        lm = lake_lbl == lcid
        if int(np.sum(lm)) < 4:
            continue
        lpid = next_water_pid
        next_water_pid += 1
        # Allocate unique lake RGB
        rgb = (30, 40 + (lpid * 17) % 180, 50 + (lpid * 29) % 180)
        while rgb in used_water_rgbs:
            rgb = (rgb[0] + 1, rgb[1], rgb[2])
        used_water_rgbs.add(rgb)
        water_def_rows.append([str(lpid), str(rgb[0]), str(rgb[1]), str(rgb[2]), "lake", "false", "lakes", "1"])
        water_pgrid[lm] = lpid
        lake_pid_list.append(lpid)
        ov = int(np.sum(lm & prut_mask))
        if ov > best_prut_overlap:
            best_prut_overlap = ov
            prut_lake_pid = lpid

    is_water = water_pgrid > 0
    is_land = ~is_water
    print(f"Carved continuous Prut lake (pid={prut_lake_pid}, overlap={best_prut_overlap} px; total lakes={len(lake_pid_list)}).")

    # 4. Build merged_state_grid: EXACT old states (1..592) inside old bbox + expanded states outside!
    yy, xx = np.indices((H, W))
    lon_grid = LON_MIN + (xx - RX0) / float(RX1 - RX0) * (LON_MAX - LON_MIN)
    lat_grid = LAT_MAX - (yy - RY0) / float(RY1 - RY0) * (LAT_MAX - LAT_MIN)
    in_old_bbox = (
        is_land
        & (lon_grid >= LON_MIN_OLD)
        & (lon_grid <= LON_MAX_OLD)
        & (lat_grid >= LAT_MIN_OLD)
        & (lat_grid <= LAT_MAX_OLD)
    )
    xo_f = RX0_OLD + (lon_grid[in_old_bbox] - LON_MIN_OLD) / (LON_MAX_OLD - LON_MIN_OLD) * (RX1_OLD - RX0_OLD)
    yo_f = RY0_OLD + (LAT_MAX_OLD - lat_grid[in_old_bbox]) / (LAT_MAX_OLD - LAT_MIN_OLD) * (RY1_OLD - RY0_OLD)
    xo_i = np.clip(np.round(xo_f).astype(np.int32), 0, W_OLD - 1)
    yo_i = np.clip(np.round(yo_f).astype(np.int32), 0, H_OLD - 1)

    rivers_arr = np.array(Image.open(MAP_DIR / "rivers.bmp"))
    riv_mask = rivers_arr <= 11

    merged_reg = np.zeros((H, W), dtype=np.int32)
    # Old region gets EXACT old_state_grid (1..592)
    proj_old = old_state_grid[yo_i, xo_i]
    ys_in, xs_in = np.where(in_old_bbox)
    valid_proj = proj_old > 0
    merged_reg[ys_in[valid_proj], xs_in[valid_proj]] = proj_old[valid_proj]

    # Same-country river-snap on old states (1..592): if projecting from 2048x1024 left a tiny
    # (<120px) sliver of an old state trapped on the wrong side of a 3072x2048 river, snap it to
    # the adjacent same-owner state on that bank (preserves 100% of country borders!).
    old_owner_arr = {sid: meta["owner"] for sid, meta in old_states.items()}
    ys_o, xs_o = np.where(merged_reg > 0)
    rs_o = merged_reg[ys_o, xs_o]
    ord_o = np.argsort(rs_o, kind="mergesort")
    rs_o, ys_o, xs_o = rs_o[ord_o], ys_o[ord_o], xs_o[ord_o]
    sp_o = np.flatnonzero(np.diff(rs_o)) + 1
    snapped_slivers = 0
    for s_i, e_i in zip(np.concatenate(([0], sp_o)), np.concatenate((sp_o, [len(rs_o)]))):
        rid = int(rs_o[s_i])
        owner = old_owner_arr.get(rid)
        if not owner:
            continue
        y0, y1 = int(ys_o[s_i:e_i].min()), int(ys_o[s_i:e_i].max())
        x0, x1 = int(xs_o[s_i:e_i].min()), int(xs_o[s_i:e_i].max())
        sub = merged_reg[y0 : y1 + 1, x0 : x1 + 1]
        sub_nr_u8 = np.ascontiguousarray((sub == rid) & (~riv_mask[y0 : y1 + 1, x0 : x1 + 1]), dtype=np.uint8)
        cc = np.zeros(sub.shape, dtype=np.int32)
        nc = lib.label_cc(sub_nr_u8.ctypes.data, cc.ctypes.data, sub.shape[1], sub.shape[0])
        if nc <= 1:
            continue
        csz = np.bincount(cc.ravel())
        main_c = int(np.argmax(csz[1:]) + 1)
        for cid in range(1, nc + 1):
            if cid == main_c or int(csz[cid]) >= 120:
                continue
            cy, cx = np.where(cc == cid)
            nbr_counts: Counter[int] = Counter()
            for py, px in zip(cy.tolist(), cx.tolist()):
                gy, gx = y0 + py, x0 + px
                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    ny, nx = gy + dy, gx + dx
                    if 0 <= ny < H and 0 <= nx < W and not riv_mask[ny, nx]:
                        nrid = int(merged_reg[ny, nx])
                        if nrid > 0 and nrid != rid and old_owner_arr.get(nrid) == owner:
                            nbr_counts[nrid] += 1
            if nbr_counts:
                best_nbr = nbr_counts.most_common(1)[0][0]
                sub[cc == cid] = best_nbr
                snapped_slivers += 1
    print(f"Snapped {snapped_slivers} river-trapped same-country old state slivers (<120px).")

    # Keep clean snapshot of old 1..592 regions BEFORE dissolving the seam in prov_gen_grid
    old_reg_clean = merged_reg.copy()

    # Build SEAMLESS prov_gen_grid: dissolves the artificial straight rectangular in_old_bbox wall
    # so provinces generate organically across the seam with ZERO straight horizontal/vertical line!
    final_state_grid = sos.build_seamless_prov_gen_grid(
        old_reg_clean, in_old_bbox, is_land, riv_mask, terr, lib, um
    )

    # 5. Generate clean Vanilla-HOI4 Lloyd-Voronoi provinces using our real 3072x2048 rivers.bmp!
    um.A_URBAN = A_URBAN
    um.A_PLAINS = A_PLAINS
    um.A_FOREST = A_FOREST
    um.MIN_BANK_SLIVER_PX = MIN_BANK_SLIVER_PX

    pgrid, new_def_rows, land_provs = um.generate_vanilla_provinces(
        final_state_grid, water_pgrid, water_def_rows, riv_mask, terr, lib, only_regs=None
    )

    # Absorb any tiny (< MIN_PROVINCE_AREA_PX) land provinces into their best adjacent
    # same-state, same-river-bank neighbor (eliminates sliver provinces trapped at borders!)
    row_lookup = {int(r[0]): r for r in new_def_rows}
    merged_tiny = 0
    for _pass in range(3):
        p_cnt = np.bincount(pgrid.ravel())
        tiny_pids = [p for p in sorted(land_provs) if p < len(p_cnt) and 0 < int(p_cnt[p]) < MIN_PROVINCE_AREA_PX]
        if not tiny_pids:
            break
        # Pre-index tiny province pixels
        tiny_set = set(tiny_pids)
        ys_t, xs_t = np.where(np.isin(pgrid, tiny_pids))
        ps_t = pgrid[ys_t, xs_t]
        ord_t = np.argsort(ps_t, kind="mergesort")
        ps_t, ys_t, xs_t = ps_t[ord_t], ys_t[ord_t], xs_t[ord_t]
        sp_t = np.flatnonzero(np.diff(ps_t)) + 1
        pass_merged = 0
        for s_i, e_i in zip(np.concatenate(([0], sp_t)), np.concatenate((sp_t, [len(ps_t)]))):
            pid = int(ps_t[s_i])
            py_a, px_a = ys_t[s_i:e_i], xs_t[s_i:e_i]
            sid_p = int(final_state_grid[py_a[0], px_a[0]])
            terr_p = row_lookup[pid][6] if pid in row_lookup else "plains"
            same_bank_nbrs: Counter[int] = Counter()
            any_state_nbrs: Counter[int] = Counter()
            for gy, gx in zip(py_a.tolist(), px_a.tolist()):
                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    ny, nx = gy + dy, gx + dx
                    if 0 <= ny < H and 0 <= nx < W:
                        npid = int(pgrid[ny, nx])
                        if npid != pid and npid in land_provs and int(final_state_grid[ny, nx]) == sid_p:
                            any_state_nbrs[npid] += 1
                            if not riv_mask[gy, gx] and not riv_mask[ny, nx]:
                                same_bank_nbrs[npid] += 1
            cands = same_bank_nbrs if same_bank_nbrs else any_state_nbrs
            if not cands:
                continue
            # Prefer same terrain and smallest resulting area (avoid creating >420px blobs)
            def score_nbr(npid: int) -> tuple[int, int]:
                t_pen = 0 if (npid in row_lookup and row_lookup[npid][6] == terr_p) else 1
                return (t_pen, int(p_cnt[npid]))
            best_npid = min(cands.keys(), key=score_nbr)
            if int(p_cnt[best_npid]) + len(py_a) <= 440 or len(py_a) < 40:
                pgrid[py_a, px_a] = best_npid
                p_cnt[best_npid] += len(py_a)
                p_cnt[pid] = 0
                pass_merged += 1
                merged_tiny += 1
        if pass_merged == 0:
            break
    print(f"Merged {merged_tiny} tiny (<{MIN_PROVINCE_AREA_PX}px) sliver provinces into neighbors.")

    # Fill any remaining pgrid == 0 holes (first from adjacent land, then from surrounding lake/water if isolated sandbars)
    for _ in range(40):
        holes = pgrid == 0
        if not np.any(holes):
            break
        nb = np.zeros_like(pgrid)
        land_mask_cur = np.isin(pgrid, list(land_provs))
        for src, dst, lm in (
            (pgrid[:-1, :], nb[1:, :], land_mask_cur[:-1, :]),
            (pgrid[1:, :], nb[:-1, :], land_mask_cur[1:, :]),
            (pgrid[:, :-1], nb[:, 1:], land_mask_cur[:, :-1]),
            (pgrid[:, 1:], nb[:, :-1], land_mask_cur[:, 1:]),
        ):
            m = (dst == 0) & lm
            dst[m] = src[m]
        filled = holes & (nb > 0)
        if not np.any(filled):
            break
        pgrid[filled] = nb[filled]
    for _ in range(40):
        holes = pgrid == 0
        if not np.any(holes):
            break
        nb = np.zeros_like(pgrid)
        for src, dst in (
            (pgrid[:-1, :], nb[1:, :]),
            (pgrid[1:, :], nb[:-1, :]),
            (pgrid[:, :-1], nb[:, 1:]),
            (pgrid[:, 1:], nb[:, :-1]),
        ):
            m = (dst == 0) & (src > 0)
            dst[m] = src[m]
        pgrid[holes] = nb[holes]

    # Resolve center_x collisions between adjacent land provinces
    for _ in range(30):
        adj_pairs: set[tuple[int, int]] = set()
        dv = pgrid[:-1, :] != pgrid[1:, :]
        for a, b in zip(pgrid[:-1, :][dv].tolist(), pgrid[1:, :][dv].tolist()):
            if a in land_provs and b in land_provs:
                adj_pairs.add((min(a, b), max(a, b)))
        dh = pgrid[:, :-1] != pgrid[:, 1:]
        for a, b in zip(pgrid[:, :-1][dh].tolist(), pgrid[:, 1:][dh].tolist()):
            if a in land_provs and b in land_provs:
                adj_pairs.add((min(a, b), max(a, b)))
        cstats = um.get_bbox_stats(pgrid, land_provs)
        cx_map = {pid: x0 + (x1 - x0 + 1) // 2 for pid, (_, _, x0, x1, _, _, _) in cstats.items()}
        dups = {b for a, b in adj_pairs if a in cx_map and b in cx_map and cx_map[a] == cx_map[b]}
        if not dups:
            break
        for pid in sorted(dups):
            y0, y1, x0, x1, w, h, _ = cstats[pid]
            nudged = False
            if w <= 38 and x1 + 2 < W:
                ys_e = np.nonzero(pgrid[y0 : y1 + 1, x1] == pid)[0] + y0
                if len(ys_e) > 0:
                    ym = int(ys_e[len(ys_e) // 2])
                    if int(pgrid[ym, x1 + 1]) in land_provs and int(pgrid[ym, x1 + 2]) in land_provs:
                        pgrid[ym, x1 + 1] = pid; pgrid[ym, x1 + 2] = pid; nudged = True
            if not nudged and w <= 38 and x0 - 2 >= 0:
                ys_e = np.nonzero(pgrid[y0 : y1 + 1, x0] == pid)[0] + y0
                if len(ys_e) > 0:
                    ym = int(ys_e[len(ys_e) // 2])
                    if int(pgrid[ym, x0 - 1]) in land_provs and int(pgrid[ym, x0 - 2]) in land_provs:
                        pgrid[ym, x0 - 1] = pid; pgrid[ym, x0 - 2] = pid

    # Resolve 4-way X-crossings & diagonal checkerboards
    cnts_p = np.bincount(pgrid.ravel(), minlength=max(int(r[0]) for r in new_def_rows) + 1)
    for _ in range(12):
        a, b, c, d = pgrid[:-1, :-1], pgrid[:-1, 1:], pgrid[1:, :-1], pgrid[1:, 1:]
        xc = ((a != b) & (a != c) & (a != d) & (b != c) & (b != d) & (c != d)) | ((a == d) & (b == c) & (a != b))
        ys_x, xs_x = np.where(xc)
        if len(ys_x) == 0:
            break
        for y, x in zip(ys_x.tolist(), xs_x.tolist()):
            vals = [int(pgrid[y, x]), int(pgrid[y, x + 1]), int(pgrid[y + 1, x]), int(pgrid[y + 1, x + 1])]
            if vals[3] in land_provs and vals[2] in land_provs and cnts_p[vals[3]] > 5:
                pgrid[y + 1, x + 1] = vals[2]; cnts_p[vals[3]] -= 1; cnts_p[vals[2]] += 1
            elif vals[1] in land_provs and vals[0] in land_provs and cnts_p[vals[1]] > 5:
                pgrid[y, x + 1] = vals[0]; cnts_p[vals[1]] -= 1; cnts_p[vals[0]] += 1
            elif vals[2] in land_provs and vals[0] in land_provs and cnts_p[vals[2]] > 5:
                pgrid[y + 1, x] = vals[0]; cnts_p[vals[2]] -= 1; cnts_p[vals[0]] += 1

    # Prune 0-pixel land provinces and compact PIDs strictly 0..max_pid
    assert not np.any(pgrid == 0), f"Black (0,0,0) pixels present: {int(np.sum(pgrid == 0))}"
    present_on_grid = set(np.unique(pgrid).tolist())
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
            pgrid[pgrid == src] = dst
            row = row_by_pid.pop(src)
            row[0] = str(dst)
            row_by_pid[dst] = row
            if src in land_provs:
                land_provs.discard(src)
                land_provs.add(dst)

    # Ensure every land province is a single 4-CC (fix any 1px fragment from center_x/xc)
    for _ in range(4):
        cstats = um.get_bbox_stats(pgrid, land_provs)
        fixed_d = 0
        for pid, (y0, y1, x0, x1, _, _, _) in cstats.items():
            sub = pgrid[y0 : y1 + 1, x0 : x1 + 1]
            m = (sub == pid).astype(np.uint8)
            cc = np.zeros_like(m, dtype=np.int32)
            nc = lib.label_cc(m.ctypes.data, cc.ctypes.data, m.shape[1], m.shape[0])
            if nc > 1:
                csz = np.bincount(cc.ravel())
                main_c = int(np.argmax(csz[1:]) + 1)
                for cid in range(1, nc + 1):
                    if cid == main_c:
                        continue
                    fy, fx = np.where(cc == cid)
                    for py, px in zip(fy.tolist(), fx.tolist()):
                        gy, gx = y0 + py, x0 + px
                        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                            ny, nx = gy + dy, gx + dx
                            if 0 <= ny < H and 0 <= nx < W and int(pgrid[ny, nx]) != pid and int(pgrid[ny, nx]) in land_provs:
                                pgrid[gy, gx] = pgrid[ny, nx]
                                fixed_d += 1
                                break
        if fixed_d == 0:
            break

    # Recompute coastal flags
    coastal_set: set[int] = set()
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        src = pgrid[max(0, -dy) : H - max(0, dy), max(0, -dx) : W - max(0, dx)]
        nbr = pgrid[max(0, dy) : H - max(0, -dy), max(0, dx) : W - max(0, -dx)]
        mask_c = np.isin(src, list(land_provs)) & np.isin(nbr, list(sea_pids))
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

    Image.fromarray(lut[pgrid], mode="RGB").save(MAP_DIR / "provinces.bmp")
    (MAP_DIR / "definition.csv").write_text("\n".join(";".join(r) for r in final_rows), encoding="utf-8")

    # 6. Seamless state assignment:
    #    - Old states 1..592 get every province with >=50% pixels in old_reg_clean (organic seam!)
    #    - All remaining outer provinces get grouped into BIOME-PURE, 4-connected states (593..N)
    #      matching the exact old 1..592 format (Urban settlements, Forest pastoral, Fields rural)!
    from collections import defaultdict, deque

    new_centroids = compute_centroids(pgrid)
    prov_terrain = {int(r[0]): r[6] for r in final_rows if int(r[0]) in land_provs}

    # Build land province adjacency (both full 4-neighbor and non-river 4-neighbor)
    p_adj: dict[int, set[int]] = defaultdict(set)
    p_adj_noriv: dict[int, set[int]] = defaultdict(set)
    for (s1, s2, r1, r2) in (
        (pgrid[:-1, :], pgrid[1:, :], riv_mask[:-1, :], riv_mask[1:, :]),
        (pgrid[:, :-1], pgrid[:, 1:], riv_mask[:, :-1], riv_mask[:, 1:]),
    ):
        diff = s1 != s2
        a_arr, b_arr = s1[diff].tolist(), s2[diff].tolist()
        nr_arr = (~(r1[diff] | r2[diff])).tolist()
        for a, b, nr in zip(a_arr, b_arr, nr_arr):
            if a in land_provs and b in land_provs:
                p_adj[a].add(b)
                p_adj[b].add(a)
                if nr:
                    p_adj_noriv[a].add(b)
                    p_adj_noriv[b].add(a)

    # Assign provinces overlapping old_reg_clean (>=50% pixels) to old states 1..592
    prov_to_sid: dict[int, int] = {}
    sid_to_provs: dict[int, list[int]] = {s: [] for s in range(1, 593)}
    old_overlap_best: dict[int, tuple[int, int]] = {}  # old_sid -> (best_overlap_px, best_pid)

    ys_l, xs_l = np.where(np.isin(pgrid, list(land_provs)))
    ps_l = pgrid[ys_l, xs_l]
    os_l = old_reg_clean[ys_l, xs_l]
    ord_l = np.argsort(ps_l, kind="mergesort")
    ps_l, os_l = ps_l[ord_l], os_l[ord_l]
    sp_l = np.flatnonzero(np.diff(ps_l)) + 1
    for s_i, e_i in zip(np.concatenate(([0], sp_l)), np.concatenate((sp_l, [len(ps_l)]))):
        pid = int(ps_l[s_i])
        vals = os_l[s_i:e_i]
        total_px = len(vals)
        in_old_vals = vals[vals > 0]
        if len(in_old_vals) > 0:
            top_sid, top_cnt = Counter(in_old_vals.tolist()).most_common(1)[0]
            if top_cnt > old_overlap_best.get(top_sid, (0, -1))[0]:
                old_overlap_best[top_sid] = (top_cnt, pid)
            if len(in_old_vals) * 2 >= total_px:
                prov_to_sid[pid] = int(top_sid)
                sid_to_provs[int(top_sid)].append(pid)

    # Guarantee every old state 1..592 has at least 1 province
    for osid in range(1, 593):
        if not sid_to_provs[osid] and osid in old_overlap_best:
            bp = old_overlap_best[osid][1]
            prev = prov_to_sid.get(bp)
            if prev and prev in sid_to_provs and len(sid_to_provs[prev]) > 1:
                sid_to_provs[prev].remove(bp)
            prov_to_sid[bp] = osid
            sid_to_provs[osid].append(bp)

    # Ensure every old state 1..592 is strictly 1 connected component (reassign any tiny detached province)
    for osid in range(1, 593):
        plist = sid_to_provs[osid]
        if len(plist) <= 1:
            continue
        pset = set(plist)
        seen_c: set[int] = set()
        comps_c: list[list[int]] = []
        for p in plist:
            if p in seen_c:
                continue
            q = deque([p])
            seen_c.add(p)
            comp = [p]
            while q:
                c = q.popleft()
                for nb in p_adj.get(c, ()):
                    if nb in pset and nb not in seen_c:
                        seen_c.add(nb)
                        comp.append(nb)
                        q.append(nb)
            comps_c.append(comp)
        if len(comps_c) > 1:
            comps_c.sort(key=len, reverse=True)
            sid_to_provs[osid] = comps_c[0]
            for detached in comps_c[1:]:
                for dp in detached:
                    # Release back to outer pool (or adjacent same-owner old state)
                    nbr_sids = [prov_to_sid[nb] for nb in p_adj.get(dp, ()) if nb in prov_to_sid and prov_to_sid[nb] != osid]
                    same_own = [ns for ns in nbr_sids if old_states.get(ns, {}).get("owner") == old_states[osid]["owner"]]
                    if same_own:
                        ns = Counter(same_own).most_common(1)[0][0]
                        prov_to_sid[dp] = ns
                        sid_to_provs[ns].append(dp)
                    else:
                        del prov_to_sid[dp]

    # Build biome-pure outer states (593..N) matching exact old 1..592 format!
    outer_provs = land_provs - set(prov_to_sid.keys())
    settlements = sos.extract_osm_settlements(feats, RX0, RY0, RX1, RY1, LON_MIN, LAT_MIN, LON_MAX, LAT_MAX)
    outer_state_dicts, outer_vps = sos.build_biome_pure_outer_states(
        outer_provs, prov_terrain, p_adj, p_adj_noriv, new_centroids, settlements
    )

    state_meta_by_sid: dict[int, dict] = {}
    for osid in range(1, 593):
        state_meta_by_sid[osid] = old_states[osid]
    next_sid = 593
    for odict in outer_state_dicts:
        sid_to_provs[next_sid] = odict["provs"]
        for p in odict["provs"]:
            prov_to_sid[p] = next_sid
        state_meta_by_sid[next_sid] = odict
        next_sid += 1

    active_sids = sorted(s for s, pl in sid_to_provs.items() if pl)
    sid_remap: dict[int, int] = {s: i for i, s in enumerate(active_sids, start=1)}
    total_final_states = len(active_sids)
    assert all(sid_remap[s] == s for s in range(1, 593)), "Old state IDs 1..592 must remain 1..592!"
    print(
        f"Seamless states built: 592 old states (1..592) + {total_final_states - 592} biome-pure outer states "
        f"(urban={sum(1 for d in outer_state_dicts if d['cat']=='city')}, "
        f"forest={sum(1 for d in outer_state_dicts if d['cat']=='pastoral')}, "
        f"fields={sum(1 for d in outer_state_dicts if d['cat']=='rural')}) -> {total_final_states} total."
    )

    # Project VPs: old VPs from 7a7f090 pinned STRICTLY inside their original state 1..592 + outer settlement VPs
    vp_by_new_pid: dict[int, tuple[int, str]] = {}
    vp_pid_remap_old: dict[int, int] = {}
    for osid, ometa in old_states.items():
        cands = [p for p in sid_to_provs[osid] if p in new_centroids]
        for opid, val, comment in ometa["vps"]:
            if opid in old_centroids and cands:
                nx, ny = old_px_to_new_px(*old_centroids[opid])
                npid = min(cands, key=lambda p: (new_centroids[p][0] - nx) ** 2 + (new_centroids[p][1] - ny) ** 2)
                vp_by_new_pid[npid] = (val, comment)
                vp_pid_remap_old[opid] = npid
    for vpid, (val, vname) in outer_vps.items():
        if vpid not in vp_by_new_pid:
            vp_by_new_pid[vpid] = (val, f" # {vname}")

    # Write all mod/history/states/1..total_final_states
    for sf in STATES_DIR.glob("*.txt"):
        sf.unlink()

    used_stems: Counter[str] = Counter()
    state_owner_map: dict[int, str] = {}
    state_mean_xy: dict[int, tuple[float, float]] = {}
    for old_final_sid in active_sids:
        nid = sid_remap[old_final_sid]
        plist = sorted(sid_to_provs[old_final_sid])
        meta = state_meta_by_sid[old_final_sid]

        stem_base = meta["stem"]
        used_stems[stem_base] += 1
        stem_final = stem_base if used_stems[stem_base] == 1 else f"{stem_base}_{used_stems[stem_base]}"
        owner = meta["owner"]
        state_owner_map[nid] = owner

        vp_lines = [f"\t\tvictory_points = {{ {p} {vp_by_new_pid[p][0]} }}{vp_by_new_pid[p][1]}" for p in plist if p in vp_by_new_pid]
        vp_block = ("\n" + "\n".join(vp_lines)) if vp_lines else ""
        content = (
            "state = {\n"
            f"\tid = {nid}\n"
            f'\tname = "STATE_{nid}"\n'
            f"\tstate_category = {meta['cat']}\n"
            f"\tmanpower = {meta['manpower']}\n"
            "\thistory = {\n"
            f"\t\towner = {owner}\n"
            f"\t\tadd_core_of = {owner}\n"
            "\t\tbuildings = {\n"
            f"\t\t\tinfrastructure = {meta['infra']}\n"
            f"\t\t\tarms_factory = {meta['arms']}\n"
            f"\t\t\tindustrial_complex = {meta['ind']}\n"
            "\t\t}"
            f"{vp_block}\n"
            "\t}\n"
            "\tprovinces = {\n"
            f"\t\t{' '.join(str(p) for p in plist)}\n"
            "\t}\n"
            f"\tlocal_supplies = {meta['supplies']}\n"
            "}\n"
        )
        (STATES_DIR / f"{nid}-{stem_final}.txt").write_text(content, encoding="utf-8")

    # 7. Write designated Prut bridge crossings in map/adjacencies.csv using local channel normal
    lake_pids_final = [int(r[0]) for r in final_rows if r[4] == "lake"]
    prut_final_pid = max(lake_pids_final, key=lambda p: int(np.sum(pgrid == p)))
    prut_mask_final = pgrid == prut_final_pid
    ys_pr, xs_pr = np.where(prut_mask_final)
    adj_lines = ["From;To;Type;Through;start_x;start_y;stop_x;stop_y;adjacency_rule_name;Comment"]
    added_pairs: set[tuple[int, int]] = set()
    for bx, by, label in PRUT_BRIDGES:
        d2 = (xs_pr - bx) ** 2 + (ys_pr - by) ** 2
        idx = int(np.argmin(d2))
        px, py = int(xs_pr[idx]), int(ys_pr[idx])
        loc = d2 <= 25 * 25
        pts = np.column_stack([xs_pr[loc] - px, ys_pr[loc] - py]).astype(float)
        _, eigvecs = np.linalg.eigh(pts.T @ pts)
        nx_v, ny_v = eigvecs[:, 0]
        bank_a = bank_b = None
        for step in range(1, 45):
            ax, ay = int(round(px + nx_v * step)), int(round(py + ny_v * step))
            if bank_a is None and 0 <= ay < H and 0 <= ax < W and int(pgrid[ay, ax]) in land_provs:
                bank_a = int(pgrid[ay, ax])
            cx, cy = int(round(px - nx_v * step)), int(round(py - ny_v * step))
            if bank_b is None and 0 <= cy < H and 0 <= cx < W and int(pgrid[cy, cx]) in land_provs:
                bank_b = int(pgrid[cy, cx])
            if bank_a and bank_b:
                break
        if bank_a and bank_b and bank_a != bank_b:
            pair = (min(bank_a, bank_b), max(bank_a, bank_b))
            if pair not in added_pairs:
                added_pairs.add(pair)
                adj_lines.append(f"{bank_a};{bank_b};sea;-1;-1;-1;-1;-1;;{label}")
    adj_lines.append("-1;-1;;-1;-1;-1;-1;-1;-1 ")
    (MAP_DIR / "adjacencies.csv").write_text("\n".join(adj_lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(added_pairs)} designated Prut bridge crossings to map/adjacencies.csv.")

    # 8. Rebuild buildings.txt (all 1..N states at strictly interior pixel + all coastal ports, NO trailing NL!)
    new_centroids = compute_centroids(pgrid)
    prov_to_final_sid = {p: sid_remap[s] for p, s in prov_to_sid.items()}
    bldg_lines: list[str] = []
    for old_final_sid in active_sids:
        nid = sid_remap[old_final_sid]
        plist = sid_to_provs[old_final_sid]
        # Pick centroid of median province in state (guaranteed strictly interior!)
        cxs = [new_centroids[p][0] for p in plist if p in new_centroids]
        cys = [new_centroids[p][1] for p in plist if p in new_centroids]
        mx_avg, my_avg = sum(cxs) / len(cxs), sum(cys) / len(cys)
        state_mean_xy[nid] = (mx_avg, my_avg)
        best_p = min(plist, key=lambda p: (new_centroids[p][0] - mx_avg) ** 2 + (new_centroids[p][1] - my_avg) ** 2)
        bx, by = new_centroids[best_p]
        bz = (H - 1) - by
        for btype in ("industrial_complex", "arms_factory", "air_base", "rocket_site_spawn"):
            bldg_lines.append(f"{nid};{btype};{bx:.2f};10.50;{bz:.2f};0.00;0")

    found_port: dict[int, tuple[int, int, int]] = {}
    for y in range(1, H - 1):
        for x in range(1, W - 1):
            pid = int(pgrid[y, x])
            if pid in coastal_set and pid not in found_port:
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    npid = int(pgrid[ny, nx])
                    if npid in sea_pids:
                        found_port[pid] = (x, (H - 1) - y, npid)
                        break
    assert set(found_port.keys()) == coastal_set, f"Missing coastal ports: {coastal_set - set(found_port.keys())}"
    for pid in sorted(found_port):
        px_x, pz, sea_pid = found_port[pid]
        bldg_lines.append(f"{prov_to_final_sid[pid]};naval_base_spawn;{px_x:.2f};9.50;{pz:.2f};0.00;{sea_pid}")
    (MAP_DIR / "buildings.txt").write_text("\n".join(bldg_lines), encoding="utf-8")

    # 9. Rebuild strategicregions (1..16 land 4x4 grid by STATE centroid so no state splits across SRs + 17-Border Sea.txt)
    sr_dir = MAP_DIR / "strategicregions"
    for f in sr_dir.glob("*.txt"):
        f.unlink()
    sr_buckets: dict[int, list[int]] = {i: [] for i in range(1, 17)}
    for old_final_sid in active_sids:
        nid = sid_remap[old_final_sid]
        mx_s, my_s = state_mean_xy[nid]
        gx = min(3, max(0, int((mx_s - RX0) / ((RX1 - RX0) / 4.0))))
        gy = min(3, max(0, int((my_s - RY0) / ((RY1 - RY0) / 4.0))))
        sr_buckets[gy * 4 + gx + 1].extend(sid_to_provs[old_final_sid])
    for pid in range(1, max_pid + 1):
        if pid in sea_pids or pid in land_provs:
            continue
        cx, cy = new_centroids.get(pid, (W // 2, H // 2))
        gx = min(3, max(0, int((cx - RX0) / ((RX1 - RX0) / 4.0))))
        gy = min(3, max(0, int((cy - RY0) / ((RY1 - RY0) / 4.0))))
        sr_buckets[gy * 4 + gx + 1].append(pid)
    for sr_id in range(1, 17):
        plist_sr = sorted(sr_buckets[sr_id])
        (sr_dir / f"{sr_id}-Prykarpattia_{sr_id}.txt").write_text(
            f"strategic_region={{\n\tid={sr_id}\n\tname=\"STRATEGICREGION_{sr_id}\"\n\tprovinces={{\n\t\t"
            + " ".join(str(p) for p in plist_sr)
            + "\n\t}\n\tweather={\n\t\tperiod={\n\t\t\tbetween={ 0.0 30.11 }\n\t\t\ttemperature={ 5.0 22.0 }\n\t\t\tno_phenomenon=0.600\n\t\t\train_light=0.250\n\t\t\train_heavy=0.100\n\t\t\tsnow=0.050\n\t\t}\n\t}\n}\n",
            encoding="utf-8",
        )
    (sr_dir / "17-Border Sea.txt").write_text(
        "strategic_region={\n\tid=17\n\tname=\"STRATEGICREGION_17\"\n\tnaval_terrain=water_shallow_sea\n\tprovinces={\n\t\t"
        + " ".join(str(p) for p in sorted(sea_pids))
        + "\n\t}\n\tweather={\n\t\tperiod={\n\t\t\tbetween={ 0.0 30.11 }\n\t\t\ttemperature={ 5.0 22.0 }\n\t\t\tno_phenomenon=0.700\n\t\t\train_light=0.200\n\t\t\train_heavy=0.100\n\t\t}\n\t}\n}\n",
        encoding="utf-8",
    )

    # 10. Rebuild supplyareas (1..10 geographic 5x2 grid covering all 1..total_final_states)
    sa_dir = MAP_DIR / "supplyareas"
    for f in sa_dir.glob("*.txt"):
        f.unlink()
    sa_buckets: dict[int, list[int]] = {i: [] for i in range(1, 11)}
    for nid in range(1, total_final_states + 1):
        mx_s, my_s = state_mean_xy[nid]
        gx = min(4, max(0, int((mx_s - RX0) / ((RX1 - RX0) / 5.0))))
        gy = min(1, max(0, int((my_s - RY0) / ((RY1 - RY0) / 2.0))))
        sa_buckets[gy * 5 + gx + 1].append(nid)
    for sa_id in range(1, 11):
        if not sa_buckets[sa_id]:
            continue
        (sa_dir / f"{sa_id}-Prykarpattia_Supply_{sa_id}.txt").write_text(
            f"supply_area={{\n\tid={sa_id}\n\tname=\"SUPPLYAREA_{sa_id}\"\n\tvalue=20\n\tstates={{\n\t\t"
            + " ".join(str(s) for s in sorted(sa_buckets[sa_id]))
            + "\n\t}\n}\n",
            encoding="utf-8",
        )

    # 11. Rebuild unitstacks.txt
    us_lines = []
    for pid in sorted(land_provs):
        cx, cy = new_centroids[pid]
        cz = (H - 1) - cy
        us_lines.append(f"{pid};0;{cx:.2f};10.50;{cz:.2f};0.00;1.00")
    (MAP_DIR / "unitstacks.txt").write_text("\n".join(us_lines) + "\n", encoding="utf-8")

    # 12 & 13. Rebuild railways.txt and supply_nodes.txt cleanly from OSM railway=rail + stations
    import rebuild_railways_from_osm as rro
    rro.rebuild_railways()

    # 14. Restore old country history + OOBs projected by (lon, lat) and verified against owner!
    for cf in (old_dir / "mod/history/countries").glob("*.txt"):
        shutil.copy2(cf, MOD_DIR / "history/countries" / cf.name)
    prov_owner_new = {p: state_owner_map[prov_to_final_sid[p]] for p in land_provs}
    for uf in (old_dir / "mod/history/units").glob("*_1936.txt"):
        txt = uf.read_text(encoding="utf-8", errors="replace")
        def repl_old_loc(m: re.Match[str]) -> str:
            opid = int(m.group(2))
            if opid in old_centroids:
                nx, ny = old_px_to_new_px(*old_centroids[opid])
                return f"{m.group(1)}{nearest_land_pid(pgrid, land_provs, nx, ny)}"
            return m.group(0)
        txt = re.sub(r"(\blocation\s*=\s*)(\d+)", repl_old_loc, txt)
        (MOD_DIR / "history/units" / uf.name).write_text(txt, encoding="utf-8")
    apply_states.update_oob_locations(prov_owner_new, pgrid)

    # Pin all 5 uprising OOBs strictly into their target uprising states (22, 100, 92, 579, 19)
    for ufname, usid in (
        ("LKH_uprising.txt", 22),
        ("MLD_uprising.txt", 100),
        ("SKP_uprising.txt", 92),
        ("SRA_uprising.txt", 579),
        ("UHR_uprising.txt", 19),
    ):
        up = MOD_DIR / "history/units" / ufname
        if up.exists() and usid in sid_to_provs:
            uprovs = sorted(sid_to_provs[usid])
            utxt = up.read_text(encoding="utf-8", errors="replace")
            ucnt = [0]
            def repl_u(m: re.Match[str]) -> str:
                pid_u = uprovs[ucnt[0] % len(uprovs)]
                ucnt[0] += 1
                return f"{m.group(1)}{pid_u}"
            up.write_text(re.sub(r"(\blocation\s*=\s*)(\d+)", repl_u, utxt), encoding="utf-8")

    # 15. Update localisation (preserve old VICTORY_POINTS + STATE_1..592, add all outer VPs & STATE_593..N)
    old_loc = (old_dir / "mod/localisation/english/replace/TST_replace_l_english.yml").read_text(encoding="utf-8-sig")
    old_loc = re.sub(
        r"(VICTORY_POINTS_)(\d+)(:\d+)",
        lambda m: f"{m.group(1)}{vp_pid_remap_old.get(int(m.group(2)), int(m.group(2)))}{m.group(3)}",
        old_loc,
    )
    existing_vp_loc = {int(m.group(1)) for m in re.finditer(r"^\s*VICTORY_POINTS_(\d+):0", old_loc, re.M)}
    existing_s = {int(m.group(1)) for m in re.finditer(r"^\s*STATE_(\d+):0", old_loc, re.M)}
    added = []
    for vpid, (_, vname) in sorted(outer_vps.items()):
        if vpid not in existing_vp_loc:
            added.append(f' VICTORY_POINTS_{vpid}:0 "{vname}"')
    for sf in sorted(STATES_DIR.glob("*.txt"), key=lambda p: int(p.stem.split("-", 1)[0])):
        sid = int(sf.stem.split("-", 1)[0])
        if sid not in existing_s:
            added.append(f' STATE_{sid}:0 "{sf.stem.split("-", 1)[1].replace("_", " ")}"')
    existing_sr = {int(m.group(1)) for m in re.finditer(r"^\s*STRATEGICREGION_(\d+):0", old_loc, re.M)}
    existing_sa = {int(m.group(1)) for m in re.finditer(r"^\s*SUPPLYAREA_(\d+):0", old_loc, re.M)}
    for i in range(1, 17):
        if i not in existing_sr:
            added.append(f' STRATEGICREGION_{i}:0 "Prykarpattia Sector {i}"')
    if 17 not in existing_sr:
        added.append(' STRATEGICREGION_17:0 "Border Sea"')
    for i in range(1, 11):
        if i not in existing_sa:
            added.append(f' SUPPLYAREA_{i}:0 "Prykarpattia Supply {i}"')
    if added:
        old_loc = old_loc.rstrip("\n") + "\n" + "\n".join(added) + "\n"
    (MOD_DIR / "localisation/english/replace/TST_replace_l_english.yml").write_text(old_loc, encoding="utf-8-sig")

    # 16. Final summary & invariants
    stats = um.get_bbox_stats(pgrid, land_provs)
    areas = np.array([a for (_, _, _, _, _, _, a) in stats.values()])
    print(f"DONE! {len(land_provs)} land provs (0..{max_pid}), {total_final_states} states (1..592 old + {total_final_states - 592} expanded).")
    print(f"Area px -> min={areas.min()}, p10={np.percentile(areas, 10):.0f}, median={np.median(areas):.0f}, p90={np.percentile(areas, 90):.0f}, max={areas.max()}")


if __name__ == "__main__":
    main()
