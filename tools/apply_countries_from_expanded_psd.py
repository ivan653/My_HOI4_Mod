#!/usr/bin/env python3
"""
Apply political borders, 6 new countries (SKR, HST, PRB, ZHK, RKV, VMD), and the
unplayable/impassable grey zone from Історія і геймплей/countries_roads_map_expanded.psd
onto mod/history/states/, mod/common/countries/, mod/history/countries/, mod/history/units/,
mod/map/buildings.txt, mod/map/strategicregions/, mod/map/supplyareas/, and localisation.
"""

from __future__ import annotations

import csv
import re
import struct
import zlib
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

from apply_countries_map import COLOR_TO_COUNTRY

ROOT = Path(__file__).resolve().parent.parent
MOD_DIR = ROOT / "mod"
MAP_DIR = MOD_DIR / "map"
STATES_DIR = MOD_DIR / "history" / "states"
PSD_PATH = ROOT / "Історія і геймплей" / "countries_roads_map_expanded.psd"

W, H = 3072, 2048
RX0, RY0, RX1, RY1 = 546, 236, 2526, 1812

NEW_COUNTRIES: dict[str, dict] = {
    "SKR": {"name": "Stari Kryvotuly", "adj": "Kryvotuly", "rgb": (100, 220, 136)},
    "HST": {"name": "Hostiv",          "adj": "Hostiv",    "rgb": (196, 148, 16)},
    "PRB": {"name": "Prybyliv",        "adj": "Prybyliv",  "rgb": (244, 184, 16)},
    "ZHK": {"name": "Zhukiv",          "adj": "Zhukiv",    "rgb": (208, 76, 148)},
    "RKV": {"name": "Rakivchyk",       "adj": "Rakivchyk", "rgb": (244, 136, 148)},
    "VMD": {"name": "Verkhnii Maidan", "adj": "Maidan",    "rgb": (112, 148, 160)},
}

# Build full RGB -> TAG map (22 existing + 6 new + 2 tiny PSD grey-blend aliases + GREY)
PALETTE_MAP: dict[tuple[int, int, int], str] = {rgb: info.tag for rgb, info in COLOR_TO_COUNTRY.items()}
for tag, meta in NEW_COUNTRIES.items():
    PALETTE_MAP[meta["rgb"]] = tag
PALETTE_MAP[(55, 142, 28)] = "FRU"     # FRU slight grey blend on southern border
PALETTE_MAP[(128, 220, 144)] = "SKR"   # SKR slight grey blend on eastern edge
PALETTE_MAP[(186, 190, 194)] = "GREY"  # Unplayable impassable zone


def decode_packbits(buf: bytes, offset: int, n_rows: int, row_len: int) -> np.ndarray:
    counts = struct.unpack_from(f">{n_rows}H", buf, offset)
    p = offset + 2 * n_rows
    out = bytearray(n_rows * row_len)
    oi = 0
    for c in counts:
        end = p + c
        while p < end:
            n = buf[p]
            p += 1
            if n < 128:
                out[oi : oi + n + 1] = buf[p : p + n + 1]
                p += n + 1
                oi += n + 1
            elif n > 128:
                cnt = 257 - n
                out[oi : oi + cnt] = bytes([buf[p]]) * cnt
                p += 1
                oi += cnt
    return np.frombuffer(out, dtype=np.uint8).reshape((n_rows, row_len))


