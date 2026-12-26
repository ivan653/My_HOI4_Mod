#!/usr/bin/env python3
"""
Upgrades the HOI4 map visuals to match vanilla aesthetics:
1. cities.bmp: sets land/urban to color index 15 (Western European 3D houses in cities.txt)
   instead of invalid index 13 -> enables 3D houses across all towns and villages.
2. trees.bmp: uses vanilla European forest indices 5 (pine) and 6 (deciduous)
   instead of 4/7 -> enables lush 3D forests across all wooded areas.
3. heightmap.bmp & world_normal.bmp: eliminates pitch-black halos around lakes and
   coastlines by zeroing shoreline cliff normals and using gentle vanilla-like hill relief.
4. colormap_rgb_cityemissivemask_a.dds: uses muted, earthy vanilla-European colors
   with subtle elevation variation and smooth Gaussian blur (no harsh biome stair-stepping).
"""

import os
import struct
import numpy as np
from PIL import Image, ImageFilter

PROJECT_DIR = "/home/ivan/ImportantFiles/My HOI4 Mod"
GAME_MAP_DIR = "/home/ivan/.local/share/Steam/steamapps/common/Hearts of Iron IV/map"
MAP_DIR = os.path.join(PROJECT_DIR, "mod", "map")
TERRAIN_DIR = os.path.join(MAP_DIR, "terrain")
DEM_CACHE_PATH = os.path.join(PROJECT_DIR, "tools", "dem_cache.npy")

W, H = 3072, 2048
HALF_W, HALF_H = W // 2, H // 2
TREE_W, TREE_H = 900, 600
RX0, RY0, RX1, RY1 = 546, 236, 2526, 1812


def save_indexed_bmp_vanilla_header(img: Image.Image, path: str) -> None:
    img.save(path, format="BMP")
    with open(path, "r+b") as f:
        f.seek(46)
        f.write(struct.pack("<II", 0, 0))


def get_vanilla_palette(filename: str):
    return Image.open(os.path.join(GAME_MAP_DIR, filename)).getpalette()


def write_dds_rgba(path: str, img_rgba: Image.Image) -> None:
    img = img_rgba.convert("RGBA")
    width, height = img.size
    pitch = width * 4
    r, g, b, a = img.split()
    bgra = Image.merge("RGBA", (b, g, r, a)).tobytes()
    header = struct.pack(
        "<4s7I11I8I5I",
        b"DDS ", 124, 0x1 | 0x2 | 0x4 | 0x1000 | 0x8,
        height, width, pitch, 0, 1, *([0] * 11),
        32, 0x40 | 0x1, 0, 32,
        0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000,
        0x1000, 0, 0, 0, 0,
    )
    with open(path, "wb") as f:
        f.write(header)
        f.write(bgra)


def smooth_2d(arr: np.ndarray, passes: int = 2) -> np.ndarray:
    out = arr.astype(np.float32, copy=True)
    for _ in range(passes):
        p = np.pad(out, 1, mode="edge")
        out = (p[1:-1, :-2] + 2.0 * p[1:-1, 1:-1] + p[1:-1, 2:]) * 0.25
        p = np.pad(out, 1, mode="edge")
        out = (p[:-2, 1:-1] + 2.0 * p[1:-1, 1:-1] + p[2:, 1:-1]) * 0.25
    return out


def dilate_mask(mask: np.ndarray, radius: int = 2) -> np.ndarray:
    out = mask.copy()
    for _ in range(radius):
        p = np.pad(out, 1, mode="edge")
        out = (
            p[1:-1, 1:-1]
            | p[:-2, 1:-1] | p[2:, 1:-1]
            | p[1:-1, :-2] | p[1:-1, 2:]
            | p[:-2, :-2] | p[:-2, 2:] | p[2:, :-2] | p[2:, 2:]
        )
    return out


