#!/usr/bin/env python3
"""
HOI4 Leader Portrait Generator (156x210 DDS + PNG)
Automatically detects the face in any stock photo (color or B&W), normalizes
framing/scale so every leader's face sits in a consistent HOI4 composition,
replaces distracting backgrounds with the classic warm parchment-to-olive HOI4
studio backdrop, and applies an oil-painted / gouache portrait stylization.

Usage:
  python3 tools/create_hoi4_portrait.py Media/Andrii.jpg -o tools/test_portraits/Andrii_hoi4.dds
"""

import argparse
import base64
import io
import json
import math
import os
import struct
import urllib.error
import urllib.request
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps


HOI4_W, HOI4_H = 156, 210
WORK_SCALE = 2
WORK_W, WORK_H = HOI4_W * WORK_SCALE, HOI4_H * WORK_SCALE  # 312x420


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
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(header)
        f.write(bgra)


def _is_grayscale_image(arr: np.ndarray) -> bool:
    """Return True if the RGB image has negligible chroma (B&W / sepia-free)."""
    rg = np.abs(arr[:, :, 0] - arr[:, :, 1]).mean()
    gb = np.abs(arr[:, :, 1] - arr[:, :, 2]).mean()
    return (rg + gb) * 0.5 < 5.0


def detect_face_box(img_rgb: Image.Image):
    """
    Detect the primary human face bounding box (x0, y0, x1, y1) in original image pixels.
    Uses YCbCr skin-tone segmentation for color photos, and central luminance/edge
    structure fallback for B&W or low-saturation photos.
    """
    w, h = img_rgb.size
    scale = min(1.0, 320.0 / max(w, h))
    sw, sh = max(16, int(round(w * scale))), max(16, int(round(h * scale)))
    small = img_rgb.resize((sw, sh), Image.Resampling.BILINEAR)
    arr = np.array(small, dtype=np.float32)

    if _is_grayscale_image(arr):
        # B&W fallback: locate the central high-detail head/face region
        lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
        gx = np.abs(np.diff(lum, axis=1, prepend=lum[:, :1]))
        gy = np.abs(np.diff(lum, axis=0, prepend=lum[:1, :]))
        energy = gx + gy
        yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
        cx_w = np.exp(-((xx - sw * 0.5) / (sw * 0.30)) ** 2)
        cy_w = np.exp(-((yy - sh * 0.38) / (sh * 0.30)) ** 2)
        weighted = energy * cx_w * cy_w
        if weighted.max() > 0:
            ys, xs = np.where(weighted > np.percentile(weighted, 70))
            if len(xs) > 40:
                bx0, bx1 = np.percentile(xs, 8), np.percentile(xs, 92)
                by0, by1 = np.percentile(ys, 5), np.percentile(ys, 88)
                # Ensure minimum reasonable face size so tight close-ups aren't over-zoomed
                if (bx1 - bx0) > sw * 0.22 and (by1 - by0) > sh * 0.22:
                    return (bx0 / scale, by0 / scale, bx1 / scale, by1 / scale)
        return (w * 0.20, h * 0.10, w * 0.80, h * 0.70)

    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    y_ch = 0.299 * r + 0.587 * g + 0.114 * b
    cb = 128.0 - 0.168736 * r - 0.331264 * g + 0.5 * b
    cr = 128.0 + 0.5 * r - 0.418688 * g - 0.081312 * b

    # Stricter Cr/Cb bounds + morphological open to separate face from hands/clothing
    skin = (
        (y_ch > 42) & (y_ch < 242)
        & (cb >= 78) & (cb <= 142)
        & (cr >= 133) & (cr <= 182)
        & ((r - g) >= 6)
    )

    skin_img = Image.fromarray((skin.astype(np.uint8) * 255), mode="L")
    skin_img = (
        skin_img.filter(ImageFilter.MinFilter(5))
        .filter(ImageFilter.MaxFilter(9))
        .filter(ImageFilter.MinFilter(3))
    )
    skin_mask = np.array(skin_img) > 127

    visited = np.zeros((sh, sw), dtype=bool)
    best_score = -1.0
    best_pts = None

    ys_all, xs_all = np.where(skin_mask)
    if len(xs_all) == 0:
        return (w * 0.28, h * 0.18, w * 0.72, h * 0.58)

    for sy, sx in zip(ys_all.tolist(), xs_all.tolist()):
        if visited[sy, sx]:
            continue
        stack = [(sy, sx)]
        visited[sy, sx] = True
        pts = []
        while stack:
            cy, cx = stack.pop()
            pts.append((cx, cy))
            for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                if 0 <= ny < sh and 0 <= nx < sw and skin_mask[ny, nx] and not visited[ny, nx]:
                    visited[ny, nx] = True
                    stack.append((ny, nx))
        if len(pts) < 25:
            continue
        pxs = [p[0] for p in pts]
        pys = [p[1] for p in pts]
        bx0, bx1 = min(pxs), max(pxs)
        by0, by1 = min(pys), max(pys)
        bw, bh = bx1 - bx0 + 1, by1 - by0 + 1
        cx_norm = ((bx0 + bx1) * 0.5) / sw
        cy_norm = ((by0 + by1) * 0.5) / sh
        if cx_norm < 0.12 or cx_norm > 0.88 or bw < sw * 0.06:
            continue
        center_weight = max(0.15, 1.3 - abs(cx_norm - 0.5) * 2.2 - max(0.0, cy_norm - 0.55) * 1.8)
        aspect = bh / max(1.0, bw)
        aspect_ok = 1.0 if 0.65 <= aspect <= 2.2 else 0.15
        score = len(pts) * center_weight * aspect_ok
        if score > best_score:
            best_score = score
            best_pts = pts

    if best_pts is None:
        return (w * 0.28, h * 0.18, w * 0.72, h * 0.58)

    pxs = np.array([p[0] for p in best_pts], dtype=np.float32)
    pys = np.array([p[1] for p in best_pts], dtype=np.float32)
    fx0, fx1 = float(pxs.min()), float(pxs.max())
    fy0, fy1 = float(pys.min()), float(pys.max())
    fw, fh = fx1 - fx0, fy1 - fy0

    # If blob merged with a beige shirt/hoodie/arm (too wide or tall), focus on its upper face core
    if fw > sw * 0.55 or fh > sh * 0.60:
        upper = pys <= np.percentile(pys, 48)
        ux = pxs[upper]
        uy = pys[upper]
        if len(ux) > 20:
            fx0, fx1 = float(np.percentile(ux, 15)), float(np.percentile(ux, 85))
            fy0, fy1 = float(uy.min()), float(uy.max())
            fw, fh = fx1 - fx0, fy1 - fy0

    if fh > fw * 1.48:
        fy1 = fy0 + fw * 1.42
    return (fx0 / scale, fy0 / scale, fx1 / scale, fy1 / scale)