def load_psd_countries_layer(psd_path: Path) -> np.ndarray:
    data = psd_path.read_bytes()
    pos = 26
    pos += 4 + struct.unpack_from(">I", data, pos)[0]
    pos += 4 + struct.unpack_from(">I", data, pos)[0]
    pos += 8
    lcount = abs(struct.unpack_from(">h", data, pos)[0])
    pos += 2
    layers = []
    for _ in range(lcount):
        top, left, bottom, right, nch = struct.unpack_from(">iiiiH", data, pos)
        pos += 18
        ch_info = [struct.unpack_from(">hI", data, pos + 6 * j) for j in range(nch)]
        pos += 6 * nch + 12
        extra_len = struct.unpack_from(">I", data, pos)[0]
        pos += 4
        extra_end = pos + extra_len
        pos += 4 + struct.unpack_from(">I", data, pos)[0]
        pos += 4 + struct.unpack_from(">I", data, pos)[0]
        nlen = data[pos]
        pos += 1
        lname = data[pos : pos + nlen].decode("latin1", errors="replace")
        pos = extra_end
        layers.append((lname, bottom - top, right - left, ch_info))
    for lname, lh, lw, ch_info in layers:
        ch_map = {}
        for cid, clen in ch_info:
            comp = struct.unpack_from(">H", data, pos)[0]
            if lname == "Countries":
                if comp == 0:
                    arr = np.frombuffer(data, dtype=np.uint8, count=lh * lw, offset=pos + 2).reshape((lh, lw))
                elif comp == 1:
                    arr = decode_packbits(data, pos + 2, lh, lw)
                elif comp == 2:
                    raw = zlib.decompress(data[pos + 2 : pos + clen])
                    arr = np.frombuffer(raw, dtype=np.uint8).reshape((lh, lw))
                elif comp == 3:
                    raw = zlib.decompress(data[pos + 2 : pos + clen])
                    arr = np.cumsum(np.frombuffer(raw, dtype=np.uint8).reshape((lh, lw)), axis=1).astype(np.uint8)
                else:
                    raise ValueError(f"Unsupported PSD compression {comp}")
                ch_map[cid] = arr
            pos += clen
        if lname == "Countries":
            return np.stack([ch_map[0], ch_map[1], ch_map[2]], axis=2)
    raise RuntimeError("No 'Countries' layer found in PSD")


