#!/usr/bin/env python3
"""
Helpers for seamless old-to-new map stitching and biome-pure outer state grouping
matching the exact format of the original 1..592 Prykarpattia states:
  - Urban settlements: <Name> or <Name> Center/North/South/West/East (city, VP on center)
  - Forests: <NearestSettlement> Forest [2..] (pastoral, ~9 provs/state)
  - Fields:  <NearestSettlement> Fields [2..] (rural, ~6 provs/state)
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict, deque
from pathlib import Path

import numpy as np

# Official Ukrainian -> Latin transliteration (Cabinet of Ministers of Ukraine 2010)
_UKR_MAP = {
    "А": "A", "Б": "B", "В": "V", "Г": "H", "Ґ": "G", "Д": "D", "Е": "E",
    "Є": "Ye", "Ж": "Zh", "З": "Z", "И": "Y", "І": "I", "Ї": "Yi", "Й": "Y",
    "К": "K", "Л": "L", "М": "M", "Н": "N", "О": "O", "П": "P", "Р": "R",
    "С": "S", "Т": "T", "У": "U", "Ф": "F", "Х": "Kh", "Ц": "Ts", "Ч": "Ch",
    "Ш": "Sh", "Щ": "Shch", "Ю": "Yu", "Я": "Ya", "Ь": "", "'": "", "’": "",
    "а": "a", "б": "b", "в": "v", "г": "h", "ґ": "g", "д": "d", "е": "e",
    "є": "ie", "ж": "zh", "з": "z", "и": "y", "і": "i", "ї": "i", "й": "i",
    "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts", "ч": "ch",
    "ш": "sh", "щ": "shch", "ю": "iu", "я": "ia", "ь": "",
}


def translit_uk(text: str) -> str:
    out = []
    for i, ch in enumerate(text):
        if i == 0 or text[i - 1] in " -":
            if ch == "є":
                out.append("ye")
                continue
            if ch == "ї":
                out.append("yi")
                continue
            if ch == "ю":
                out.append("yu")
                continue
            if ch == "я":
                out.append("ya")
                continue
        out.append(_UKR_MAP.get(ch, ch))
    s = "".join(out).strip()
    s = re.sub(r"[^A-Za-z0-9 \-]", "", s)
    s = re.sub(r"\s+", " ", s)
    return s or "Prykarpattia"


def extract_osm_settlements(
    feats: list[dict],
    rx0: int,
    ry0: int,
    rx1: int,
    ry1: int,
    lon_min: float,
    lat_min: float,
    lon_max: float,
    lat_max: float,
) -> list[dict]:
    """Extract all OSM city/town/village/hamlet points inside the land rectangle."""
    settlements: list[dict] = []
    for feat in feats:
        p = feat.get("properties") or {}
        g = feat.get("geometry") or {}
        pl = p.get("place")
        if pl not in ("city", "town", "village", "hamlet") or g.get("type") != "Point":
            continue
        lon, lat = g["coordinates"][:2]
        if not (lon_min <= lon <= lon_max and lat_min <= lat <= lat_max):
            continue
        x = rx0 + (lon - lon_min) / (lon_max - lon_min) * (rx1 - rx0)
        y = ry0 + (lat_max - lat) / (lat_max - lat_min) * (ry1 - ry0)
        raw_en = p.get("name:en") or p.get("int_name") or ""
        raw_uk = p.get("name") or ""
        name_en = re.sub(r"[^A-Za-z0-9 \-]", "", raw_en).strip() if raw_en else translit_uk(raw_uk)
        if not name_en:
            continue
        settlements.append(
            {
                "name": name_en,
                "stem": name_en.replace(" ", "_"),
                "place": pl,
                "x": float(x),
                "y": float(y),
            }
        )
    return settlements


def build_seamless_prov_gen_grid(
    old_reg: np.ndarray,
    in_old_bbox: np.ndarray,
    is_land: np.ndarray,
    riv_mask: np.ndarray,
    terr: np.ndarray,
    lib,
    um,
) -> np.ndarray:
    """
    Build the region grid passed to generate_vanilla_provinces so that:
      1. Interior old states (1..592) keep exact borders.
      2. Outer territory is split into organic biome-pure, river-bounded macro-regions (~3400 px).
      3. Any outer macro-region touching the artificial rectangular in_old_bbox seam is FLOODED
         by the adjacent perimeter old states (1..592) along the seam, completely erasing the
         straight horizontal/vertical rectangular wall from prov_gen_grid so provinces generate
         100% seamlessly across the old-to-new boundary!
    """
    H, W = old_reg.shape
    prov_gen = old_reg.copy()

    # Build river-bounded organic outer macro-regions (~3600 px) WITHOUT hard biome pre-cuts!
    # Priority 1: compact vanilla shape (no thin snakes/C-hooks around narrow forest/urban strips)
    # Priority 2: strict river separation
    # Priority 3: soft biome affinity inside Lloyd-Voronoi (terr_sub)
    outer_mask = is_land & (~in_old_bbox)
    next_outer_reg = 20000
    outer_ids: set[int] = set()

    bm = outer_mask & (~riv_mask)
    bm_u8 = np.ascontiguousarray(bm, dtype=np.uint8)
    cc = np.zeros((H, W), dtype=np.int32)
    lib.label_cc(bm_u8.ctypes.data, cc.ctypes.data, W, H)
    csz = np.bincount(cc.ravel())
    ys_c, xs_c = np.where(cc > 0)
    if len(ys_c) > 0:
        cs_c = cc[ys_c, xs_c]
        ord_c = np.argsort(cs_c, kind="mergesort")
        cs_c, ys_c, xs_c = cs_c[ord_c], ys_c[ord_c], xs_c[ord_c]
        sp_c = np.flatnonzero(np.diff(cs_c)) + 1
        for s_i, e_i in zip(np.concatenate(([0], sp_c)), np.concatenate((sp_c, [len(cs_c)]))):
            cid = int(cs_c[s_i])
            area = int(csz[cid])
            if area < 60:
                continue
            y0, y1 = int(ys_c[s_i:e_i].min()), int(ys_c[s_i:e_i].max())
            x0, x1 = int(xs_c[s_i:e_i].min()), int(xs_c[s_i:e_i].max())
            sub_m = cc[y0 : y1 + 1, x0 : x1 + 1] == cid
            sub_t = terr[y0 : y1 + 1, x0 : x1 + 1]
            k_macro = max(1, int(round(area / 3600.0)))
            if k_macro == 1:
                local_m = sub_m.astype(np.int32)
            else:
                sub_small = sub_m[::2, ::2]
                t_small = sub_t[::2, ::2]
                lbl_s = um.lloyd_partition_component(sub_small, k_macro, lib, terr_sub=t_small, n_iters=6)
                local_m = np.repeat(np.repeat(lbl_s, 2, axis=0), 2, axis=1)[: sub_m.shape[0], : sub_m.shape[1]]
                local_m = np.where(sub_m, local_m, 0)
                for _ in range(4):
                    holes_m = sub_m & (local_m == 0)
                    if not np.any(holes_m):
                        break
                    nb_m = np.zeros_like(local_m)
                    for src, dst in (
                        (local_m[:-1, :], nb_m[1:, :]),
                        (local_m[1:, :], nb_m[:-1, :]),
                        (local_m[:, :-1], nb_m[:, 1:]),
                        (local_m[:, 1:], nb_m[:, :-1]),
                    ):
                        mm = (dst == 0) & (src > 0)
                        dst[mm] = src[mm]
                    local_m[holes_m] = nb_m[holes_m]
            for mid in np.unique(local_m):
                if mid <= 0:
                    continue
                mm = local_m == mid
                prov_gen[y0 : y1 + 1, x0 : x1 + 1][mm] = next_outer_reg
                outer_ids.add(next_outer_reg)
                next_outer_reg += 1

    # Fill tiny outer land pixels (rivers / <40px specks) into nearest outer region
    for _ in range(40):
        holes = outer_mask & (prov_gen == 0)
        if not np.any(holes):
            break
        nb = np.zeros_like(prov_gen)
        for src, dst in (
            (prov_gen[:-1, :], nb[1:, :]),
            (prov_gen[1:, :], nb[:-1, :]),
            (prov_gen[:, :-1], nb[:, 1:]),
            (prov_gen[:, 1:], nb[:, :-1]),
        ):
            m = (dst == 0) & (src >= 20000)
            dst[m] = src[m]
        filled = holes & (nb >= 20000)
        if not np.any(filled):
            break
        prov_gen[filled] = nb[filled]

    # SEAM REMOVAL: find every outer macro-region (>=20000) that touches an old state (1..592)
    # across non-river pixels along the rectangular in_old_bbox edge, and flood it from those
    # touching old states so the artificial straight rectangular wall disappears completely!
    seam_outer_ids: set[int] = set()
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        s1 = prov_gen[max(0, -dy) : H - max(0, dy), max(0, -dx) : W - max(0, dx)]
        s2 = prov_gen[max(0, dy) : H - max(0, -dy), max(0, dx) : W - max(0, -dx)]
        r1 = riv_mask[max(0, -dy) : H - max(0, dy), max(0, -dx) : W - max(0, dx)]
        r2 = riv_mask[max(0, dy) : H - max(0, -dy), max(0, dx) : W - max(0, -dx)]
        touch = (s1 >= 20000) & (s2 >= 1) & (s2 <= 592) & (~r1) & (~r2)
        if np.any(touch):
            seam_outer_ids.update(int(x) for x in np.unique(s1[touch]))

    if seam_outer_ids:
        seam_mask = np.isin(prov_gen, list(seam_outer_ids))
        # Clear seam_outer_ids and flood outward from adjacent old states (1..592) strictly inside seam_mask
        prov_gen[seam_mask] = 0
        for _ in range(160):
            rem = seam_mask & (prov_gen == 0)
            if not np.any(rem):
                break
            nb = np.zeros_like(prov_gen)
            for src, dst in (
                (prov_gen[:-1, :], nb[1:, :]),
                (prov_gen[1:, :], nb[:-1, :]),
                (prov_gen[:, :-1], nb[:, 1:]),
                (prov_gen[:, 1:], nb[:, :-1]),
            ):
                m = (dst == 0) & (src >= 1) & (src <= 592)
                dst[m] = src[m]
            filled = rem & (nb > 0)
            if not np.any(filled):
                break
            prov_gen[filled] = nb[filled]
        # Any tiny unreachable pocket in seam_mask gets filled from any neighbor
        for _ in range(40):
            rem = is_land & (prov_gen == 0)
            if not np.any(rem):
                break
            nb = np.zeros_like(prov_gen)
            for src, dst in (
                (prov_gen[:-1, :], nb[1:, :]),
                (prov_gen[1:, :], nb[:-1, :]),
                (prov_gen[:, :-1], nb[:, 1:]),
                (prov_gen[:, 1:], nb[:, :-1]),
            ):
                m = (dst == 0) & (src > 0)
                dst[m] = src[m]
            prov_gen[rem] = nb[rem]

    print(
        f"Seamless prov_gen_grid: dissolved {len(seam_outer_ids)} seam-bordering outer regions "
        f"(total outer biome macro-regions: {len(outer_ids)})."
    )
    return prov_gen


def _split_connected_provinces(
    provs: list[int],
    p_adj: dict[int, set[int]],
    centroids: dict[int, tuple[float, float]],
    target_size: int,
) -> list[list[int]]:
    """
    Partition a connected set of provinces into compact, strictly 4-connected clusters
    of ~target_size provinces each using k-means + multi-source BFS on the province graph.
    """
    n = len(provs)
    k = max(1, int(round(n / float(target_size))))
    if k <= 1 or n <= target_size + 2:
        return [sorted(provs)]

    pset = set(provs)
    pts = np.array([centroids[p] for p in provs], dtype=np.float64)
    # Farthest-point seeding for well-spaced cluster centers
    cy, cx = pts[:, 1].mean(), pts[:, 0].mean()
    d0 = (pts[:, 0] - cx) ** 2 + (pts[:, 1] - cy) ** 2
    seeds = [int(np.argmax(d0))]
    min_d2 = np.full(n, 1e18)
    for _ in range(k - 1):
        sx, sy = pts[seeds[-1]]
        d2 = (pts[:, 0] - sx) ** 2 + (pts[:, 1] - sy) ** 2
        np.minimum(min_d2, d2, out=min_d2)
        seeds.append(int(np.argmax(min_d2)))

    # 6 iterations of k-means on province centroids to get balanced seed provinces
    centers = pts[seeds].copy()
    for _ in range(6):
        dx = pts[:, 0:1] - centers[None, :, 0]
        dy = pts[:, 1:2] - centers[None, :, 1]
        lbl = np.argmin(dx * dx + dy * dy, axis=1)
        for ci in range(k):
            cm = lbl == ci
            if np.any(cm):
                centers[ci] = pts[cm].mean(axis=0)

    # Pick the closest actual province to each center as the multi-source BFS seed
    seed_provs: list[int] = []
    used_seeds: set[int] = set()
    for ci in range(k):
        d2 = (pts[:, 0] - centers[ci, 0]) ** 2 + (pts[:, 1] - centers[ci, 1]) ** 2
        for idx in np.argsort(d2):
            p = provs[int(idx)]
            if p not in used_seeds:
                seed_provs.append(p)
                used_seeds.add(p)
                break

    # Multi-source BFS on p_adj restricted to pset -> GUARANTEES every cluster is 100% connected!
    owner: dict[int, int] = {}
    q: deque[int] = deque()
    for ci, sp in enumerate(seed_provs):
        owner[sp] = ci
        q.append(sp)
    while q:
        cur = q.popleft()
        ci = owner[cur]
        cx_c, cy_c = centers[ci]
        # Visit neighbors closest to cluster center first for compact shapes
        nbs = [nb for nb in p_adj.get(cur, ()) if nb in pset and nb not in owner]
        nbs.sort(key=lambda nb: (centroids[nb][0] - cx_c) ** 2 + (centroids[nb][1] - cy_c) ** 2)
        for nb in nbs:
            if nb not in owner:
                owner[nb] = ci
                q.append(nb)

    clusters: dict[int, list[int]] = defaultdict(list)
    for p in provs:
        clusters[owner.get(p, 0)].append(p)
    return [sorted(v) for v in clusters.values() if v]


def build_biome_pure_outer_states(
    outer_provs: set[int],
    prov_terrain: dict[int, str],
    p_adj: dict[int, set[int]],
    p_adj_noriv: dict[int, set[int]],
    centroids: dict[int, tuple[float, float]],
    settlements: list[dict],
) -> tuple[list[dict], dict[int, tuple[int, str]]]:
    """
    Group all outer land provinces into biome-pure, 4-connected states matching the exact
    format of old states 1..592 (Urban settlements, Forest pastoral, Fields rural).
    Returns (list of state dicts, {vp_pid: (vp_val, vp_name)}).
    """
    states_out: list[dict] = []
    outer_vps: dict[int, tuple[int, str]] = {}

    def nearest_settlement(plist: list[int]) -> dict:
        mx = sum(centroids[p][0] for p in plist) / len(plist)
        my = sum(centroids[p][1] for p in plist) / len(plist)
        return min(settlements, key=lambda s: (s["x"] - mx) ** 2 + (s["y"] - my) ** 2)

    def connected_components(pset: set[int], graph: dict[int, set[int]]) -> list[list[int]]:
        seen: set[int] = set()
        comps: list[list[int]] = []
        for p in sorted(pset):
            if p in seen:
                continue
            q = deque([p])
            seen.add(p)
            comp = [p]
            while q:
                c = q.popleft()
                for nb in graph.get(c, ()):
                    if nb in pset and nb not in seen:
                        seen.add(nb)
                        comp.append(nb)
                        q.append(nb)
            comps.append(comp)
        return comps

    # 1. URBAN states (pure urban provinces, split cleanly by rivers and directional sectors if large)
    urban_set = {p for p in outer_provs if prov_terrain.get(p) == "urban"}
    assigned_settlement_vp: set[str] = set()
    for comp in connected_components(urban_set, p_adj_noriv):
        st = nearest_settlement(comp)
        mx_all = sum(centroids[p][0] for p in comp) / len(comp)
        my_all = sum(centroids[p][1] for p in comp) / len(comp)
        sub_clusters = _split_connected_provinces(comp, p_adj_noriv, centroids, target_size=8) if len(comp) > 12 else [comp]
        for sub in sub_clusters:
            sx = sum(centroids[p][0] for p in sub) / len(sub)
            sy = sum(centroids[p][1] for p in sub) / len(sub)
            if len(sub_clusters) == 1:
                stem = st["stem"]
            else:
                dx, dy = sx - mx_all, sy - my_all
                if math.hypot(dx, dy) < 12:
                    suffix = "Center"
                elif abs(dx) > abs(dy):
                    suffix = "East" if dx > 0 else "West"
                else:
                    suffix = "South" if dy > 0 else "North"
                stem = f"{st['stem']}_{suffix}"
            is_town = st["place"] in ("city", "town")
            states_out.append(
                {
                    "provs": sorted(sub),
                    "stem": stem,
                    "owner": "OTN",
                    "cat": "city",
                    "manpower": (24000 if is_town else 12000) + len(sub) * 600,
                    "infra": 3 if is_town else 2,
                    "arms": 0,
                    "ind": 1 if (is_town and len(sub) >= 6) else 0,
                    "supplies": "0.0",
                }
            )
            # Add settlement VP once on the province closest to the settlement center
            if st["name"] not in assigned_settlement_vp:
                best_vp = min(sub, key=lambda p: (centroids[p][0] - st["x"]) ** 2 + (centroids[p][1] - st["y"]) ** 2)
                dist_st = math.hypot(centroids[best_vp][0] - st["x"], centroids[best_vp][1] - st["y"])
                if dist_st <= 45:
                    vp_val = 10 if st["place"] == "city" else (5 if st["place"] == "town" else 2)
                    outer_vps[best_vp] = (vp_val, st["name"])
                    assigned_settlement_vp.add(st["name"])

    # 2. FOREST states (pure forest provinces, ~9 provs/state, pastoral)
    forest_set = {p for p in outer_provs if prov_terrain.get(p) == "forest"}
    for comp in connected_components(forest_set, p_adj_noriv):
        sub_clusters = _split_connected_provinces(comp, p_adj_noriv, centroids, target_size=9) if len(comp) > 12 else [comp]
        for sub in sub_clusters:
            st = nearest_settlement(sub)
            states_out.append(
                {
                    "provs": sorted(sub),
                    "stem": f"{st['stem']}_Forest",
                    "owner": "OTN",
                    "cat": "pastoral",
                    "manpower": 3000 + len(sub) * 250,
                    "infra": 1,
                    "arms": 0,
                    "ind": 0,
                    "supplies": "0.0",
                }
            )

    # 3. FIELDS states (pure plains provinces, ~6 provs/state, rural)
    plains_set = outer_provs - urban_set - forest_set
    for comp in connected_components(plains_set, p_adj_noriv):
        sub_clusters = _split_connected_provinces(comp, p_adj_noriv, centroids, target_size=6) if len(comp) > 9 else [comp]
        for sub in sub_clusters:
            st = nearest_settlement(sub)
            states_out.append(
                {
                    "provs": sorted(sub),
                    "stem": f"{st['stem']}_Fields",
                    "owner": "OTN",
                    "cat": "rural",
                    "manpower": 6000 + len(sub) * 400,
                    "infra": 2,
                    "arms": 0,
                    "ind": 0,
                    "supplies": "0.0",
                }
            )

    # 4. Eliminate tiny micro-states (< 4 provinces) by merging into best adjacent outer state!
    #    Priority: (a) adjacent same-biome outer state (even across a small stream for villages),
    #              (b) adjacent outer state on same river bank,
    #              (c) any adjacent outer state (smallest resulting size).
    prov_to_oidx: dict[int, int] = {}
    for idx, sd in enumerate(states_out):
        for p in sd["provs"]:
            prov_to_oidx[p] = idx

    for _pass in range(6):
        merged_any = False
        # Process smallest states first (1-prov, then 2-prov, then 3-prov)
        order_idx = sorted(range(len(states_out)), key=lambda i: len(states_out[i]["provs"]))
        for idx in order_idx:
            sd = states_out[idx]
            provs = sd["provs"]
            if not provs or len(provs) >= 4:
                continue
            # Keep standalone 3-prov village if it has a VP, merge everything <3 and all non-VP <4
            has_vp = any(p in outer_vps for p in provs)
            if has_vp and len(provs) >= 3:
                continue

            same_biome_nbrs: Counter[int] = Counter()
            same_bank_nbrs: Counter[int] = Counter()
            any_nbrs: Counter[int] = Counter()
            for p in provs:
                for nb in p_adj.get(p, ()):
                    nidx = prov_to_oidx.get(nb)
                    if nidx is None or nidx == idx or not states_out[nidx]["provs"]:
                        continue
                    any_nbrs[nidx] += 1
                    if nb in p_adj_noriv.get(p, ()):
                        same_bank_nbrs[nidx] += 1
                    if states_out[nidx]["cat"] == sd["cat"]:
                        same_biome_nbrs[nidx] += 1

            cands = same_biome_nbrs if same_biome_nbrs else (same_bank_nbrs if same_bank_nbrs else any_nbrs)
            if not cands:
                continue
            # Prefer neighbor with smallest province count (keeps states balanced, avoids giant blobs)
            target_idx = min(cands.keys(), key=lambda ni: (len(states_out[ni]["provs"]), -cands[ni]))
            states_out[target_idx]["provs"] = sorted(states_out[target_idx]["provs"] + provs)
            for p in provs:
                prov_to_oidx[p] = target_idx
            sd["provs"] = []
            merged_any = True
        if not merged_any:
            break

    states_out = [sd for sd in states_out if sd["provs"]]
    return states_out, outer_vps