def main():
    terrain_arr = np.array(Image.open(os.path.join(MAP_DIR, "terrain.bmp")))
    sea_mask = terrain_arr == 15
    water_mask = terrain_arr == 14
    forest_mask = terrain_arr == 1
    marsh_mask = terrain_arr == 9
    urban_mask = terrain_arr == 13
    land_mask = (~sea_mask) & (~water_mask)

    # 1. Fix cities.bmp -> index 15 (Western European 3D houses in cities.txt)
    cities_arr = np.full((H, W), 15, dtype=np.uint8)
    cities_img = Image.fromarray(cities_arr, mode="P")
    cities_img.putpalette(get_vanilla_palette("cities.bmp"))
    save_indexed_bmp_vanilla_header(cities_img, os.path.join(MAP_DIR, "cities.bmp"))
    print("Updated cities.bmp -> index 15 (Western European 3D houses enabled)")

    # 2. Fix trees.bmp -> vanilla European forest indices 5 (pine) and 6 (deciduous)
    forest_small = np.array(
        Image.fromarray((forest_mask.astype(np.uint8) * 255), mode="L").resize((TREE_W, TREE_H), Image.NEAREST)
    ) > 0
    trees_arr = np.zeros((TREE_H, TREE_W), dtype=np.uint8)
    rng = np.random.default_rng(42)
    choice = rng.random((TREE_H, TREE_W))
    # Mix pine (5) and broadleaf (6) naturally inside forests
    trees_arr[forest_small & (choice < 0.45)] = 5
    trees_arr[forest_small & (choice >= 0.45)] = 6
    trees_img = Image.fromarray(trees_arr, mode="P")
    trees_img.putpalette(get_vanilla_palette("trees.bmp"))
    save_indexed_bmp_vanilla_header(trees_img, os.path.join(MAP_DIR, "trees.bmp"))
    print(f"Updated trees.bmp -> indices 5 & 6 ({int(forest_small.sum())} forest pixels)")

    # 3. Rebuild heightmap.bmp (gentle 1/3x relief) & clean world_normal.bmp (no black lake halos)
    dem = smooth_2d(np.load(DEM_CACHE_PATH), passes=3)
    elev_full = np.zeros((H, W), dtype=np.float32)
    elev_full[RY0:RY1, RX0:RX1] = dem

    land_elevs = elev_full[land_mask]
    e_min = float(np.percentile(land_elevs, 0.5))
    e_max = float(np.percentile(land_elevs, 99.5))
    norm_elev = np.clip((elev_full - e_min) / max(e_max - e_min, 1.0), 0.0, 1.0)
    land_height = 102.0 + norm_elev * (141.0 - 102.0)

    height_arr = np.full((H, W), 85, dtype=np.uint8)
    height_arr[land_mask] = np.rint(land_height[land_mask]).astype(np.uint8)
    Image.fromarray(height_arr, mode="L").save(os.path.join(MAP_DIR, "heightmap.bmp"), format="BMP")

    # Compute world_normal.bmp purely from smooth land elevation (NEVER from the water drop-off!)
    # This completely eliminates the pitch-black cliff halos around lakes and coastlines.
    land_elev_half = np.array(
        Image.fromarray(land_height.astype(np.float32), mode="F").resize((HALF_W, HALF_H), Image.BILINEAR)
    )
    land_elev_half = smooth_2d(land_elev_half, passes=2)

    dz_dx = np.zeros_like(land_elev_half)
    dz_dy = np.zeros_like(land_elev_half)
    dz_dx[:, 1:-1] = (land_elev_half[:, 2:] - land_elev_half[:, :-2]) * 0.5
    dz_dy[1:-1, :] = (land_elev_half[2:, :] - land_elev_half[:-2, :]) * 0.5

    # Flatten normals on sea, lakes, and a 2px shoreline buffer
    non_land_half = np.array(
        Image.fromarray(((sea_mask | water_mask).astype(np.uint8) * 255), mode="L").resize((HALF_W, HALF_H), Image.NEAREST)
    ) > 0
    flat_zone = dilate_mask(non_land_half, radius=2)
    dz_dx[flat_zone] = 0.0
    dz_dy[flat_zone] = 0.0

    strength = 0.85
    nx = -dz_dx * strength
    ny = -dz_dy * strength
    nz = np.ones_like(land_elev_half)
    length = np.sqrt(nx * nx + ny * ny + nz * nz)
    nx /= length
    ny /= length
    nz /= length

    normal_rgb = np.zeros((HALF_H, HALF_W, 3), dtype=np.uint8)
    normal_rgb[:, :, 0] = np.clip((nx * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    normal_rgb[:, :, 1] = np.clip((ny * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    normal_rgb[:, :, 2] = np.clip((nz * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    Image.fromarray(normal_rgb, mode="RGB").save(os.path.join(MAP_DIR, "world_normal.bmp"), format="BMP")
    print("Updated heightmap.bmp and world_normal.bmp (zero black lake halos)")

    # 4. Generate vanilla-style muted, softly blurred colormap_rgb_cityemissivemask_a.dds
    def down2(m):
        return np.array(
            Image.fromarray((m.astype(np.uint8) * 255), mode="L").resize((HALF_W, HALF_H), Image.NEAREST)
        ) > 0

    elev_half_norm = np.array(
        Image.fromarray(norm_elev.astype(np.float32), mode="F").resize((HALF_W, HALF_H), Image.BILINEAR)
    )

    rgb = np.zeros((HALF_H, HALF_W, 3), dtype=np.float32)
    # Deep muted steel-blue water
    rgb[:, :] = (26.0, 50.0, 78.0)

    land_h = down2(land_mask)
    forest_h = down2(forest_mask)
    marsh_h = down2(marsh_mask)
    urban_h = down2(urban_mask)
    water_h = down2(water_mask)

    # Vanilla-matched earthy European olive-green plains ([57, 69, 33]) with subtle elevation tint
    plains_r = 55.0 + elev_half_norm * 16.0
    plains_g = 67.0 + elev_half_norm * 12.0
    plains_b = 31.0 + elev_half_norm * 8.0
    rgb[land_h, 0] = plains_r[land_h]
    rgb[land_h, 1] = plains_g[land_h]
    rgb[land_h, 2] = plains_b[land_h]

    # Vanilla-matched deep forest olive ([41, 54, 16]) under 3D trees
    rgb[forest_h] = (38.0, 52.0, 18.0)
    # Muted wetland
    rgb[marsh_h] = (46.0, 58.0, 28.0)
    # Soft warm grey-brown urban base (blends naturally under 3D houses)
    rgb[urban_h] = (74.0, 72.0, 58.0)
    # Lakes
    rgb[water_h] = (26.0, 48.0, 74.0)

    # Smooth Gaussian blur on RGB so biome transitions look organic like vanilla
    rgb_img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB").filter(
        ImageFilter.GaussianBlur(radius=4.5)
    )

    # City emissive mask in alpha channel (soft night glow on towns)
    alpha_arr = np.zeros((HALF_H, HALF_W), dtype=np.uint8)
    alpha_arr[urban_h] = 45
    alpha_img = Image.fromarray(alpha_arr, mode="L").filter(ImageFilter.GaussianBlur(radius=1.5))

    r_ch, g_ch, b_ch = rgb_img.split()
    cmap_rgba = Image.merge("RGBA", (r_ch, g_ch, b_ch, alpha_img))

    cmap_path = os.path.join(TERRAIN_DIR, "colormap_rgb_cityemissivemask_a.dds")
    write_dds_rgba(cmap_path, cmap_rgba)
    write_dds_rgba(os.path.join(PROJECT_DIR, "tools", "colormap_base.dds"), cmap_rgba)
    print(f"Updated {cmap_path} (vanilla-style muted palette + soft blur)")


if __name__ == "__main__":
    main()