def ensure_new_countries_registered(tag_capitals: dict[str, int], tag_spawn_provs: dict[str, list[int]]) -> None:
    tags_path = MOD_DIR / "common" / "country_tags" / "00_countries.txt"
    tags_txt = tags_path.read_text(encoding="utf-8")

    colors_path = MOD_DIR / "common" / "countries" / "colors.txt"
    colors_txt = colors_path.read_text(encoding="utf-8")

    loc_path = MOD_DIR / "localisation" / "english" / "countries_l_english.yml"
    loc_txt = loc_path.read_text(encoding="utf-8-sig")

    for tag, meta in NEW_COUNTRIES.items():
        name = meta["name"]
        adj = meta["adj"]
        r, g, b = meta["rgb"]

        # 1. common/country_tags/00_countries.txt
        if not re.search(rf"^\s*{tag}\s*=", tags_txt, re.M):
            tags_txt = tags_txt.rstrip("\n") + f'\n{tag} = "countries/{name}.txt"\n'

        # 2. common/countries/<Name>.txt
        c_file = MOD_DIR / "common" / "countries" / f"{name}.txt"
        if not c_file.exists():
            c_file.write_text(
                "graphical_culture = western_european_gfx\n"
                "graphical_culture_2d = western_european_2d\n\n"
                f"color = {{ {r} {g} {b} }}\n",
                encoding="utf-8",
            )

        # 3. common/countries/colors.txt
        if not re.search(rf"^\s*{tag}\s*=\s*\{{", colors_txt, re.M):
            ur, ug, ub = min(255, r + 24), min(255, g + 24), min(255, b + 24)
            colors_txt = colors_txt.rstrip("\n") + (
                f"\n\n{tag} = {{\n"
                f"\tcolor = rgb {{ {r} {g} {b} }}\n"
                f"\tcolor_ui = rgb {{ {ur} {ug} {ub} }}\n"
                "}\n"
            )

        # 4. history/countries/<TAG> - <Name>.txt
        cap = tag_capitals[tag]
        h_file = MOD_DIR / "history" / "countries" / f"{tag} - {name}.txt"
        h_file.write_text(
            f"capital = {cap}\n"
            f'oob = "{tag}_1936"\n\n'
            "set_research_slots = 3\n"
            "set_stability = 0.55\n"
            "set_war_support = 0.30\n\n"
            "set_technology = {\n"
            "\tinfantry_weapons = 1\n"
            "}\n\n"
            "add_ideas = {\n"
            "\tpeasant_grain_trade\n"
            "}\n\n"
            "set_politics = {\n"
            "\truling_party = neutrality\n"
            '\tlast_election = "1936.1.1"\n'
            "\telection_frequency = 48\n"
            "\telections_allowed = no\n"
            "}\n\n"
            "set_popularities = {\n"
            "\tdemocratic = 10\n"
            "\tneutrality = 70\n"
            "\tcommunism = 10\n"
            "\tfascism = 10\n"
            "}\n",
            encoding="utf-8",
        )

        # 5. history/units/<TAG>_1936.txt
        sp_provs = tag_spawn_provs[tag]
        p1 = sp_provs[0]
        p2 = sp_provs[min(1, len(sp_provs) - 1)]
        u_file = MOD_DIR / "history" / "units" / f"{tag}_1936.txt"
        u_file.write_text(
            "division_template = {\n"
            '\tname = "Local Militia"\n'
            "\tregiments = {\n"
            "\t\tinfantry = { x = 0 y = 0 }\n"
            "\t\tinfantry = { x = 0 y = 1 }\n"
            "\t\tinfantry = { x = 1 y = 0 }\n"
            "\t}\n"
            "}\n\n"
            "units = {\n"
            "\tdivision = {\n"
            f'\t\tname = "1st {adj} Militia"\n'
            f"\t\tlocation = {p1}\n"
            '\t\tdivision_template = "Local Militia"\n'
            "\t\tstart_experience_factor = 0.2\n"
            "\t}\n"
            "\tdivision = {\n"
            f'\t\tname = "2nd {adj} Militia"\n'
            f"\t\tlocation = {p2}\n"
            '\t\tdivision_template = "Local Militia"\n'
            "\t\tstart_experience_factor = 0.2\n"
            "\t}\n"
            "}\n",
            encoding="utf-8",
        )

        # 6. localisation/english/countries_l_english.yml
        if not re.search(rf"^\s*{tag}:0\s", loc_txt, re.M):
            loc_txt = loc_txt.rstrip("\n") + (
                f'\n {tag}:0 "{name}"\n'
                f' {tag}_DEF:0 "{name}"\n'
                f' {tag}_ADJ:0 "{adj}"\n'
                f' {tag}_neutrality:0 "{name}"\n'
                f' {tag}_neutrality_DEF:0 "{name}"\n'
                f' {tag}_democratic:0 "Republic of {name}"\n'
                f' {tag}_democratic_DEF:0 "the Republic of {name}"\n'
                f' {tag}_communism:0 "{adj} Commune"\n'
                f' {tag}_communism_DEF:0 "the {adj} Commune"\n'
                f' {tag}_fascism:0 "{adj} National State"\n'
                f' {tag}_fascism_DEF:0 "the {adj} National State"\n'
            )

    tags_path.write_text(tags_txt, encoding="utf-8")
    colors_path.write_text(colors_txt, encoding="utf-8")
    loc_path.write_text(loc_txt, encoding="utf-8-sig")


