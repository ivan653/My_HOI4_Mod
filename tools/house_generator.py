#!/usr/bin/env python3
"""
Procedural Galician/Prykarpattia house placement generator matching real
Google Maps settlement patterns (Otyniia, Strupkiv, Uhornyky).

Iteration 2:
- Exact sub-pixel segment-distance spatial hash for roads & railways
  (symmetric on both sides, allows houses between tight parallel village streets).
- Realistic density, setbacks, and footprints calibrated to the 6 Google Maps
  reference screenshots in Houses Generator/.
"""

from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

PROJECT_DIR = Path("/home/ivan/ImportantFiles/My HOI4 Mod")
GEOJSON_PATH = PROJECT_DIR / "planet_24.675,48.609_25.060,48.775.osm.geojson"
MOD_DIR = PROJECT_DIR / "mod"
MAP_DIR = MOD_DIR / "map"
PREVIEW_DIR = PROJECT_DIR / "Houses Generator"

LON_MIN, LAT_MIN = 24.675, 48.609
LON_MAX, LAT_MAX = 25.060, 48.775
W, H = 2048, 1024
RX0, RY0, RX1, RY1 = 374, 100, 1674, 924


@dataclass
class House:
    x: float
    y: float
    w: float          # width along road (map px)
    d: float          # depth perpendicular to road (map px)
    yaw_deg: float    # HOI4 ambient_object yaw in degrees
    angle_rad: float  # 2D image-space angle of road tangent
    kind: str         # "house_small", "house_med", "house_large", "barn"


def lonlat_to_px(lon: float, lat: float) -> tuple[float, float]:
    x = RX0 + (lon - LON_MIN) / (LON_MAX - LON_MIN) * (RX1 - RX0)
    y = RY0 + (LAT_MAX - lat) / (LAT_MAX - LAT_MIN) * (RY1 - RY0)
    return x, y


def point_seg_dist(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    d2 = dx * dx + dy * dy
    if d2 < 1e-9:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / d2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def load_roads_and_rails() -> tuple[dict[str, list[list[tuple[float, float]]]], list[list[tuple[float, float]]]]:
    gj = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))
    roads: dict[str, list[list[tuple[float, float]]]] = {
        "primary": [],
        "tertiary": [],
        "unclassified": [],
        "residential": [],
    }
    rails: list[list[tuple[float, float]]] = []
    for feat in gj.get("features", []):
        props = feat.get("properties") or {}
        geom = feat.get("geometry") or {}
        gtype = geom.get("type")
        coords = geom.get("coordinates") or []
        lines = [coords] if gtype == "LineString" else (coords if gtype == "MultiLineString" else [])
        if not lines:
            continue

        hw = props.get("highway")
        rw = props.get("railway")
        if rw == "rail":
            target = rails
        elif hw == "primary":
            target = roads["primary"]
        elif hw in ("tertiary", "tertiary_link"):
            target = roads["tertiary"]
        elif hw == "unclassified":
            target = roads["unclassified"]
        elif hw == "residential":
            target = roads["residential"]
        else:
            continue

        for line in lines:
            pts = [lonlat_to_px(lon, lat) for lon, lat in line]
            if len(pts) >= 2:
                target.append(pts)
    return roads, rails


