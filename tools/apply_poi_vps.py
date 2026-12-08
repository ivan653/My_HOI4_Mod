#!/usr/bin/env python3
"""
Applies 48 curated real-world OSM landmark Victory Points ("малі міста")
across all settlements on the map into:
  - mod/history/states/*.txt  (inside the exact state owning each province)
  - mod/localisation/english/replace/TST_replace_l_english.yml (UTF-8 with BOM)
Also renders a full-map overview image: poi_vps_full_map.png.
"""

import csv
import glob
import os
import re
import numpy as np
from PIL import Image, ImageDraw, ImageFont

PROJECT_DIR = "/home/ivan/ImportantFiles/My HOI4 Mod"
MOD_DIR = os.path.join(PROJECT_DIR, "mod")
STATES_DIR = os.path.join(MOD_DIR, "history", "states")
LOC_PATH = os.path.join(MOD_DIR, "localisation", "english", "replace", "TST_replace_l_english.yml")
MAP_DIR = os.path.join(MOD_DIR, "map")
PREVIEW_OUT = os.path.join(PROJECT_DIR, "poi_vps_full_map.png")

# PID -> (English HOI4 VP name, VP value, Category)
MINOR_VPS = {
    # Otyniia
    248: ("Otyniia Lyceum", 3, "civic"),
    218: ("Otyniia Station", 3, "transport"),
    250: ("Nativity Church", 2, "church"),
    240: ("Slaviia Stadium", 2, "sport"),
    226: ("Nova Poshta No. 1", 1, "shop"),
    215: ("Lisovychok", 1, "shop"),
    2074: ("WOG Highway", 1, "shop"),

    # Uhornyky / Babianka / Strupkiv
    267: ("St. Paraskeva Church", 1, "church"),
    684: ("Uhornyky Monastery", 2, "church"),
    2935: ("Transfiguration Monastery", 2, "church"),
    1024: ("Platform 166 km", 1, "transport"),

    # Korshiv & Kazaniv
    590: ("Korshiv Station", 3, "transport"),
    335: ("Korshiv Agrarian Lyceum", 2, "school"),
    327: ("Korshiv Care Home", 1, "civic"),
    325: ("Korshiv Park", 1, "sport"),
    398: ("Hospodar Store", 1, "shop"),
    3379: ("Tsaryna Lavandy", 1, "sport"),

    # Havrylivka
    113: ("Havrylivka Council", 2, "civic"),
    133: ("Havrylivka School", 2, "school"),
    126: ("Havrylivka Bakery", 1, "shop"),
    106: ("Havrylivka Memorial", 1, "civic"),

    # Vorona
    416: ("Vorona Lyceum", 2, "school"),
    413: ("Assumption Church", 1, "church"),
    431: ("Vorona Halt", 1, "transport"),
    400: ("Vorona Auto Shop", 1, "shop"),

    # Paryshche
    440: ("Ascension Church", 2, "church"),
    453: ("Paryshche School", 2, "school"),

    # Lisnyi Khlibychyn
    287: ("Khlibychyn Halt", 1, "transport"),
    292: ("Khlibychyn School", 2, "school"),
    1287: ("GTA Fuel Station", 1, "shop"),

    # Holoskiv / Hlyboka / Cheremkhiv
    2540: ("Holoskiv Station", 2, "transport"),
    533: ("Chaina Bar", 1, "shop"),
    2407: ("Cheremkhiv Halt", 1, "transport"),

    # Sidlyshche / Khorosna / Bodnariv / Vyshnivtsi
    744: ("Sidlyshche Club", 2, "civic"),
    739: ("Sidlyshche Memorial", 1, "civic"),
    3233: ("Bredtheim Cemetery", 1, "civic"),
    3234: ("St. Joseph Chapel", 1, "church"),
    1173: ("40th Rocket Regiment", 2, "civic"),

    # Other villages (Velesnytsia, Vynohrad, Volosiv, Torhovytsia, Lisky, Molodyliv, Stanislavivka, Kaminne)
    46: ("Intercession Church", 1, "church"),
    57: ("St. Nicholas Church", 1, "church"),
    82: ("Volosiv Shop", 1, "shop"),
    480: ("Torhovytsia Church", 1, "church"),
    610: ("Lisky Shop", 1, "shop"),
    3206: ("Molodyliv Church", 1, "church"),
    1625: ("Tysmenchany Halt", 1, "transport"),
    1304: ("Krai Neba", 1, "shop"),
    1332: ("Ekvius Equestrian Club", 1, "sport"),
    3765: ("Klen Cafe", 1, "shop"),
}


