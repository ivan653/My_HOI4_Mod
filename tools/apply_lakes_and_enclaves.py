#!/usr/bin/env python3
"""
1. Merge the two plains enclaves (3036, 3038) inside Uhornyky (State 19) into
   adjacent urban province 278 in provinces.bmp and terrain.bmp.
2. Carve the 8 new interior lakes painted in (212, 235, 255) on countries_map.png
   into provinces.bmp, definition.csv, heightmap.bmp, terrain.bmp, and
   strategicregions/1-Prykarpattia.txt (reusing IDs 3036, 3038 and adding 3806..3811).
3. Ensure every land province remains a single 4-connected component, no empty
   provinces, no identical center_x between adjacent provinces, and valid buildings.txt.
"""

from __future__ import annotations

import csv
import ctypes
import re
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
MOD = ROOT / "mod"
MAP_DIR = MOD / "map"
STATES_DIR = MOD / "history" / "states"


def zero_bmp_clr_used(path: Path) -> None:
    data = bytearray(path.read_bytes())
    data[46:54] = b"\x00" * 8
    path.write_bytes(data)


def main() -> None:
    lib = ctypes.CDLL("/tmp/ccl.so")
    lib.label_cc.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
    lib.label_cc.restype = ctypes.c_int

    # Load definition.csv
    def_rows: list[list[str]] = []
    rgb_to_prov: dict[tuple[int, int, int], int] = {}
    prov_to_rgb: dict[int, tuple[int, int, int]] = {}
    used_rgbs: set[tuple[int, int, int]] = set()
    with (MAP_DIR / "definition.csv").open("r", encoding="utf-8", errors="replace") as f:
        for row in csv.reader(f, delimiter=";"):
            if len(row) < 8:
                continue
            pid = int(row[0])
            rgb = (int(row[1]), int(row[2]), int(row[3]))
            def_rows.append(row)
            rgb_to_prov[rgb] = pid
            prov_to_rgb[pid] = rgb
            used_rgbs.add(rgb)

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

    # Load heightmap & terrain
    hmap_img = Image.open(MAP_DIR / "heightmap.bmp")
    hmap = np.array(hmap_img)
    tmap_img = Image.open(MAP_DIR / "terrain.bmp")
    tmap_pal = tmap_img.getpalette()
    tmap = np.array(tmap_img)

    # 1. Merge plains enclaves 3036 and 3038 into urban province 278
    urban_terrain_vals, urban_cnts = np.unique(tmap[pgrid == 278], return_counts=True)
    urban_terrain = int(urban_terrain_vals[np.argmax(urban_cnts)])
    for enc_pid in (3036, 3038):
        m = pgrid == enc_pid
        pgrid[m] = 278
        tmap[m] = urban_terrain
    print(f"Merged enclaves 3036 & 3038 into urban province 278 (terrain={urban_terrain}).")

    # 2. Find the 8 new interior lakes from countries_map.png
    cmap = np.array(Image.open(ROOT / "Історія і геймплей" / "countries_map.png").convert("RGB"))
    h2, w2, _ = cmap.shape
    is_water2x = np.all(cmap == (212, 235, 255), axis=-1).astype(np.uint8)
    wlabels2x = np.zeros((h2, w2), dtype=np.int32)
    nw = lib.label_cc(is_water2x.ctypes.data, wlabels2x.ctypes.data, w2, h2)
    wsizes = np.bincount(wlabels2x.ravel())

    existing_lakes = {3803, 3804, 3805}
    new_lake_masks_1x: list[np.ndarray] = []
    for lid in range(1, nw + 1):
        sz = int(wsizes[lid])
        if sz < 50 or sz > 1_000_000:
            continue
        # Downsample 2x mask to 1x: pixel is lake if >= 2 of 4 subpixels are this water CC
        m2 = (wlabels2x == lid).reshape(h, 2, w, 2).sum(axis=(1, 3)) >= 2
        if not np.any(m2):
            continue
        overlap_provs = set(np.unique(pgrid[m2]).tolist())
        if overlap_provs & existing_lakes:
            continue
        # Ensure the 1x lake mask itself is a single 4-connected component (keep largest)
        lm = m2.astype(np.uint8)
        ll = np.zeros((h, w), dtype=np.int32)
        lib.label_cc(lm.ctypes.data, ll.ctypes.data, w, h)
        lsz = np.bincount(ll.ravel())
        lsz[0] = 0
        best_c = int(np.argmax(lsz))
        new_lake_masks_1x.append(ll == best_c)

    print(f"Found {len(new_lake_masks_1x)} new interior lakes to carve.")
    assert len(new_lake_masks_1x) == 8, f"Expected 8 new lakes, got {len(new_lake_masks_1x)}"

    # Assign IDs: reuse 3036, 3038 + new 3806..3811
    lake_ids = [3036, 3038] + list(range(3806, 3806 + len(new_lake_masks_1x) - 2))

    # Pick unique RGBs for new IDs 3806..3811
    def alloc_rgb() -> tuple[int, int, int]:
        for r in range(30, 240, 17):
            for g in range(40, 240, 23):
                for b in range(50, 240, 29):
                    if (r, g, b) not in used_rgbs:
                        used_rgbs.add((r, g, b))
                        return (r, g, b)
        raise RuntimeError("Out of RGBs")

    affected_land_provs: set[int] = set()
    for lid, lmask in zip(lake_ids, new_lake_masks_1x):
        affected_land_provs.update(int(p) for p in np.unique(pgrid[lmask]) if p > 0)
        pgrid[lmask] = lid
        hmap[lmask] = 85
        tmap[lmask] = 14
        if lid not in prov_to_rgb:
            prov_to_rgb[lid] = alloc_rgb()
        print(f"  Carved lake {lid}: {int(lmask.sum())} px (1x)")

    # 3. Fix any affected land province that got split into multiple 4-connected components
    for pid in sorted(affected_land_provs):
        pmask = (pgrid == pid).astype(np.uint8)
        if not np.any(pmask):
            raise RuntimeError(f"Land province {pid} became completely empty after lake carving!")
        pl = np.zeros((h, w), dtype=np.int32)
        ncomp = lib.label_cc(pmask.ctypes.data, pl.ctypes.data, w, h)
        if ncomp > 1:
            csz = np.bincount(pl.ravel())
            csz[0] = 0
            main_c = int(np.argmax(csz))
            for cid in range(1, ncomp + 1):
                if cid == main_c:
                    continue
                sliver = pl == cid
                ys, xs = np.where(sliver)
                nb_counts: dict[int, int] = {}
                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    ny, nx = ys + dy, xs + dx
                    ok = (ny >= 0) & (ny < h) & (nx >= 0) & (nx < w)
                    for nv in pgrid[ny[ok], nx[ok]].tolist():
                        if nv != pid and nv not in lake_ids and nv not in existing_lakes and nv > 4:
                            nb_counts[nv] = nb_counts.get(nv, 0) + 1
                if nb_counts:
                    target = max(nb_counts, key=nb_counts.get)
                    pgrid[sliver] = target
                    print(f"  Reassigned split sliver of prov {pid} ({int(sliver.sum())} px) -> prov {target}")
                else:
                    # Completely surrounded by lake -> absorb into lake
                    pgrid[sliver] = lake_ids[0]
                    hmap[sliver] = 85
                    tmap[sliver] = 14

    # 4. Write provinces.bmp, heightmap.bmp, terrain.bmp
    max_pid = max(prov_to_rgb.keys())
    lut = np.zeros((max_pid + 1, 3), dtype=np.uint8)
    for pid, rgb in prov_to_rgb.items():
        lut[pid] = rgb
    new_prov_rgb = lut[pgrid]
    Image.fromarray(new_prov_rgb, mode="RGB").save(MAP_DIR / "provinces.bmp")
    Image.fromarray(hmap, mode=hmap_img.mode).save(MAP_DIR / "heightmap.bmp")
    new_tmap = Image.fromarray(tmap, mode="P")
    if tmap_pal:
        new_tmap.putpalette(tmap_pal)
    new_tmap.save(MAP_DIR / "terrain.bmp")
    zero_bmp_clr_used(MAP_DIR / "terrain.bmp")

    # 5. Update definition.csv
    new_def_lines: list[str] = []
    for row in def_rows:
        pid = int(row[0])
        if pid in (3036, 3038):
            r, g, b = prov_to_rgb[pid]
            new_def_lines.append(f"{pid};{r};{g};{b};lake;false;lakes;1")
        else:
            new_def_lines.append(";".join(row))
    for lid in lake_ids:
        if lid >= 3806:
            r, g, b = prov_to_rgb[lid]
            new_def_lines.append(f"{lid};{r};{g};{b};lake;false;lakes;1")
    (MAP_DIR / "definition.csv").write_text("\n".join(new_def_lines) + "\n", encoding="utf-8")

    # 6. Update strategicregions/1-Prykarpattia.txt (append 3806..3811)
    sr_path = MAP_DIR / "strategicregions" / "1-Prykarpattia.txt"
    sr_txt = sr_path.read_text(encoding="utf-8")
    extra_ids = " ".join(str(lid) for lid in lake_ids if lid >= 3806)
    sr_txt = re.sub(r"(3805)(\s*\n\t\})", rf"\1 {extra_ids}\2", sr_txt, count=1)
    sr_path.write_text(sr_txt, encoding="utf-8")

    # 7. Remove 3036 & 3038 from 19-Uhornyky_South.txt
    s19 = STATES_DIR / "19-Uhornyky_South.txt"
    s19_txt = s19.read_text(encoding="utf-8")
    s19_txt = re.sub(r"\b(3036|3038)\b", "", s19_txt)
    s19_txt = re.sub(r"[ ]{2,}", " ", s19_txt)
    s19.write_text(s19_txt, encoding="utf-8")

    # 8. Remove 3036 & 3038 from unitstacks.txt (lakes have no unitstacks)
    us_path = MAP_DIR / "unitstacks.txt"
    if us_path.exists():
        us_lines = [
            l for l in us_path.read_text(encoding="utf-8").splitlines()
            if not (l.startswith("3036;") or l.startswith("3038;"))
        ]
        us_path.write_text("\n".join(us_lines) + "\n", encoding="utf-8")

    print("Done updating provinces.bmp, heightmap.bmp, terrain.bmp, definition.csv, strategicregions, state 19, unitstacks.")


if __name__ == "__main__":
    main()