def crop_to_hoi4_composition(img_rgb: Image.Image, face_box):
    """
    Standard HOI4 framing rendered at 2x working resolution (312x420):
      - Face horizontal center -> 0.50 * W
      - Face vertical center   -> ~0.43 * H (leaves room for hair/hat, shows shoulders/collar)
    """
    fx0, fy0, fx1, fy1 = face_box
    fcx = (fx0 + fx1) * 0.5
    fcy = (fy0 + fy1) * 0.5
    fh = max(20.0, fy1 - fy0)
    fw = max(20.0, fx1 - fx0)
    head_size = max(fh, fw * 1.32)

    target_head_h = 0.74 * WORK_H
    crop_h = head_size * (WORK_H / target_head_h)
    crop_w = crop_h * (WORK_W / WORK_H)

    cx0 = fcx - 0.50 * crop_w
    cy0 = fcy - 0.49 * crop_h
    cx1 = cx0 + crop_w
    cy1 = cy0 + crop_h

    w, h = img_rgb.size
    # Shift crop inside image bounds if possible before resorting to edge padding
    if cy1 > h and cy0 > 0:
        shift = min(cy0, cy1 - h)
        cy0 -= shift
        cy1 -= shift
    if cx0 < 0 and cx1 < w:
        shift = min(-cx0, w - cx1)
        cx0 += shift
        cx1 += shift
    if cx1 > w and cx0 > 0:
        shift = min(cx0, cx1 - w)
        cx0 -= shift
        cx1 -= shift

    pad_l = max(0, int(math.ceil(-cx0)))
    pad_t = max(0, int(math.ceil(-cy0)))
    pad_r = max(0, int(math.ceil(cx1 - w)))
    pad_b = max(0, int(math.ceil(cy1 - h)))
    if pad_l or pad_t or pad_r or pad_b:
        # Use edge-replicated padding (never a flat grey bar below shoulders)
        arr_orig = np.array(img_rgb)
        padded_arr = np.pad(arr_orig, ((pad_t, pad_b), (pad_l, pad_r), (0, 0)), mode="edge")
        padded = Image.fromarray(padded_arr, mode="RGB")
        cx0 += pad_l
        cx1 += pad_l
        cy0 += pad_t
        cy1 += pad_t
        cropped = padded.crop((cx0, cy0, cx1, cy1))
    else:
        cropped = img_rgb.crop((cx0, cy0, cx1, cy1))

    return cropped.resize((WORK_W, WORK_H), Image.Resampling.LANCZOS)


