"""Turn the Gemini GIF into clean, mirrored RGBA frames for the desktop.

The GIF has a fake grey/white checkerboard baked into every frame. Because that
checkerboard is identical in all 30 frames and only the character moves, we:

  1. rebuild the exact background, pixel by pixel, from the frames where the
     character is NOT covering that pixel;
  2. mark as "character" every pixel that differs from that background;
  3. fill enclosed areas (the white shirt / shoes look like the light checker
     squares by colour, but they sit inside the dark outline) - except gaps
     that really show background, e.g. between the stick and the leg;
  4. remove GIF speckle noise and peel off the pale fringe on the outline.

Run directly to rebuild the cache:  python sprites.py
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from scipy import ndimage

HERE = Path(__file__).resolve().parent
GIF = HERE / "Gemini_Generated_Gif_eem056eem056eem0.gif"
CACHE = HERE / "frames"
MIRROR = True        # flip left<->right so he walks in from the right edge of the screen
DIFF = 30            # colour distance that counts as "not background"
MIN_BLOB = 120       # smaller islands are GIF noise


def _checker_like(a):
    mx, mn = a.max(axis=-1), a.min(axis=-1)
    return (mn > 160) & (mx - mn < 24)


def background_model(frames: np.ndarray) -> np.ndarray:
    """Per-pixel background = median of that pixel over frames where it looks like checker."""
    like = _checker_like(frames)                                  # (N,H,W)
    masked = np.where(like[..., None], frames, np.nan).astype(np.float32)
    bg = np.nanmedian(masked, axis=0)                             # NaN where never visible
    missing = np.isnan(bg[..., 0])
    if missing.any():                                             # borrow from nearest known pixel
        idx = ndimage.distance_transform_edt(missing, return_distances=False, return_indices=True)
        bg = bg[tuple(idx)]
    return bg


def cut_out(rgb: np.ndarray, bg: np.ndarray) -> np.ndarray:
    f = rgb.astype(np.float32)
    diff = np.abs(f - bg).max(axis=-1)
    mx, mn = rgb.max(axis=-1).astype(int), rgb.min(axis=-1).astype(int)
    light = (mn > 185) & (mx - mn < 32)       # white / light grey: shirt, shoes OR checker
    lum = f @ np.array([0.299, 0.587, 0.114], np.float32)

    # 1) definite character pixels = clearly different from the background
    sure = diff > DIFF
    lab, n = ndimage.label(sure)
    if n:
        ids = range(1, n + 1)
        sizes = ndimage.sum(sure, lab, ids)
        solid = ndimage.sum(sure & ~light, lab, ids)      # how much real colour a blob has
        good = (sizes >= MIN_BLOB) & (solid >= 0.25 * sizes)  # drop specks + pale "smoke"
        sure = np.isin(lab, 1 + np.flatnonzero(good))
    sure = ndimage.binary_closing(sure, iterations=1)

    # 2) ambiguous = white pixels sitting on a light checker square (shirt / shoes).
    #    Inside the character the neighbourhood is mostly character; outside it is
    #    mostly background (the dark squares around it match the background model).
    ambiguous = light & ~sure
    decided = ~ambiguous
    k = 9
    fg_share = ndimage.uniform_filter(sure.astype(np.float32), k) / \
        np.maximum(ndimage.uniform_filter(decided.astype(np.float32), k), 1e-3)
    fg = sure | (ambiguous & (fg_share > 0.62))

    # 3) also fill fully enclosed areas, unless they show the checker pattern
    holes = ndimage.binary_fill_holes(fg) & ~fg
    hl, hn = ndimage.label(holes)
    if hn:
        ids = range(1, hn + 1)
        size = ndimage.sum(holes, hl, ids)
        match = diff < 16
        dark_sq = bg.min(axis=-1) < 228
        dark_hit = ndimage.sum(match & dark_sq, hl, ids)
        light_hit = ndimage.sum(match & ~dark_sq, hl, ids)
        is_bg = (dark_hit > 0.2 * size) & (light_hit > 0.2 * size) & (size > 12)
        fg |= holes & ~np.isin(hl, 1 + np.flatnonzero(is_bg))

    # 4) peel the pale anti-alias ring off the OUTSIDE edge (stops at the dark outline)
    #    Every light-grey pixel that can be reached from outside through other
    #    light-grey pixels is halo; the dark outline blocks it from the shirt.
    grey_light = ((mx - mn) < 40) & (lum > 140)
    exterior = ~ndimage.binary_fill_holes(fg)
    reach = ndimage.binary_propagation(exterior, mask=exterior | (fg & grey_light))
    fg &= ~reach
    # one more pass for the darker anti-alias pixels right on the edge
    exterior = ~ndimage.binary_fill_holes(fg)
    edge = fg & ndimage.binary_dilation(exterior)
    fg &= ~(edge & ((mx - mn) < 40) & (lum > 95))

    # 5) final tidy: drop anything tiny left over
    lab, n = ndimage.label(fg)
    if n:
        sizes = ndimage.sum(fg, lab, range(1, n + 1))
        fg = np.isin(lab, 1 + np.flatnonzero(sizes >= 40))
    return fg


def build(force: bool = False) -> list[Path]:
    CACHE.mkdir(exist_ok=True)
    gif = Image.open(GIF)
    n = gif.n_frames
    paths = [CACHE / f"{i:02d}.png" for i in range(n)]
    stamp = CACHE / f".source-{GIF.name}-{int(GIF.stat().st_mtime)}-{int(MIRROR)}-v3"
    if not force and stamp.exists() and all(p.exists() for p in paths):
        return paths
    for old in CACHE.iterdir():
        old.unlink()

    raw = []
    for i in range(n):
        gif.seek(i)
        raw.append(np.asarray(gif.convert("RGB")))
    raw = np.stack(raw)
    bg = background_model(raw.astype(np.float32))

    frames = []
    for rgb in raw:
        fg = cut_out(rgb, bg)
        img = Image.fromarray(np.dstack([rgb, (fg * 255).astype(np.uint8)]), "RGBA")
        frames.append(ImageOps.mirror(img) if MIRROR else img)

    box = None
    for f in frames:
        b = f.getbbox()
        if b:
            box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]),
                                         max(box[2], b[2]), max(box[3], b[3]))
    pad = 4
    box = (max(0, box[0] - pad), max(0, box[1] - pad),
           min(gif.width, box[2] + pad), min(gif.height, box[3] + pad))
    for f, p in zip(frames, paths):
        f.crop(box).save(p)
    stamp.touch()
    return paths


if __name__ == "__main__":
    out = build(force=True)
    print(f"wrote {len(out)} frames to {CACHE}")