class RoadSpatialIndex:
    """Sub-pixel accurate spatial index for road & rail exclusion checks."""

    def __init__(
        self,
        roads: dict[str, list[list[tuple[float, float]]]],
        rails: list[list[tuple[float, float]]],
        cell: float = 4.0,
    ) -> None:
        self.cell = cell
        self.cells: dict[tuple[int, int], list[tuple[float, float, float, float, float]]] = {}
        half_widths = {
            "primary": 0.60,
            "tertiary": 0.42,
            "unclassified": 0.34,
            "residential": 0.25,
        }
        for kind, lines in roads.items():
            hw = half_widths[kind]
            for pts in lines:
                for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
                    self._add_seg(x0, y0, x1, y1, hw)
        for pts in rails:
            for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
                self._add_seg(x0, y0, x1, y1, 0.55)

    def _add_seg(self, x0: float, y0: float, x1: float, y1: float, hw: float) -> None:
        pad = hw + 1.2
        gx0 = int(math.floor((min(x0, x1) - pad) / self.cell))
        gx1 = int(math.floor((max(x0, x1) + pad) / self.cell))
        gy0 = int(math.floor((min(y0, y1) - pad) / self.cell))
        gy1 = int(math.floor((max(y0, y1) + pad) / self.cell))
        seg = (x0, y0, x1, y1, hw)
        for gx in range(gx0, gx1 + 1):
            for gy in range(gy0, gy1 + 1):
                self.cells.setdefault((gx, gy), []).append(seg)

    def hits_road(self, px: float, py: float, margin: float = 0.0) -> bool:
        gx, gy = int(math.floor(px / self.cell)), int(math.floor(py / self.cell))
        for x0, y0, x1, y1, hw in self.cells.get((gx, gy), ()):
            if point_seg_dist(px, py, x0, y0, x1, y1) < hw + margin:
                return True
        return False


def build_terrain_forbidden(terrain_arr: np.ndarray, rivers_arr: np.ndarray) -> np.ndarray:
    water_arr = (rivers_arr <= 11) | (rivers_arr == 254) | (terrain_arr == 14) | (terrain_arr == 15)
    water_dil = water_arr.copy()
    water_dil[1:, :] |= water_arr[:-1, :]
    water_dil[:-1, :] |= water_arr[1:, :]
    water_dil[:, 1:] |= water_arr[:, :-1]
    water_dil[:, :-1] |= water_arr[:, 1:]
    return (terrain_arr != 13) | water_dil


