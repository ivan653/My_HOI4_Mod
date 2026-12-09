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
from collections import Counter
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


def main() -> None:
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
    c2p = np.zeros(len(ucols), dtype=np.int32)
    for i, c in enumerate(ucols.tolist()):
        c2p[i] = rgb_to_prov.get(((c >> 16) & 255, (c >> 8) & 255, c & 255), 0)
    pgrid1x = c2p[inv].reshape(h1, w1)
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
            parent_sid = ov.most_common(1)[0][0]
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

    # Update buildings.txt
    bldg_path = MAP_DIR / "buildings.txt"
    if bldg_path.exists():
        seen_bldg: set[tuple[int, str]] = set()
        new_bldg_lines: list[str] = []
        for line in bldg_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            parts = line.split(";")
            if parts[0].isdigit():
                osid = int(parts[0])
                nsid = old_to_new.get(osid)
                if nsid is None:
                    continue
                key = (nsid, parts[1])
                if key in seen_bldg:
                    continue
                seen_bldg.add(key)
                parts[0] = str(nsid)
                new_bldg_lines.append(";".join(parts))
            else:
                new_bldg_lines.append(line)
        bldg_path.write_text("\n".join(new_bldg_lines) + "\n", encoding="utf-8")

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

    print(f"Rebuilt {total_new} states from countries_map.png (covering {len(prov_to_reg)} land provinces).")


if __name__ == "__main__":
    main()