def format_state(
    sid: int,
    cat: str,
    manpower: int,
    owner: str,
    infra: int,
    arms: int,
    ind: int,
    vp_lines: list[str],
    plist: list[int],
    supplies: str,
) -> str:
    if owner == "GREY":
        return (
            "state = {\n"
            f"\tid = {sid}\n"
            f'\tname = "STATE_{sid}"\n'
            f"\tstate_category = {cat}\n"
            f"\tmanpower = {manpower}\n"
            "\timpassable = yes\n"
            "\thistory = {\n"
            "\t\tbuildings = {\n"
            "\t\t\tinfrastructure = 0\n"
            "\t\t}\n"
            "\t}\n"
            "\tprovinces = {\n"
            f"\t\t{' '.join(str(p) for p in sorted(plist))}\n"
            "\t}\n"
            "\tlocal_supplies = 0.0\n"
            "}\n"
        )
    vp_block = ("\n" + "\n".join(vp_lines)) if vp_lines else ""
    return (
        "state = {\n"
        f"\tid = {sid}\n"
        f'\tname = "STATE_{sid}"\n'
        f"\tstate_category = {cat}\n"
        f"\tmanpower = {manpower}\n"
        "\thistory = {\n"
        f"\t\towner = {owner}\n"
        f"\t\tadd_core_of = {owner}\n"
        "\t\tbuildings = {\n"
        f"\t\t\tinfrastructure = {infra}\n"
        f"\t\t\tarms_factory = {arms}\n"
        f"\t\t\tindustrial_complex = {ind}\n"
        "\t\t}"
        f"{vp_block}\n"
        "\t}\n"
        "\tprovinces = {\n"
        f"\t\t{' '.join(str(p) for p in sorted(plist))}\n"
        "\t}\n"
        f"\tlocal_supplies = {supplies}\n"
        "}\n"
    )


