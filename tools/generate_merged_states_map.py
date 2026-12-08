#!/usr/bin/env python3
"""
Generate merged state-border maps where all non-village regions smaller than
500 pixels (at 1x 2048x1024 resolution) are merged into their neighboring region
with the longest shared border, regardless of biome differences.

Outputs:
  - states_map_merged_blank.png: Pure white regions separated by solid black borders.
  - states_map_merged_labeled.png: Same borders with subtle rivers and state IDs.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from generate_states_map import (
    MAP_DIR,
    ROOT,
    SCALE,
    STATES_DIR,
    compute_border_mask,
    interior_label_point,
    load_definitions,
    load_states,
    pick_font,
)

MIN_PIXELS_1X = 500


def load_vp_states(states_dir: Path) -> set[int]:
    """Return set of state IDs that contain victory_points (villages/towns)."""
    vp_states: set[int] = set()
    id_re = re.compile(r"\bid\s*=\s*(\d+)")
    for state_file in states_dir.glob("*.txt"):
        text = state_file.read_text(encoding="utf-8", errors="replace")
        if "victory_points" in text:
            m = id_re.search(text)
            if m:
                vp_states.add(int(m.group(1)))
    return vp_states


def merge_small_states(
    grid: np.ndarray,
    protected_states: set[int],
    min_pixels: int = MIN_PIXELS_1X,
) -> tuple[np.ndarray, int]:
    """
    Iteratively merge non-protected states with area < min_pixels into their
    neighboring state (> 0) with the longest shared 4-connected border.
    """
    grid = grid.copy()
    merged_count = 0

    while True:
        sids, counts = np.unique(grid, return_counts=True)
        area_map = {int(s): int(c) for s, c in zip(sids, counts) if s > 0}
        candidates = [
            (c, s)
            for s, c in area_map.items()
            if c < min_pixels and s not in protected_states
        ]
        if not candidates:
            break

        # Merge smallest regions first
        candidates.sort()
        changed_in_pass = False

        for _, sid in candidates:
            mask = grid == sid
            if not np.any(mask):
                continue

            # Find 4-connected neighbors
            neighbors: Counter[int] = Counter()
            ys, xs = np.where(mask)
            h, w = grid.shape
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                ny = ys + dy
                nx = xs + dx
                valid = (ny >= 0) & (ny < h) & (nx >= 0) & (nx < w)
                n_vals = grid[ny[valid], nx[valid]]
                for nv in n_vals[n_vals > 0]:
                    nv_int = int(nv)
                    if nv_int != sid:
                        neighbors[nv_int] += 1

            if not neighbors:
                continue

            # Pick neighbor with longest shared border (tie-break by largest area)
            best_neighbor = max(
                neighbors.keys(),
                key=lambda n: (neighbors[n], area_map.get(n, 0)),
            )
            grid[mask] = best_neighbor
            area_map[best_neighbor] = area_map.get(best_neighbor, 0) + area_map.pop(sid, 0)
            merged_count += 1
            changed_in_pass = True

        if not changed_in_pass:
            break

    return grid, merged_count


def main() -> None:
    rgb_to_prov, water_provs = load_definitions(MAP_DIR / "definition.csv")
    prov_to_state, _ = load_states(STATES_DIR)
    vp_states = load_vp_states(STATES_DIR)

    prov_img = np.array(Image.open(MAP_DIR / "provinces.bmp").convert("RGB"))
    h, w, _ = prov_img.shape

    packed = (
        (prov_img[:, :, 0].astype(np.int32) << 16)
        | (prov_img[:, :, 1].astype(np.int32) << 8)
        | prov_img[:, :, 2].astype(np.int32)
    )
    unique_colors, inverse = np.unique(packed, return_inverse=True)
    color_to_state = np.zeros(len(unique_colors), dtype=np.int32)
    for idx, c in enumerate(unique_colors.tolist()):
        rgb = ((c >> 16) & 255, (c >> 8) & 255, c & 255)
        prov_id = rgb_to_prov.get(rgb, 0)
        if prov_id in water_provs:
            color_to_state[idx] = -1
        else:
            color_to_state[idx] = prov_to_state.get(prov_id, 0)

    state_grid_1x = color_to_state[inverse].reshape(h, w)
    merged_grid_1x, merged_count = merge_small_states(state_grid_1x, vp_states, MIN_PIXELS_1X)

    state_grid = np.repeat(np.repeat(merged_grid_1x, SCALE, axis=0), SCALE, axis=1)
    sh, sw = state_grid.shape
    border_mask = compute_border_mask(state_grid)

    # 1. Blank bucket-fill-friendly map
    blank = np.full((sh, sw, 3), 255, dtype=np.uint8)
    blank[state_grid == -1] = (212, 235, 255)
    blank[state_grid == 0] = (235, 235, 235)
    blank[border_mask] = (20, 20, 20)

    blank_path = ROOT / "states_map_merged_blank.png"
    Image.fromarray(blank, mode="RGB").save(blank_path, optimize=True)

    # 2. Labeled map with subtle rivers and state IDs
    labeled_arr = blank.copy()
    rivers_path = MAP_DIR / "rivers.bmp"
    if rivers_path.exists():
        rivers_1x = np.array(Image.open(rivers_path))
        river_mask_1x = rivers_1x < 254
        river_mask = np.repeat(np.repeat(river_mask_1x, SCALE, axis=0), SCALE, axis=1)
        labeled_arr[river_mask & ~border_mask & (state_grid > 0)] = (120, 185, 245)

    labeled_img = Image.fromarray(labeled_arr, mode="RGB")
    draw = ImageDraw.Draw(labeled_img)

    font_cache: dict[int, ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}
    unique_states = [int(s) for s in np.unique(state_grid) if s > 0]

    for sid in unique_states:
        ys, xs = np.where(state_grid == sid)
        y0, y1 = int(ys.min()), int(ys.max()) + 1
        x0, x1 = int(xs.min()), int(xs.max()) + 1
        sub_mask = state_grid[y0:y1, x0:x1] == sid
        ly, lx, radius = interior_label_point(sub_mask)
        cx, cy = x0 + lx, y0 + ly

        font_size = max(11, min(26, int(radius * 0.75)))
        if font_size not in font_cache:
            font_cache[font_size] = pick_font(font_size)
        font = font_cache[font_size]

        draw.text(
            (cx, cy),
            str(sid),
            fill=(15, 15, 15),
            font=font,
            anchor="mm",
            stroke_width=2,
            stroke_fill=(255, 255, 255),
        )

    labeled_path = ROOT / "states_map_merged_labeled.png"
    labeled_img.save(labeled_path, optimize=True)

    print(f"Merged {merged_count} small non-village states (< {MIN_PIXELS_1X} px).")
    print(f"Remaining states: {len(unique_states)}")
    print(f"Saved: {blank_path} ({sw}x{sh})")
    print(f"Saved: {labeled_path} ({sw}x{sh})")


if __name__ == "__main__":
    main()