def _bilateral_filter(arr: np.ndarray, radius: int = 4, sigma_space: float = 3.5, sigma_color: float = 24.0) -> np.ndarray:
    """
    Vectorized edge-preserving bilateral filter in pure NumPy.
    Smooths skin/surfaces into painterly brush strokes while keeping eyes, brows,
    nostrils, lips, and collar edges crisp.
    """
    h, w, c = arr.shape
    padded = np.pad(arr, ((radius, radius), (radius, radius), (0, 0)), mode="edge")
    acc = np.zeros_like(arr, dtype=np.float32)
    w_sum = np.zeros((h, w, 1), dtype=np.float32)

    inv_2_space = -0.5 / (sigma_space * sigma_space)
    inv_2_color = -0.5 / (sigma_color * sigma_color * 3.0)

    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            d2_space = dx * dx + dy * dy
            if d2_space > radius * radius:
                continue
            shifted = padded[radius + dy : radius + dy + h, radius + dx : radius + dx + w]
            diff = shifted - arr
            d2_color = np.sum(diff * diff, axis=2, keepdims=True)
            weight = np.exp(d2_space * inv_2_space + d2_color * inv_2_color)
            acc += shifted * weight
            w_sum += weight

    return acc / np.maximum(w_sum, 1e-6)


def build_person_mask(portrait_rgb: Image.Image) -> np.ndarray:
    """
    Build a clean foreground mask using multi-cluster border color matching,
    edge barriers (gradient stops flood-fill from bleeding into pale cheeks),
    and connected-component cleanup (removes floating background blobs).
    """
    arr = np.array(portrait_rgb, dtype=np.float32)
    h, w, _ = arr.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w * 0.5) / (w * 0.5)   # -1..1
    ny = yy / float(h)                # 0..1

    # Protect core head/face/neck and lower chest/shoulders without creating a triangle around the neck
    inner_head = ((nx / 0.39) ** 2 + ((ny - 0.45) / 0.32) ** 2) <= 1.0
    inner_neck = (ny >= 0.55) & (ny <= 0.80) & (np.abs(nx) <= 0.19)
    shoulder_half_w = np.clip(0.20 + (ny - 0.76) * 3.4, 0.20, 0.96)
    inner_torso = (ny >= 0.76) & (np.abs(nx) <= shoulder_half_w)
    # Also protect warm skin-toned pixels in the central face/jaw zone from flood-fill
    skin_zone = (np.abs(nx) <= 0.44) & (ny >= 0.22) & (ny <= 0.72) & ((arr[:, :, 0] - arr[:, :, 1]) >= 5.0)
    protected = inner_head | inner_neck | inner_torso | skin_zone

    # Sample ONLY the outer top-left and top-right corners (never top-center where hats/hair sit!)
    corner_l = arr[:16, :16].reshape(-1, 3)
    corner_r = arr[:16, -16:].reshape(-1, 3)
    corner_samples = np.concatenate([corner_l, corner_r], axis=0)
    corner_std = float(corner_samples.std(axis=0).mean())

    lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    gx = np.abs(np.diff(lum, axis=1, prepend=lum[:, :1]))
    gy = np.abs(np.diff(lum, axis=0, prepend=lum[:1, :]))
    edge_mag = np.hypot(gx, gy)

    # If the upper corners have noticeable texture/variance (tight close-up of hair/beard),
    # keep the subject intact and only softly blend the very outer upper corners.
    if corner_std > 18.0:
        corner_fade = np.clip(
            1.0 - np.maximum(0.0, (np.abs(nx) - 0.82) * 2.5) * np.maximum(0.0, (0.38 - ny) * 2.0),
            0.35,
            1.0,
        )
        return corner_fade.astype(np.float32)

    palette = np.array([
        np.median(corner_l, axis=0),
        np.median(corner_r, axis=0),
        np.median(arr[16:50, :10].reshape(-1, 3), axis=0),
        np.median(arr[16:50, -10:].reshape(-1, 3), axis=0),
    ], dtype=np.float32)

    dists = np.linalg.norm(arr[:, :, None, :] - palette[None, None, :, :], axis=3)
    min_dist = dists.min(axis=2)

    bg_candidate = (min_dist < 32.0) & (edge_mag < 24.0) & (~protected)

    # Flood-fill from top edge and upper left/right edges
    bg_mask = np.zeros((h, w), dtype=bool)
    stack = []
    for x in range(w):
        if bg_candidate[0, x] or min_dist[0, x] < 55.0:
            if not protected[0, x]:
                bg_mask[0, x] = True
                stack.append((0, x))
    for y in range(int(h * 0.78)):
        for x in (0, w - 1):
            if bg_candidate[y, x] and not bg_mask[y, x]:
                bg_mask[y, x] = True
                stack.append((y, x))

    while stack:
        cy, cx = stack.pop()
        for ny_i, nx_i in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny_i < h and 0 <= nx_i < w and not bg_mask[ny_i, nx_i] and bg_candidate[ny_i, nx_i]:
                bg_mask[ny_i, nx_i] = True
                stack.append((ny_i, nx_i))

    # Keep only the largest foreground connected component (removes isolated background blobs)
    fg_raw = ~bg_mask
    visited = np.zeros((h, w), dtype=bool)
    best_comp = None
    best_size = 0
    ys_fg, xs_fg = np.where(fg_raw)
    for sy, sx in zip(ys_fg.tolist(), xs_fg.tolist()):
        if visited[sy, sx]:
            continue
        comp = []
        st = [(sy, sx)]
        visited[sy, sx] = True
        while st:
            cy, cx = st.pop()
            comp.append((cy, cx))
            for ny_i, nx_i in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                if 0 <= ny_i < h and 0 <= nx_i < w and fg_raw[ny_i, nx_i] and not visited[ny_i, nx_i]:
                    visited[ny_i, nx_i] = True
                    st.append((ny_i, nx_i))
        if len(comp) > best_size:
            best_size = len(comp)
            best_comp = comp

    clean_fg = np.zeros((h, w), dtype=np.float32)
    if best_comp:
        ys_c, xs_c = zip(*best_comp)
        clean_fg[ys_c, xs_c] = 1.0
    else:
        clean_fg = fg_raw.astype(np.float32)

    # Safety guard: if flood-fill ate >58% of the portrait (e.g., gray hair/beard close-up),
    # fall back to preserving the full close-up subject.
    if clean_fg.mean() < 0.42:
        corner_fade = np.clip(
            1.0 - np.maximum(0.0, (np.abs(nx) - 0.82) * 2.5) * np.maximum(0.0, (0.38 - ny) * 2.0),
            0.35,
            1.0,
        )
        return corner_fade.astype(np.float32)

    mask_img = Image.fromarray((clean_fg * 255).astype(np.uint8), mode="L")
    # Slight erosion + soft feathering eliminates bright background edge halos
    mask_img = mask_img.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(radius=1.8))
    return np.array(mask_img, dtype=np.float32) / 255.0