def apply_to_states() -> dict:
    # Build pid -> state_file map and collect existing VPs
    pid_to_file = {}
    existing_vps = {}
    for sf in sorted(glob.glob(os.path.join(STATES_DIR, "*.txt"))):
        with open(sf, "r", encoding="utf-8") as f:
            txt = f.read()
        m_p = re.search(r"provinces\s*=\s*\{([^}]+)\}", txt)
        if m_p:
            for tok in m_p.group(1).split():
                if tok.isdigit():
                    pid_to_file[int(tok)] = sf
        for m_v in re.finditer(r"victory_points\s*=\s*\{\s*(\d+)\s+(\d+)\s*\}", txt):
            existing_vps[int(m_v.group(1))] = int(m_v.group(2))

    # Group new VPs by state file
    file_to_vps = {}
    for pid, (name, vp_val, _cat) in MINOR_VPS.items():
        if pid not in pid_to_file:
            raise ValueError(f"PID {pid} ({name}) not found in any state file!")
        file_to_vps.setdefault(pid_to_file[pid], []).append((pid, name, vp_val))

    updated_files = 0
    added_vps = 0
    for sf, vp_list in sorted(file_to_vps.items()):
        with open(sf, "r", encoding="utf-8") as f:
            txt = f.read()

        changed = False
        for pid, name, vp_val in vp_list:
            vp_line = f"\t\tvictory_points = {{ {pid} {vp_val} }} # {name}"
            pat = re.compile(rf"^[ \t]*victory_points\s*=\s*\{{\s*{pid}\s+\d+\s*\}}.*$", re.MULTILINE)
            if pat.search(txt):
                new_txt = pat.sub(vp_line, txt)
                if new_txt != txt:
                    txt = new_txt
                    changed = True
            else:
                # Insert right before closing brace of history = { ... }
                # Find the `history = {` block and its matching `}`
                m_hist = re.search(r"history\s*=\s*\{", txt)
                if not m_hist:
                    raise ValueError(f"No history block in {sf}")
                depth = 0
                insert_pos = None
                for i in range(m_hist.start(), len(txt)):
                    if txt[i] == "{":
                        depth += 1
                    elif txt[i] == "}":
                        depth -= 1
                        if depth == 0:
                            insert_pos = i
                            break
                if insert_pos is None:
                    raise ValueError(f"Unclosed history block in {sf}")
                # Back up to start of line containing the closing brace
                line_start = txt.rfind("\n", 0, insert_pos) + 1
                txt = txt[:line_start] + vp_line + "\n" + txt[line_start:]
                changed = True
                added_vps += 1

        if changed:
            with open(sf, "w", encoding="utf-8") as f:
                f.write(txt)
            updated_files += 1

    print(f"States updated: {updated_files}, new victory_points added: {added_vps}")
    return existing_vps


