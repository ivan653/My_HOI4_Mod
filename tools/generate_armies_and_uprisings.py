#!/usr/bin/env python3
"""
Generate:
  1. Starting armies (OOBs) for all 12 countries on the map:
     - 25 infantry divisions: OTN, KSR, HLS, FRU
     - 15 infantry divisions: STR, TRH, BRT, BHR, STN, SDL, BDN, TST
  2. 5 Holoskiv rebel countries (MLD, UHR, LKH, SKP, SRA) with dynamically
     resolved state IDs inside HLS, uprising OOBs (4-6 militia divisions),
     flags, localisation, and mod/events/HLS_uprisings.txt.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
MOD_DIR = ROOT / "mod"
STATES_DIR = MOD_DIR / "history" / "states"
UNITS_DIR = MOD_DIR / "history" / "units"
HIST_COUNTRIES_DIR = MOD_DIR / "history" / "countries"
COMMON_COUNTRIES_DIR = MOD_DIR / "common" / "countries"

STARTING_DIVISIONS: dict[str, int] = {
    "OTN": 25,
    "KSR": 25,
    "HLS": 25,
    "FRU": 25,
    "OKC": 20,
    "VYN": 18,
    "HVR": 18,
    "STR": 15,
    "TRH": 15,
    "BRT": 15,
    "BHR": 15,
    "STN": 15,
    "SDL": 15,
    "KMN": 14,
    "SMN": 12,
    "VLS": 12,
    "PRS": 10,
    "VSH": 10,
    "YVA": 10,
    "BDN": 10,
    "HLN": 6,
}

DIVISION_TEMPLATE_NAME: dict[str, str] = {
    "OTN": "Otyniian Infantry Division",
    "KSR": "Korshiv Red Rifle Division",
    "HLS": "Holoskiv Garrison Division",
    "FRU": "Forest Union Rifle Division",
    "OKC": "Ost-Kalush Security Division",
    "VYN": "Vynohrad Infantry Division",
    "HVR": "Havrylivka Infantry Division",
    "STR": "Strupkiv Infantry Division",
    "TRH": "Torhovytsia Peasant Division",
    "BRT": "Bortnyky Peasant Division",
    "BHR": "Bohorodychyn Peasant Division",
    "STN": "Stanislavivka Peasant Division",
    "SDL": "Sidlyshche Peasant Division",
    "BDN": "Bodnariv Peasant Division",
    "PRS": "Paryshche Infantry Division",
    "KMN": "Kaminne Infantry Division",
    "VLS": "Volosiv Infantry Division",
    "SMN": "Serednii Maidan Infantry Division",
    "VSH": "Vyshnivtsi Infantry Division",
    "HLN": "Hlynky Guard Division",
    "YVA": "Yavir Agro Guard Division",
}


@dataclass(frozen=True)
class RebelDef:
    tag: str
    event_num: int
    flag_key: str
    file_name: str
    display_name: str
    def_name: str
    adj_name: str
    rgb: tuple[int, int, int]
    name_keyword: str
    divisions: int
    ideology: str


REBEL_DEFS: list[RebelDef] = [
    RebelDef("MLD", 1, "mld", "Molodyliv", "Molodyliv", "Molodyliv", "Molodyliv", (230, 126, 34), "Molodyliv", 5, "neutrality"),
    RebelDef("UHR", 2, "uhr", "Uhornyky", "Uhornyky", "Uhornyky", "Uhornyky", (155, 89, 182), "Uhornyky", 4, "democratic"),
    RebelDef("LKH", 3, "lkh", "Lisnyi Khlibychyn", "Lisnyi Khlibychyn", "Lisnyi Khlibychyn", "Lisnyi Khlibychyn", (192, 57, 43), "Lisnyi_Khlibychyn", 6, "neutrality"),
    RebelDef("SKP", 4, "skp", "Skopivka", "Skopivka", "Skopivka", "Skopivka", (241, 196, 15), "Skopivka", 5, "neutrality"),
    RebelDef("SRA", 5, "sra", "Strupkiv Reunification Army", "Strupkiv Reunification Army", "the Strupkiv Reunification Army", "Strupkiv", (125, 206, 160), "Strupkiv", 4, "neutrality"),
]


def lighten(rgb: tuple[int, int, int], delta: int = 24) -> tuple[int, int, int]:
    return tuple(min(255, c + delta) for c in rgb)  # type: ignore[return-value]


def load_state_data() -> dict[int, dict]:
    states: dict[int, dict] = {}
    for sf in sorted(STATES_DIR.glob("*.txt")):
        txt = sf.read_text(encoding="utf-8", errors="replace")
        sid = int(re.search(r"\bid\s*=\s*(\d+)", txt).group(1))  # type: ignore[union-attr]
        owner = re.search(r"\bowner\s*=\s*([A-Z0-9]{3})", txt).group(1)  # type: ignore[union-attr]
        cat_m = re.search(r"state_category\s*=\s*(\S+)", txt)
        provs = [
            int(t)
            for t in re.search(r"provinces\s*=\s*\{([^}]*)\}", txt, re.S).group(1).split()  # type: ignore[union-attr]
            if t.isdigit()
        ]
        vp_match = re.search(r"victory_points\s*=\s*\{\s*(\d+)", txt)
        vp_prov = int(vp_match.group(1)) if vp_match else provs[0]
        states[sid] = {
            "id": sid,
            "stem": sf.stem,
            "cat": cat_m.group(1) if cat_m else "rural",
            "owner": owner,
            "provs": provs,
            "vp": vp_prov,
        }
    return states


def write_flag(tag: str, rgb: tuple[int, int, int]) -> None:
    flags_root = MOD_DIR / "gfx" / "flags"
    sizes = [
        (flags_root / f"{tag}.tga", (82, 52)),
        (flags_root / "medium" / f"{tag}.tga", (41, 26)),
        (flags_root / "small" / f"{tag}.tga", (10, 7)),
    ]
    r, g, b = rgb
    dark = (max(0, int(r * 0.65)), max(0, int(g * 0.65)), max(0, int(b * 0.65)), 255)
    base = (r, g, b, 255)
    for out_path, (w, h) in sizes:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        arr = np.zeros((h, w, 4), dtype=np.uint8)
        arr[: h // 2, :] = base
        arr[h // 2 :, :] = dark
        Image.fromarray(arr, mode="RGBA").save(out_path, compression=None)


def ordinal(n: int) -> str:
    if 11 <= (n % 100) <= 13:
        return f"{n}th"
    return f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th') }"


def build_oob_text(template_name: str, unit_prefix: str, locations: list[int], is_militia: bool = False) -> str:
    if is_militia:
        regiments = (
            "\t\tinfantry = { x = 0 y = 0 }\n"
            "\t\tinfantry = { x = 0 y = 1 }\n"
            "\t\tinfantry = { x = 1 y = 0 }\n"
            "\t\tinfantry = { x = 1 y = 1 }\n"
        )
        exp = "0.1"
    else:
        regiments = (
            "\t\tinfantry = { x = 0 y = 0 }\n"
            "\t\tinfantry = { x = 0 y = 1 }\n"
            "\t\tinfantry = { x = 0 y = 2 }\n"
            "\t\tinfantry = { x = 1 y = 0 }\n"
            "\t\tinfantry = { x = 1 y = 1 }\n"
            "\t\tinfantry = { x = 1 y = 2 }\n"
        )
        exp = "0.2"

    lines = [
        "division_template = {",
        f'\tname = "{template_name}"',
        "\tregiments = {",
        regiments.rstrip("\n"),
        "\t}",
        "}",
        "",
        "units = {",
    ]
    for i, loc in enumerate(locations, start=1):
        lines.extend(
            [
                "\tdivision = {",
                f'\t\tname = "{ordinal(i)} {unit_prefix}"',
                f"\t\tlocation = {loc}",
                f'\t\tdivision_template = "{template_name}"',
                f"\t\tstart_experience_factor = {exp}",
                "\t\tstart_equipment_factor = 1.0",
                "\t}",
            ]
        )
    lines.append("}")
    return "\n".join(lines) + "\n"


def update_country_history_for_army(tag: str) -> None:
    matches = list(HIST_COUNTRIES_DIR.glob(f"{tag} - *.txt"))
    assert len(matches) == 1, f"Expected 1 history file for {tag}, found {matches}"
    path = matches[0]
    txt = path.read_text(encoding="utf-8")

    if re.search(r"^\s*oob\s*=", txt, re.M):
        txt = re.sub(r'^\s*oob\s*=\s*"[^"]*"', f'oob = "{tag}_1936"', txt, flags=re.M)
    else:
        txt = re.sub(r"^(capital\s*=\s*\d+)", rf'\1\n\noob = "{tag}_1936"', txt, count=1, flags=re.M)

    if "set_technology" not in txt:
        tech_block = "\nset_technology = {\n\tinfantry_weapons = 1\n}\n"
        txt = re.sub(r'(oob\s*=\s*"[^"]*")', rf"\1\n{tech_block}", txt, count=1)
    elif "infantry_weapons" not in txt:
        txt = re.sub(r"(set_technology\s*=\s*\{)", r"\1\n\tinfantry_weapons = 1", txt, count=1)

    path.write_text(txt, encoding="utf-8")


def write_hls_uprisings_events(resolved: list[tuple[RebelDef, int, list[int]]]) -> None:
    trigger_checks = "\n".join(
        f"\t\t\tAND = {{ NOT = {{ has_country_flag = HLS_uprising_{r.flag_key}_done }} owns_state = {cap} }}"
        for r, cap, _ in resolved
    )
    random_entries = "\n".join(
        f"\t\t\t10 = {{\n"
        f"\t\t\t\tmodifier = {{\n"
        f"\t\t\t\t\tfactor = 0\n"
        f"\t\t\t\t\tOR = {{\n"
        f"\t\t\t\t\t\thas_country_flag = HLS_uprising_{r.flag_key}_done\n"
        f"\t\t\t\t\t\tNOT = {{ owns_state = {cap} }}\n"
        f"\t\t\t\t\t}}\n"
        f"\t\t\t\t}}\n"
        f"\t\t\t\tset_country_flag = HLS_uprising_{r.flag_key}_done\n"
        f"\t\t\t\tcountry_event = {{ id = holoskiv_uprising.{r.event_num} }}\n"
        f"\t\t\t}}"
        for r, cap, _ in resolved
    )
    reschedule_checks = "\n".join(
        f"\t\t\t\t\tAND = {{ NOT = {{ has_country_flag = HLS_uprising_{r.flag_key}_done }} owns_state = {cap} }}"
        for r, cap, _ in resolved
    )

    event_blocks = [
        "add_namespace = holoskiv_uprising\n",
        "# Hidden sequential dispatcher: fires one random remaining uprising every 35-70 days\n"
        "country_event = {\n"
        "\tid = holoskiv_uprising.0\n"
        "\thidden = yes\n"
        "\tis_triggered_only = yes\n\n"
        "\ttrigger = {\n"
        "\t\ttag = HLS\n"
        "\t\texists = yes\n"
        "\t\tOR = {\n"
        f"{trigger_checks}\n"
        "\t\t}\n"
        "\t}\n\n"
        "\timmediate = {\n"
        "\t\trandom_list = {\n"
        f"{random_entries}\n"
        "\t\t}\n\n"
        "\t\tif = {\n"
        "\t\t\tlimit = {\n"
        "\t\t\t\tOR = {\n"
        f"{reschedule_checks}\n"
        "\t\t\t\t}\n"
        "\t\t\t}\n"
        "\t\t\tcountry_event = {\n"
        "\t\t\t\tid = holoskiv_uprising.0\n"
        "\t\t\t\tdays = 35\n"
        "\t\t\t\trandom_days = 35\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "\t}\n"
        "}\n",
    ]

    for r, _cap, sids in resolved:
        transfers = "\n".join(
            f"\t\t\tif = {{ limit = {{ owns_state = {sid} }} {sid} = {{ add_core_of = {r.tag} transfer_state_to = {r.tag} }} }}"
            for sid in sids
        )
        event_blocks.append(
            f"# {r.event_num}. {r.display_name} Uprising ({r.tag})\n"
            "country_event = {\n"
            f"\tid = holoskiv_uprising.{r.event_num}\n"
            f"\ttitle = holoskiv_uprising.{r.event_num}.t\n"
            f"\tdesc = holoskiv_uprising.{r.event_num}.d\n"
            "\tpicture = GFX_report_event_generic_riot\n"
            "\tis_triggered_only = yes\n\n"
            "\timmediate = {\n"
            "\t\thidden_effect = {\n"
            f"{transfers}\n"
            f"\t\t\t{r.tag} = {{\n"
            "\t\t\t\tif = {\n"
            "\t\t\t\t\tlimit = { exists = yes }\n"
            f'\t\t\t\t\tload_oob = "{r.tag}_uprising"\n'
            "\t\t\t\t\tdeclare_war_on = {\n"
            "\t\t\t\t\t\ttarget = HLS\n"
            "\t\t\t\t\t\ttype = annex_everything\n"
            "\t\t\t\t\t}\n"
            "\t\t\t\t}\n"
            "\t\t\t}\n"
            "\t\t}\n"
            "\t}\n\n"
            "\toption = {\n"
            f"\t\tname = holoskiv_uprising.{r.event_num}.a\n"
            "\t\tai_chance = { factor = 100 }\n"
            f"\t\tcustom_effect_tooltip = holoskiv_uprising.{r.event_num}.tt\n"
            "\t}\n"
            "}\n"
        )

    (MOD_DIR / "events" / "HLS_uprisings.txt").write_text("\n".join(event_blocks), encoding="utf-8")


def main() -> None:
    UNITS_DIR.mkdir(parents=True, exist_ok=True)
    states = load_state_data()

    # Resolve rebel states dynamically from states currently owned by HLS
    hls_states = [s for s in states.values() if s["owner"] == "HLS"]
    resolved: list[tuple[RebelDef, int, list[int]]] = []
    used_rebel_sids: set[int] = set()
    for r in REBEL_DEFS:
        matched = sorted(
            [s["id"] for s in hls_states if r.name_keyword.lower() in s["stem"].lower() and s["id"] not in used_rebel_sids]
        )
        # Fallback for SRA (Strupkiv Reunification Army): pick HLS states directly bordering STR!
        if not matched and r.tag == "SRA":
            # Compute state adjacency from provinces.bmp + definition.csv
            import csv
            rgb_to_prov = {}
            with (MOD_DIR / "map" / "definition.csv").open("r", encoding="utf-8", errors="replace") as f:
                for row in csv.reader(f, delimiter=";"):
                    if len(row) >= 5:
                        rgb_to_prov[(int(row[1]), int(row[2]), int(row[3]))] = int(row[0])
            p2s = {p: sid for sid, st in states.items() for p in st["provs"]}
            pimg = np.array(Image.open(MOD_DIR / "map" / "provinces.bmp").convert("RGB"))
            pk = (pimg[:, :, 0].astype(np.int32) << 16) | (pimg[:, :, 1].astype(np.int32) << 8) | pimg[:, :, 2].astype(np.int32)
            ucols, inv = np.unique(pk, return_inverse=True)
            c2s = np.zeros(len(ucols), dtype=np.int32)
            for i, c in enumerate(ucols.tolist()):
                pid = rgb_to_prov.get(((c >> 16) & 255, (c >> 8) & 255, c & 255), 0)
                c2s[i] = p2s.get(pid, 0)
            sg = c2s[inv].reshape(pimg.shape[:2])
            border_hls = set()
            for a, b in list(zip(sg[:-1, :].ravel().tolist(), sg[1:, :].ravel().tolist())) + list(zip(sg[:, :-1].ravel().tolist(), sg[:, 1:].ravel().tolist())):
                if a != b and a > 0 and b > 0:
                    if states[a]["owner"] == "HLS" and states[b]["owner"] == "STR":
                        border_hls.add(a)
                    elif states[b]["owner"] == "HLS" and states[a]["owner"] == "STR":
                        border_hls.add(b)
            matched = sorted(sid for sid in border_hls if sid not in used_rebel_sids and states[sid]["cat"] not in ("city", "large_city"))
            if not matched:
                matched = sorted(sid for sid in border_hls if sid not in used_rebel_sids and "Holoskiv" not in states[sid]["stem"])
        assert matched, f"No HLS states matched rebel {r.tag} ({r.name_keyword})"
        used_rebel_sids.update(matched)
        # Prefer city state as capital, else smallest ID
        city_cands = [sid for sid in matched if states[sid]["cat"] in ("city", "large_city")]
        cap = city_cands[0] if city_cands else matched[0]
        resolved.append((r, cap, matched))

    rebel_state_set = {sid for _, _, sids in resolved for sid in sids}

    # 1. Generate starting OOBs for all 12 countries
    for tag, count in STARTING_DIVISIONS.items():
        owned_states = [s for s in states.values() if s["owner"] == tag]
        assert owned_states, f"No owned states for {tag}"
        if tag == "HLS":
            core_states = [s for s in owned_states if s["id"] not in rebel_state_set]
            candidate_states = core_states if core_states else owned_states
        else:
            candidate_states = owned_states

        provs: list[int] = []
        for st in sorted(candidate_states, key=lambda x: x["id"]):
            if st["vp"] not in provs:
                provs.append(st["vp"])
        for st in sorted(candidate_states, key=lambda x: x["id"]):
            for p in st["provs"]:
                if p not in provs:
                    provs.append(p)

        spread = provs[: min(len(provs), max(5, count))]
        locations = [spread[i % len(spread)] for i in range(count)]
        tmpl = DIVISION_TEMPLATE_NAME[tag]
        oob_txt = build_oob_text(tmpl, tmpl, locations, is_militia=False)
        if tag == "KSR":
            tractor_template = (
                '\ndivision_template = {\n'
                '\tname = "Korshiv Armored Tractor Division"\n'
                '\tregiments = {\n'
                '\t\tlight_armor = { x = 0 y = 0 }\n'
                '\t\tlight_armor = { x = 0 y = 1 }\n'
                '\t\tlight_armor = { x = 1 y = 0 }\n'
                '\t\tlight_armor = { x = 1 y = 1 }\n'
                '\t}\n'
                '}\n'
            )
            tractor_unit = (
                '\tdivision = {\n'
                '\t\tname = "1st Korshiv Armored Tractor Division"\n'
                f'\t\tlocation = {locations[0]}\n'
                '\t\tdivision_template = "Korshiv Armored Tractor Division"\n'
                '\t\tstart_experience_factor = 0.3\n'
                '\t\tstart_equipment_factor = 1.0\n'
                '\t}\n'
            )
            oob_txt = oob_txt.replace("\nunits = {\n", f"{tractor_template}\nunits = {{\n{tractor_unit}", 1)
        (UNITS_DIR / f"{tag}_1936.txt").write_text(oob_txt, encoding="utf-8")
        update_country_history_for_army(tag)

    # 2. Update 5 rebel countries & uprising OOBs
    tags_path = MOD_DIR / "common" / "country_tags" / "00_countries.txt"
    tags_txt = tags_path.read_text(encoding="utf-8")
    colors_path = COMMON_COUNTRIES_DIR / "colors.txt"
    colors_txt = colors_path.read_text(encoding="utf-8")
    loc_path = MOD_DIR / "localisation" / "english" / "countries_l_english.yml"
    loc_txt = loc_path.read_text(encoding="utf-8-sig")

    for r, cap, sids in resolved:
        tag_line = f'{r.tag} = "countries/{r.file_name}.txt"'
        if not re.search(rf"^{r.tag}\s*=", tags_txt, re.M):
            tags_txt = tags_txt.rstrip() + "\n" + tag_line + "\n"

        cr, cg, cb = r.rgb
        (COMMON_COUNTRIES_DIR / f"{r.file_name}.txt").write_text(
            "graphical_culture = western_european_gfx\n"
            "graphical_culture_2d = western_european_2d\n\n"
            f"color = {{ {cr} {cg} {cb} }}\n",
            encoding="utf-8",
        )

        if not re.search(rf"^{r.tag}\s*=\s*\{{", colors_txt, re.M):
            ur, ug, ub = lighten(r.rgb)
            colors_txt = (
                colors_txt.rstrip()
                + f"\n\n{r.tag} = {{\n\tcolor = rgb {{ {cr} {cg} {cb} }}\n\tcolor_ui = rgb {{ {ur} {ug} {ub} }}\n}}\n"
            )

        pops = {"democratic": 10, "neutrality": 10, "communism": 10, "fascism": 10}
        pops[r.ideology] = 70
        elections = "yes" if r.ideology == "democratic" else "no"
        (HIST_COUNTRIES_DIR / f"{r.tag} - {r.file_name}.txt").write_text(
            f"capital = {cap}\n\n"
            "set_technology = {\n\tinfantry_weapons = 1\n}\n\n"
            "set_politics = {\n"
            f"\truling_party = {r.ideology}\n"
            '\tlast_election = "1936.1.1"\n'
            "\telection_frequency = 48\n"
            f"\telections_allowed = {elections}\n"
            "}\n\n"
            "set_popularities = {\n"
            f"\tdemocratic = {pops['democratic']}\n"
            f"\tneutrality = {pops['neutrality']}\n"
            f"\tcommunism = {pops['communism']}\n"
            f"\tfascism = {pops['fascism']}\n"
            "}\n",
            encoding="utf-8",
        )

        r_provs: list[int] = [states[cap]["vp"]]
        for sid in sids:
            for p in [states[sid]["vp"], *states[sid]["provs"]]:
                if p not in r_provs:
                    r_provs.append(p)
        spread = r_provs[: min(len(r_provs), r.divisions)]
        r_locs = [spread[i % len(spread)] for i in range(r.divisions)]
        tmpl = f"{r.display_name} Militia"
        (UNITS_DIR / f"{r.tag}_uprising.txt").write_text(
            build_oob_text(tmpl, f"{r.display_name} Rebel Militia", r_locs, is_militia=True),
            encoding="utf-8",
        )
        write_flag(r.tag, r.rgb)

        if not re.search(rf"^\s+{r.tag}:0", loc_txt, re.M):
            add_lines = [
                f' {r.tag}:0 "{r.display_name}"',
                f' {r.tag}_DEF:0 "{r.def_name}"',
                f' {r.tag}_ADJ:0 "{r.adj_name}"',
            ]
            for ideo in ("democratic", "neutrality", "communism", "fascism"):
                add_lines.append(f' {r.tag}_{ideo}:0 "{r.display_name}"')
                add_lines.append(f' {r.tag}_{ideo}_DEF:0 "{r.def_name}"')
            loc_txt = loc_txt.rstrip() + "\n" + "\n".join(add_lines) + "\n"

    tags_path.write_text(tags_txt, encoding="utf-8")
    colors_path.write_text(colors_txt, encoding="utf-8")
    loc_path.write_text(loc_txt, encoding="utf-8-sig")

    # 3. Regenerate HLS_uprisings.txt with resolved state IDs
    write_hls_uprisings_events(resolved)

    print("Regenerated OOBs and HLS_uprisings.txt:")
    for r, cap, sids in resolved:
        print(f"  {r.tag} ({r.display_name}): cap={cap}, states={sids}, divs={r.divisions}")


if __name__ == "__main__":
    main()