def _auto_colorize_bw(arr: np.ndarray, fg_mask: np.ndarray) -> np.ndarray:
    """
    If the stock image is black-and-white, apply a vintage 1930s-40s oil-portrait
    colorization (warm skin in the central face region, charcoal/silver for hair & attire).
    """
    h, w, _ = arr.shape
    lum = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]) / 255.0
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w * 0.5) / (w * 0.28)
    ny = (yy - h * 0.43) / (h * 0.25)
    # Soft spatial skin weight centered on the face
    face_w = np.exp(-(nx * nx + ny * ny) * 1.15) * fg_mask

    # Skin tint curve: midtones warm peach-ochre, shadows warm umber
    skin_r = np.clip(lum * 255.0 * 1.12 + 16.0, 0, 255)
    skin_g = np.clip(lum * 255.0 * 0.94 + 4.0, 0, 255)
    skin_b = np.clip(lum * 255.0 * 0.80 - 6.0, 0, 255)
    skin_rgb = np.stack([skin_r, skin_g, skin_b], axis=2)

    # Attire/hair tint: slightly warm-charcoal / olive-slate
    cloth_r = np.clip(lum * 255.0 * 1.02, 0, 255)
    cloth_g = np.clip(lum * 255.0 * 1.00, 0, 255)
    cloth_b = np.clip(lum * 255.0 * 0.95, 0, 255)
    cloth_rgb = np.stack([cloth_r, cloth_g, cloth_b], axis=2)

    fw = face_w[:, :, None]
    return skin_rgb * fw + cloth_rgb * (1.0 - fw)


