#!/usr/bin/env python3
"""
Read countries_map.png and apply country ownership, tags, colors, capitals, flags,
and localisation to the current mod/map/ and mod/history/states/ files.
Works dynamically across map regenerations!
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
MOD_DIR = ROOT / "mod"
MAP_DIR = MOD_DIR / "map"
STATES_DIR = MOD_DIR / "history" / "states"

SCALE = 2


@dataclass(frozen=True)
class CountrySpec:
    tag: str
    file_name: str
    display_name: str
    def_name: str
    adj_name: str
    rgb: tuple[int, int, int]
    capital_hints: tuple[str, ...]
    ideology: str


COLOR_TO_COUNTRY: dict[tuple[int, int, int], CountrySpec] = {
    (217, 50, 50): CountrySpec(
        tag="KSR",
        file_name="Korshiv Socialist Republic",
        display_name="Korshiv Socialist Republic",
        def_name="the Korshiv Socialist Republic",
        adj_name="Korshiv",
        rgb=(217, 50, 50),
        capital_hints=("Korshiv_West", "Korshiv_East", "Korshiv"),
        ideology="communism",
    ),
    (50, 103, 217): CountrySpec(
        tag="OTN",
        file_name="Republic of Otyniia",
        display_name="Republic of Otyniia",
        def_name="the Republic of Otyniia",
        adj_name="Otyniian",
        rgb=(50, 103, 217),
        capital_hints=("Otyniia_Center", "Otyniia"),
        ideology="democratic",
    ),
    (50, 217, 186): CountrySpec(
        tag="HLS",
        file_name="Holoskiv",
        display_name="Holoskiv",
        def_name="Holoskiv",
        adj_name="Holoskiv",
        rgb=(50, 217, 186),
        capital_hints=("Holoskiv_North", "Holoskiv_South", "Holoskiv"),
        ideology="neutrality",
    ),
    (59, 217, 7): CountrySpec(
        tag="STR",
        file_name="Strupkiv",
        display_name="Strupkiv",
        def_name="Strupkiv",
        adj_name="Strupkiv",
        rgb=(59, 217, 7),
        capital_hints=("Strupkiv_North", "Strupkiv_South", "Strupkiv"),
        ideology="neutrality",
    ),
    (38, 140, 4): CountrySpec(
        tag="FRU",
        file_name="Forest Union",
        display_name="Forest Union",
        def_name="the Forest Union",
        adj_name="Forest Union",
        rgb=(38, 140, 4),
        capital_hints=("Kubaivka_Fields", "Stanislavivka_Fields"),
        ideology="neutrality",
    ),
    (222, 220, 115): CountrySpec(
        tag="TRH",
        file_name="Torhovytsia",
        display_name="Torhovytsia",
        def_name="Torhovytsia",
        adj_name="Torhovytsian",
        rgb=(222, 220, 115),
        capital_hints=("Torhovytsia_North", "Torhovytsia"),
        ideology="neutrality",
    ),
    (196, 194, 45): CountrySpec(
        tag="BRT",
        file_name="Bortnyky",
        display_name="Bortnyky",
        def_name="Bortnyky",
        adj_name="Bortnyky",
        rgb=(196, 194, 45),
        capital_hints=("Bortnyky",),
        ideology="neutrality",
    ),
    (217, 214, 50): CountrySpec(
        tag="BHR",
        file_name="Bohorodychyn",
        display_name="Bohorodychyn",
        def_name="Bohorodychyn",
        adj_name="Bohorodychyn",
        rgb=(217, 214, 50),
        capital_hints=("Bohorodychyn_West", "Bohorodychyn"),
        ideology="neutrality",
    ),
    (255, 250, 0): CountrySpec(
        tag="STN",
        file_name="Stanislavivka",
        display_name="Stanislavivka",
        def_name="Stanislavivka",
        adj_name="Stanislavivkan",
        rgb=(255, 250, 0),
        capital_hints=("Stanislavivka_North", "Stanislavivka"),
        ideology="neutrality",
    ),
    (207, 203, 0): CountrySpec(
        tag="SDL",
        file_name="Sidlyshche",
        display_name="Sidlyshche",
        def_name="Sidlyshche",
        adj_name="Sidlyshche",
        rgb=(207, 203, 0),
        capital_hints=("Sidlyshche_North", "Sidlyshche"),
        ideology="neutrality",
    ),
    (166, 163, 0): CountrySpec(
        tag="BDN",
        file_name="Bodnariv",
        display_name="Bodnariv",
        def_name="Bodnariv",
        adj_name="Bodnariv",
        rgb=(166, 163, 0),
        capital_hints=("Bodnariv",),
        ideology="neutrality",
    ),
    (151, 7, 217): CountrySpec(
        tag="OKC",
        file_name="Ost-Kalush Company",
        display_name="Ost-Kalush Company",
        def_name="the Ost-Kalush Company",
        adj_name="Ost-Kalush",
        rgb=(151, 7, 217),
        capital_hints=("Vorona_West", "Vorona_East", "Vorona"),
        ideology="neutrality",
    ),
    (222, 87, 213): CountrySpec(
        tag="HVR",
        file_name="Havrylivka",
        display_name="Havrylivka",
        def_name="Havrylivka",
        adj_name="Havrylivkan",
        rgb=(222, 87, 213),
        capital_hints=("Havrylivka_North", "Havrylivka_South", "Havrylivka"),
        ideology="neutrality",
    ),
    (222, 133, 216): CountrySpec(
        tag="PRS",
        file_name="Paryshche",
        display_name="Paryshche",
        def_name="Paryshche",
        adj_name="Paryshche",
        rgb=(222, 133, 216),
        capital_hints=("Paryshche_South", "Paryshche_North", "Paryshche"),
        ideology="neutrality",
    ),
    (122, 121, 38): CountrySpec(
        tag="KMN",
        file_name="Kaminne",
        display_name="Kaminne",
        def_name="Kaminne",
        adj_name="Kaminne",
        rgb=(122, 121, 38),
        capital_hints=("Kaminne_West", "Kaminne_East", "Kaminne"),
        ideology="neutrality",
    ),
    (89, 88, 9): CountrySpec(
        tag="VLS",
        file_name="Volosiv",
        display_name="Volosiv",
        def_name="Volosiv",
        adj_name="Volosiv",
        rgb=(89, 88, 9),
        capital_hints=("Volosiv_North", "Volosiv_South", "Volosiv"),
        ideology="neutrality",
    ),
    (74, 102, 69): CountrySpec(
        tag="SMN",
        file_name="Serednii Maidan",
        display_name="Serednii Maidan",
        def_name="Serednii Maidan",
        adj_name="Serednii Maidan",
        rgb=(74, 102, 69),
        capital_hints=("Serednii_Maidan_North", "Serednii_Maidan_South", "Serednii_Maidan"),
        ideology="neutrality",
    ),
    (78, 138, 107): CountrySpec(
        tag="VSH",
        file_name="Vyshnivtsi",
        display_name="Vyshnivtsi",
        def_name="Vyshnivtsi",
        adj_name="Vyshnivtsi",
        rgb=(78, 138, 107),
        capital_hints=("Vyshnivtsi_East", "Vyshnivtsi"),
        ideology="neutrality",
    ),
    (111, 161, 103): CountrySpec(
        tag="HLN",
        file_name="Hlynky",
        display_name="Hlynky",
        def_name="Hlynky",
        adj_name="Hlynky",
        rgb=(111, 161, 103),
        capital_hints=("Hlynky_North", "Hlynky_South", "Hlynky"),
        ideology="democratic",
    ),
    (217, 7, 203): CountrySpec(
        tag="VYN",
        file_name="Vynohrad",
        display_name="Vynohrad",
        def_name="Vynohrad",
        adj_name="Vynohrad",
        rgb=(217, 7, 203),
        capital_hints=("Vynohrad_North", "Vynohrad_South", "Nyzhnia_Velesnytsia_North", "Vynohrad"),
        ideology="neutrality",
    ),
    (255, 153, 0): CountrySpec(
        tag="YVA",
        file_name="Yavir Agro",
        display_name="Yavir Agro",
        def_name="Yavir Agro",
        adj_name="Yavir Agro",
        rgb=(255, 153, 0),
        capital_hints=("Vyshnivtsi_West", "Paryshche_South_2", "Vyshnivtsi"),
        ideology="neutrality",
    ),
    (125, 7, 98): CountrySpec(
        tag="NVL",
        file_name="Nyzhnia Velesnytsia",
        display_name="Nyzhnia Velesnytsia",
        def_name="Nyzhnia Velesnytsia",
        adj_name="Nyzhnia Velesnytsia",
        rgb=(125, 7, 98),
        capital_hints=("Nyzhnia_Velesnytsia_South", "Nyzhnia_Velesnytsia"),
        ideology="neutrality",
    ),
}

COLOR_ALIASES: dict[tuple[int, int, int], tuple[int, int, int]] = {
    (50, 217, 103): (59, 217, 7),  # Mint green -> Strupkiv
    (26, 123, 5): (38, 140, 4),    # Darker forest green -> Forest Union
}
IGNORE_COLORS = {(20, 20, 20), (212, 235, 255), (0, 0, 0), (255, 255, 255), (207, 123, 6)}  # Border lines, water, blank gaps, mine markers


def lighten(rgb: tuple[int, int, int], delta: int = 24) -> tuple[int, int, int]:
    return tuple(min(255, c + delta) for c in rgb)  # type: ignore[return-value]


def nearest_palette_color(rgb: tuple[int, int, int]) -> tuple[int, int, int]:
    palette = list(COLOR_TO_COUNTRY.keys()) + list(COLOR_ALIASES.keys())
    best = min(palette, key=lambda p: sum((a - b) ** 2 for a, b in zip(rgb, p)))
    return COLOR_ALIASES.get(best, best)


def load_state_owners_from_map() -> tuple[dict[int, str], dict[int, dict]]:
    rgb_to_prov: dict[tuple[int, int, int], int] = {}
    water_provs: set[int] = {0}
    with (MAP_DIR / "definition.csv").open("r", encoding="utf-8", errors="replace") as f:
        for row in csv.reader(f, delimiter=";"):
            if len(row) < 5:
                continue
            pid = int(row[0])
            rgb_to_prov[(int(row[1]), int(row[2]), int(row[3]))] = pid
            if row[4].strip().lower() in ("sea", "lake") or pid == 0:
                water_provs.add(pid)

    prov_to_state: dict[int, int] = {}
    state_meta: dict[int, dict] = {}
    for sf in sorted(STATES_DIR.glob("*.txt")):
        txt = sf.read_text(encoding="utf-8", errors="replace")
        sid = int(re.search(r"\bid\s*=\s*(\d+)", txt).group(1))  # type: ignore[union-attr]
        cat_m = re.search(r"state_category\s*=\s*(\S+)", txt)
        mp_m = re.search(r"manpower\s*=\s*(\d+)", txt)
        provs = [
            int(t)
            for t in re.search(r"provinces\s*=\s*\{([^}]*)\}", txt, re.S).group(1).split()  # type: ignore[union-attr]
            if t.isdigit()
        ]
        vp_m = re.search(r"victory_points\s*=\s*\{\s*(\d+)", txt)
        state_meta[sid] = {
            "id": sid,
            "stem": sf.stem,
            "cat": cat_m.group(1) if cat_m else "rural",
            "manpower": int(mp_m.group(1)) if mp_m else 0,
            "provs": provs,
            "vp": int(vp_m.group(1)) if vp_m else provs[0],
        }
        for p in provs:
            prov_to_state[p] = sid

    prov_img = np.array(Image.open(MAP_DIR / "provinces.bmp").convert("RGB"))
    h, w, _ = prov_img.shape
    packed = (
        (prov_img[:, :, 0].astype(np.int32) << 16)
        | (prov_img[:, :, 1].astype(np.int32) << 8)
        | prov_img[:, :, 2].astype(np.int32)
    )
    ucols, inv = np.unique(packed, return_inverse=True)
    c2s = np.zeros(len(ucols), dtype=np.int32)
    for i, c in enumerate(ucols.tolist()):
        pid = rgb_to_prov.get(((c >> 16) & 255, (c >> 8) & 255, c & 255), 0)
        c2s[i] = -1 if pid in water_provs else prov_to_state.get(pid, 0)
    sgrid = np.repeat(np.repeat(c2s[inv].reshape(h, w), SCALE, axis=0), SCALE, axis=1)

    map_path = ROOT / "Історія і геймплей" / "countries_mines_map.png"
    if not map_path.exists():
        map_path = ROOT / "Історія і геймплей" / "countries_map.png"
    if not map_path.exists():
        map_path = ROOT / "countries_map.png"
    cmap = np.array(Image.open(map_path).convert("RGB"))

    state_owner: dict[int, str] = {}
    unassigned: list[int] = []
    for sid in sorted(state_meta):
        pixels = cmap[sgrid == sid]
        p = (
            (pixels[:, 0].astype(np.int32) << 16)
            | (pixels[:, 1].astype(np.int32) << 8)
            | pixels[:, 2].astype(np.int32)
        )
        vals, cnts = np.unique(p, return_counts=True)
        order = np.argsort(-cnts)
        chosen_rgb = None
        for idx in order:
            c = int(vals[idx])
            rgb = ((c >> 16) & 255, (c >> 8) & 255, c & 255)
            if rgb in IGNORE_COLORS:
                continue
            rgb = COLOR_ALIASES.get(rgb, rgb)
            if rgb not in COLOR_TO_COUNTRY:
                rgb = nearest_palette_color(rgb)
            chosen_rgb = rgb
            break
        if chosen_rgb is None:
            unassigned.append(sid)
        else:
            state_owner[sid] = COLOR_TO_COUNTRY[chosen_rgb].tag

    # Resolve any state that only had ignored/white pixels by majority of neighbors
    if unassigned:
        adj: dict[int, set[int]] = {s: set() for s in state_meta}
        dv = sgrid[:-1, :] != sgrid[1:, :]
        dh = sgrid[:, :-1] != sgrid[:, 1:]
        for a, b in zip(sgrid[:-1, :][dv].tolist(), sgrid[1:, :][dv].tolist()):
            if a > 0 and b > 0:
                adj[a].add(b)
                adj[b].add(a)
        for a, b in zip(sgrid[:, :-1][dh].tolist(), sgrid[:, 1:][dh].tolist()):
            if a > 0 and b > 0:
                adj[a].add(b)
                adj[b].add(a)
        for sid in unassigned:
            nb_counts: dict[str, int] = {}
            for n in adj[sid]:
                if n in state_owner:
                    t = state_owner[n]
                    nb_counts[t] = nb_counts.get(t, 0) + 1
            state_owner[sid] = max(nb_counts, key=nb_counts.get) if nb_counts else "OKC"

    return state_owner, state_meta


def pick_capital(tag: str, hints: tuple[str, ...], state_owner: dict[int, str], state_meta: dict[int, dict]) -> int:
    owned = [sid for sid, t in state_owner.items() if t == tag]
    assert owned, f"No owned states for {tag}"
    for hint in hints:
        for sid in sorted(owned):
            if hint.lower() in state_meta[sid]["stem"].lower():
                return sid
    # Fallback: highest manpower, then smallest ID
    owned.sort(key=lambda s: (-state_meta[s]["manpower"], s))
    return owned[0]


def write_flag(tag: str, rgb: tuple[int, int, int]) -> None:
    flags_root = MOD_DIR / "gfx" / "flags"
    sizes = [
        (flags_root / f"{tag}.tga", (82, 52)),
        (flags_root / "medium" / f"{tag}.tga", (41, 26)),
        (flags_root / "small" / f"{tag}.tga", (10, 7)),
    ]
    r, g, b = rgb
    dark = (max(0, int(r * 0.72)), max(0, int(g * 0.72)), max(0, int(b * 0.72)), 255)
    base = (r, g, b, 255)
    for out_path, (w, h) in sizes:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        arr = np.zeros((h, w, 4), dtype=np.uint8)
        arr[: h // 2, :] = base
        arr[h // 2 :, :] = dark
        Image.fromarray(arr, mode="RGBA").save(out_path, compression=None)


def main() -> None:
    state_owner, state_meta = load_state_owners_from_map()
    specs = list(COLOR_TO_COUNTRY.values())

    capitals: dict[str, int] = {}
    for sp in specs:
        capitals[sp.tag] = pick_capital(sp.tag, sp.capital_hints, state_owner, state_meta)

    # 1. Update mod/common/country_tags/00_countries.txt
    tags_lines = []
    for sp in specs:
        tags_lines.append(f'{sp.tag} = "countries/{sp.file_name}.txt"')
    (MOD_DIR / "common" / "country_tags" / "00_countries.txt").write_text(
        "\n".join(tags_lines) + "\n", encoding="utf-8"
    )

    # 2. Update common/countries/
    countries_dir = MOD_DIR / "common" / "countries"
    for sp in specs:
        r, g, b = sp.rgb
        (countries_dir / f"{sp.file_name}.txt").write_text(
            "graphical_culture = western_european_gfx\n"
            "graphical_culture_2d = western_european_2d\n\n"
            f"color = {{ {r} {g} {b} }}\n",
            encoding="utf-8",
        )

    # 3. Update colors.txt
    colors_blocks = ["#reload countrycolors\n"]
    for sp in specs:
        r, g, b = sp.rgb
        ur, ug, ub = lighten(sp.rgb)
        colors_blocks.append(
            f"{sp.tag} = {{\n\tcolor = rgb {{ {r} {g} {b} }}\n\tcolor_ui = rgb {{ {ur} {ug} {ub} }}\n}}\n"
        )
    (countries_dir / "colors.txt").write_text("\n".join(colors_blocks), encoding="utf-8")

    # 4. Update history/countries/ (preserving custom KSR tank/tractor blocks)
    hist_countries_dir = MOD_DIR / "history" / "countries"
    ksr_extra = (
        'if = {\n'
        '\tlimit = {\n'
        '\t\tNOT = { has_dlc = "No Step Back" }\n'
        '\t}\n'
        '\tset_technology = {\n'
        '\t\tgwtank = 1\n'
        '\t}\n'
        '}\n\n'
        'if = {\n'
        '\tlimit = {\n'
        '\t\thas_dlc = "No Step Back"\n'
        '\t}\n'
        '\tset_technology = {\n'
        '\t\tgwtank_chassis = 1\n'
        '\t}\n'
        '\tcreate_equipment_variant = {\n'
        '\t\tname = "MTZ-80 Armored Tractor"\n'
        '\t\ttype = light_tank_chassis_0\n'
        '\t\tparent_version = 0\n'
        '\t\tmodules = {\n'
        '\t\t\tmain_armament_slot = tank_heavy_machine_gun\n'
        '\t\t\tturret_type_slot = tank_light_fixed_superstructure_turret\n'
        '\t\t\tsuspension_type_slot = tank_bogie_suspension\n'
        '\t\t\tarmor_type_slot = tank_riveted_armor\n'
        '\t\t\tengine_type_slot = tank_gasoline_engine\n'
        '\t\t}\n'
        '\t\tupgrades = {\n'
        '\t\t\ttank_nsb_engine_upgrade = 1\n'
        '\t\t\ttank_nsb_armor_upgrade = 1\n'
        '\t\t}\n'
        '\t\tmodel = "red_tractor_fix_entity"\n'
        '\t}\n'
        '}\n\n'
    )
    peasant_tags = {"TRH", "BRT", "BHR", "STN", "SDL", "BDN"}
    country_ideas: dict[str, list[str]] = {
        "HLS": ["HLS_oligarchic_grip", "HLS_rising_separatism"],
        "KSR": ["KSR_party_dictatorship", "KSR_rural_partisans"],
        "OKC": ["OKC_corporate_state"],
        "FRU": ["FRU_forest_warlords"],
        **{t: ["peasant_grain_trade"] for t in peasant_tags},
    }
    country_characters: dict[str, list[str]] = {
        "HLS": ["HLS_ivan_pasichniak"],
        "KSR": ["KSR_viktor_boiechko"],
        "OKC": ["OKC_andrii_tkachuk"],
        "HVR": ["HVR_mc_petrenko"],
        "BDN": ["BDN_viktor_koreneplid"],
        "SDL": ["SDL_anastasiia_zemleryika"],
        "STR": ["STR_ivan_chobaniuk"],
        "STN": ["STN_yaroslav_tsyferblat"],
    }
    country_stability: dict[str, tuple[float, float]] = {
        "HLS": (0.35, 0.30),
        "KSR": (0.70, 0.45),
        "OKC": (0.55, 0.40),
        "FRU": (0.40, 0.55),
        "OTN": (0.65, 0.30),
    }

    for sp in specs:
        pops = {"democratic": 10, "neutrality": 10, "communism": 10, "fascism": 10}
        pops[sp.ideology] = 70
        elections = "yes" if sp.ideology == "democratic" else "no"
        stab, ws = country_stability.get(sp.tag, (0.55, 0.30))
        parts = [
            f"capital = {capitals[sp.tag]}\n"
            f'oob = "{sp.tag}_1936"\n\n'
            f"set_research_slots = 3\n"
            f"set_stability = {stab:.2f}\n"
            f"set_war_support = {ws:.2f}\n\n"
            "set_technology = {\n"
            "\tinfantry_weapons = 1\n"
            "}\n\n"
        ]
        if sp.tag == "KSR":
            parts.append(ksr_extra)
        if sp.tag in country_ideas:
            idea_lines = "\n".join(f"\t{i}" for i in country_ideas[sp.tag])
            parts.append(f"add_ideas = {{\n{idea_lines}\n}}\n\n")
        if sp.tag in country_characters:
            char_lines = "\n".join(f"recruit_character = {c}" for c in country_characters[sp.tag])
            parts.append(f"{char_lines}\n\n")
        parts.append(
            "set_politics = {\n"
            f"\truling_party = {sp.ideology}\n"
            '\tlast_election = "1936.1.1"\n'
            "\telection_frequency = 48\n"
            f"\telections_allowed = {elections}\n"
            "}\n\n"
            "set_popularities = {\n"
            f"\tdemocratic = {pops['democratic']}\n"
            f"\tneutrality = {pops['neutrality']}\n"
            f"\tcommunism = {pops['communism']}\n"
            f"\tfascism = {pops['fascism']}\n"
            "}\n"
        )
        (hist_countries_dir / f"{sp.tag} - {sp.file_name}.txt").write_text(
            "".join(parts), encoding="utf-8"
        )

    # 5. Update mod/history/states/*.txt
    for sf in sorted(STATES_DIR.glob("*.txt")):
        txt = sf.read_text(encoding="utf-8", errors="replace")
        sid = int(re.search(r"\bid\s*=\s*(\d+)", txt).group(1))  # type: ignore[union-attr]
        tag = state_owner[sid]
        txt = re.sub(r"(\bowner\s*=\s*)[A-Z0-9]{3}", rf"\g<1>{tag}", txt)
        txt = re.sub(r"(\badd_core_of\s*=\s*)[A-Z0-9]{3}", rf"\g<1>{tag}", txt)
        sf.write_text(txt, encoding="utf-8")

    # 6. Flags & localisation
    for sp in specs:
        write_flag(sp.tag, sp.rgb)

    loc_lines = ["l_english:"]
    for sp in specs:
        loc_lines.append(f' {sp.tag}:0 "{sp.display_name}"')
        loc_lines.append(f' {sp.tag}_DEF:0 "{sp.def_name}"')
        loc_lines.append(f' {sp.tag}_ADJ:0 "{sp.adj_name}"')
        for ideo in ("democratic", "neutrality", "communism", "fascism"):
            loc_lines.append(f' {sp.tag}_{ideo}:0 "{sp.display_name}"')
            loc_lines.append(f' {sp.tag}_{ideo}_DEF:0 "{sp.def_name}"')
    (MOD_DIR / "localisation" / "english" / "countries_l_english.yml").write_text(
        "\n".join(loc_lines) + "\n", encoding="utf-8-sig"
    )

    counts: dict[str, int] = {}
    for tag in state_owner.values():
        counts[tag] = counts.get(tag, 0) + 1
    print(f"Applied countries_map.png to {len(state_owner)} states:")
    for sp in specs:
        print(f"  {sp.tag} ({sp.display_name:28s}): {counts.get(sp.tag, 0):3d} states | capital={capitals[sp.tag]}")


if __name__ == "__main__":
    main()
