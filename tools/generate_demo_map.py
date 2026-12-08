#!/usr/bin/env python3
"""
Generates the custom demo map for My HOI4 Mod:
- 2048x1024 flat plains continent surrounded by 4 sea provinces
- Central lake province
- 8 land provinces grouped into 2 states
- 2 strictly 4-connected rivers (one flowing into the lake, one flowing to the sea)
- Matching heightmap, world_normal, terrain, trees, cities, and DDS colormaps
- Strategic regions, supply areas, and map metadata files
"""

import os
import shutil
import struct
from PIL import Image, ImageDraw

GAME_DIR = "/home/ivan/.local/share/Steam/steamapps/common/Hearts of Iron IV"
MOD_DIR = "/home/ivan/ImportantFiles/My HOI4 Mod/mod"
MAP_DIR = os.path.join(MOD_DIR, "map")
TERRAIN_DIR = os.path.join(MAP_DIR, "terrain")
STRAT_DIR = os.path.join(MAP_DIR, "strategicregions")
SUPPLY_DIR = os.path.join(MAP_DIR, "supplyareas")
STATES_DIR = os.path.join(MOD_DIR, "history", "states")

W, H = 2048, 1024
HALF_W, HALF_H = W // 2, H // 2
TREE_W, TREE_H = 600, 300

# Continent bounding box
CX0, CY0, CX1, CY1 = 320, 160, 1728, 864
# Central lake ellipse
LAKE_CX, LAKE_CY = 1024, 512
LAKE_RX, LAKE_RY = 160, 110

# Province definitions: id -> (R, G, B, type, coastal, terrain, continent)
PROVINCES = {
    1:  (20,  60, 180, "sea",  "true",  "ocean",  0),  # North Sea
    2:  (20,  80, 200, "sea",  "true",  "ocean",  0),  # South Sea
    3:  (40,  70, 190, "sea",  "true",  "ocean",  0),  # West Sea
    4:  (40,  90, 210, "sea",  "true",  "ocean",  0),  # East Sea
    5:  (60, 160, 220, "lake", "false", "lakes",  1),  # Central Lake
    6:  (120, 180,  70, "land", "true",  "plains", 1), # NW Plains
    7:  (140, 190,  80, "land", "true",  "plains", 1), # N-Center-W Plains
    8:  (160, 200,  90, "land", "true",  "plains", 1), # N-Center-E Plains
    9:  (180, 210, 100, "land", "true",  "plains", 1), # NE Plains
    10: (110, 160,  90, "land", "true",  "plains", 1), # SW Plains
    11: (130, 170, 100, "land", "true",  "plains", 1), # S-Center-W Plains (Capital)
    12: (150, 180, 110, "land", "true",  "plains", 1), # S-Center-E Plains
    13: (170, 190, 120, "land", "true",  "plains", 1), # SE Plains
}


def write_dds_rgba(path: str, img_rgba: Image.Image) -> None:
    """Write an uncompressed 32-bit BGRA DDS file (compatible with Clausewitz engine)."""
    img = img_rgba.convert("RGBA")
    width, height = img.size
    pitch = width * 4

    # Convert RGBA -> BGRA
    r, g, b, a = img.split()
    bgra = Image.merge("RGBA", (b, g, r, a)).tobytes()

    # DDS header (124 bytes) + magic (4 bytes)
    dwSize = 124
    dwFlags = 0x1 | 0x2 | 0x4 | 0x1000 | 0x8  # CAPS | HEIGHT | WIDTH | PIXELFORMAT | PITCH
    dwHeight = height
    dwWidth = width
    dwPitchOrLinearSize = pitch
    dwDepth = 0
    dwMipMapCount = 1
    dwReserved1 = [0] * 11

    # DDS_PIXELFORMAT (32 bytes)
    pfSize = 32
    pfFlags = 0x40 | 0x1  # DDPF_RGB | DDPF_ALPHAPIXELS
    pfFourCC = 0
    pfRGBBitCount = 32
    pfRBitMask = 0x00FF0000
    pfGBitMask = 0x0000FF00
    pfBBitMask = 0x000000FF
    pfABitMask = 0xFF000000

    dwCaps = 0x1000  # DDSCAPS_TEXTURE
    dwCaps2 = 0
    dwCaps3 = 0
    dwCaps4 = 0
    dwReserved2 = 0

    header = struct.pack(
        "<4s7I11I8I5I",
        b"DDS ",
        dwSize, dwFlags, dwHeight, dwWidth, dwPitchOrLinearSize, dwDepth, dwMipMapCount,
        *dwReserved1,
        pfSize, pfFlags, pfFourCC, pfRGBBitCount, pfRBitMask, pfGBitMask, pfBBitMask, pfABitMask,
        dwCaps, dwCaps2, dwCaps3, dwCaps4, dwReserved2,
    )
    with open(path, "wb") as f:
        f.write(header)
        f.write(bgra)