def generate_houses(
    roads: dict[str, list[list[tuple[float, float]]]],
    rails: list[list[tuple[float, float]]],
    terrain_arr: np.ndarray,
    rivers_arr: np.ndarray,
    region_mask: np.ndarray | None = None,
    seed: int = 42,
) -> list[House]:
    rng = random.Random(seed)
    road_idx = RoadSpatialIndex(roads, rails)
    forbidden = build_terrain_forbidden(terrain_arr, rivers_arr)

    houses: list[House] = []
    CELL = 3.0
    grid: dict[tuple[int, int], list[House]] = {}

    def can_place(cx: float, cy: float, w: float, d: float, angle: float) -> bool:
        ix, iy = int(round(cx)), int(round(cy))
        if ix < 2 or ix >= W - 2 or iy < 2 or iy >= H - 2:
            return False
        if region_mask is not None and not region_mask[iy, ix]:
            return False
        if forbidden[iy, ix]:
            return False

        ca, sa = math.cos(angle), math.sin(angle)
        hw, hd = w * 0.50, d * 0.50
        # Check center + 4 corners against terrain & exact sub-pixel roads
        if road_idx.hits_road(cx, cy, margin=min(hw, hd) * 0.6):
            return False
        for lx, ly in ((-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd)):
            px = cx + lx * ca - ly * sa
            py = cy + lx * sa + ly * ca
            ipx, ipy = int(round(px)), int(round(py))
            if ipx < 0 or ipx >= W or ipy < 0 or ipy >= H or forbidden[ipy, ipx]:
                return False
            if road_idx.hits_road(px, py, margin=0.06):
                return False

        # Oriented/bounding clearance check against existing houses
        r_new = 0.52 * math.hypot(w, d)
        gx, gy = int(cx // CELL), int(cy // CELL)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for other in grid.get((gx + dx, gy + dy), ()):
                    r_oth = 0.52 * math.hypot(other.w, other.d)
                    if math.hypot(cx - other.x, cy - other.y) < (r_new + r_oth) * 0.90:
                        return False
        return True

    def add_house(h: House) -> None:
        houses.append(h)
        gx, gy = int(h.x // CELL), int(h.y // CELL)
        grid.setdefault((gx, gy), []).append(h)

    # Calibrated to Google Maps references (Otyniia, Strupkiv, Uhornyky)
    road_params = [
        # (kind, step_min, step_max, sb_min, sb_max, gap_prob, barn_prob, large_prob)
        ("primary",      1.55, 2.55, 0.90, 1.35, 0.14, 0.45, 0.24),
        ("tertiary",     1.35, 2.30, 0.72, 1.15, 0.12, 0.50, 0.12),
        ("unclassified", 1.25, 2.15, 0.62, 1.05, 0.14, 0.48, 0.06),
        ("residential",  1.15, 2.00, 0.52, 0.90, 0.13, 0.44, 0.04),
    ]

    for kind, step_min, step_max, sb_min, sb_max, gap_prob, barn_prob, large_prob in road_params:
        for pts in roads[kind]:
            cum = [0.0]
            for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
                cum.append(cum[-1] + math.hypot(x1 - x0, y1 - y0))
            total_len = cum[-1]
            if total_len < 1.0:
                continue

            def sample_at(s: float) -> tuple[float, float, float, float]:
                s = max(0.0, min(total_len, s))
                for i in range(len(cum) - 1):
                    if cum[i + 1] >= s and cum[i + 1] > cum[i]:
                        t = (s - cum[i]) / (cum[i + 1] - cum[i])
                        x = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t
                        y = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t
                        dx = pts[i + 1][0] - pts[i][0]
                        dy = pts[i + 1][1] - pts[i][1]
                        L = math.hypot(dx, dy)
                        return x, y, dx / L, dy / L
                dx = pts[-1][0] - pts[-2][0]
                dy = pts[-1][1] - pts[-2][1]
                L = max(1e-6, math.hypot(dx, dy))
                return pts[-1][0], pts[-1][1], dx / L, dy / L

            for side in (-1.0, 1.0):
                s = rng.uniform(0.4, 1.2)
                while s < total_len - 0.4:
                    if rng.random() < gap_prob:
                        s += rng.uniform(step_min, step_max)
                        continue

                    rx, ry, tx, ty = sample_at(s)
                    nx, ny = -ty * side, tx * side
                    angle = math.atan2(ty, tx)
                    angle_j = angle + math.radians(rng.uniform(-4.0, 4.0))

                    r = rng.random()
                    if r < large_prob:
                        h_kind = "house_large"
                        hw = rng.uniform(1.15, 1.65)
                        hd = rng.uniform(0.65, 0.90)
                    elif r < large_prob + 0.56:
                        h_kind = "house_med"
                        hw = rng.uniform(0.75, 1.05)
                        hd = rng.uniform(0.52, 0.72)
                    else:
                        h_kind = "house_small"
                        hw = rng.uniform(0.55, 0.78)
                        hd = rng.uniform(0.42, 0.60)

                    if rng.random() < 0.18:
                        hw, hd = hd, hw

                    setback = rng.uniform(sb_min, sb_max) + hd * 0.45
                    cx = rx + nx * setback
                    cy = ry + ny * setback

                    if can_place(cx, cy, hw, hd, angle_j):
                        yaw_deg = -math.degrees(math.atan2(math.cos(angle_j), -math.sin(angle_j)))
                        add_house(House(cx, cy, hw, hd, yaw_deg, angle_j, h_kind))

                        # Second-row outbuilding / barn behind the main house
                        if rng.random() < barn_prob:
                            bw = rng.uniform(0.42, 0.68)
                            bd = rng.uniform(0.30, 0.48)
                            b_angle = angle_j + (math.pi / 2.0 if rng.random() < 0.45 else 0.0)
                            b_sb = setback + hd * 0.5 + rng.uniform(0.48, 1.05)
                            b_lat = rng.uniform(-0.65, 0.65)
                            bx = rx + nx * b_sb + tx * b_lat
                            by = ry + ny * b_sb + ty * b_lat
                            if can_place(bx, by, bw, bd, b_angle):
                                b_yaw = -math.degrees(math.atan2(math.cos(b_angle), -math.sin(b_angle)))
                                add_house(House(bx, by, bw, bd, b_yaw, b_angle, "barn"))

                    s += rng.uniform(step_min, step_max)

    return houses


def render_google_maps_preview(
    out_path: Path,
    bbox_1x: tuple[int, int, int, int],
    terrain_arr: np.ndarray,
    rivers_arr: np.ndarray,
    roads: dict[str, list[list[tuple[float, float]]]],
    rails: list[list[tuple[float, float]]],
    houses: list[House],
    scale: int = 14,
) -> None:
    x0, y0, x1, y1 = bbox_1x
    pw, ph = (x1 - x0) * scale, (y1 - y0) * scale

    sub_t = terrain_arr[y0:y1, x0:x1]
    sub_r = rivers_arr[y0:y1, x0:x1]
    base = np.full((y1 - y0, x1 - x0, 3), (214, 245, 224), dtype=np.uint8)
    base[sub_t == 13] = (242, 242, 240)
    base[(sub_t == 14) | (sub_r == 254)] = (140, 210, 245)
    base[sub_r <= 11] = (140, 210, 245)
    img = Image.fromarray(base, mode="RGB").resize((pw, ph), Image.Resampling.NEAREST)
    draw = ImageDraw.Draw(img)

    def to_p(x: float, y: float) -> tuple[float, float]:
        return ((x - x0) * scale, (y - y0) * scale)

    for pts in rails:
        draw.line([to_p(x, y) for x, y in pts], fill=(195, 195, 195), width=max(2, scale // 3))

    road_styles = [
        ("residential", (184, 198, 210), max(2, int(scale * 0.22))),
        ("unclassified", (176, 192, 206), max(2, int(scale * 0.28))),
        ("tertiary", (164, 184, 202), max(3, int(scale * 0.36))),
        ("primary", (148, 174, 198), max(4, int(scale * 0.52))),
    ]
    for kind, col, w_px in road_styles:
        for pts in roads[kind]:
            draw.line([to_p(x, y) for x, y in pts], fill=col, width=w_px)

    for h in houses:
        if not (x0 - 2 <= h.x <= x1 + 2 and y0 - 2 <= h.y <= y1 + 2):
            continue
        ca, sa = math.cos(h.angle_rad), math.sin(h.angle_rad)
        hw, hd = h.w * 0.5, h.d * 0.5
        corners = []
        for lx, ly in ((-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd)):
            px = h.x + lx * ca - ly * sa
            py = h.y + lx * sa + ly * ca
            corners.append(to_p(px, py))
        fill = (224, 226, 228) if h.kind != "barn" else (216, 218, 220)
        draw.polygon(corners, fill=fill, outline=(172, 175, 180))

    img.save(out_path)


def main() -> None:
    terrain_arr = np.array(Image.open(MAP_DIR / "terrain.bmp"))
    rivers_arr = np.array(Image.open(MAP_DIR / "rivers.bmp"))
    roads, rails = load_roads_and_rails()

    region = np.zeros((H, W), dtype=bool)
    region[210:490, 780:1100] = True

    houses = generate_houses(roads, rails, terrain_arr, rivers_arr, region_mask=region, seed=42)
    print(f"Iteration 2: generated {len(houses)} houses in Otyniia/Strupkiv/Uhornyky.")

    render_google_maps_preview(
        PREVIEW_DIR / "gen_preview_otyniia.png",
        (930, 250, 1020, 325),
        terrain_arr, rivers_arr, roads, rails, houses, scale=14,
    )
    render_google_maps_preview(
        PREVIEW_DIR / "gen_preview_strupkiv.png",
        (815, 390, 900, 465),
        terrain_arr, rivers_arr, roads, rails, houses, scale=14,
    )
    render_google_maps_preview(
        PREVIEW_DIR / "gen_preview_uhornyky.png",
        (940, 330, 1020, 400),
        terrain_arr, rivers_arr, roads, rails, houses, scale=14,
    )
    print("Saved updated previews.")


if __name__ == "__main__":
    main()
