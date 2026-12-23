#!/usr/bin/env python3
"""Extract CRAFTS wide-band pre-release footprint from the official release figure.

HIverse's block API lists tar.gz packaging rectangles (10 deg x 0.5 deg) rather
than observed spaxels, which overstates area by ~5x. The official Fig. 1
(wideband-D8wl5xGJ.jpg on HIverse) draws actual released drift-scan strips in blue
("This release") on an equatorial Mollweide projection (24h on left, 0h on right).
We segment blue pixels inside the fitted ellipse, convert to Galactic coordinates,
and store official-image polygonGroups.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import healpy as hp
import numpy as np
from astropy.coordinates import SkyCoord
import astropy.units as u
from PIL import Image

Image.MAX_IMAGE_PIXELS = None

ROOT = Path(__file__).resolve().parents[1]
CACHE_IMG = ROOT / "缓存" / "crafts_readme" / "wideband.jpg"
IMG_URL = "https://hiverse.zero2x.org/assets/wideband-D8wl5xGJ.jpg"
PAGE_URL = "https://hiverse.zero2x.org/wide"

spec = importlib.util.spec_from_file_location("prepare_footprints", ROOT / "工具" / "prepare_footprints.py")
pf = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(pf)


def load_image() -> np.ndarray:
    if not CACHE_IMG.exists():
        CACHE_IMG.parent.mkdir(parents=True, exist_ok=True)
        CACHE_IMG.write_bytes(pf.get_with_retry(IMG_URL, timeout=60).content)
    im = Image.open(CACHE_IMG).convert("RGB")
    im.thumbnail((2400, 1600))
    return np.asarray(im).astype(float)


def main() -> None:
    a = load_image()
    h, w, _ = a.shape
    r_ch, g_ch, b_ch = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    black = (r_ch < 60) & (g_ch < 60) & (b_ch < 60)

    # Fit outer ellipse from widest horizontal black span and tallest central span.
    best = (0, 0, 0, 0)
    for row in range(int(h * 0.3), int(h * 0.7), 4):
        cols = np.where(black[row])[0]
        if len(cols) > 10:
            span = int(cols.max() - cols.min())
            if span > best[0]:
                best = (span, int(cols.min()), int(cols.max()), row)
    left, right = best[1], best[2]
    cx = 0.5 * (left + right)
    tallest = (0, 0, 0)
    for col in range(int(cx) - 40, int(cx) + 41, 2):
        rows = np.where(black[: int(h * 0.85), col])[0]
        rows = rows[rows > h * 0.12]
        if len(rows):
            span = int(rows.max() - rows.min())
            if span > tallest[0]:
                tallest = (span, int(rows.min()), int(rows.max()))
    top, bot = tallest[1], tallest[2]
    cy = 0.5 * (top + bot)
    ax, ay = 0.5 * (right - left), 0.5 * (bot - top)

    yy, xx = np.mgrid[0:h, 0:w]
    nx = (xx - cx) / ax
    ny = (cy - yy) / ay
    inside = nx * nx + ny * ny <= 1.0
    blue = (b_ch - r_ch > 55.0) & (b_ch - g_ch > 15.0) & (r_ch < 200.0) & inside
    image_fraction = float(blue.sum() / inside.sum())

    # Sample directly on the Galactic (l, b) grid via forward Mollweide into the image.
    # Avoids HEALPix pixel-size mismatch (image pixels are ~35x larger than nside=2048 cells)
    # and avoids treating Galactic (l, b) as ICRS in hp.ang2pix.
    lons = np.linspace(-180.0, 180.0, pf.GRID_LON + 1)
    lats = np.linspace(-90.0, 90.0, pf.GRID_LAT)
    L, B = np.meshgrid(lons, lats)
    m = pf.gal_to_icrs_matrix()
    lr = np.deg2rad(L)
    br = np.deg2rad(B)
    cb = np.cos(br)
    gx = cb * np.cos(lr)
    gy = cb * np.sin(lr)
    gz = np.sin(br)
    x = m[0, 0] * gx + m[0, 1] * gy + m[0, 2] * gz
    y = m[1, 0] * gx + m[1, 1] * gy + m[1, 2] * gz
    z = m[2, 0] * gx + m[2, 1] * gy + m[2, 2] * gz
    ra = np.degrees(np.arctan2(y, x)) % 360.0
    dec_rad = np.arcsin(np.clip(z, -1.0, 1.0))

    target = np.pi * np.sin(dec_rad)
    theta = dec_rad.copy()
    for _ in range(12):
        fp_val = 2.0 + 2.0 * np.cos(2.0 * theta)
        delta = np.where(np.abs(fp_val) > 1e-6, (2.0 * theta + np.sin(2.0 * theta) - target) / np.where(np.abs(fp_val) > 1e-6, fp_val, 1.0), 0.0)
        theta = np.clip(theta - delta, -np.pi / 2.0, np.pi / 2.0)
    lam = np.deg2rad((180.0 - ra + 180.0) % 360.0 - 180.0)
    x_pix = cx + (lam / np.pi) * np.cos(theta) * ax
    y_pix = cy - np.sin(theta) * ay
    xi = np.clip(np.round(x_pix).astype(int), 0, w - 1)
    yi = np.clip(np.round(y_pix).astype(int), 0, h - 1)
    grid = blue[yi, xi]
    grid[:, -1] = grid[:, 0]

    groups, outers = pf.extract_polygon_groups(
        grid, apply_closing=False, eps=0.15, min_outer_area=0.2, min_hole_area=0.2
    )
    iou, area_fraction = pf.groups_containment_metrics(groups, grid, sample_n=60000)
    note = (
        f"CRAFTS 宽带预发布官方发布图 Fig. 1 中蓝色“This release”覆盖条带直接采样到银道网格（1323–1419 MHz；"
        f"官方文字说明约 3,500 deg²；原图等面积 Mollweide 蓝色像素占比 {image_fraction:.4f}（≈{image_fraction * 41253:.0f} deg²），"
        f"图上简化多边形球面面积约 {area_fraction * 41253:.0f} deg²，与提取栅格 IoU≈{iou:.3f}）。为显示做了简化，不是逐像元 mask。"
    )
    footprint = {
        "type": "polygons",
        "frame": "galactic",
        "method": "official-image",
        "note": note,
        "polygons": outers,
        "polygonGroups": groups,
        "singlePath": True,
        "skyFraction": round(image_fraction, 6),
    }

    manual_path = ROOT / "源数据" / "manual_footprints.json"
    manual = json.loads(manual_path.read_text(encoding="utf-8"))
    manual["footprints"]["crafts"] = footprint
    manual_path.write_text(json.dumps(manual, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    surveys_path = ROOT / "源数据" / "surveys.json"
    payload = json.loads(surveys_path.read_text(encoding="utf-8"))
    for row in payload["surveys"]:
        if row["id"] != "crafts":
            continue
        row["mapPrecision"] = "official-image"
        row["mapMethod"] = "official-release-figure"
        row["mapNote"] = note
        row["mapSource"] = [IMG_URL, PAGE_URL]
        row["coverage"] = (
            "CRAFTS wide-band pre-release blue drift-scan strips in official Fig. 1 "
            f"(HIverse Fig. 1 area ≈{area_fraction * 41253:.0f} deg²; release text states ~3,500 deg² over 182 drift scans; "
            "1323–1419 MHz). Not the full planned CRAFTS survey."
        )
    surveys_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"CRAFTS official-image footprint saved: area={area_fraction * 41253:.0f} deg² ({area_fraction:.3%} sky), groups={len(groups)}")


if __name__ == "__main__":
    main()