def save_indexed_bmp_vanilla_header(img: Image.Image, path: str) -> None:
    """Save an 8-bit paletted BMP with biClrUsed=0 and biClrImportant=0 like vanilla HOI4."""
    img.save(path, format="BMP")
    with open(path, "r+b") as f:
        f.seek(46)
        f.write(struct.pack("<II", 0, 0))


def get_vanilla_palette(filename: str):
    im = Image.open(os.path.join(GAME_DIR, "map", filename))
    return im.getpalette()


def main():
    for d in [MAP_DIR, TERRAIN_DIR, STRAT_DIR, SUPPLY_DIR, STATES_DIR]:
        os.makedirs(d, exist_ok=True)

    # 1. Build continent & lake masks
    land_mask = Image.new("L", (W, H), 0)
    draw_land = ImageDraw.Draw(land_mask)
    draw_land.rounded_rectangle([CX0, CY0, CX1, CY1], radius=80, fill=255)

    lake_mask = Image.new("L", (W, H), 0)
    draw_lake = ImageDraw.Draw(lake_mask)
    draw_lake.ellipse(
        [LAKE_CX - LAKE_RX, LAKE_CY - LAKE_RY, LAKE_CX + LAKE_RX, LAKE_CY + LAKE_RY],
        fill=255,
    )

    land_px = land_mask.load()
    lake_px = lake_mask.load()

    # 2. Build provinces.bmp (24-bit RGB)
    prov_img = Image.new("RGB", (W, H), PROVINCES[1][:3])
    prov_px = prov_img.load()

    # 3. Build heightmap.bmp (8-bit L) - flat land at 110, water at 85
    height_img = Image.new("L", (W, H), 85)
    height_px = height_img.load()

    # 4. Build terrain.bmp (8-bit P with vanilla palette) - 0=plains, 15=ocean
    terrain_img = Image.new("P", (W, H), 15)
    terrain_img.putpalette(get_vanilla_palette("terrain.bmp"))
    terrain_px = terrain_img.load()

    # 5. Build rivers.bmp (8-bit P with vanilla palette) - 255=land, 254=water
    rivers_img = Image.new("P", (W, H), 254)
    rivers_img.putpalette(get_vanilla_palette("rivers.bmp"))
    rivers_px = rivers_img.load()

    # 6. Build cities.bmp (8-bit P with vanilla palette) - 15=ocean, 0=land
    cities_img = Image.new("P", (W, H), 15)
    cities_img.putpalette(get_vanilla_palette("cities.bmp"))
    cities_px = cities_img.load()

    # Staggered grid splits for land provinces so no two adjacent provinces share exact center X
    x_splits_north = [640, 1024, 1360]
    x_splits_south = [710, 1070, 1430]
    y_split = 512

    for y in range(H):
        for x in range(W):
            is_lake = lake_px[x, y] > 0
            is_land = (land_px[x, y] > 0) and (not is_lake)

            if is_land:
                # Determine land province ID (6..13) with staggered north/south borders
                splits = x_splits_north if y < y_split else x_splits_south
                col = 0
                if x >= splits[2]:
                    col = 3
                elif x >= splits[1]:
                    col = 2
                elif x >= splits[0]:
                    col = 1
                pid = (6 + col) if y < y_split else (10 + col)
                prov_px[x, y] = PROVINCES[pid][:3]
                height_px[x, y] = 110
                terrain_px[x, y] = 0
                rivers_px[x, y] = 255
                cities_px[x, y] = 0
            elif is_lake:
                prov_px[x, y] = PROVINCES[5][:3]
                height_px[x, y] = 85
                terrain_px[x, y] = 15
                rivers_px[x, y] = 254
                cities_px[x, y] = 15
            else:
                # 4 surrounding sea provinces (staggered so center X values are all distinct)
                if y < CY0:
                    pid = 1 if x < 1600 else 4
                elif y > CY1:
                    pid = 2 if x > 400 else 3
                elif x < W // 2:
                    pid = 3
                else:
                    pid = 4
                prov_px[x, y] = PROVINCES[pid][:3]
                height_px[x, y] = 85
                terrain_px[x, y] = 15
                rivers_px[x, y] = 254
                cities_px[x, y] = 15

    # Draw 2 strictly 4-connected rivers in rivers.bmp
    def draw_river_path(points):
        """Draw a strictly 4-connected 1px river path. First point = source (0)."""
        # Expand segments into 4-connected pixels
        pixels = []
        for i in range(len(points) - 1):
            x0, y0 = points[i]
            x1, y1 = points[i + 1]
            cx, cy = x0, y0
            if not pixels:
                pixels.append((cx, cy))
            while (cx, cy) != (x1, y1):
                if cx != x1:
                    cx += 1 if x1 > cx else -1
                elif cy != y1:
                    cy += 1 if y1 > cy else -1
                pixels.append((cx, cy))

        # Keep only pixels that are on land (stop right as we reach water 254)
        land_pixels = []
        for (px, py) in pixels:
            if rivers_px[px, py] == 254:
                break
            land_pixels.append((px, py))

        n = len(land_pixels)
        for idx, (px, py) in enumerate(land_pixels):
            if idx == 0:
                rivers_px[px, py] = 0  # green source
            else:
                # Gradually widen river from index 3 to 6
                frac = idx / max(1, n - 1)
                if frac < 0.25:
                    rivers_px[px, py] = 3
                elif frac < 0.55:
                    rivers_px[px, py] = 4
                elif frac < 0.80:
                    rivers_px[px, py] = 5
                else:
                    rivers_px[px, py] = 6

    # River 1: North River — flows south along the border of provinces 7 & 8 into the central lake
    draw_river_path([
        (960, 220),
        (1024, 220),
        (1024, 420),  # hits lake at y=402
    ])

    # River 2: East River — flows from near the east side of the lake along border of 8/12 & 9/13 to East Sea
    draw_river_path([
        (1240, 460),
        (1240, 512),
        (1740, 512),  # hits East Sea at x=1728
    ])

    # River 3 (bonus small western tributary flowing to West Sea, or keep strictly 2 rivers as requested!)
    # User asked for "пару рік" (a couple of rivers) -> 2 rivers is exact and clean!

    # Save BMPs
    prov_img.save(os.path.join(MAP_DIR, "provinces.bmp"), format="BMP")
    height_img.save(os.path.join(MAP_DIR, "heightmap.bmp"), format="BMP")
    save_indexed_bmp_vanilla_header(terrain_img, os.path.join(MAP_DIR, "terrain.bmp"))
    save_indexed_bmp_vanilla_header(rivers_img, os.path.join(MAP_DIR, "rivers.bmp"))
    save_indexed_bmp_vanilla_header(cities_img, os.path.join(MAP_DIR, "cities.bmp"))

    # 7. trees.bmp (600x300, 8-bit P with vanilla palette, index 0 = no trees)
    trees_img = Image.new("P", (TREE_W, TREE_H), 0)
    trees_img.putpalette(get_vanilla_palette("trees.bmp"))
    save_indexed_bmp_vanilla_header(trees_img, os.path.join(MAP_DIR, "trees.bmp"))

    # 8. world_normal.bmp (1024x512, 24-bit RGB, flat normal (128, 128, 255))
    normal_img = Image.new("RGB", (HALF_W, HALF_H), (128, 128, 255))
    normal_img.save(os.path.join(MAP_DIR, "world_normal.bmp"), format="BMP")

    # 9. Terrain DDS colormaps (1024x512)
    land_half = land_mask.resize((HALF_W, HALF_H), Image.NEAREST)
    lake_half = lake_mask.resize((HALF_W, HALF_H), Image.NEAREST)
    lh_px = land_half.load()
    lkh_px = lake_half.load()

    cmap_img = Image.new("RGBA", (HALF_W, HALF_H), (30, 60, 105, 0))
    cmap_px = cmap_img.load()
    for y in range(HALF_H):
        for x in range(HALF_W):
            if lh_px[x, y] > 0 and lkh_px[x, y] == 0:
                cmap_px[x, y] = (92, 126, 62, 0)  # flat green plains
            elif lkh_px[x, y] > 0:
                cmap_px[x, y] = (40, 95, 145, 0)  # lake water

    write_dds_rgba(os.path.join(TERRAIN_DIR, "colormap_rgb_cityemissivemask_a.dds"), cmap_img)

    water_img = Image.new("RGBA", (HALF_W, HALF_H), (28, 74, 122, 255))
    write_dds_rgba(os.path.join(TERRAIN_DIR, "colormap_water_0.dds"), water_img)

    fow_img = Image.new("RGBA", (HALF_W, HALF_H), (90, 100, 110, 128))
    write_dds_rgba(os.path.join(TERRAIN_DIR, "fow_rgb_waterspec_a.dds"), fow_img)

    # 10. definition.csv
    lines = ["0;0;0;0;land;false;unknown;0"]
    for pid in sorted(PROVINCES.keys()):
        r, g, b, ptype, coastal, terrain, cont = PROVINCES[pid]
        lines.append(f"{pid};{r};{g};{b};{ptype};{coastal};{terrain};{cont}")
    with open(os.path.join(MAP_DIR, "definition.csv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")

    # 11. default.map & continent.txt & adjacencies.csv & empty map files
    with open(os.path.join(MAP_DIR, "default.map"), "w", encoding="utf-8") as f:
        f.write(
            'definitions = "definition.csv"\n'
            'provinces = "provinces.bmp"\n'
            'positions = "positions.txt"\n'
            'terrain = "terrain.bmp"\n'
            'rivers = "rivers.bmp"\n'
            'heightmap = "heightmap.bmp"\n'
            'tree_definition = "trees.bmp"\n'
            'continent = "continent.txt"\n'
            'adjacency_rules = "adjacency_rules.txt"\n'
            'adjacencies = "adjacencies.csv"\n'
            'ambient_object = "ambient_object.txt"\n'
            'seasons = "seasons.txt"\n'
            'tree = { 3 4 7 10 }\n'
        )

    with open(os.path.join(MAP_DIR, "continent.txt"), "w", encoding="utf-8") as f:
        f.write("continents = {\n\tmain_continent\n}\n")

    with open(os.path.join(MAP_DIR, "adjacencies.csv"), "w", encoding="utf-8") as f:
        f.write("From;To;Type;Through;start_x;start_y;stop_x;stop_y;adjacency_rule_name;Comment\n")
        f.write("-1;-1;;-1;-1;-1;-1;-1;-1 \n")

    for empty_fn in [
        "adjacency_rules.txt",
        "ambient_object.txt",
        "positions.txt",
    ]:
        with open(os.path.join(MAP_DIR, empty_fn), "w", encoding="utf-8") as f:
            f.write("")

    # Compute province centroids (world X = px_x, world Z = H - 1 - px_y)
    color_to_pid = {v[:3]: k for k, v in PROVINCES.items()}
    sums = {pid: [0, 0, 0] for pid in PROVINCES}
    for y in range(H):
        for x in range(W):
            pid = color_to_pid[prov_px[x, y]]
            sums[pid][0] += x
            sums[pid][1] += y
            sums[pid][2] += 1

    centroids = {}
    for pid, (sx, sy, cnt) in sums.items():
        cx = sx / cnt
        cz = (H - 1) - (sy / cnt)
        centroids[pid] = (cx, cz)

    with open(os.path.join(MAP_DIR, "unitstacks.txt"), "w", encoding="utf-8") as f:
        for pid in sorted(centroids):
            cx, cz = centroids[pid]
            wy = 9.50 if pid <= 5 else 10.50
            f.write(f"{pid};0;{cx:.2f};{wy:.2f};{cz:.2f};0.00;1.00\n")

    with open(os.path.join(MAP_DIR, "buildings.txt"), "w", encoding="utf-8") as f:
        cx1, cz1 = centroids[11]
        cx2, cz2 = centroids[7]
        lines = [
            f"1;industrial_complex;{cx1:.2f};10.50;{cz1:.2f};0.00;0",
            f"1;arms_factory;{cx1 + 10:.2f};10.50;{cz1:.2f};0.00;0",
            f"1;air_base;{cx1 - 10:.2f};10.50;{cz1:.2f};0.00;0",
            f"1;supply_node;{cx1:.2f};10.50;{cz1 + 10:.2f};0.00;0",
            f"2;industrial_complex;{cx2:.2f};10.50;{cz2:.2f};0.00;0",
            f"2;arms_factory;{cx2 + 10:.2f};10.50;{cz2:.2f};0.00;0",
            f"2;supply_node;{cx2:.2f};10.50;{cz2 + 10:.2f};0.00;0",
        ]
        # Add naval_base_spawn for every coastal land province (6..13)
        # Find an actual coastal pixel inside each land province adjacent to a sea province (1..4)
        prov_to_state = {6: 2, 7: 2, 8: 2, 9: 2, 10: 1, 11: 1, 12: 1, 13: 1}
        found_port = {}
        for y in range(1, H - 1):
            for x in range(1, W - 1):
                pid = color_to_pid[prov_px[x, y]]
                if pid in prov_to_state and pid not in found_port:
                    for nx, ny in ((x+1, y), (x-1, y), (x, y+1), (x, y-1)):
                        npid = color_to_pid[prov_px[nx, ny]]
                        if npid in (1, 2, 3, 4):
                            found_port[pid] = (x, (H - 1) - y, npid)
                            break
        for pid in sorted(found_port):
            px_x, pz, sea_pid = found_port[pid]
            sid = prov_to_state[pid]
            lines.append(f"{sid};naval_base_spawn;{px_x:.2f};9.50;{pz:.2f};0.00;{sea_pid}")
        f.write("\n".join(lines))

    with open(os.path.join(MAP_DIR, "supply_nodes.txt"), "w", encoding="utf-8") as f:
        f.write("1 11 \n1 7 \n")

    with open(os.path.join(MAP_DIR, "railways.txt"), "w", encoding="utf-8") as f:
        f.write("1 2 11 7 \n")

    with open(os.path.join(MAP_DIR, "weatherpositions.txt"), "w", encoding="utf-8") as f:
        f.write("1;1024.00;10.00;512.00;small\n")

    for copy_fn in ["seasons.txt", "cities.txt", "colors.txt"]:
        shutil.copy2(os.path.join(GAME_DIR, "map", copy_fn), os.path.join(MAP_DIR, copy_fn))

    # 12. Strategic Regions (1 = Land + Lake, 2 = Surrounding Sea)
    weather_block = """\tweather={
\t\tperiod={
\t\t\tbetween={ 0.0 30.11 }
\t\t\ttemperature={ 10.0 22.0 }
\t\t\tno_phenomenon=0.800
\t\t\train_light=0.200
\t\t\train_heavy=0.000
\t\t\tsnow=0.000
\t\t\tblizzard=0.000
\t\t\tarctic_water=0.000
\t\t\tmud=0.000
\t\t\tsandstorm=0.000
\t\t\tmin_snow_level=0.000
\t\t}
\t}"""

    with open(os.path.join(STRAT_DIR, "1-Demo Mainland.txt"), "w", encoding="utf-8") as f:
        f.write(
            "strategic_region={\n"
            "\tid=1\n"
            '\tname="STRATEGICREGION_1"\n'
            "\tprovinces={\n"
            "\t\t5 6 7 8 9 10 11 12 13\n"
            "\t}\n"
            f"{weather_block}\n"
            "}\n"
        )

    with open(os.path.join(STRAT_DIR, "2-Demo Ocean.txt"), "w", encoding="utf-8") as f:
        f.write(
            "strategic_region={\n"
            "\tid=2\n"
            '\tname="STRATEGICREGION_2"\n'
            "\tnaval_terrain=water_deep_ocean\n"
            "\tprovinces={\n"
            "\t\t1 2 3 4\n"
            "\t}\n"
            f"{weather_block}\n"
            "}\n"
        )

    # 13. Supply Area
    with open(os.path.join(SUPPLY_DIR, "1-Demo Supply Area.txt"), "w", encoding="utf-8") as f:
        f.write(
            "supply_area={\n"
            "\tid=1\n"
            '\tname="SUPPLYAREA_1"\n'
            "\tvalue=16\n"
            "\tstates={\n"
            "\t\t1 2\n"
            "\t}\n"
            "}\n"
        )

    # 14. States (State 1 = Southern Heartland / Capital, State 2 = Northern Plains)
    with open(os.path.join(STATES_DIR, "1-Southern Heartland.txt"), "w", encoding="utf-8") as f:
        f.write(
            "state = {\n"
            "\tid = 1\n"
            '\tname = "STATE_1"\n'
            "\tstate_category = metropolis\n"
            "\tmanpower = 1500000\n"
            "\tresources = {\n"
            "\t\tsteel = 24\n"
            "\t\taluminium = 12\n"
            "\t}\n"
            "\thistory = {\n"
            "\t\towner = TST\n"
            "\t\tadd_core_of = TST\n"
            "\t\tbuildings = {\n"
            "\t\t\tinfrastructure = 4\n"
            "\t\t\tarms_factory = 3\n"
            "\t\t\tindustrial_complex = 5\n"
            "\t\t\tair_base = 1\n"
            "\t\t\t11 = {\n"
            "\t\t\t\tnaval_base = 1\n"
            "\t\t\t}\n"
            "\t\t}\n"
            "\t\tvictory_points = {\n"
            "\t\t\t11 20\n"
            "\t\t}\n"
            "\t}\n"
            "\tprovinces = {\n"
            "\t\t10 11 12 13\n"
            "\t}\n"
            "\tlocal_supplies = 0.0\n"
            "}\n"
        )

    with open(os.path.join(STATES_DIR, "2-Northern Plains.txt"), "w", encoding="utf-8") as f:
        f.write(
            "state = {\n"
            "\tid = 2\n"
            '\tname = "STATE_2"\n'
            "\tstate_category = city\n"
            "\tmanpower = 850000\n"
            "\tresources = {\n"
            "\t\tsteel = 12\n"
            "\t\toil = 8\n"
            "\t}\n"
            "\thistory = {\n"
            "\t\towner = TST\n"
            "\t\tadd_core_of = TST\n"
            "\t\tbuildings = {\n"
            "\t\t\tinfrastructure = 3\n"
            "\t\t\tarms_factory = 2\n"
            "\t\t\tindustrial_complex = 3\n"
            "\t\t}\n"
            "\t\tvictory_points = {\n"
            "\t\t\t7 10\n"
            "\t\t}\n"
            "\t}\n"
            "\tprovinces = {\n"
            "\t\t6 7 8 9\n"
            "\t}\n"
            "\tlocal_supplies = 0.0\n"
            "}\n"
        )

    print("Successfully generated custom demo map in:", MAP_DIR)


if __name__ == "__main__":
    main()