def _build_hoi4_studio_backdrop(h: int, w: int) -> np.ndarray:
    """
    Classic HOI4 painted leader portrait studio backdrop (matching reference):
      - Upper area: warm ivory/parchment cream (~238, 234, 222)
      - Soft warm studio glow behind the head
      - Lower area: smooth transition to muted olive-taupe (~128, 128, 114)
    """
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ny = yy / float(h)
    nx = (xx - w * 0.5) / (w * 0.5)

    # Vertical gradient from warm parchment top to muted olive-taupe bottom
    t_vert = np.clip((ny - 0.12) / 0.85, 0.0, 1.0)
    t_vert = t_vert * t_vert * (3.0 - 2.0 * t_vert)  # smoothstep

    top_col = np.array([239.0, 235.0, 222.0], dtype=np.float32)
    bot_col = np.array([124.0, 124.0, 110.0], dtype=np.float32)
    bg = top_col * (1.0 - t_vert[:, :, None]) + bot_col * t_vert[:, :, None]

    # Subtle radial studio halo behind the head/shoulders
    dx = (xx - w * 0.50) / (w * 0.62)
    dy = (yy - h * 0.36) / (h * 0.52)
    glow = np.exp(-(dx * dx + dy * dy) * 1.35)[:, :, None]
    bg = bg * (0.86 + 0.14 * glow)

    # Gentle edge falloff (keeps corners clean, not black)
    edge_falloff = 1.0 - np.clip((nx * nx + (ny - 0.45) ** 2 - 0.65) * 0.12, 0.0, 0.18)
    return bg * edge_falloff[:, :, None]


