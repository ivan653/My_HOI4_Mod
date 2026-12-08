#!/usr/bin/env python3
"""
Renders a high-resolution preview illustration of proposed minor Victory Points
("малі міста") for Otyniia based on real OSM POIs mapped to HOI4 provinces.
Does NOT modify any mod/ game files.
"""

import csv
import json
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

PROJECT_DIR = "/home/ivan/ImportantFiles/My HOI4 Mod"
MAP_DIR = os.path.join(PROJECT_DIR, "mod", "map")
GEOJSON_PATH = os.path.join(PROJECT_DIR, "planet_24.675,48.609_25.060,48.775.osm.geojson")
OUT_PATH = os.path.join(PROJECT_DIR, "otyniia_vp_preview.png")

LON_MIN, LAT_MIN = 24.675, 48.609
LON_MAX, LAT_MAX = 25.060, 48.775
RX0, RY0, RX1, RY1 = 374, 100, 1674, 924

# Crop window around Otyniia in 2048x1024 map pixels
X0, Y0, X1, Y1 = 845, 175, 1110, 430
SCALE = 6


def lonlat_to_px(lon: float, lat: float):
    x = RX0 + (lon - LON_MIN) / (LON_MAX - LON_MIN) * (RX1 - RX0)
    y = RY0 + (LAT_MAX - lat) / (LAT_MAX - LAT_MIN) * (RY1 - RY0)
    return x, y


def to_canvas(px: float, py: float):
    return (px - X0) * SCALE, (py - Y0) * SCALE