def apply_to_localisation() -> None:
    with open(LOC_PATH, "r", encoding="utf-8-sig") as f:
        lines = f.read().splitlines()

    # Track existing VICTORY_POINTS_<pid> lines
    existing_idx = {}
    for idx, line in enumerate(lines):
        m = re.match(r"^\s*VICTORY_POINTS_(\d+):0\s+", line)
        if m:
            existing_idx[int(m.group(1))] = idx

    added = 0
    for pid, (name, _vp_val, _cat) in sorted(MINOR_VPS.items()):
        entry = f' VICTORY_POINTS_{pid}:0 "{name}"'
        if pid in existing_idx:
            lines[existing_idx[pid]] = entry
        else:
            lines.append(entry)
            added += 1

    with open(LOC_PATH, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Localisation updated ({LOC_PATH}): {added} entries added")


def render_overview(existing_major_vps: dict) -> None:
    prov_arr = np.array(Image.open(os.path.join(MAP_DIR, "provinces.bmp")))
    terr_arr = np.array(Image.open(os.path.join(MAP_DIR, "terrain.bmp")))
    h_arr = np.array(Image.open(os.path.join(MAP_DIR, "heightmap.bmp")), dtype=np.float32)

    rgb_to_pid = {}
    with open(os.path.join(MAP_DIR, "definition.csv")) as f:
        for row in csv.reader(f, delimiter=";"):
            if len(row) >= 5:
                rgb_to_pid[(int(row[1]), int(row[2]), int(row[3]))] = int(row[0])

    # Crop to land rectangle
    RX0, RY0, RX1, RY1 = 374, 100, 1674, 924
    cp = prov_arr[RY0:RY1, RX0:RX1]
    ct = terr_arr[RY0:RY1, RX0:RX1]
    ch = h_arr[RY0:RY1, RX0:RX1]

    base = np.zeros((ct.shape[0], ct.shape[1], 3), dtype=np.float32)
    base[:, :] = (165, 182, 138)
    base[ct == 1] = (92, 132, 82)
    base[ct == 13] = (182, 172, 156)
    base[ct == 14] = (75, 135, 195)
    base[ct == 15] = (55, 95, 145)

    gx = np.zeros_like(ch)
    gy = np.zeros_like(ch)
    gx[:, 1:-1] = ch[:, 2:] - ch[:, :-2]
    gy[1:-1, :] = ch[2:, :] - ch[:-2, :]
    shade = np.clip(1.0 + (gx * -0.02 + gy * -0.02), 0.80, 1.15)
    base = np.clip(base * shade[:, :, None], 0, 255).astype(np.uint8)

    # Map every pixel RGB -> PID via fast packed uint32 LUT
    packed = (cp[:, :, 0].astype(np.uint32) << 16) | (cp[:, :, 1].astype(np.uint32) << 8) | cp[:, :, 2].astype(np.uint32)
    packed_to_pid = {(r << 16) | (g << 8) | b: pid for (r, g, b), pid in rgb_to_pid.items()}

    scale = 2
    img = Image.fromarray(base, mode="RGB").resize((ct.shape[1] * scale, ct.shape[0] * scale), Image.NEAREST)
    draw = ImageDraw.Draw(img, "RGBA")

    font_lbl = ImageFont.truetype("/usr/share/fonts/noto/NotoSans-Bold.ttf", 12)
    font_title = ImageFont.truetype("/usr/share/fonts/noto/NotoSans-Bold.ttf", 22)

    # Compute centroids for all target VPs (major + minor)
    all_target = set(MINOR_VPS.keys()) | set(existing_major_vps.keys())
    pid_to_packed = {pid: pk for pk, pid in packed_to_pid.items() if pid in all_target}

    cat_colors = {
        "church": (235, 190, 55),
        "school": (80, 175, 255),
        "civic": (220, 95, 95),
        "shop": (110, 215, 130),
        "transport": (195, 130, 245),
        "sport": (255, 155, 65),
    }

    # Draw major VPs (white/gold squares)
    for pid, vp_val in existing_major_vps.items():
        if pid in MINOR_VPS or pid not in pid_to_packed:
            continue
        ys, xs = np.where(packed == pid_to_packed[pid])
        if len(xs) == 0:
            continue
        cx, cy = xs.mean() * scale, ys.mean() * scale
        r = 6
        draw.rectangle([cx - r, cy - r, cx + r, cy + r], fill=(255, 215, 60, 255), outline=(20, 20, 20, 255), width=2)

    # Draw new minor VPs (colored dots + small labels)
    for pid, (name, vp_val, cat) in MINOR_VPS.items():
        if pid not in pid_to_packed:
            continue
        ys, xs = np.where(packed == pid_to_packed[pid])
        if len(xs) == 0:
            continue
        cx, cy = xs.mean() * scale, ys.mean() * scale
        col = cat_colors.get(cat, (230, 230, 230))
        r = 6 if vp_val >= 2 else 5
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col + (255,), outline=(15, 15, 15, 255), width=2)
        draw.text((cx + 8, cy - 7), f"{name} ({vp_val})", fill=(20, 20, 20, 255), font=font_lbl)
        draw.text((cx + 7, cy - 8), f"{name} ({vp_val})", fill=(255, 255, 255, 255), font=font_lbl)

    draw.rectangle([0, 0, img.size[0], 44], fill=(18, 22, 28, 230))
    draw.text(
        (14, 8),
        f"Full Map Victory Points: {len(existing_major_vps)} main settlements (squares) + {len(MINOR_VPS)} new landmark VPs (circles)",
        fill=(255, 220, 110, 255),
        font=font_title,
    )
    img.save(PREVIEW_OUT)
    print(f"Saved full-map overview to {PREVIEW_OUT}")


if __name__ == "__main__":
    existing = apply_to_states()
    apply_to_localisation()
    render_overview(existing)
