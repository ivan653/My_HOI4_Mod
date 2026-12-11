#!/usr/bin/env python3
"""
Apply real 2001 Ukrainian Census populations (x10) to all states in
mod/history/states/, distributed by biome density ratios:
  1. Urban / city biome               = 1.00
  2. Fields biome adjacent to urban   = 0.30
  3. Other fields biome               = 0.05
  4. Forest biome                     = 0.01
"""

from __future__ import annotations

import csv
import re
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
MOD = ROOT / "mod"
MAP_DIR = MOD / "map"
STATES_DIR = MOD / "history" / "states"

# 2001 Ukrainian Census population for all 37 settlements on the map
CENSUS_2001: dict[str, int] = {
    "Otyniia": 5327,
    "Havrylivka": 2767,
    "Uhornyky": 2660,
    "Lisnyi_Khlibychyn": 2368,
    "Korshiv": 2365,
    "Strupkiv": 1895,
    "Vorona": 1860,
    "Paryshche": 1748,
    "Volosiv": 1601,
    "Cheremkhiv": 1418,
    "Torhovytsia": 1412,
    "Holoskiv": 1373,
    "Vynohrad": 1318,
    "Bortnyky": 1164,
    "Kaminne": 1107,
    "Prybyliv": 1053,
    "Kazaniv": 1030,
    "Serednii_Maidan": 874,
    "Zakrivtsi": 843,
    "Puzhnyky": 833,
    "Lisky": 775,
    "Hrabych": 589,
    "Babianka": 517,
    "Skopivka": 447,
    "Nyzhnia_Velesnytsia": 361,
    "Molodyliv": 353,
    "Bohorodychyn": 338,
    "Vyshnivtsi": 258,
    "Hlyboka": 255,
    "Hlynky": 184,
    "Khorosna": 146,
    "Sidlyshche": 117,
    "Mykhalkiv": 106,
    "Bodnariv": 100,
    "Stanislavivka": 99,
    "Nova_Lypivka": 71,
    "Kubaivka": 53,
}

SCALE_MULT = 10
BIOME_WEIGHT = {
    "urban": 1.0,
    "fields_adj": 0.3,
    "fields": 0.05,
    "forest": 0.01,
}


def extract_settlement(stem: str) -> str | None:
    name = stem.split("-", 1)[1] if "-" in stem else stem
    for key in sorted(CENSUS_2001.keys(), key=len, reverse=True):
        if name == key or name.startswith(key + "_"):
            return key
    return None