def load_font(size: int, bold: bool = False):
    candidates = [
        "/usr/share/fonts/noto/NotoSans-Bold.ttf" if bold else "/usr/share/fonts/noto/NotoSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


# Curated proposed minor VPs per hit province (PID -> (label, vp, category, anchor_dx, anchor_dy))
PROPOSED_VPS = {
    260: ("Отинія (Центр / Костел)", 5, "center", 75, 65),
    248: ("Рада / Ліцей / Лікарня", 3, "civic", 90, -80),
    218: ("Станція «Отинія»", 3, "transport", -115, -65),
    250: ("Церква Різдва Богородиці", 2, "church", -15, -80),
    240: ("Стадіон «Славія» / АТБ", 2, "sport", -130, 60),
    684: ("Угорницький монастир", 2, "church", 15, -65),
    226: ("Нова Пошта №1", 1, "shop", -115, 25),
    267: ("Церква Параскеви Сербської", 1, "church", 65, 65),
    215: ("Магазин «Лісовичок»", 1, "shop", -15, -60),
    1024: ("Зуп. пл. 166 км", 1, "transport", -20, -55),
    2074: ("АЗС WOG (Траса)", 1, "shop", 95, 25),
}

CAT_COLORS = {
    "church": (235, 190, 55),     # gold
    "school": (80, 175, 255),     # sky blue
    "civic": (220, 95, 95),       # coral red
    "shop": (110, 215, 130),      # green
    "transport": (195, 130, 245), # purple
    "sport": (255, 155, 65),      # orange
    "center": (255, 225, 90),     # bright gold
}


def classify_poi(cat: str) -> str:
    if cat in ("place_of_worship", "monastery"):
        return "church"
    if cat in ("school", "college", "kindergarten", "library"):
        return "school"
    if cat in ("townhall", "hospital", "police", "fire_station", "memorial"):
        return "civic"
    if cat in ("station", "halt"):
        return "transport"
    if cat in ("stadium", "fitness_station"):
        return "sport"
    return "shop"


def main():
    prov_arr = np.array(Image.open(os.path.join(MAP_DIR, "provinces.bmp")))
    terr_arr = np.array(Image.open(os.path.join(MAP_DIR, "terrain.bmp")))
    riv_arr = np.array(Image.open(os.path.join(MAP_DIR, "rivers.bmp")))
    h_arr = np.array(Image.open(os.path.join(MAP_DIR, "heightmap.bmp")), dtype=np.float32)

    rgb_to_pid = {}
    with open(os.path.join(MAP_DIR, "definition.csv")) as f:
        for row in csv.reader(f, delimiter=";"):
            if len(row) >= 5:
                rgb_to_pid[(int(row[1]), int(row[2]), int(row[3]))] = int(row[0])

    # Build pid_crop
    crop_prov = prov_arr[Y0:Y1, X0:X1]
    crop_terr = terr_arr[Y0:Y1, X0:X1]
    crop_riv = riv_arr[Y0:Y1, X0:X1]
    crop_h = h_arr[Y0:Y1, X0:X1]

    ch, cw = crop_terr.shape
    pid_crop = np.zeros((ch, cw), dtype=np.int32)
    for y in range(ch):
        for x in range(cw):
            pid_crop[y, x] = rgb_to_pid.get(tuple(int(v) for v in crop_prov[y, x]), 0)

    # Base terrain colors + subtle hillshade
    base = np.zeros((ch, cw, 3), dtype=np.float32)
    base[:, :] = (165, 182, 138)              # plains
    base[crop_terr == 1] = (92, 132, 82)      # forest
    base[crop_terr == 13] = (182, 172, 156)   # urban
    base[crop_terr == 14] = (75, 135, 195)    # lake
    base[crop_terr == 15] = (55, 95, 145)     # sea

    # Hillshade from heightmap
    gx = np.zeros_like(crop_h)
    gy = np.zeros_like(crop_h)
    gx[:, 1:-1] = crop_h[:, 2:] - crop_h[:, :-2]
    gy[1:-1, :] = crop_h[2:, :] - crop_h[:-2, :]
    shade = np.clip(1.0 + (gx * -0.025 + gy * -0.025), 0.78, 1.18)
    base = np.clip(base * shade[:, :, None], 0, 255)

    # Tint proposed VP provinces softly
    vp_mask = np.isin(pid_crop, list(PROPOSED_VPS.keys()))
    base[vp_mask] = np.clip(base[vp_mask] * 0.72 + np.array([255, 232, 145]) * 0.28, 0, 255)

    # Upscale nearest-neighbor so province pixels are crisp
    img = Image.fromarray(base.astype(np.uint8), mode="RGB").resize((cw * SCALE, ch * SCALE), Image.NEAREST)
    draw = ImageDraw.Draw(img, "RGBA")

    # Draw province borders cleanly at scaled resolution
    for y in range(ch):
        for x in range(cw):
            p = pid_crop[y, x]
            is_vp = p in PROPOSED_VPS
            col = (40, 40, 40, 140) if not is_vp else (180, 95, 20, 220)
            w_line = 1 if not is_vp else 2
            if x + 1 < cw and pid_crop[y, x + 1] != p:
                sx = (x + 1) * SCALE
                draw.line([(sx, y * SCALE), (sx, (y + 1) * SCALE)], fill=col, width=w_line)
            if y + 1 < ch and pid_crop[y + 1, x] != p:
                sy = (y + 1) * SCALE
                draw.line([(x * SCALE, sy), ((x + 1) * SCALE, sy)], fill=col, width=w_line)

    # Draw rivers (indices 0..11 in rivers.bmp)
    riv_ys, riv_xs = np.where(crop_riv <= 11)
    for ry, rx in zip(riv_ys, riv_xs):
        draw.rectangle(
            [rx * SCALE + 1, ry * SCALE + 1, (rx + 1) * SCALE - 1, (ry + 1) * SCALE - 1],
            fill=(55, 140, 220, 220),
        )

    # Draw railways & Otyniia town boundary from GeoJSON
    with open(GEOJSON_PATH, encoding="utf-8") as f:
        gj = json.load(f)

    for feat in gj["features"]:
        p = feat.get("properties", {})
        g = feat["geometry"]
        if p.get("railway") == "rail" and g["type"] == "LineString":
            pts = [to_canvas(*lonlat_to_px(lon, lat)) for lon, lat in g["coordinates"]]
            if len(pts) >= 2:
                draw.line(pts, fill=(45, 45, 45, 230), width=4)
                draw.line(pts, fill=(235, 235, 235, 200), width=2)
        elif p.get("name") == "Отинія" and p.get("place") == "town" and g["type"] == "MultiPolygon":
            for poly in g["coordinates"]:
                pts = [to_canvas(*lonlat_to_px(lon, lat)) for lon, lat in poly[0]]
                draw.line(pts, fill=(200, 40, 40, 170), width=2)

    # Plot all individual POIs as small colored dots
    seen = set()
    poi_points = []
    for feat in gj["features"]:
        p = feat.get("properties", {})
        g = feat["geometry"]
        name = p.get("name")
        if not name:
            continue
        cat = p.get("amenity") or p.get("shop") or p.get("railway") or p.get("leisure") or p.get("historic")
        if not cat or cat in ("waste_basket", "drinking_water", "rail"):
            continue
        coords = g["coordinates"]
        if g["type"] == "Point":
            lon, lat = coords[0], coords[1]
        elif g["type"] == "Polygon":
            pts = coords[0]
            lon = sum(c[0] for c in pts) / len(pts)
            lat = sum(c[1] for c in pts) / len(pts)
        elif g["type"] == "MultiPolygon":
            pts = coords[0][0]
            lon = sum(c[0] for c in pts) / len(pts)
            lat = sum(c[1] for c in pts) / len(pts)
        else:
            continue
        if not (24.820 <= lon <= 24.887 and 48.711 <= lat <= 48.757):
            continue
        if (name, cat) in seen:
            continue
        seen.add((name, cat))
        px, py = lonlat_to_px(lon, lat)
        cx, cy = to_canvas(px, py)
        c_cat = classify_poi(cat)
        col = CAT_COLORS[c_cat]
        r = 5
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col + (240,), outline=(20, 20, 20, 255), width=1)
        poi_points.append((c_cat, name, px, py))

    font_title = load_font(22, bold=True)
    font_sub = load_font(14, bold=False)
    font_vp = load_font(15, bold=True)
    font_lbl = load_font(14, bold=True)
    font_small = load_font(12, bold=False)

    # Draw HOI4-style VP badges + callout labels at province centroids
    for pid, (label, vp, c_cat, dx, dy) in PROPOSED_VPS.items():
        ys, xs = np.where(pid_crop == pid)
        if len(xs) == 0:
            continue
        mx = (xs.mean() + 0.5) * SCALE
        my = (ys.mean() + 0.5) * SCALE
        lx = mx + dx
        ly = my + dy

        # Leader line
        draw.line([(mx, my), (lx, ly)], fill=(25, 25, 25, 220), width=2)

        # VP square/star marker at province centroid
        bs = 12 if vp >= 5 else 10
        badge_col = (255, 200, 40) if vp >= 3 else (235, 235, 235)
        draw.rectangle([mx - bs, my - bs, mx + bs, my + bs], fill=badge_col + (255,), outline=(20, 20, 20, 255), width=2)
        vtxt = str(vp)
        bbox = draw.textbbox((0, 0), vtxt, font=font_vp)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text((mx - tw / 2, my - th / 2 - 2), vtxt, fill=(15, 15, 15, 255), font=font_vp)

        # Label box
        sub_txt = f"PID {pid}  •  {vp} VP"
        b1 = draw.textbbox((0, 0), label, font=font_lbl)
        b2 = draw.textbbox((0, 0), sub_txt, font=font_small)
        box_w = max(b1[2] - b1[0], b2[2] - b2[0]) + 14
        box_h = (b1[3] - b1[1]) + (b2[3] - b2[1]) + 14

        bx0 = max(8, min(cw * SCALE - box_w - 8, lx - box_w / 2))
        by0 = max(64, min(ch * SCALE - box_h - 60, ly - box_h / 2))
        draw.rounded_rectangle([bx0, by0, bx0 + box_w, by0 + box_h], radius=6, fill=(24, 28, 36, 225), outline=CAT_COLORS[c_cat] + (255,), width=2)
        draw.text((bx0 + 7, by0 + 4), label, fill=(250, 250, 250, 255), font=font_lbl)
        draw.text((bx0 + 7, by0 + 23), sub_txt, fill=(195, 205, 220, 255), font=font_small)

    # Header banner
    draw.rectangle([0, 0, cw * SCALE, 56], fill=(18, 22, 28, 235))
    draw.text((16, 8), "Отинія: прев'ю «малих міст» (Victory Points) на основі OSM POI", fill=(255, 220, 110, 255), font=font_title)
    draw.text((16, 35), f"Знайдено {len(poi_points)} об'єктів у {len(PROPOSED_VPS)} провінціях HOI4 (1 провінція = 1 VP)", fill=(205, 215, 225, 255), font=font_sub)

    # Bottom legend bar
    bh = 46
    draw.rectangle([0, ch * SCALE - bh, cw * SCALE, ch * SCALE], fill=(18, 22, 28, 235))
    legend_items = [
        ("Церкви / Монастирі", CAT_COLORS["church"]),
        ("Школи / Ліцей", CAT_COLORS["school"]),
        ("Рада / Лікарня", CAT_COLORS["civic"]),
        ("Магазини / Кафе / АЗС", CAT_COLORS["shop"]),
        ("Залізниця", CAT_COLORS["transport"]),
        ("Стадіон", CAT_COLORS["sport"]),
    ]
    lx_cur = 18
    ly_cur = ch * SCALE - bh + 15
    for name_l, col in legend_items:
        draw.ellipse([lx_cur, ly_cur, lx_cur + 14, ly_cur + 14], fill=col + (255,), outline=(255, 255, 255, 200))
        draw.text((lx_cur + 20, ly_cur - 1), name_l, fill=(235, 235, 235, 255), font=font_small)
        lx_cur += len(name_l) * 8 + 42

    img.save(OUT_PATH)
    print(f"Saved preview to {OUT_PATH} ({img.size[0]}x{img.size[1]})")


if __name__ == "__main__":
    main()
