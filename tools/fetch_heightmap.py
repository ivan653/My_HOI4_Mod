#!/usr/bin/env python3
"""
Downloads real-world elevation data (Mapzen Terrarium DEM tiles via AWS S3)
for the Prykarpattia / Otyniia map bounding box and generates:
  - tools/dem_cache.npy (raw float32 elevation in meters, aligned to RX0..RX1, RY0..RY1)
  - mod/map/heightmap.bmp (2048x1024 grayscale 'L')
  - mod/map/world_normal.bmp (1024x512 RGB normal map)
"""

import argparse
import io
import math
import os
import urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image, ImageFilter

PROJECT_DIR = "/home/ivan/ImportantFiles/My HOI4 Mod"
MAP_DIR = os.path.join(PROJECT_DIR, "mod", "map")
DEM_CACHE_PATH = os.path.join(PROJECT_DIR, "tools", "dem_cache.npy")

LON_MIN, LAT_MIN = 24.515, 48.490
LON_MAX, LAT_MAX = 25.105, 48.802

W, H = 3072, 2048
HALF_W, HALF_H = W // 2, H // 2
RX0, RY0, RX1, RY1 = 546, 236, 2526, 1812

ZOOM = 13
TILE_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"


def lonlat_to_tile_xy(lon: float, lat: float, z: int):
    n = 2.0 ** z
    x = (lon + 180.0) / 360.0 * n
    lat_rad = math.radians(lat)
    y = (1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n
    return x, y


def fetch_tile(args):
    z, tx, ty = args
    url = TILE_URL.format(z=z, x=tx, y=ty)
    req = urllib.request.Request(url, headers={"User-Agent": "HOI4-Map-Generator/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = resp.read()
    img = Image.open(io.BytesIO(data)).convert("RGB")
    arr = np.asarray(img, dtype=np.float32)
    elev = (arr[:, :, 0] * 256.0 + arr[:, :, 1] + arr[:, :, 2] / 256.0) - 32768.0
    return tx, ty, elev


def download_dem(zoom: int = ZOOM, out_path: str = DEM_CACHE_PATH) -> np.ndarray:
    tx_min_f, ty_min_f = lonlat_to_tile_xy(LON_MIN, LAT_MAX, zoom)
    tx_max_f, ty_max_f = lonlat_to_tile_xy(LON_MAX, LAT_MIN, zoom)

    tx0, tx1 = int(math.floor(tx_min_f)), int(math.floor(tx_max_f))
    ty0, ty1 = int(math.floor(ty_min_f)), int(math.floor(ty_max_f))

    tiles = [(zoom, tx, ty) for ty in range(ty0, ty1 + 1) for tx in range(tx0, tx1 + 1)]
    print(f"Downloading {len(tiles)} Terrarium DEM tiles at zoom {zoom} ({tx0}..{tx1}, {ty0}..{ty1})...")

    mosaic_w = (tx1 - tx0 + 1) * 256
    mosaic_h = (ty1 - ty0 + 1) * 256
    mosaic = np.zeros((mosaic_h, mosaic_w), dtype=np.float32)

    with ThreadPoolExecutor(max_workers=8) as pool:
        for tx, ty, elev in pool.map(fetch_tile, tiles):
            ox = (tx - tx0) * 256
            oy = (ty - ty0) * 256
            mosaic[oy:oy + 256, ox:ox + 256] = elev

    # Sample mosaic at exact linear (lon, lat) pixel coordinates of the HOI4 land rectangle
    land_w = RX1 - RX0
    land_h = RY1 - RY0

    px = np.arange(land_w, dtype=np.float64) + 0.5
    py = np.arange(land_h, dtype=np.float64) + 0.5
    lons = LON_MIN + (px / land_w) * (LON_MAX - LON_MIN)
    lats = LAT_MAX - (py / land_h) * (LAT_MAX - LAT_MIN)

    n = 2.0 ** zoom
    mx = ((lons + 180.0) / 360.0 * n - tx0) * 256.0 - 0.5
    lat_rad = np.radians(lats)
    my = ((1.0 - np.arcsinh(np.tan(lat_rad)) / math.pi) / 2.0 * n - ty0) * 256.0 - 0.5

    mx = np.clip(mx, 0.0, mosaic_w - 1.001)
    my = np.clip(my, 0.0, mosaic_h - 1.001)

    x0 = np.floor(mx).astype(np.int32)
    y0 = np.floor(my).astype(np.int32)
    dx = (mx - x0)[None, :]
    dy = (my - y0)[:, None]

    v00 = mosaic[y0[:, None], x0[None, :]]
    v10 = mosaic[y0[:, None], x0[None, :] + 1]
    v01 = mosaic[y0[:, None] + 1, x0[None, :]]
    v11 = mosaic[y0[:, None] + 1, x0[None, :] + 1]

    dem = (
        v00 * (1.0 - dx) * (1.0 - dy)
        + v10 * dx * (1.0 - dy)
        + v01 * (1.0 - dx) * dy
        + v11 * dx * dy
    ).astype(np.float32)

    np.save(out_path, dem)
    print(f"Saved DEM cache to {out_path}: shape={dem.shape}, min={dem.min():.1f}m, max={dem.max():.1f}m")
    return dem


def smooth_2d(arr: np.ndarray, passes: int = 2) -> np.ndarray:
    """Fast 3x3 separable [1, 2, 1]/4 Gaussian-like smoothing with edge replication."""
    out = arr.astype(np.float32, copy=True)
    for _ in range(passes):
        p = np.pad(out, 1, mode="edge")
        out = (p[1:-1, :-2] + 2.0 * p[1:-1, 1:-1] + p[1:-1, 2:]) * 0.25
        p = np.pad(out, 1, mode="edge")
        out = (p[:-2, 1:-1] + 2.0 * p[1:-1, 1:-1] + p[2:, 1:-1]) * 0.25
    return out


def build_heightmap_and_normals(dem_path: str = DEM_CACHE_PATH) -> None:
    dem = smooth_2d(np.load(dem_path), passes=2)
    terrain_path = os.path.join(MAP_DIR, "terrain.bmp")
    terrain_arr = np.array(Image.open(terrain_path))

    sea_mask = terrain_arr == 15
    water_mask = terrain_arr == 14
    land_mask = (~sea_mask) & (~water_mask)

    # Place DEM into full (H, W) array
    elev_full = np.zeros((H, W), dtype=np.float32)
    elev_full[RY0:RY1, RX0:RX1] = dem

    land_elevs = elev_full[land_mask]
    e_min = float(np.percentile(land_elevs, 0.5))
    e_max = float(np.percentile(land_elevs, 99.5))
    print(f"Land elevation range (0.5%..99.5%): {e_min:.1f}m .. {e_max:.1f}m (raw {land_elevs.min():.1f}m .. {land_elevs.max():.1f}m)")

    # Map land elevation to [102, 141] (1/3 strength of [102, 220]; HOI4 sea level is 95)
    norm_elev = np.clip((elev_full - e_min) / max(e_max - e_min, 1.0), 0.0, 1.0)
    land_height_smooth = 102.0 + norm_elev * (141.0 - 102.0)

    height_arr = np.full((H, W), 85, dtype=np.uint8)
    height_arr[land_mask] = np.rint(land_height_smooth[land_mask]).astype(np.uint8)

    height_path = os.path.join(MAP_DIR, "heightmap.bmp")
    Image.fromarray(height_arr, mode="L").save(height_path, format="BMP")
    print(f"Saved {height_path}: land min={height_arr[land_mask].min()}, max={height_arr[land_mask].max()}")

    # Generate world_normal.bmp (1024x512 RGB) from smoothed heightmap
    h_half = np.array(
        Image.fromarray(height_arr.astype(np.float32), mode="F").resize((HALF_W, HALF_H), Image.BILINEAR)
    )
    # Central differences
    dz_dx = np.zeros_like(h_half)
    dz_dy = np.zeros_like(h_half)
    dz_dx[:, 1:-1] = (h_half[:, 2:] - h_half[:, :-2]) * 0.5
    dz_dy[1:-1, :] = (h_half[2:, :] - h_half[:-2, :]) * 0.5

    # Zero out steep artificial cliff normals right at the outer sea border
    sea_half = np.array(Image.fromarray((sea_mask.astype(np.uint8) * 255), mode="L").resize((HALF_W, HALF_H), Image.NEAREST)) > 0
    dz_dx[sea_half] = 0.0
    dz_dy[sea_half] = 0.0

    strength = 1.5
    nx = -dz_dx * strength
    ny = -dz_dy * strength
    nz = np.ones_like(h_half)
    length = np.sqrt(nx * nx + ny * ny + nz * nz)
    nx /= length
    ny /= length
    nz /= length

    normal_rgb = np.zeros((HALF_H, HALF_W, 3), dtype=np.uint8)
    normal_rgb[:, :, 0] = np.clip((nx * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    normal_rgb[:, :, 1] = np.clip((ny * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    normal_rgb[:, :, 2] = np.clip((nz * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)

    normal_path = os.path.join(MAP_DIR, "world_normal.bmp")
    Image.fromarray(normal_rgb, mode="RGB").save(normal_path, format="BMP")
    print(f"Saved {normal_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fetch DEM via API and build HOI4 heightmap + world_normal")
    parser.add_argument("--download", action="store_true", help="Download elevation tiles from API to dem_cache.npy")
    parser.add_argument("--apply", action="store_true", help="Build heightmap.bmp and world_normal.bmp from dem_cache.npy")
    args = parser.parse_args()

    if not args.download and not args.apply:
        args.download = True
        args.apply = True

    if args.download:
        download_dem()
    if args.apply:
        build_heightmap_and_normals()