def main() -> None:
    print("Reading Countries layer from countries_roads_map_expanded.psd...")
    cimg_2x = load_psd_countries_layer(PSD_PATH)
    c1x = cimg_2x[::2, ::2]

    # Load definition.csv & provinces.bmp
    defs = [
        r
        for r in csv.reader((MAP_DIR / "definition.csv").open("r", encoding="utf-8"), delimiter=";")
        if len(r) >= 8 and r[0].isdigit()
    ]
    lut = np.zeros(1 << 24, dtype=np.int32)
    land_provs: set[int] = set()
    sea_pids: set[int] = set()
    lake_pids: set[int] = set()
    coastal_set: set[int] = set()
    for r in defs:
        pid = int(r[0])
        lut[(int(r[1]) << 16) | (int(r[2]) << 8) | int(r[3])] = pid
        if pid > 0:
            if r[4] == "land":
                land_provs.add(pid)
                if r[5] == "true":
                    coastal_set.add(pid)
            elif r[4] == "sea":
                sea_pids.add(pid)
            elif r[4] == "lake":
                lake_pids.add(pid)
    rgb = np.array(Image.open(MAP_DIR / "provinces.bmp").convert("RGB"), dtype=np.int32)
    pgrid = lut[(rgb[:, :, 0] << 16) | (rgb[:, :, 1] << 8) | rgb[:, :, 2]]

    # Fast province centroids
    flat_p = pgrid.ravel()
    max_pid = int(flat_p.max())
    ys_i, xs_i = np.divmod(np.arange(H * W, dtype=np.int64), W)
    cnt_p = np.bincount(flat_p, minlength=max_pid + 1).astype(float)
    sx_p = np.bincount(flat_p, weights=xs_i, minlength=max_pid + 1)
    sy_p = np.bincount(flat_p, weights=ys_i, minlength=max_pid + 1)
    centroids = {
        p: (float(sx_p[p] / cnt_p[p]), float(sy_p[p] / cnt_p[p]))
        for p in range(1, max_pid + 1)
        if cnt_p[p] > 0
    }

    # Assign majority PSD tag to every land province
    packed_c = (c1x[:, :, 0].astype(np.int32) << 16) | (c1x[:, :, 1].astype(np.int32) << 8) | c1x[:, :, 2].astype(np.int32)
    pack_map = {(r << 16) | (g << 8) | b: tag for (r, g, b), tag in PALETTE_MAP.items()}
    p_tag: dict[int, str] = {}
    ys_l, xs_l = np.where(np.isin(pgrid, list(land_provs)))
    ps_l = pgrid[ys_l, xs_l]
    cs_l = packed_c[ys_l, xs_l]
    ord_l = np.argsort(ps_l, kind="mergesort")
    ps_l, cs_l = ps_l[ord_l], cs_l[ord_l]
    sp_l = np.flatnonzero(np.diff(ps_l)) + 1
    for s_i, e_i in zip(np.concatenate(([0], sp_l)), np.concatenate((sp_l, [len(ps_l)]))):
        pid = int(ps_l[s_i])
        vals = [pack_map[int(v)] for v in cs_l[s_i:e_i] if int(v) in pack_map]
        p_tag[pid] = Counter(vals).most_common(1)[0][0] if vals else "GREY"

    # Parse all existing states and split any mixed-owner states cleanly
    state_files = sorted(STATES_DIR.glob("*.txt"), key=lambda p: int(p.stem.split("-", 1)[0]))
    max_sid = max(int(p.stem.split("-", 1)[0]) for p in state_files)
    next_sid = max_sid + 1
    new_states_info: list[tuple[int, str, str, list[int]]] = []
    added_loc_states: list[str] = []
    split_count = 0

    for sf in state_files:
        sid = int(sf.stem.split("-", 1)[0])
        stem = sf.stem.split("-", 1)[1]
        txt = sf.read_text(encoding="utf-8", errors="replace")
        cm = re.search(r"state_category\s*=\s*(\w+)", txt)
        cat = cm.group(1) if cm else "rural"
        mm = re.search(r"\bmanpower\s*=\s*(\d+)", txt)
        manpower = int(mm.group(1)) if mm else 5000
        im = re.search(r"\binfrastructure\s*=\s*(\d+)", txt)
        infra = int(im.group(1)) if im else 2
        am = re.search(r"\barms_factory\s*=\s*(\d+)", txt)
        arms = int(am.group(1)) if am else 0
        nm = re.search(r"\bindustrial_complex\s*=\s*(\d+)", txt)
        ind = int(nm.group(1)) if nm else 0
        sm = re.search(r"local_supplies\s*=\s*([\d.]+)", txt)
        supplies = sm.group(1) if sm else "0.0"
        vp_raw = re.findall(r"(\t*victory_points\s*=\s*\{\s*(\d+)\s+\d+\s*\}[^\n]*)", txt)
        pm = re.search(r"provinces\s*=\s*\{([^}]*)\}", txt, re.S)
        plist = [int(t) for t in pm.group(1).split() if t.isdigit()] if pm else []

        by_tag: dict[str, list[int]] = {}
        for p in plist:
            by_tag.setdefault(p_tag.get(p, "GREY"), []).append(p)
        ordered_tags = sorted(by_tag.keys(), key=lambda t: -len(by_tag[t]))
        main_tag = ordered_tags[0]
        main_provs = by_tag[main_tag]
        main_vps = [vl for vl, vp_p in vp_raw if int(vp_p) in set(main_provs)]
        sf.write_text(
            format_state(sid, cat, manpower, main_tag, infra, arms, ind, main_vps, main_provs, supplies),
            encoding="utf-8",
        )
        new_states_info.append((sid, stem, main_tag, main_provs))

        for extra_tag in ordered_tags[1:]:
            extra_provs = by_tag[extra_tag]
            extra_sid = next_sid
            next_sid += 1
            extra_stem = f"{stem}_Split"
            extra_vps = [vl for vl, vp_p in vp_raw if int(vp_p) in set(extra_provs)]
            extra_mp = max(1000, int(manpower * len(extra_provs) / max(1, len(plist))))
            (STATES_DIR / f"{extra_sid}-{extra_stem}.txt").write_text(
                format_state(extra_sid, cat, extra_mp, extra_tag, infra, 0, 0, extra_vps, extra_provs, supplies),
                encoding="utf-8",
            )
            new_states_info.append((extra_sid, extra_stem, extra_tag, extra_provs))
            added_loc_states.append(f' STATE_{extra_sid}:0 "{extra_stem.replace("_", " ")}"')
            split_count += 1

    # Gather state stats per playable owner
    tag_states: dict[str, list[tuple[int, str, list[int]]]] = {}
    state_mean_xy: dict[int, tuple[float, float]] = {}
    prov_to_sid: dict[int, int] = {}
    prov_owner: dict[int, str] = {}
    for sid, stem, owner, plist in new_states_info:
        cxs = [centroids[p][0] for p in plist if p in centroids]
        cys = [centroids[p][1] for p in plist if p in centroids]
        state_mean_xy[sid] = (sum(cxs) / len(cxs), sum(cys) / len(cys))
        for p in plist:
            prov_to_sid[p] = sid
            if owner != "GREY":
                prov_owner[p] = owner
        if owner != "GREY":
            tag_states.setdefault(owner, []).append((sid, stem, plist))

    # Pick capital & spawn provinces for the 6 new countries (prefer city/urban states!)
    new_caps: dict[str, int] = {}
    new_spawns: dict[str, list[int]] = {}
    for tag in NEW_COUNTRIES:
        st_list = tag_states[tag]
        st_list_sorted = sorted(
            st_list,
            key=lambda x: (0 if ("Forest" not in x[1] and "Fields" not in x[1]) else 1, -len(x[2])),
        )
        new_caps[tag] = st_list_sorted[0][0]
        sp: list[int] = []
        for _, _, pl in st_list_sorted:
            sp.extend(pl)
        new_spawns[tag] = sp
    ensure_new_countries_registered(new_caps, new_spawns)

    # Verify/fix capitals for ALL existing playable countries
    for cf in sorted((MOD_DIR / "history" / "countries").glob("*.txt")):
        tag = cf.stem.split("-", 1)[0].strip()
        if tag not in tag_states:
            continue
        owned_sids = {sid for sid, _, _ in tag_states[tag]}
        txt = cf.read_text(encoding="utf-8", errors="replace")
        cm = re.search(r"\bcapital\s*=\s*(\d+)", txt)
        if cm and int(cm.group(1)) not in owned_sids:
            best_sid = sorted(
                tag_states[tag],
                key=lambda x: (0 if ("Forest" not in x[1] and "Fields" not in x[1]) else 1, -len(x[2])),
            )[0][0]
            txt = re.sub(r"(\bcapital\s*=\s*)\d+", rf"\g<1>{best_sid}", txt, count=1)
            cf.write_text(txt, encoding="utf-8")
            print(f"  Updated capital for {tag} -> state {best_sid}")

    # Verify/fix starting OOB locations for ALL countries (strictly inside owned province!)
    for uf in sorted((MOD_DIR / "history" / "units").glob("*_1936.txt")):
        tag = uf.stem.split("_", 1)[0]
        if tag not in tag_states:
            continue
        owned_provs = sorted(p for _, _, pl in tag_states[tag] for p in pl)
        txt = uf.read_text(encoding="utf-8", errors="replace")
        idx = [0]
        def repl_loc(m: re.Match[str]) -> str:
            pid = int(m.group(2))
            if prov_owner.get(pid) == tag:
                return m.group(0)
            npid = owned_provs[idx[0] % len(owned_provs)]
            idx[0] += 1
            return f"{m.group(1)}{npid}"
        new_txt = re.sub(r"(\blocation\s*=\s*)(\d+)", repl_loc, txt)
        if new_txt != txt:
            uf.write_text(new_txt, encoding="utf-8")

    # Rebuild buildings.txt (all 1..N states at STRICTLY INTERIOR pixel + all coastal ports, NO trailing newline)
    bldg_lines: list[str] = []
    for sid, _, owner, plist in sorted(new_states_info, key=lambda x: x[0]):
        mx_a, my_a = state_mean_xy[sid]
        best_p = min(plist, key=lambda p: (centroids[p][0] - mx_a) ** 2 + (centroids[p][1] - my_a) ** 2)
        pys, pxs = np.where(pgrid == best_p)
        pmy, pmx = float(np.median(pys)), float(np.median(pxs))
        pidx = int(np.argmin((pys - pmy) ** 2 + (pxs - pmx) ** 2))
        bx, by = int(pxs[pidx]), int(pys[pidx])
        bz = (H - 1) - by
        for btype in ("industrial_complex", "arms_factory", "air_base", "rocket_site_spawn"):
            bldg_lines.append(f"{sid};{btype};{bx:.2f};10.50;{bz:.2f};0.00;0")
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
    for pid in sorted(found_port):
        px_x, pz, sea_pid = found_port[pid]
        bldg_lines.append(f"{prov_to_sid[pid]};naval_base_spawn;{px_x:.2f};9.50;{pz:.2f};0.00;{sea_pid}")
    (MAP_DIR / "buildings.txt").write_text("\n".join(bldg_lines), encoding="utf-8")

    # Rebuild strategicregions 1..16 per-state (so 0 MAP_ERRORs for newly split states!)
    sr_dir = MAP_DIR / "strategicregions"
    sr_buckets: dict[int, list[int]] = {i: [] for i in range(1, 17)}
    for sid, _, _, plist in new_states_info:
        mx_s, my_s = state_mean_xy[sid]
        gx = min(3, max(0, int((mx_s - RX0) / ((RX1 - RX0) / 4.0))))
        gy = min(3, max(0, int((my_s - RY0) / ((RY1 - RY0) / 4.0))))
        sr_buckets[gy * 4 + gx + 1].extend(plist)
    for pid in sorted(lake_pids):
        cx, cy = centroids.get(pid, (W // 2, H // 2))
        gx = min(3, max(0, int((cx - RX0) / ((RX1 - RX0) / 4.0))))
        gy = min(3, max(0, int((cy - RY0) / ((RY1 - RY0) / 4.0))))
        sr_buckets[gy * 4 + gx + 1].append(pid)
    for sr_id in range(1, 17):
        (sr_dir / f"{sr_id}-Prykarpattia_{sr_id}.txt").write_text(
            f"strategic_region={{\n\tid={sr_id}\n\tname=\"STRATEGICREGION_{sr_id}\"\n\tprovinces={{\n\t\t"
            + " ".join(str(p) for p in sorted(sr_buckets[sr_id]))
            + "\n\t}\n\tweather={\n\t\tperiod={\n\t\t\tbetween={ 0.0 30.11 }\n\t\t\ttemperature={ 5.0 22.0 }\n\t\t\tno_phenomenon=0.600\n\t\t\train_light=0.250\n\t\t\train_heavy=0.100\n\t\t\tsnow=0.050\n\t\t}\n\t}\n}\n",
            encoding="utf-8",
        )

    # Rebuild supplyareas 1..10
    sa_dir = MAP_DIR / "supplyareas"
    sa_buckets: dict[int, list[int]] = {i: [] for i in range(1, 11)}
    for sid, _, _, _ in new_states_info:
        mx_s, my_s = state_mean_xy[sid]
        gx = min(4, max(0, int((mx_s - RX0) / ((RX1 - RX0) / 5.0))))
        gy = min(1, max(0, int((my_s - RY0) / ((RY1 - RY0) / 2.0))))
        sa_buckets[gy * 5 + gx + 1].append(sid)
    for sa_id in range(1, 11):
        if sa_buckets[sa_id]:
            (sa_dir / f"{sa_id}-Prykarpattia_Supply_{sa_id}.txt").write_text(
                f"supply_area={{\n\tid={sa_id}\n\tname=\"SUPPLYAREA_{sa_id}\"\n\tvalue=20\n\tstates={{\n\t\t"
                + " ".join(str(s) for s in sorted(sa_buckets[sa_id]))
                + "\n\t}\n}\n",
                encoding="utf-8",
            )

    # Add loc for newly split states
    if added_loc_states:
        loc_p = MOD_DIR / "localisation" / "english" / "replace" / "TST_replace_l_english.yml"
        ltxt = loc_p.read_text(encoding="utf-8-sig").rstrip("\n") + "\n" + "\n".join(added_loc_states) + "\n"
        loc_p.write_text(ltxt, encoding="utf-8-sig")

    grey_count = sum(1 for _, _, o, _ in new_states_info if o == "GREY")
    playable_count = len(new_states_info) - grey_count
    print(
        f"DONE! Total states={len(new_states_info)} (split {split_count} mixed states): "
        f"{playable_count} playable ({len(tag_states)} countries: 22 old + 6 new), "
        f"{grey_count} unplayable impassable (GREY)."
    )
    print(f"New country capitals: {new_caps}")


if __name__ == "__main__":
    main()