def apply_hoi4_style(portrait_rgb: Image.Image) -> Image.Image:
    """
    Apply classic HOI4 oil/gouache painted leader portrait style:
      1. Edge-aware foreground mask + optional B&W auto-colorization
      2. Highlight-preserving exposure & midtone S-curve normalization
      3. Multi-pass bilateral smoothing (creamy painted skin without blurring features)
      4. Dark-crease painted line emphasis + high-detail eye/hair crisping
      5. Warm-ochre highlight / cool-umber shadow split-toning + directional shading
      6. Warm parchment-to-olive studio backdrop compositing
    """
    arr = np.array(portrait_rgb, dtype=np.float32)
    h, w, _ = arr.shape
    fg_mask = build_person_mask(portrait_rgb)

    if _is_grayscale_image(arr):
        arr = _auto_colorize_bw(arr, fg_mask)

    # 1. Normalize subject tonal range & compress blown-out smartphone flash highlights
    fg_pixels = arr[fg_mask > 0.6]
    if len(fg_pixels) > 50:
        lo = np.percentile(fg_pixels, 2.5)
        hi = np.percentile(fg_pixels, 98.0)
        if hi - lo > 25:
            arr = np.clip((arr - lo) / (hi - lo) * 232.0 + 12.0, 0, 255)

    # Soft highlight roll-off + adaptive midtone richness so pale/overexposed faces get oil-paint warmth
    lum_pre = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]) / 255.0
    if len(fg_pixels) > 50:
        face_region_lum = lum_pre[int(h * 0.25) : int(h * 0.65), int(w * 0.3) : int(w * 0.7)]
        if face_region_lum.size > 0 and np.median(face_region_lum) > 0.60:
            # Gentle gamma > 1 deepens washed-out midtones into rich painted skin
            lum_gamma = np.power(np.clip(lum_pre, 0.0, 1.0), 1.24)
            scale_g = np.where(lum_pre > 1e-4, lum_gamma / np.maximum(lum_pre, 1e-4), 1.0)
            arr = np.clip(arr * scale_g[:, :, None], 0, 255)
            lum_pre = lum_gamma

    hi_compress = np.where(lum_pre > 0.76, 0.76 + (lum_pre - 0.76) * 0.50, lum_pre)
    scale_lum = np.where(lum_pre > 1e-4, hi_compress / np.maximum(lum_pre, 1e-4), 1.0)
    arr = np.clip(arr * scale_lum[:, :, None], 0, 255)

    # 2. Multi-pass bilateral filter for authentic oil-painted smoothness
    painted = _bilateral_filter(arr, radius=4, sigma_space=3.2, sigma_color=26.0)
    painted = _bilateral_filter(painted, radius=4, sigma_space=3.2, sigma_color=20.0)

    # 3. Painted dark-crease emphasis (eyes, nostrils, lip line, hair strands, collar)
    lum_smooth = 0.299 * painted[:, :, 0] + 0.587 * painted[:, :, 1] + 0.114 * painted[:, :, 2]
    blur_wide = np.array(
        Image.fromarray(lum_smooth.astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(radius=2.2)),
        dtype=np.float32,
    )
    # Only keep dark creases (where local luminance is darker than surrounding average)
    dark_creases = np.clip((blur_wide - lum_smooth) / 28.0, 0.0, 0.45)
    painted = painted * (1.0 - dark_creases[:, :, None] * 0.65)

    # Subtle high-frequency detail restoration from original for crisp eyes/brows
    detail_layer = arr - _bilateral_filter(arr, radius=2, sigma_space=1.5, sigma_color=18.0)
    painted = np.clip(painted + detail_layer * 0.55, 0, 255)

    # 4. Warm vintage 1930s-40s oil palette & 3D tonal modeling
    painted_img = Image.fromarray(painted.astype(np.uint8), mode="RGB")
    painted_img = ImageEnhance.Color(painted_img).enhance(0.90)
    painted_img = ImageEnhance.Contrast(painted_img).enhance(1.14)
    fg_arr = np.array(painted_img, dtype=np.float32)

    # Warm-ochre highlights & deep warm-umber/slate shadows
    lum = (0.299 * fg_arr[:, :, 0] + 0.587 * fg_arr[:, :, 1] + 0.114 * fg_arr[:, :, 2]) / 255.0
    fg_arr[:, :, 0] += lum * 11.0 - (1.0 - lum) * 3.0
    fg_arr[:, :, 1] += lum * 3.0 - (1.0 - lum) * 2.0
    fg_arr[:, :, 2] -= lum * 9.0 - (1.0 - lum) * 2.0

    # Gentle directional studio key light (upper-left brighter, lower-right subtly shaded)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w * 0.5) / (w * 0.5)
    ny = (yy - h * 0.5) / (h * 0.5)
    dir_light = 1.03 - 0.05 * nx - 0.04 * ny
    fg_arr *= dir_light[:, :, None]

    # 5. Composite subject over classic warm parchment-to-olive HOI4 studio backdrop
    bg_arr = _build_hoi4_studio_backdrop(h, w)
    m3 = fg_mask[:, :, None]
    comp = fg_arr * m3 + bg_arr * (1.0 - m3)

    # Subtle canvas/oil-paint micro-texture
    rng = np.random.default_rng(42)
    comp += rng.normal(0.0, 1.4, size=comp.shape)

    work_img = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGB")

    # Downscale from 2x working resolution to final 156x210 with crisp LANCZOS + micro-sharpen
    final_img = work_img.resize((HOI4_W, HOI4_H), Image.Resampling.LANCZOS)
    final_img = final_img.filter(ImageFilter.UnsharpMask(radius=0.8, percent=55, threshold=3))
    return final_img


