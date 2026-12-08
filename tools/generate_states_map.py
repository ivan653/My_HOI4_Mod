#!/usr/bin/env python3
"""
Generate clean state-border maps for planning/drawing country borders.

Outputs:
  - states_map_blank.png: Pure white regions separated by solid black borders
    (bucket-fill friendly, no text or rivers inside regions).
  - states_map_labeled.png: Same state borders with subtle rivers and state IDs
    placed at the interior center of each state.
"""

from __future__ import annotations

import csv
import re
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
MAP_DIR = ROOT / "mod" / "map"
STATES_DIR = ROOT / "mod" / "history" / "states"

SCALE = 2  # 2048x1024 -> 4096x2048 for crisp lines and legible labels


def load_definitions(path: Path) -> tuple[dict[tuple[int, int, int], int], set[int]]:
    """Return rgb->prov_id mapping and set of water (sea/lake) province IDs."""
    rgb_to_prov: dict[tuple[int, int, int], int] = {}
    water_provs: set[int] = {0}
    with path.open("r", encoding="utf-8", errors="replace") as f:
        reader = csv.reader(f, delimiter=";")
        for row in reader:
            if len(row) < 5:
                continue
            prov_id = int(row[0])
            r, g, b = int(row[1]), int(row[2]), int(row[3])
            ptype = row[4].strip().lower()
            rgb_to_prov[(r, g, b)] = prov_id
            if ptype in ("sea", "lake") or prov_id == 0:
                water_provs.add(prov_id)
    return rgb_to_prov, water_provs


def load_states(states_dir: Path) -> tuple[dict[int, int], dict[int, str]]:
    """Return prov_id->state_id mapping and state_id->label mapping."""
    prov_to_state: dict[int, int] = {}
    state_names: dict[int, str] = {}
    id_re = re.compile(r"\bid\s*=\s*(\d+)")
    provs_re = re.compile(r"provinces\s*=\s*\{([^}]*)\}", re.DOTALL)

    for state_file in sorted(states_dir.glob("*.txt")):
        text = state_file.read_text(encoding="utf-8", errors="replace")
        id_match = id_re.search(text)
        provs_match = provs_re.search(text)
        if not id_match or not provs_match:
            continue
        state_id = int(id_match.group(1))
        state_names[state_id] = state_file.stem
        for tok in provs_match.group(1).split():
            if tok.isdigit():
                prov_to_state[int(tok)] = state_id

    return prov_to_state, state_names


def interior_label_point(mask: np.ndarray) -> tuple[int, int, int]:
    """
    Find (y, x, radius) inside a boolean 2D mask maximizing distance to the boundary.
    Uses a fast multi-source BFS from all exterior/boundary pixels.
    """
    h, w = mask.shape
    dist = np.full((h, w), -1, dtype=np.int32)
    q: deque[tuple[int, int]] = deque()

    # Seed BFS from pixels inside mask that touch outside or image edge
    padded = np.pad(mask, 1, mode="constant", constant_values=False)
    is_edge = mask & ~(
        padded[:-2, 1:-1] & padded[2:, 1:-1] & padded[1:-1, :-2] & padded[1:-1, 2:]
    )
    ys, xs = np.where(is_edge)
    for y, x in zip(ys.tolist(), xs.tolist()):
        dist[y, x] = 1
        q.append((y, x))

    best_y, best_x, best_d = (int(ys[0]), int(xs[0]), 1) if len(ys) else (h // 2, w // 2, 0)

    while q:
        y, x = q.popleft()
        d = dist[y, x]
        if d > best_d:
            best_d = d
            best_y, best_x = y, x
        nd = d + 1
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and dist[ny, nx] == -1:
                dist[ny, nx] = nd
                q.append((ny, nx))

    return best_y, best_x, best_d


def compute_border_mask(grid: np.ndarray) -> np.ndarray:
    """Return boolean mask of pixels that sit on a boundary between different region IDs."""
    h, w = grid.shape
    border = np.zeros((h, w), dtype=bool)
    diff_v = grid[:-1, :] != grid[1:, :]
    diff_h = grid[:, :-1] != grid[:, 1:]
    border[:-1, :] |= diff_v
    border[1:, :] |= diff_v
    border[:, :-1] |= diff_h
    border[:, 1:] |= diff_h
    return border


def pick_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in (
        "/usr/share/fonts/TTF/OpenSans-SemiBold.ttf",
        "/usr/share/fonts/noto/NotoSans-Regular.ttf",
        "/usr/share/fonts/TTF/Consolas-Bold.ttf",
    ):
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size=size)
    return ImageFont.load_default()


def main() -> None:
    rgb_to_prov, water_provs = load_definitions(MAP_DIR / "definition.csv")
    prov_to_state, _ = load_states(STATES_DIR)

    prov_img = np.array(Image.open(MAP_DIR / "provinces.bmp").convert("RGB"))
    h, w, _ = prov_img.shape

    # Pack RGB into a single int32 key for vectorized lookup
    packed = (
        (prov_img[:, :, 0].astype(np.int32) << 16)
        | (prov_img[:, :, 1].astype(np.int32) << 8)
        | prov_img[:, :, 2].astype(np.int32)
    )
    max_prov = max(rgb_to_prov.values(), default=0)
    # Map packed RGB -> state_id (-1 = water, 0 = unassigned land)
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
    state_grid = np.repeat(np.repeat(state_grid_1x, SCALE, axis=0), SCALE, axis=1)

    sh, sw = state_grid.shape
    border_mask = compute_border_mask(state_grid)

    # 1. Blank bucket-fill-friendly map
    blank = np.full((sh, sw, 3), 255, dtype=np.uint8)
    blank[state_grid == -1] = (212, 235, 255)  # soft water blue
    blank[state_grid == 0] = (235, 235, 235)   # unassigned land (if any)
    blank[border_mask] = (20, 20, 20)          # crisp dark borders

    blank_path = ROOT / "states_map_blank.png"
    Image.fromarray(blank, mode="RGB").save(blank_path, optimize=True)

    # 2. Labeled map with subtle rivers and state IDs
    labeled_arr = blank.copy()
    rivers_path = MAP_DIR / "rivers.bmp"
    if rivers_path.exists():
        rivers_1x = np.array(Image.open(rivers_path))
        # In HOI4 rivers.bmp, 255 is land, 254 is sea/water, 0..15 are river pixels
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

        label = str(sid)
        draw.text(
            (cx, cy),
            label,
            fill=(15, 15, 15),
            font=font,
            anchor="mm",
            stroke_width=2,
            stroke_fill=(255, 255, 255),
        )

    labeled_path = ROOT / "states_map_labeled.png"
    labeled_img.save(labeled_path, optimize=True)

    print(f"States rendered: {len(unique_states)}")
    print(f"Saved: {blank_path} ({sw}x{sh})")
    print(f"Saved: {labeled_path} ({sw}x{sh})")


if __name__ == "__main__":
    main()