def main() -> None:
    rgb_to_prov: dict[tuple[int, int, int], int] = {}
    prov_terrain: dict[int, str] = {}
    with (MAP_DIR / "definition.csv").open("r", encoding="utf-8", errors="replace") as f:
        for row in csv.reader(f, delimiter=";"):
            if len(row) < 7:
                continue
            pid = int(row[0])
            rgb_to_prov[(int(row[1]), int(row[2]), int(row[3]))] = pid
            prov_terrain[pid] = row[6].strip().lower()

    prov_img = np.array(Image.open(MAP_DIR / "provinces.bmp").convert("RGB"))
    h, w, _ = prov_img.shape
    packed = (
        (prov_img[:, :, 0].astype(np.int32) << 16)
        | (prov_img[:, :, 1].astype(np.int32) << 8)
        | prov_img[:, :, 2].astype(np.int32)
    )
    ucols, inv = np.unique(packed, return_inverse=True)
    c2p = np.zeros(len(ucols), dtype=np.int32)
    for i, c in enumerate(ucols.tolist()):
        c2p[i] = rgb_to_prov.get(((c >> 16) & 255, (c >> 8) & 255, c & 255), 0)
    pgrid = c2p[inv].reshape(h, w)

    # Parse all states
    states: dict[int, dict] = {}
    prov_to_state: dict[int, int] = {}
    for sf in sorted(STATES_DIR.glob("*.txt")):
        txt = sf.read_text(encoding="utf-8", errors="replace")
        sid = int(re.search(r"\bid\s*=\s*(\d+)", txt).group(1))  # type: ignore[union-attr]
        owner = re.search(r"\bowner\s*=\s*([A-Z0-9]{3})", txt).group(1)  # type: ignore[union-attr]
        provs = [
            int(t)
            for t in re.search(r"provinces\s*=\s*\{([^}]*)\}", txt, re.S).group(1).split()  # type: ignore[union-attr]
            if t.isdigit()
        ]
        settlement = extract_settlement(sf.stem)
        t_counts = Counter(prov_terrain.get(p, "plains") for p in provs)
        top_t = t_counts.most_common(1)[0][0]
        if top_t == "urban":
            base_biome = "urban"
        elif top_t == "forest":
            base_biome = "forest"
        else:
            base_biome = "fields"
        states[sid] = {
            "path": sf,
            "txt": txt,
            "owner": owner,
            "settlement": settlement,
            "provs": provs,
            "base_biome": base_biome,
        }
        for p in provs:
            prov_to_state[p] = sid

    max_p = max(prov_to_state.keys())
    p2s = np.zeros(max_p + 1, dtype=np.int32)
    for p, s in prov_to_state.items():
        p2s[p] = s
    sgrid = p2s[np.minimum(pgrid, max_p)]
    sgrid[pgrid > max_p] = 0

    # State pixel areas and adjacency
    sids_arr, s_areas = np.unique(sgrid, return_counts=True)
    area_map = {int(s): int(c) for s, c in zip(sids_arr, s_areas) if s > 0}

    adj: dict[int, set[int]] = {s: set() for s in states}
    dv = sgrid[:-1, :] != sgrid[1:, :]
    for a, b in zip(sgrid[:-1, :][dv].tolist(), sgrid[1:, :][dv].tolist()):
        if a > 0 and b > 0:
            adj[a].add(b)
            adj[b].add(a)
    dh = sgrid[:, :-1] != sgrid[:, 1:]
    for a, b in zip(sgrid[:, :-1][dh].tolist(), sgrid[:, 1:][dh].tolist()):
        if a > 0 and b > 0:
            adj[a].add(b)
            adj[b].add(a)

    urban_sids = {s for s, m in states.items() if m["base_biome"] == "urban"}
    for sid, meta in states.items():
        if meta["base_biome"] == "fields" and (adj[sid] & urban_sids):
            meta["biome"] = "fields_adj"
        else:
            meta["biome"] = meta["base_biome"]
        meta["area"] = area_map.get(sid, 1)

    # Resolve any non-settlement states (e.g. Mine_*) to an adjacent state's settlement
    for sid, meta in states.items():
        if meta["settlement"] is None:
            same_owner = [states[n]["settlement"] for n in adj[sid] if states[n]["settlement"] and states[n]["owner"] == meta["owner"]]
            any_nb = [states[n]["settlement"] for n in adj[sid] if states[n]["settlement"]]
            candidates = same_owner or any_nb
            if not candidates:
                raise KeyError(f"Cannot infer settlement for state {sid} ({meta['path'].stem})")
            meta["settlement"] = Counter(candidates).most_common(1)[0][0]

    # Group states by settlement and distribute census_2001 * 10
    by_settlement: dict[str, list[int]] = {}
    for sid, meta in states.items():
        by_settlement.setdefault(meta["settlement"], []).append(sid)

    biome_counts = Counter(m["biome"] for m in states.values())
    country_pop: Counter[str] = Counter()
    total_pop = 0

    for settlement, sids in sorted(by_settlement.items()):
        target = CENSUS_2001[settlement] * SCALE_MULT
        weights = [BIOME_WEIGHT[states[s]["biome"]] * states[s]["area"] for s in sids]
        w_sum = sum(weights)
        allocs = [max(10, int(round(target * w / w_sum))) for w in weights]
        # Adjust rounding diff on largest state of this settlement
        diff = target - sum(allocs)
        best_i = max(range(len(sids)), key=lambda i: allocs[i])
        allocs[best_i] = max(10, allocs[best_i] + diff)

        for sid, mp in zip(sids, allocs):
            meta = states[sid]
            new_txt = re.sub(r"(\bmanpower\s*=\s*)\d+", rf"\g<1>{mp}", meta["txt"], count=1)
            meta["path"].write_text(new_txt, encoding="utf-8")
            country_pop[meta["owner"]] += mp
            total_pop += mp

    print(f"Updated manpower for {len(states)} states across {len(by_settlement)} settlements.")
    print(f"Biome breakdown: {dict(biome_counts)}")
    print(f"Total map population: {total_pop:,}")
    print("Population by country:")
    for tag, pop in country_pop.most_common():
        print(f"  {tag}: {pop:,}")


if __name__ == "__main__":
    main()