HOI4_PORTRAIT_PROMPT = (
    "Transform this centered portrait photo into a classic Hearts of Iron IV (HOI4) "
    "vanilla 1936-era painted leader portrait. Preserve the person's exact facial features, "
    "identity, expression, pose, hairstyle/hat, and clothing, but render the entire image "
    "in a refined 1930s-1940s digital oil and gouache painting style: smooth painterly "
    "skin shading with warm ochre highlights and sculpted umber shadows, crisp painted eyes, "
    "eyebrows, and clothing folds, slightly muted vintage color palette. Replace the "
    "background completely with a clean, smooth vertical studio gradient from warm "
    "ivory-parchment cream at the top to muted olive-taupe grey at the bottom, with a soft "
    "studio glow behind the head. No text, no frames, no borders."
)


def stylize_with_gemini(
    cropped_rgb: Image.Image,
    api_key: str,
    model: str = "gemini-2.5-flash-image",
    prompt: str = HOI4_PORTRAIT_PROMPT,
) -> Image.Image:
    """
    Call the free-tier Google Gemini API (AI Studio) to stylize the centered portrait
    into a painted HOI4 leader portrait.
    """
    buf = io.BytesIO()
    cropped_rgb.save(buf, format="PNG")
    b64_img = base64.b64encode(buf.getvalue()).decode("ascii")

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={api_key}"
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": "image/png", "data": b64_img}},
                ]
            }
        ],
        "generationConfig": {
            "responseModalities": ["IMAGE", "TEXT"],
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Gemini API HTTP {e.code}: {err_body}") from e

    for cand in data.get("candidates", []):
        for part in cand.get("content", {}).get("parts", []):
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and "data" in inline:
                raw = base64.b64decode(inline["data"])
                out = Image.open(io.BytesIO(raw)).convert("RGB")
                return out.resize((HOI4_W, HOI4_H), Image.Resampling.LANCZOS)

    raise RuntimeError(f"Gemini API did not return an image: {json.dumps(data)[:400]}")


def stylize_with_huggingface(
    cropped_rgb: Image.Image,
    api_key: str,
    model: str = "black-forest-labs/FLUX.1-Kontext-dev",
    prompt: str = HOI4_PORTRAIT_PROMPT,
) -> Image.Image:
    """
    Call the Hugging Face Inference Router API (free tier with HF_TOKEN) for
    image-to-image portrait stylization.
    """
    buf = io.BytesIO()
    cropped_rgb.save(buf, format="PNG")
    b64_img = base64.b64encode(buf.getvalue()).decode("ascii")

    url = f"https://router.huggingface.co/hf-inference/models/{model}"
    payload = {
        "inputs": b64_img,
        "parameters": {"prompt": prompt},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "image/png",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Hugging Face API HTTP {e.code}: {err_body}") from e

    out = Image.open(io.BytesIO(raw)).convert("RGB")
    return out.resize((HOI4_W, HOI4_H), Image.Resampling.LANCZOS)


def generate_portrait(
    input_path: str,
    output_path: str,
    preview_path: str = None,
    ai_backend: str = "none",
    api_key: str = None,
    model: str = None,
    save_crop_path: str = None,
):
    img = ImageOps.exif_transpose(Image.open(input_path)).convert("RGB")
    face_box = detect_face_box(img)
    cropped_work = crop_to_hoi4_composition(img, face_box)

    if save_crop_path:
        os.makedirs(os.path.dirname(os.path.abspath(save_crop_path)), exist_ok=True)
        cropped_work.save(save_crop_path)
        print(f"Saved centered crop: {save_crop_path}")

    if ai_backend == "gemini":
        key = api_key or os.environ.get("GEMINI_API_KEY")
        if not key:
            raise SystemExit("Missing GEMINI_API_KEY (pass --api-key or set GEMINI_API_KEY env var).")
        styled = stylize_with_gemini(
            cropped_work,
            api_key=key,
            model=model or "gemini-2.5-flash-image",
        )
    elif ai_backend == "hf":
        key = api_key or os.environ.get("HF_TOKEN")
        if not key:
            raise SystemExit("Missing HF_TOKEN (pass --api-key or set HF_TOKEN env var).")
        styled = stylize_with_huggingface(
            cropped_work,
            api_key=key,
            model=model or "black-forest-labs/FLUX.1-Kontext-dev",
        )
    else:
        styled = apply_hoi4_style(cropped_work)

    if output_path.lower().endswith(".dds"):
        write_dds_rgba(output_path, styled.convert("RGBA"))
    else:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        styled.save(output_path)

    if preview_path:
        os.makedirs(os.path.dirname(os.path.abspath(preview_path)), exist_ok=True)
        styled.save(preview_path)

        orig_vis = img.copy()
        d = ImageDraw.Draw(orig_vis)
        d.rectangle(face_box, outline=(0, 255, 120), width=max(3, img.width // 200))
        orig_h = HOI4_H * 2
        orig_w = int(round(orig_vis.width * (orig_h / orig_vis.height)))
        orig_vis = orig_vis.resize((orig_w, orig_h), Image.Resampling.LANCZOS)
        crop_vis = cropped_work.resize((HOI4_W * 2, HOI4_H * 2), Image.Resampling.LANCZOS)
        styled_vis = styled.resize((HOI4_W * 2, HOI4_H * 2), Image.Resampling.NEAREST)

        sheet = Image.new("RGB", (orig_w + HOI4_W * 4 + 24, orig_h + 32), (24, 28, 32))
        sheet.paste(orig_vis, (0, 32))
        sheet.paste(crop_vis, (orig_w + 12, 32))
        sheet.paste(styled_vis, (orig_w + HOI4_W * 2 + 24, 32))
        sd = ImageDraw.Draw(sheet)
        sd.text((8, 8), "1. Original + Detected Face", fill=(230, 235, 240))
        sd.text((orig_w + 16, 8), "2. Centered Crop (156x210)", fill=(230, 235, 240))
        sd.text((orig_w + HOI4_W * 2 + 28, 8), "3. Final HOI4 Style (156x210)", fill=(230, 235, 240))
        comp_path = os.path.splitext(preview_path)[0] + "_comparison.png"
        sheet.save(comp_path)
        print(f"Saved comparison sheet: {comp_path}")

    print(f"Generated HOI4 portrait ({HOI4_W}x{HOI4_H}): {output_path} | face_box={[round(v, 1) for v in face_box]}")


def main():
    parser = argparse.ArgumentParser(description="Create standardized HOI4 leader portraits from stock photos.")
    parser.add_argument("input", help="Path to input stock image (jpg/png)")
    parser.add_argument("-o", "--output", required=True, help="Output .dds or .png path")
    parser.add_argument("--preview", help="Optional PNG preview path (also writes *_comparison.png)")
    parser.add_argument(
        "--ai",
        choices=["none", "gemini", "hf"],
        default="none",
        help="Optional free-tier AI stylization backend after centering the face (gemini or hf)",
    )
    parser.add_argument("--api-key", help="API key/token (or set GEMINI_API_KEY / HF_TOKEN)")
    parser.add_argument("--model", help="Override AI model name for --ai backend")
    parser.add_argument("--save-crop", help="Optional path to save the centered 312x420 crop before stylization")
    args = parser.parse_args()
    generate_portrait(
        args.input,
        args.output,
        args.preview,
        ai_backend=args.ai,
        api_key=args.api_key,
        model=args.model,
        save_crop_path=args.save_crop,
    )


if __name__ == "__main__":
    main()
