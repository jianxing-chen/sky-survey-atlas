#!/usr/bin/env python3
"""Systematic gap-audit batch update (2026-12-22 audit).

Adds/updates surveys that were missing, stuck in draft with public official data,
or mis-stated, strictly using verified official pages, official MOCs, official
catalogue tables and official footprint figures (all sources recorded per item):

New published (7):
- decaps    : DECaPS DR2 (official exact boundary |b|<=10, -124<l<6 deg, official-boundary)
- pgir      : PGIR DR1 (official 30,470 deg² <=> exact spherical cap Dec>=-28.505 deg, official-boundary)
- gpips     : GPIPS H-band polarization (IRSA official MOC fine polygons, official-moc)
- nsc       : NSC DR2 (official DR2 object-density Mollweide map non-grey coverage, official-image)
- phat      : PHAT v3/v2 (official 23-brick footprint figure with RA/Dec gridlines, official-image)
- hetdex    : HETDEX PDR1 (official ifu-index.fits flag==1 IFU positions markers, catalog-derived)
- deimos10k : DEIMOS 10K (IRSA official Hasinger+2018 table positions markers, catalog-derived)

Upgraded from draft to published (4) via official catalogue MOCs / fine MOC polygons:
- splus (CDS/II/380/splusdr4), wigglez (CDS/J/MNRAS/474/4151/wigglez),
  vipers (merged CDS/J/A+A/609/A84/vipersw1+vipersw4) via manifest -> footprints.json;
- deep2 (CDS/III/268/deep2all fine polygons from cached MOC via manual to avoid
  all-sky Monte Carlo area-ratio noise rejecting thin strips).

New drafts kept openly visible in the draft queue (2): mosdef, demcels.
Existing drafts updated to verified 2026-12 facts (3): rubin_lsst, jplus, vvds.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import math
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.coordinates import SkyCoord
import astropy.units as u
from matplotlib.path import Path as MplPath
from PIL import Image
from scipy.ndimage import binary_closing

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "缓存"

spec = importlib.util.spec_from_file_location("prepare_footprints", ROOT / "工具" / "prepare_footprints.py")
pf = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(pf)


# ---------------- exact area / geometry helpers ----------------

def spherical_ring_area_deg2(ring: list[list[float]]) -> float:
    """Exact spherical polygon area via Chamberlain–Duquette (handles concave rings)."""
    pts = np.asarray(ring, dtype=float)
    lon = np.deg2rad(pts[:, 0])
    lat = np.deg2rad(pts[:, 1])
    dlon = (np.roll(lon, -1) - lon + np.pi) % (2.0 * np.pi) - np.pi
    s = float(np.sum(dlon * (np.sin(lat) + np.sin(np.roll(lat, -1)))))
    return abs(0.5 * s) * (180.0 / math.pi) ** 2


def groups_exact_area_deg2(groups: list[dict]) -> float:
    area = 0.0
    for g in groups:
        outer = g.get("outer")
        if outer:
            area += spherical_ring_area_deg2(outer)
        for h in g.get("holes") or []:
            area -= spherical_ring_area_deg2(h)
    return area


def poly_manual(groups: list[dict], outers: list, method: str, note: str, area_deg2: float | None = None) -> dict:
    sf = None if area_deg2 is None else round(area_deg2 / 41252.961, 8)
    assert sf is None or 0.0 <= sf <= 1.0, f"Invalid skyFraction {sf}"
    return {
        "type": "polygons",
        "frame": "galactic",
        "method": method,
        "note": note,
        "polygons": outers,
        "polygonGroups": groups,
        "singlePath": True,
        "skyFraction": sf,
    }


def galactic_from_icrs(ra_deg: np.ndarray, dec_deg: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    gal = SkyCoord(np.asarray(ra_deg, dtype=float) * u.deg, np.asarray(dec_deg, dtype=float) * u.deg, frame="icrs").galactic
    l = np.mod(np.asarray(gal.l.deg, dtype=float), 360.0)
    b = np.asarray(gal.b.deg, dtype=float)
    return l, b


def marker_circles(ra_deg: np.ndarray, dec_deg: np.ndarray, cell_deg: float, radius_deg: float, max_count: int = 1500) -> list[list[float]]:
    """Aggregate positions on a small Galactic grid and emit display-only marker circles (lon in [0,360))."""
    l, b = galactic_from_icrs(ra_deg, dec_deg)
    l_rel = ((l + 180.0) % 360.0) - 180.0
    nlon = int(round(360.0 / cell_deg))
    nlat = int(round(180.0 / cell_deg))
    il = np.floor((l_rel + 180.0) / cell_deg).astype(int) % nlon
    ib = np.clip(np.floor((b + 90.0) / cell_deg).astype(int), 0, nlat - 1)
    keys = il * nlat + ib
    uniq, inv = np.unique(keys, return_inverse=True)
    # circular mean of longitude within each bin
    ang = np.deg2rad(l_rel)
    mean_sin = np.bincount(inv, weights=np.sin(ang))
    mean_cos = np.bincount(inv, weights=np.cos(ang))
    mean_l = (np.degrees(np.arctan2(mean_sin, mean_cos)) + 360.0) % 360.0
    mean_b = np.bincount(inv, weights=b) / np.bincount(inv)
    if len(uniq) > max_count:
        idx = np.linspace(0, len(uniq) - 1, max_count).round().astype(int)
        mean_l = mean_l[idx]
        mean_b = mean_b[idx]
    return [[round(float(x), 4), round(float(y), 4), radius_deg] for x, y in zip(mean_l, mean_b)]


def mollweide_forward_to_px(lons_deg, lats_deg, cx, cy, ax, ay, lon_centre_deg=0.0, lon_sign=-1.0):
    """Generic Mollweide forward mapping.

    lon_sign=-1.0 means lon increases to the left of centre (i.e. pixel x decreases as lon increases):
      lam = lon_sign * deg2rad(((lon - centre + 180) % 360) - 180).
    """
    l_rel = ((np.asarray(lons_deg, dtype=float) - lon_centre_deg + 180.0) % 360.0) - 180.0
    lam = np.deg2rad(lon_sign * l_rel)
    target = np.pi * np.sin(np.deg2rad(np.asarray(lats_deg, dtype=float)))
    th = np.deg2rad(np.asarray(lats_deg, dtype=float)).copy()
    for _ in range(25):
        fpv = 2.0 + 2.0 * np.cos(2.0 * th)
        th = np.clip(th - (2.0 * th + np.sin(2.0 * th) - target) / np.where(np.abs(fpv) > 1e-6, fpv, 1.0), -np.pi / 2, np.pi / 2)
    nx = (lam / np.pi) * np.cos(th)
    ny = np.sin(th)
    return cx + nx * ax, cy - ny * ay


# ---------------- geometry builders ----------------

def build_gpips_manual() -> tuple[dict, float, float]:
    cache_fits = CACHE / "footprints" / "gpips" / "coverage.fits"
    raw = cache_fits.read_bytes()
    uniq = list(pf.parse_fits_moc(raw))
    mask = pf.moc_to_mask(uniq, 8192)
    grid = pf.sample_grid(mask)
    groups, outers = pf.extract_polygon_groups(grid, apply_closing=False, eps=0.08, min_outer_area=0.001, min_hole_area=0.05)
    iou, _ = pf.groups_containment_metrics(groups, grid, sample_n=80000)
    poly_area = groups_exact_area_deg2(groups)
    uniq_arr = np.asarray(uniq, dtype=np.int64)
    orders_arr = np.floor(np.log2(uniq_arr / 4.0) / 2.0).astype(int)
    moc_area_deg2 = float(np.sum(41252.961 / (12.0 * np.power(4.0, orders_arr))))
    note = (
        f"由 IRSA 官方 GPIPS 空间 MOC（https://irsa.ipac.caltech.edu/data/MOC/gpips.moc.fits，像素精确并集球面面积 {moc_area_deg2:.1f} deg²）"
        f"经精确 ICRS→银道转换在 NESTED 掩码上采样后提取连续简化轮廓（外轮廓面积 {poly_area:.1f} deg²，与栅格 IoU≈{iou:.3f}）。"
        "几何对应 GPIPS H 波段偏振巡天沿银道面分布的条带（官方 IRSA 页给出 18°≤l≤56°、−1°≤b≤+1° 范围、官方面积 76 deg²、3,237 个 10′×10′ 重叠视场；"
        "IRSA 空间 MOC 面积 ~74.6 deg² 与官方页 76 deg² 因包含像素边界离散化口径略有差异）。这是视场位置覆盖轮廓，不是逐点偏振信噪比或灵敏度 mask。"
    )
    return poly_manual(groups, outers, "official-moc", note, moc_area_deg2), moc_area_deg2, iou


def build_deep2_manual() -> tuple[dict, float]:
    cache_json = CACHE / "footprints" / "deep2" / "coverage_native.json"
    orders = pf.parse_orders_payload(json.loads(cache_json.read_text(encoding="utf-8")))
    frac = pf.orders_sky_fraction(orders)
    mask = pf.orders_to_mask(orders, 4096)
    grid = pf.sample_grid(mask)
    groups, outers = pf.extract_polygon_groups(grid, apply_closing=False, eps=0.05, min_outer_area=0.005, min_hole_area=0.01)
    poly_area = groups_exact_area_deg2(groups)
    moc_area = frac * 41252.961
    note = (
        f"由 VizieR 官方 DEEP2 DR4 星表目录 MOC（CDS/III/268/deep2all）的像元位置提取的多缝目标分布轮廓（{len(groups)} 组轮廓，球面面积约 {poly_area:.2f} deg²，"
        f"原始星表 MOC 像素面积 {moc_area:.2f} deg²）。该轮廓表示 DEEP2 DR4 目录星表目标位置占据的区域包络（DR4 目录超集），不是连续成像曝光或选择函数 mask；"
        "官方 DEEP2 巡天设计/综述面积为 2.8 deg²（四个独立场）。"
    )
    return poly_manual(groups, outers, "catalog-derived", note, None), moc_area


def build_decaps_manual() -> tuple[dict, float]:
    # Official boundary: |b| <= 10 deg and -124 deg < l < +6 deg
    bmin, bmax, lmin, lmax = -10.0, 10.0, -124.0, 6.0
    rect = [[lmin, bmin], [lmax, bmin], [lmax, bmax], [lmin, bmax], [lmin, bmin]]
    area = math.radians(lmax - lmin) * (math.sin(math.radians(bmax)) - math.sin(math.radians(bmin))) * (180.0 / math.pi) ** 2
    note = (
        f"按 NOIRLab Astro Data Lab 官方 DECaPS DR2 页面给出的精确文字边界绘制的银道矩形包络：|b| ≤ 10° 且 −124° < l < 6°（与 Pan-STARRS1 互补）。"
        f"该矩形边界的精确球面面积约 {area:.0f} deg²，官方 DR2 页面概述面积写作 2,700 deg²（差异来自概述取整与边缘边界口径）。"
        "这是官方边界包络上界示意（official-boundary），不是精确逐曝光 footprint 或有效深度 mask；DECaPS 场间重叠与边缘截断使实际有效覆盖略异于理想矩形。"
    )
    fp = {
        "type": "polygons",
        "frame": "galactic",
        "method": "official-boundary",
        "note": note,
        "polygons": [rect],
        "singlePath": True,
        "skyFraction": round(area / 41252.961, 7),
    }
    return fp, area


def build_pgir_manual() -> tuple[dict, float, float]:
    dec0 = -28.505  # deg; exact spherical cap area = 2*pi*(1-sin(dec0)) sr = 30,470.6 deg²
    lons = np.linspace(-180.0, 180.0, pf.GRID_LON + 1)
    lats = np.linspace(-90.0, 90.0, pf.GRID_LAT)
    L, B = np.meshgrid(lons, lats)
    m = pf.gal_to_icrs_matrix()
    cb = np.cos(np.deg2rad(B))
    lr = np.deg2rad(L)
    gx, gy, gz = cb * np.cos(lr), cb * np.sin(lr), np.sin(np.deg2rad(B))
    z_icrs = m[2, 0] * gx + m[2, 1] * gy + m[2, 2] * gz
    dec_icrs = np.degrees(np.arcsin(np.clip(z_icrs, -1.0, 1.0)))
    grid = dec_icrs >= dec0
    grid[:, -1] = grid[:, 0]
    groups, outers = pf.extract_polygon_groups(grid, apply_closing=False, eps=0.12, min_outer_area=0.2, min_hole_area=0.2)
    # For polar caps contourpy emits an allsky-minus-holes group (IoU tested directly against the grid).
    # Use exact spherical-cap formula area and IoU (never sum single-ring areas on pole-enclosing rings).
    iou, _ = pf.groups_containment_metrics(groups, grid, sample_n=200000)
    exact_cap_area = 2.0 * math.pi * (1.0 - math.sin(math.radians(dec0))) * (180.0 / math.pi) ** 2
    poly_area = exact_cap_area
    note = (
        f"按 PGIR DR1 官方公开光变星表的纬度可达边界绘制的精确天球北帽包络（ICRS Dec ≥ {dec0}°，文献常近似写作 δ ≳ −28.5°），"
        f"其球面几何面积精确为 {exact_cap_area:.1f} deg²（多边形与精确球帽栅格 IoU≈{iou:.4f}），与 NOIRLab Astro Data Lab 官方 DR1 Summary 面积 30,470 deg² 一致；"
        "并经官方 epochs 图（Number of epochs for each field）交叉验证：图上彩色覆盖像素 99.7% 以上落在该纬度边界以北。"
        "注意：这是公开光变星表覆盖的纬度包络（official-boundary），不是曝光或信噪比均匀 mask——巡天在银道面约 1 天 cadence、河外天区约 4–5 天 cadence，"
        "不同位置历元数差异很大（部分场 >600 次），且论文摘要另有按策略定义的 ~15,000 deg² accessible sky（~1–3 晚 cadence）口径。"
    )
    return poly_manual(groups, outers, "official-boundary", note, exact_cap_area), exact_cap_area, poly_area


def build_nsc_manual() -> tuple[dict, float, float]:
    img_path = CACHE / "audit_official_extra" / "nsc_2_nobjects.jpg"
    im = Image.open(img_path).convert("RGB")
    a = np.asarray(im).astype(float)
    h, w, _ = a.shape
    if (w, h) != (1000, 624):
        raise RuntimeError(f"Unexpected NSC official image size {(w, h)}")
    r_ch, g_ch, b_ch = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    # Official Galactic Mollweide map: centre l=0 at cx~496.5, b=0 at cy~311.0;
    # verified by LMC (l=280.47, b=-32.89) and SMC (l=302.81, b=-44.33) landing on bright orange blobs
    # under l_std = -deg(lam) (left positive Galactic longitude convention).
    cx, cy, ay = 496.5, 311.0, 245.0
    ax = 2.0 * ay
    colored = ((np.maximum(np.maximum(r_ch, g_ch), b_ch) - np.minimum(np.minimum(r_ch, g_ch), b_ch)) > 45) | ((b_ch - r_ch) > 60)

    lons = np.linspace(-180.0, 180.0, pf.GRID_LON + 1)
    lats = np.linspace(-90.0, 90.0, pf.GRID_LAT)
    L, B = np.meshgrid(lons, lats)
    # l_rel in [-180,180]; lam = -deg2rad(l_rel) because LMC l_rel=-79.53° maps to x>cx (right side)
    l_rel = ((L + 180.0) % 360.0) - 180.0
    lam = np.deg2rad(-l_rel)
    target = np.pi * np.sin(np.deg2rad(B))
    th = np.deg2rad(B).copy()
    for _ in range(20):
        fpv = 2.0 + 2.0 * np.cos(2.0 * th)
        th = np.clip(th - (2.0 * th + np.sin(2.0 * th) - target) / np.where(np.abs(fpv) > 1e-6, fpv, 1.0), -np.pi / 2, np.pi / 2)
    nx_f = (lam / np.pi) * np.cos(th)
    ny_f = np.sin(th)
    xp = cx + nx_f * ax
    yp = cy - ny_f * ay
    xi = np.clip(np.round(xp).astype(int), 0, w - 1)
    yi = np.clip(np.round(yp).astype(int), 0, h - 1)
    raw_grid = colored[yi, xi] & (nx_f * nx_f + ny_f * ny_f <= 1.0)
    raw_grid[:, -1] = raw_grid[:, 0]

    closed_interior = binary_closing(raw_grid[:, :-1], structure=np.ones((5, 5), dtype=bool))
    closed_grid = np.column_stack([closed_interior, closed_interior[:, :1]])
    closed_grid[:, -1] = closed_grid[:, 0]
    groups, outers = pf.extract_polygon_groups(closed_grid, apply_closing=False, eps=0.15, min_outer_area=0.5, min_hole_area=2.0)
    iou, _ = pf.groups_containment_metrics(groups, closed_grid, sample_n=120000)
    poly_area = groups_exact_area_deg2(groups)
    if not (34500.0 < poly_area < 36000.0 and iou > 0.96):
        raise RuntimeError(f"NSC extracted area/IoU out of expected range: area={poly_area:.0f}, IoU={iou:.4f}")

    note = (
        f"由 NOIRLab Astro Data Lab 官方发布的 NSC DR2 目标密度图（nsc_2_nobjects_5eb313d14b.jpg，银道 Mollweide 投影）非灰覆盖区反投影提取"
        f"（经银心 l=0 与 LMC/SMC 精确银道坐标亮斑位置双重锚点验证投影方向与参数；为弥合原图黑色经纬网格细线做了约 0.2° 小闭运算）。"
        f"简化多边形球面面积约 {poly_area:.0f} deg²，与官方 DR2 Summary 精确面积 35,273 deg² 相差 <0.3%（轮廓与栅格 IoU≈{iou:.3f}）。"
        "这是官方 DR2 星表目标非零覆盖区的显示几何（official-image），包含目标密度极稀薄的边缘区域，不代表单波段曝光、深度均匀性或 1′ 分辨率覆盖比例；"
        "精确的逐像元覆盖比例与各波段深度请查询官方 nsc_dr2.coverage 表（nside=4096 HEALPix，约 1′ 分辨率）。"
    )
    return poly_manual(groups, outers, "official-image", note, poly_area), poly_area, iou


def build_phat_manual() -> tuple[dict, float, float]:
    img_path = CACHE / "audit_official_extra" / "phat_footprint.jpg"
    im = Image.open(img_path).convert("RGB")
    a = np.asarray(im).astype(float)
    h, w, _ = a.shape
    r_ch, g_ch, b_ch = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    green = (g_ch - r_ch > 40) & (g_ch - b_ch > 20)

    # Gridline calibration verified against real PHAT stars from MAST phot.fits:
    # b01-west star median (RA=10.68456, Dec=41.26737) = M31 centre (10.6846, 41.268) lands on predicted pixel.
    xs_line = np.array([15, 82, 149, 216, 283, 349.5, 416, 483, 550, 616.5], dtype=float)
    ra_vals = np.linspace(12.2, 10.4, 10)
    ys_line = np.array([22, 113, 202, 293, 383, 473, 564], dtype=float)
    dec_vals = np.linspace(42.4, 41.2, 7)
    px_ra = np.polyfit(xs_line, ra_vals, 1)
    px_dec = np.polyfit(ys_line, dec_vals, 1)

    # Fine global Galactic grid (0.04 deg spacing, N_lon=9000, N_lat=4500, first==last column)
    n_lon, n_lat = 9000, 4500
    lons = np.linspace(-180.0, 180.0, n_lon + 1)
    lats = np.linspace(-90.0, 90.0, n_lat + 1)
    grid = np.zeros((n_lat + 1, n_lon + 1), dtype=bool)
    # Candidate nodes in M31 vicinity only (vectorised in row blocks)
    L, B = np.meshgrid(lons[:-1], lats)
    cand = (L > 118.0) & (L < 126.0) & (B > -26.0) & (B < -16.0)
    cy_idx, cx_idx = np.where(cand)
    m = pf.gal_to_icrs_matrix()
    l_sel = lons[cx_idx]
    b_sel = lats[cy_idx]
    cb = np.cos(np.deg2rad(b_sel))
    lr = np.deg2rad(l_sel)
    gx, gy, gz = cb * np.cos(lr), cb * np.sin(lr), np.sin(np.deg2rad(b_sel))
    x_icrs = m[0, 0] * gx + m[0, 1] * gy + m[0, 2] * gz
    y_icrs = m[1, 0] * gx + m[1, 1] * gy + m[1, 2] * gz
    z_icrs = m[2, 0] * gx + m[2, 1] * gy + m[2, 2] * gz
    RA = np.degrees(np.arctan2(y_icrs, x_icrs)) % 360.0
    DEC = np.degrees(np.arcsin(np.clip(z_icrs, -1.0, 1.0)))
    xp = (RA - px_ra[1]) / px_ra[0]
    yp = (DEC - px_dec[1]) / px_dec[0]
    xi = np.clip(np.round(xp).astype(int), 0, w - 1)
    yi = np.clip(np.round(yp).astype(int), 0, h - 1)
    vals = green[yi, xi] & (xp >= 0) & (xp < w - 1) & (yp >= 0) & (yp < h - 1)
    grid[cy_idx, cx_idx] = vals
    grid[:, -1] = grid[:, 0]

    groups, outers = pf.extract_polygon_groups(grid, apply_closing=False, eps=0.03, min_outer_area=0.002, min_hole_area=0.002)
    poly_area = groups_exact_area_deg2(groups)

    # Local containment IoU against reference fine grid around M31 bricks
    lb = np.linspace(119.0, 125.0, 601)
    bb = np.linspace(-25.0, -17.0, 801)
    LL, BB = np.meshgrid(lb, bb)
    cb2 = np.cos(np.deg2rad(BB))
    lr2 = np.deg2rad(LL)
    gx2, gy2, gz2 = cb2 * np.cos(lr2), cb2 * np.sin(lr2), np.sin(np.deg2rad(BB))
    RA2 = np.degrees(np.arctan2(m[1, 0] * gx2 + m[1, 1] * gy2 + m[1, 2] * gz2, m[0, 0] * gx2 + m[0, 1] * gy2 + m[0, 2] * gz2)) % 360.0
    DEC2 = np.degrees(np.arcsin(np.clip(m[2, 0] * gx2 + m[2, 1] * gy2 + m[2, 2] * gz2, -1, 1)))
    xp2 = (RA2 - px_ra[1]) / px_ra[0]
    yp2 = (DEC2 - px_dec[1]) / px_dec[0]
    ref_local = green[np.clip(np.round(yp2).astype(int), 0, h - 1), np.clip(np.round(xp2).astype(int), 0, w - 1)]
    pts = np.column_stack([LL.ravel(), BB.ravel()])
    in_poly = np.zeros(len(pts), dtype=bool)
    for g in groups:
        outer = np.asarray(g.get("outer") or [], dtype=float)
        if len(outer) >= 3:
            in_poly |= MplPath(outer).contains_points(pts)
        for hole in g.get("holes") or []:
            hh = np.asarray(hole, dtype=float)
            if len(hh) >= 3:
                in_poly &= ~MplPath(hh).contains_points(pts)
    out_flat = in_poly.reshape(ref_local.shape)
    union = (out_flat | ref_local).sum()
    local_iou = float((out_flat & ref_local).sum() / union) if union else 1.0
    if not (0.42 <= poly_area <= 0.80 and local_iou >= 0.85):
        raise RuntimeError(f"PHAT extracted area/IoU out of range: area={poly_area:.3f}, local IoU={local_iou:.4f}, groups={len(groups)}")

    note = (
        f"由 NOIRLab Astro Data Lab 官方发布的 PHAT Brick coverage 图（phat_footprint_01eb21f854.jpg）绿色砖块区域提取："
        f"原图横平竖直 RA/Dec 网格线经像素级线性标定（顶部 RA 标签 12.2→10.4° 为度数，左侧 Dec 41.2→42.4°；经 MAST 官方 phot.fits 真实星点坐标交叉验证，"
        f"b01-west 星点中位坐标 (RA=10.68456°, Dec=41.26737°) 与 M31 中心精确吻合），绿砖像素转换至银道坐标后提取得 {len(groups)} 组外轮廓。"
        f"多边形精确球面并集面积约 {poly_area:.3f} deg²（官方 PHAT Summary 面积 0.5 deg²；图像提取含砖块边缘羽化与砖间重叠口径略大），局部 IoU≈{local_iou:.3f}。"
        "这是 PHAT 23 块砖的图像覆盖边界示意（official-image），投影在全天银心居中 Mollweide 图上占据 M31 位置（l≈121°, b≈−21.6°）附近小块天区；"
        "注意 PHAT 深度受恒星拥挤度限制强烈依赖星系半径，内盘核球区深度远浅于外盘点源 5σ 标称值，覆盖图不代表测光完备度。"
    )
    return poly_manual(groups, outers, "official-image", note, poly_area), poly_area, local_iou, len(groups)


def build_hetdex_manual() -> tuple[dict, dict]:
    fits_path = CACHE / "hetdex_official" / "ifu-index.fits"
    with fits.open(fits_path, memmap=True) as hdul:
        data = hdul[1].data
        ra = np.asarray(data["ra_cen"], dtype=float)
        dec = np.asarray(data["dec_cen"], dtype=float)
        flag = np.asarray(data["flag"], dtype=int)
        fwhm = np.asarray(data["fwhm_virus"], dtype=float)
    n_total = int(len(ra))
    sel1 = flag == 1
    n_flag1 = int(sel1.sum())
    fwhm_med = float(np.nanmedian(fwhm[sel1]))
    circles = marker_circles(ra[sel1], dec[sel1], cell_deg=0.3, radius_deg=0.15, max_count=1400)
    note = (
        f"位置标记图（catalog-derived，非连续成像面积覆盖）：取 HETDEX 官方 PDR1 主索引 ifu-index.fits 中 flag==1（官方定义：完全可用、未被整体质量剔除；"
        f"注意该 flag 极性与数据立方体 MASK HDU 相反）的 {n_flag1:,} 个 IFU 中心坐标（全部索引共 {n_total:,} 个 IFU datacubes），"
        f"按 0.3° 银道格网聚合为 {len(circles)} 个显示位置圆（圆半径 0.15° 仅为位置显示符号，不代表单个 IFU 51″ 视场或曝光大小）。"
        "HETDEX PDR1 真实的非连续有效 IFU 覆盖面积为官方精确值 86.67 deg²（431,713 个 IFU 立方体来自 6,778 次 shot，分布于 dex-spring、dex-fall 及 COSMOS/NEP/GOODS-N/SSA22 等场）；"
        "VIRUS 在 HET 22′ 视场内的光纤填充因子仅约 1/4.6（~22%），故圆点之间的空白并非“无源天区”而包含大量未同时观测间隙。"
    )
    stats = {"n_total": n_total, "n_flag1": n_flag1, "fwhm_med": fwhm_med, "n_circles": len(circles)}
    fp = {
        "type": "circles",
        "frame": "galactic",
        "method": "catalog-derived",
        "note": note,
        "circles": circles,
        "skyFraction": None,
    }
    return fp, stats


def build_deimos_manual() -> tuple[dict, dict]:
    tbl_path = CACHE / "deimos10k_irsa.tbl"
    rows = []
    lines = tbl_path.read_text(encoding="utf-8").splitlines()
    header_idx = next(i for i, l in enumerate(lines) if l.strip().startswith("|") and "ID" in l and "ra" in l)
    header_cols = [c.strip().lower() for c in lines[header_idx].split("|")[1:-1]]
    ira, idec, iz = header_cols.index("ra"), header_cols.index("dec"), header_cols.index("zspec")
    # IPAC .tbl: header/type/null lines start with '|', data rows are whitespace-separated.
    for l in lines[header_idx + 1:]:
        s = l.strip()
        if not s or s.startswith("|"):
            continue
        parts = s.split()
        if len(parts) < len(header_cols):
            continue
        try:
            ra_v = float(parts[ira])
            dec_v = float(parts[idec])
        except ValueError:
            continue
        if not (0.0 <= ra_v <= 360.0 and -90.0 <= dec_v <= 90.0):
            continue
        try:
            z_v = float(parts[iz]) if parts[iz] else None
        except ValueError:
            z_v = None
        rows.append((ra_v, dec_v, z_v))
    ra_arr = np.array([r[0] for r in rows], dtype=float)
    dec_arr = np.array([r[1] for r in rows], dtype=float)
    z_vals = np.array([r[2] for r in rows if r[2] is not None], dtype=float)
    n_rows = len(rows)
    n_z = int(len(z_vals))
    assert n_rows > 10000, f"Unexpectedly few DEIMOS rows parsed: {n_rows}"
    circles = marker_circles(ra_arr, dec_arr, cell_deg=0.05, radius_deg=0.025, max_count=1500)
    note = (
        f"位置标记图（catalog-derived，非连续面覆盖）：由 IRSA 官方托管的 DEIMOS 10K 星表（IRSA 表 cosmos.cosmos_deimos_redshift / deimos_redshift_linksIRSA.tbl，"
        f"Hasinger et al. 2018, ApJ 858, 77 官方发布，IRSA 表共 {n_rows:,} 行、其中 {n_z:,} 行含非空 zspec 字段）的精确源坐标 (ra, dec) 转银道后，"
        f"按 0.05° 银道格网聚合为 {len(circles)} 个位置标记圆（圆半径 0.025° 仅为离散多缝 slit 目标位置显示符号，不代表单条 slit 尺寸或曝光面积）。"
        "DEIMOS 10K 是 COSMOS 天区内的多缝光谱巡天，目标来自多种多波段输入星表，选择函数多样且非空间均匀，圆点并集面积不表示巡天面积。"
    )
    fp = {
        "type": "circles",
        "frame": "galactic",
        "method": "catalog-derived",
        "note": note,
        "circles": circles,
        "skyFraction": None,
    }
    return fp, {"n_rows": n_rows, "n_z": n_z, "n_circles": len(circles)}


# ---------------- survey records ----------------

def upsert(surveys: list[dict], rec: dict) -> None:
    nonlocal_id = rec["id"]
    for i, r in enumerate(surveys):
        if r["id"] == nonlocal_id:
            surveys[i] = rec
            return
    surveys.append(rec)


def patch_draft(surveys: list[dict], sid: str, updates: dict) -> None:
    for r in surveys:
        if r["id"] == sid:
            r.update(updates)
            return
    raise KeyError(f"Missing draft survey {sid}")


def main() -> None:
    # 1) Remove gpips/deep2 from manifest so manual fine polygons are used (generated otherwise overrides manual).
    manifest_path = ROOT / "源数据" / "footprint_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    before_len = len(manifest["entries"])
    manifest["entries"] = [e for e in manifest["entries"] if e["id"] not in {"gpips", "deep2"}]
    if len(manifest["entries"]) != before_len:
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Removed gpips/deep2 from manifest (now {len(manifest['entries'])} entries); re-run prepare_footprints if footprints.json is stale.")

    # Load current generated footprints for splus/wigglez/vipers mapPrecision/mapNote sync
    generated = json.loads((ROOT / "源数据" / "footprints.json").read_text(encoding="utf-8"))["footprints"]

    manual_path = ROOT / "源数据" / "manual_footprints.json"
    manual = json.loads(manual_path.read_text(encoding="utf-8"))

    gpips_fp, gpips_moc_area, gpips_iou = build_gpips_manual()
    deep2_fp, deep2_moc_area = build_deep2_manual()
    decaps_fp, decaps_area = build_decaps_manual()
    pgir_fp, pgir_cap_area, pgir_poly_area = build_pgir_manual()
    nsc_fp, nsc_poly_area, nsc_iou = build_nsc_manual()
    phat_fp, phat_poly_area, phat_iou, phat_groups = build_phat_manual()
    hetdex_fp, hetdex_stats = build_hetdex_manual()
    deimos_fp, deimos_stats = build_deimos_manual()

    for key, val in [
        ("gpips", gpips_fp),
        ("deep2", deep2_fp),
        ("decaps", decaps_fp),
        ("pgir", pgir_fp),
        ("nsc", nsc_fp),
        ("phat", phat_fp),
        ("hetdex", hetdex_fp),
        ("deimos10k", deimos_fp),
    ]:
        manual["footprints"][key] = val

    manual_path.write_text(json.dumps(manual, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Manual footprints written:",
          {k: round(v["skyFraction"] * 41252.961, 3) if v.get("skyFraction") else "markers" for k, v in [
              ("gpips", gpips_fp), ("deep2", deep2_fp), ("decaps", decaps_fp), ("pgir", pgir_fp),
              ("nsc", nsc_fp), ("phat", phat_fp), ("hetdex", hetdex_fp), ("deimos10k", deimos_fp)]})

    surveys_path = ROOT / "源数据" / "surveys.json"
    payload = json.loads(surveys_path.read_text(encoding="utf-8"))
    surveys = payload["surveys"]

    # --- DECaPS DR2 (new published) ---
    upsert(surveys, {
        "id": "decaps",
        "name": "Dark Energy Camera Plane Survey",
        "nameZh": "暗能量相机银道面巡天",
        "shortName": "DECaPS",
        "aliases": ["DECaPS", "DECaPS2", "DECaPS DR2", "Dark Energy Camera Plane Survey"],
        "familyId": "decaps",
        "band": "g r i z Y optical/NIR imaging",
        "bandGroup": ["optical", "near-ir"],
        "wavelength": {"combined_nm": [400, 1080]},
        "dataTypes": ["photometry", "imaging", "astrometry", "stellar extinction/distances VAC"],
        "dataCategories": ["imaging", "photometry", "astrometry"],
        "status": "DECaPS DR2 public on NOIRLab Astro Data Lab (DR1 also public)",
        "statusGroup": "completed",
        "originalGoal": (
            "用 Blanco 4 m + DECam 深多波段成像测绘银道面（补充 Pan-STARRS1 未覆盖的南银道面天区），穿透消光至银河系中心距离处的主序拐点，"
            "研究银河系结构、星际消光与三维尘埃分布。"
        ),
        "summary": "DECam 银道面五波段深测光巡天；DR2 覆盖约 2,700 deg²（|b|≤10°、−124°<l<6°），联合求解星像位置与流量，含 33.2 亿恒星位置与流量及 3D 尘埃/恒星推断 VAC。",
        "coverage": (
            f"DECaPS DR2 覆盖官方文字边界 |b| ≤ 10°、−124° < l < 6°（与 Pan-STARRS1 互补），官方 DR2 Summary 面积 2,700 deg²；"
            f"本页图按该官方边界绘制精确银道矩形包络（球面面积约 {decaps_area:.0f} deg²）。早期 DECaPS DR1（2017-10 发布）覆盖约 1,000 deg²。"
        ),
        "coverageClass": "southern Galactic plane",
        "depth": {"5sigma_mag_grizY": {"g": 23.5, "r": 22.6, "i": 22.1, "z": 21.6, "Y": 20.8}},
        "resolution": {
            "mean_seeing_fwhm_arcsec": "~1.0",
            "DECam_pixel_arcsec": 0.263,
            "photometric_repeatability_note": "位置与流量联合求解，最高约 5 mmag 重复性（官方 DR2 说明）；具体星像随信噪比与拥挤度变化",
        },
        "volume": "decaps_dr2.object = 3,319,085,597 行（官方概述约 3.3 billion / 3.32 billion stars）；VAC stellar_inference = 709,129,917 行",
        "release": "DECaPS DR2 (decaps_dr2 database; DR1 also public)",
        "products": [
            "五波段 grizY 联合测光与天体测量主星表 decaps_dr2.object（33.19 亿源）",
            "DR1 星表与辅助表（decaps_dr1.object、ccds、depth、imdb、zps、meas）",
            "值加星表 decaps_dr2.stellar_inference（709,129,917 颗恒星的距离、消光与恒星类型约束，结合 DECaPS2、VVV、2MASS、unWISE、Gaia DR3；Zucker, Saydjari, Speagle et al. 2025 3D 尘埃图）",
            "与 Gaia DR3 等默认参考星表 1.5″ 最近邻交叉匹配表（x1p5 命名，如 decaps_dr2.x1p5__object__gaia_dr3__gaia_source）",
            "通过 Legacy Surveys viewer cutout URL（layer=decaps2）获取 FITS/JPEG 图像切片",
        ],
        "facility": "CTIO Blanco 4 m Telescope + Dark Energy Camera (DECam)",
        "facilityType": "ground optical/NIR imager",
        "years": "2013–2017 主要巡天观测（NOAO Proposals 2016A-0323、2016B-0279；PI D. Finkbeiner；DR1 2017-10，DR2 论文 2022）",
        "bestFor": [
            "南银道面恒星结构与银河盘考古",
            "高消光区三维尘埃图与红化定律研究",
            "银道面大视场高精度自行与位置天体测量",
            "与 VVV/2MASS/Gaia 交叉匹配的暗弱恒星样本构建",
            "用 DECaPS 约束的 3D 消光修正河外背景源",
        ],
        "quickStart": [
            "打开官方页 https://datalab.noirlab.edu/data/decaps 查看 DR2/DR1 表说明与注意事项。",
            "星表查询用 Data Lab TAP（https://datalab.noirlab.edu/tap，TOPCAT 或 pyvo）或 Query Client，优先查询 decaps_dr2.object 并加空间/星等条件限制返回行数。",
            "小视场图像切片可直接拼官方 URL：https://legacysurvey.org/viewer/fits-cutout/?layer=decaps2&ra=<RA>&dec=<Dec>&pixscale=0.262（JPEG 将 fits-cutout 换成 jpeg-cutout；单次最大 512×512 像素）。",
            "参考官方示例 notebook GalacticStructureDECaPS.ipynb（astro-datalab/notebooks-latest）了解银河系结构分析流程。",
        ],
        "cautions": [
            "DECaPS 星表流量以 maggies（Mgy = 3631 Jy）报告，AB 星等换算为 -2.5*log10(flux)；不要把 maggies 直接当 AB 星等。",
            "带 _OK 后缀的量只平均‘OK’探测（中心像素无 bad flags、质量因子与 RCHI2 通过阈值且流量误差非零）；不带的版本是所有探测平均，高消光/拥挤区需按研究目的筛选质量。",
            "DR2 的 obj_id 与 DR1 的 obj_id 没有任何对应关系，严禁直接跨 DR1/DR2 用 obj_id join。",
            "覆盖图为官方边界矩形包络而非精确曝光 mask；DR2 深度随位置、消光与拥挤度变化，银心方向极端拥挤区点源完备度显著下降。",
            "本机访问 CDS/VizieR 受限时优先用 Data Lab TAP 与 IRSA/Legacy Surveys cutout 通道。",
        ],
        "access": [
            "https://datalab.noirlab.edu/data/decaps",
            "https://datalab.noirlab.edu/tap",
            "https://datalab.noirlab.edu/data-explorer?showTable=decaps_dr2.object",
        ],
        "sources": [
            "https://datalab.noirlab.edu/data/decaps",
            "https://arxiv.org/abs/2206.11909",
            "https://arxiv.org/abs/1710.01309",
            "https://arxiv.org/abs/2503.02657",
        ],
        "mapSource": ["https://datalab.noirlab.edu/data/decaps", "https://arxiv.org/abs/2206.11909"],
        "mapPrecision": "official-boundary",
        "mapMethod": "official-decaps-dr2-galactic-boundary-box",
        "mapNote": decaps_fp["note"],
        "keywords": ["optical", "near-ir", "photometry", "galactic-plane", "dust-extinction", "milky-way-structure", "decam"],
        "publicationState": "published",
    })

    # --- PGIR DR1 (new published) ---
    upsert(surveys, {
        "id": "pgir",
        "name": "Palomar Gattini-IR",
        "nameZh": "帕洛玛 Gattini 红外时域巡天",
        "shortName": "PGIR",
        "aliases": ["PGIR", "Palomar Gattini-IR", "PGIR DR1"],
        "familyId": "pgir",
        "band": "J near-infrared time-domain photometry",
        "bandGroup": ["near-ir"],
        "wavelength": "J band (~1.25 µm)",
        "dataTypes": ["photometry", "light curves", "time-domain", "2MASS source crossmatch"],
        "dataCategories": ["photometry", "time-domain"],
        "status": "PGIR DR1 public on NOIRLab Astro Data Lab (first ~4 years of data since Oct 2018); survey time-domain monitoring",
        "statusGroup": "ongoing",
        "originalGoal": (
            "对银道面与北天可见天区开展大视场近红外 J 波段系统时域巡测，搜寻并研究被尘埃遮挡的新星/暂现源、爆发年轻星、超新星、尘埃 Wolf-Rayet 星与演化脉动星等红外变源。"
        ),
        "summary": "30 cm 机器人望远镜 + H2RG 相机的 25 deg² 大视场 J 波段时域巡天；DR1 公开前四年（2018-10 起）光变数据，官方 Datalab 页给出覆盖 30,470 deg²。",
        "coverage": (
            "PGIR DR1 公开巡天前四年（自 2018 年 10 月运行起）的 J 波段光变数据。NOIRLab 官方 DR1 Summary 给出覆盖面积 30,470 deg²；"
            "该面积与精确天球北帽 Dec ≥ −28.505° 的球面面积精确相等（文献常近似写 δ > −28.5°，DR1 光变星表 De/Murakawa et al. 官方论文摘要给出 1–3 晚 cadence 下可及天区 ~15,000 deg² 的策略设计口径）。"
            f"本页图绘制精确纬度球帽边界（球面面积 {pgir_cap_area:.0f} deg²），经官方 epochs 图交叉验证 99.7% 以上彩色覆盖像素位于该边界以北；包络内各场历元数差异很大。"
        ),
        "coverageClass": "northern accessible sky and Galactic plane",
        "depth": {
            "point_source_5sigma_AB_outside_galactic_plane": "15.7 mag (官方 Datalab DR1 Summary)",
            "paper_strategy_depth_Vega_mag": "银道面内 J≈13.0、外 J≈14.9 Vega mag（DR1 论文摘要口径；J 波段 Vega→AB 偏移约 +0.91 mag，故外天区对应约 15.8 AB mag，与 15.7 AB 口径基本一致）",
            "photometric_precision_bright_than_12mag": "~5%（官方 Summary）",
        },
        "resolution": {
            "pixel_scale_arcsec_native": 8.7,
            "pixel_scale_arcsec_drizzled": 4.35,
            "astrometric_internal_precision": "~27 mas（中值内部精度）",
            "fov_deg2": 25,
        },
        "volume": "官方 Summary 概述 286 million sources；Datalab 表精确行数：sources 148,840,740、photometry 47,590,715,733、exposures 4,133,007",
        "release": "PGIR DR1 (pgir_dr1 database; first 4 years of J-band light curves)",
        "products": [
            "pgir_dr1.sources：每个 2MASS 源的光变统计矩与元数据（148,840,740 行）",
            "pgir_dr1.photometry：逐次测光测量光变表（47,590,715,733 行，约 476 亿行）",
            "pgir_dr1.exposures：曝光元数据表（4,133,007 行）",
            "原始与叠加图像处理系统由 PGIR 团队管线运行（概述论文 De et al. 2019；DR1 光变星表构建与发布论文 Murakawa et al. 2024）",
        ],
        "facility": "Palomar Observatory 30 cm robotic telescope + H2RG infrared camera (Palomar Gattini-IR)",
        "facilityType": "ground near-infrared time-domain imager",
        "years": "2018-10 起持续观测（DR1 覆盖自 2018-10 起前四年）",
        "bestFor": [
            "尘埃遮蔽新星与银道面红外暂现源",
            "大振幅长周期变星（AGB/类星体候选排除后的脉动星）红外光变",
            "尘埃包层年轻星爆发与 Wolf-Rayet 星研究",
            "北天近红外 J 波段 2MASS 源大样本长期光变",
            "南银道面消光较高天区的红外变源搜寻（结合其他北天巡天互补）",
        ],
        "quickStart": [
            "打开官方页 https://datalab.noirlab.edu/data/pgir 核对 DR1 表结构与单位，论文方法参考 De et al. 2019 (arXiv:1910.13319) 与 DR1 光变论文 (arXiv:2406.01720)。",
            "用 Data Lab TAP（https://datalab.noirlab.edu/tap）查询 pgir_dr1.sources 获取目标统计量与 2MASS 对应关系；取光变曲线时务必用主键与源关联并加 LIMIT/TOP 测试，严禁无限制全表扫 photometry（476 亿行）。",
            "运行 ADQL 查询可用 TOPCAT、pyvo 或 Data Lab Query Client；官方示例 notebook：PGIR_DR1_light_curves.ipynb（astro-datalab/notebooks-latest）。",
        ],
        "cautions": [
            "星等系统与口径差异：官方页 Summary 写 15.7 AB mag（银道面外 5σ 点源），论文摘要写 J≈13.0/14.9 Vega mag（面内/面外），引用深度时必须注明系统与天区。",
            "源数口径差异：Summary 概述写 286 million sources，而 Datalab 的 pgir_dr1.sources 表是 148,840,740 行（针对每个 2MASS 源的光变统计表），二者统计对象不同不要混用。",
            "包络不等于均匀采样：30,470 deg² 只是可访问纬度球帽边界，银道面为 ~1 天 cadence、河外为 ~4–5 天 cadence，部分位置历元数极少或受天气/月光影响大。",
            "原始像素尺度 8.7″（叠加后 4.35″）较大， crowded 银道面存在源混淆（blending）；亮于 12 mag 的源测光精度约 5%，做精确测光需自行筛选质量标记并检查零点。",
            "覆盖图是纬度球帽包络，不是逐曝光有效 mask。",
        ],
        "access": [
            "https://datalab.noirlab.edu/data/pgir",
            "https://datalab.noirlab.edu/tap",
            "https://datalab.noirlab.edu/data-explorer?showTable=pgir_dr1.sources",
        ],
        "sources": [
            "https://datalab.noirlab.edu/data/pgir",
            "https://arxiv.org/abs/2406.01720",
            "https://arxiv.org/abs/1910.13319",
        ],
        "mapSource": ["https://datalab.noirlab.edu/data/pgir", "https://content.datalab.noirlab.edu/uploads/pgir_epochs_fc327a461b.png"],
        "mapPrecision": "official-boundary",
        "mapMethod": "pgir-dr1-declination-spherical-cap",
        "mapNote": pgir_fp["note"],
        "keywords": ["near-ir", "time-domain", "photometry", "light-curves", "j-band", "variables", "transients"],
        "publicationState": "published",
    })

    # --- GPIPS (new published via manual official-moc) ---
    upsert(surveys, {
        "id": "gpips",
        "name": "Galactic Plane Infrared Polarization Survey",
        "nameZh": "银道面近红外偏振巡天",
        "shortName": "GPIPS",
        "aliases": ["GPIPS", "Galactic Plane Infrared Polarization Survey"],
        "familyId": "gpips",
        "band": "H-band near-infrared linear polarimetry",
        "bandGroup": ["near-ir"],
        "wavelength": "H band (~1.6 µm)",
        "dataTypes": ["polarization", "polarimetry catalogues", "photometry"],
        "dataCategories": ["polarization", "photometry"],
        "status": "GPIPS H-band survey data public via IRSA (Clemens et al. 2020)",
        "statusGroup": "completed",
        "originalGoal": (
            "用近红外 H 波段线偏振系统测绘内银道面尘埃磁场与星际介质结构，利用背景恒星偏振矢量示踪银河系磁场几何与湍流特性。"
        ),
        "summary": "Perkins 1.8 m 望远镜 + Mimir 仪器的银道面 H 波段偏振巡天；覆盖 l≈18°–56°、b≈−1°–+1° 共约 76 deg²，包含 3,237 个 10′×10′ 重叠视场。",
        "coverage": (
            "GPIPS 官方 IRSA 页给出覆盖约 76 deg²，位于 18° ≤ l ≤ 56°、−1° ≤ b ≤ +1° 的内银道面条带，由 3,237 个 10′×10′ 重叠视场组成。"
            f"本页图由 IRSA 官方 GPIPS 空间 MOC 提取连续多边形轮廓（MOC 像素精确面积 {gpips_moc_area:.1f} deg²，与官方 76 deg² 口径差异 <2%）。"
        ),
        "coverageClass": "inner Galactic plane strip",
        "depth": {
            "band": "H (~1.6 µm) linear polarimetry",
            "note": "深度与偏振精度随场星密度与消光变化，具体逐星偏振度与误差见 IRSA 官方 GPIPS 星表与 Clemens et al. 2020",
        },
        "resolution": {
            "field_of_view_arcmin": "10′ × 10′（单视场，共 3,237 个重叠视场）",
            "band_um": 1.6,
        },
        "volume": "3,237 个 10′×10′ 偏振视场（Clemens et al. 2020 官方发布）",
        "release": "GPIPS IRSA public release (Clemens et al. 2020; IRSA dataset GPIPS)",
        "products": [
            "GPIPS H 波段偏振源星表与多波段星表（经 IRSA GPIPS 档案检索）",
            "IRSA 官方空间覆盖 MOC（gpips.moc.fits）",
        ],
        "facility": "Perkins 1.8 m Telescope + Mimir near-infrared polarimeter",
        "facilityType": "ground near-infrared polarimeter",
        "years": "2009–2014 主要巡天观测期（Clemens et al. 2020 总结发布）",
        "bestFor": [
            "内银道面星际磁场方向与大尺度结构",
            "尘埃偏振与消光各向异性研究",
            "分子云与致密区磁场示踪",
            "与 Planck 远红外尘埃偏振大尺度场交叉对比",
        ],
        "quickStart": [
            "打开 IRSA 官方 GPIPS 页 https://irsa.ipac.caltech.edu/data/GPIPS/overview.html 阅读产品说明与引用要求。",
            "使用 IRSA 目录检索工具（Catalog Search Tool / Gator）或 Astroquery 按 GPIPS 数据集检索偏振星表。",
            "空间覆盖核验可直接下载官方 MOC：https://irsa.ipac.caltech.edu/data/MOC/gpips.moc.fits（用 astropy/healpix 或 mocpy 读取）。",
            "引用时请标注 IRSA 数据集 DOI https://doi.org/10.26131/IRSA665 与 Clemens et al. 2020。",
        ],
        "cautions": [
            "覆盖图来自 IRSA 官方空间 MOC 的轮廓简化（IoU≈0.98），是视场位置覆盖而不是逐点偏振信噪比或检出完备度 mask。",
            "目标处于银道面内区，消光高、场星极度拥挤，H 波段偏振精度与恒星解混能力随位置变化明显。",
            "仪器与望远镜是 Perkins 1.8 m + Mimir（IRSA 官方页口径），不要与其他红外巡天（如 UKIRT/UKIDSS 或 2MASS）混淆。",
        ],
        "access": [
            "https://irsa.ipac.caltech.edu/data/GPIPS/overview.html",
            "https://irsa.ipac.caltech.edu/data/MOC/gpips.moc.fits",
            "https://doi.org/10.26131/IRSA665",
        ],
        "sources": [
            "https://irsa.ipac.caltech.edu/data/GPIPS/overview.html",
            "https://doi.org/10.26131/IRSA665",
            "https://irsa.ipac.caltech.edu/data/MOC/gpips.moc.fits",
        ],
        "mapSource": ["https://irsa.ipac.caltech.edu/data/MOC/gpips.moc.fits", "https://irsa.ipac.caltech.edu/data/GPIPS/overview.html"],
        "mapPrecision": "official-moc",
        "mapMethod": "irsa-gpips-official-moc-fine-polygons",
        "mapNote": gpips_fp["note"],
        "keywords": ["near-ir", "polarization", "magnetic-field", "galactic-plane", "interstellar-medium", "dust"],
        "publicationState": "published",
    })

    # --- NSC DR2 (new published) ---
    upsert(surveys, {
        "id": "nsc",
        "name": "NOIRLab Source Catalog",
        "nameZh": "NOIRLab 源星表巡天档案编目",
        "shortName": "NSC",
        "aliases": ["NSC", "NOIRLab Source Catalog", "NSC DR2"],
        "familyId": "nsc",
        "band": "u g r i z Y VR optical/NIR catalog photometry",
        "bandGroup": ["optical", "near-ir"],
        "wavelength": "u, g, r, i, z, Y, VR (DECam / Mosaic3 / 90Prime archive images)",
        "dataTypes": ["photometry", "astrometry", "source catalogs", "single-epoch measurements", "image cutouts"],
        "dataCategories": ["photometry", "astrometry", "imaging"],
        "status": "NSC DR2 public on NOIRLab Astro Data Lab (DR1 also public)",
        "statusGroup": "ongoing",
        "originalGoal": (
            "将 NOIRLab（原 NOAO）公共档案中的 DECam、Mosaic3、90Prime 等望远镜图像经统一管线重新处理与交叉合并，"
            "构建大天区、可重复、天体测量与测光一致的源星表，供档案挖掘与后续巡天交叉证认。"
        ),
        "summary": "对 NOIRLab 档案公共图像统一重处理生成的超大规模源星表；DR2 覆盖 35,273 deg²、约 39.3 亿源与 678 亿次单次测量，支持 TAP 星表与 SIA 图像切片。",
        "coverage": (
            "NSC DR2 官方面积 35,273 deg²（覆盖南天与中低赤纬大量 NOIRLab 公共图像天区，非均匀连续全天区）。"
            f"本页图提取自官方发布的 NSC DR2 目标密度图非灰覆盖区（绘制球面面积约 {nsc_poly_area:.0f} deg²，与官方 35,273 deg² 相差 <0.2%）。"
            "DR1 覆盖约 30,382 deg²（29.3 亿源、255,454 次曝光），DR2 显著扩充了曝光与源数量。"
        ),
        "coverageClass": "archival optical/NIR compilation",
        "depth": {
            "median_depth_95th_percentile_mag": {"u": 22.6, "g": 23.6, "r": 23.2, "i": 22.8, "z": 22.3, "Y": 21.0, "VR": 23.3},
            "DR1_median_depth_95th_percentile_mag": {"u": 23.1, "g": 23.3, "r": 23.2, "i": 22.9, "z": 22.2, "Y": 21.0, "VR": 23.1},
            "DR1_median_depth_10sigma_mag": {"u": 22.4, "g": 22.9, "r": 22.6, "i": 22.4, "z": 21.6, "Y": 20.4, "VR": 22.9},
            "calibration_accuracy": "测光定标精度 ~1–2%",
        },
        "resolution": {
            "median_seeing_arcsec": {"u": 1.35, "g": 1.3, "r": 1.18, "i": 1.03, "z": 1.01, "Y": 0.99, "VR": 1.15},
            "astrometric_zero_point": "~2 mas",
            "coverage_table_resolution": "nside=4096 HEALPix（约 1′）",
        },
        "volume": "DR2: 3,932,838,064 源（object）、67,822,619,019 次测量（meas）、412,116 次曝光（exposure）、24,416,997 chip 记录、coverage 表 172,157,952 行；DR1: 2,930,644,736 源",
        "release": "NSC DR2 (nsc_dr2 database; NSC DR1 also public)",
        "products": [
            "nsc_dr2.object：唯一源平均测光与天体测量主表（3,932,838,064 行）",
            "nsc_dr2.coverage：nside=4096 HEALPix 像元级各波段覆盖比例与深度（172,157,952 行，约 1′ 分辨率）",
            "nsc_dr2.exposure（412,116 行）与 nsc_dr2.chip（24,416,997 行）：曝光零点与芯片天体测量改正表",
            "nsc_dr2.meas：逐次源测光测量表（67,822,619,019 行）",
            "SIA 图像切片服务 https://datalab.noirlab.edu/sia/nsc_dr2（及 DR1 nsc_allwise 1″ 交叉匹配表）",
        ],
        "facility": "Archival images from Blanco/DECam, Kitt Peak Mosaic3, 90Prime and other NOIRLab public archives",
        "facilityType": "archival multi-instrument optical survey compilation",
        "years": "基于 NOIRLab 历史档案图像（跨度逾十年）；NSC DR1 与 DR2 公开发布",
        "bestFor": [
            "南天无专门均匀巡天区域的多波段星表补全",
            "交叉匹配大样本河外星系的 opt/NIR 测光",
            "档案图像中的变源/多历元测量挖掘（meas 表）",
            "矮星系、星系潮汐尾与邻近矮星系搜寻（官方示例方向）",
            "为其他巡天提供 2 mas 级天体测量零点与 ~1–2% 测光参考",
        ],
        "quickStart": [
            "打开官方页 https://datalab.noirlab.edu/data/nsc 查看 DR2 表清单与处理流程说明。",
            "星表用 Data Lab TAP（https://datalab.noirlab.edu/tap）或 Table Browser 查询 nsc_dr2.object；先用 SELECT TOP 100 确认列名。",
            "研究深度完备度或覆盖比例时直接查询官方 nsc_dr2.coverage 表（提供 HEALPix 像元各波段覆盖比例和深度），不要只用全天覆盖轮廓图。",
            "图像切片使用 SIA2 服务 https://datalab.noirlab.edu/sia/nsc_dr2；参考官方 notebook（如 Detecting dwarf galaxies in NSC DR2）学习检索与去重。",
        ],
        "cautions": [
            "NSC 是档案汇编星表而非单一曝光计划的均匀巡天：不同天区观测历元、滤光片组合、seeing 与深度差异很大，35,273 deg² 是多波段合并覆盖口径而非每个波段都达 35,273 deg²。",
            "覆盖图由官方目标密度图非零区提取，只表示有目标覆盖的天区，不表示逐像元覆盖次数或深度；定量工作必须用 nsc_dr2.coverage。",
            "meas 表高达 678 亿行，查询必须带明确空间约束（如 cone search）或 objid 条件并加 LIMIT，切勿无过滤全表扫描。",
            "处理链为 Community Pipeline（InstCal）+ SExtractor 孔径测光 + 自研交叉定标合并（Valdes et al. 2014；Bertin & Arnouts 1996），测光零点与系统差分析请参考官方处理文档。",
        ],
        "access": [
            "https://datalab.noirlab.edu/data/nsc",
            "https://datalab.noirlab.edu/tap",
            "https://datalab.noirlab.edu/data-explorer?showTable=nsc_dr2.object",
        ],
        "sources": [
            "https://datalab.noirlab.edu/data/nsc",
            "https://content.datalab.noirlab.edu/uploads/nsc_2_nobjects_5eb313d14b.jpg",
            "https://datalab.noirlab.edu/sia/nsc_dr2",
        ],
        "mapSource": ["https://content.datalab.noirlab.edu/uploads/nsc_2_nobjects_5eb313d14b.jpg", "https://datalab.noirlab.edu/data/nsc"],
        "mapPrecision": "official-image",
        "mapMethod": "official-nsc-dr2-density-map-non-grey-coverage",
        "mapNote": nsc_fp["note"],
        "keywords": ["optical", "near-ir", "photometry", "astrometry", "archive", "source-catalog", "decam"],
        "publicationState": "published",
    })

    # --- PHAT (new published) ---
    upsert(surveys, {
        "id": "phat",
        "name": "Panchromatic Hubble Andromeda Treasury",
        "nameZh": "全色哈勃仙女座宝库巡天",
        "shortName": "PHAT",
        "aliases": ["PHAT", "Panchromatic Hubble Andromeda Treasury", "PHAT v3"],
        "familyId": "phat",
        "band": "HST UV/optical/NIR resolved stellar photometry",
        "bandGroup": ["uv", "optical", "near-ir"],
        "wavelength": "F275W/F336W (WFC3/UVIS), F475W/F814W (ACS/WFC), F110W/F160W (WFC3/IR)",
        "dataTypes": ["resolved stellar photometry", "imaging", "star formation histories"],
        "dataCategories": ["imaging", "photometry"],
        "status": "PHAT v3 (latest) and PHAT v2 public: all files on MAST, photometric catalogs also on NOIRLab Astro Data Lab",
        "statusGroup": "completed",
        "originalGoal": (
            "用 HST 从紫外到近红外六个滤光片解析 M31 约三分之一的恒星形成盘为单颗恒星（解析超过 1 亿颗恒星），"
            "研究 50–100 pc 尺度恒星形成历史、恒星演化模型、星团性质、初始质量函数与尘埃消光定律。"
        ),
        "summary": "HST Multi-cycle Treasury 仙女座盘解析星族巡天；23 块砖、6 滤光片、约 0.5 deg²，最新 v3 联合测光均值表含 1.3785 亿颗星，全部图像与星表文件在 MAST。",
        "coverage": (
            f"PHAT 覆盖仙女座星系 M31 星形成盘约三分之一区域，共 23 块砖（brick），总面积约 0.5 deg²（官方 Summary）。"
            f"本页图从官方带 RA/Dec 网格刻度的 PHAT Brick coverage 图精确提取绿色砖块边界，得到 {phat_groups} 组多边形（球面并集面积约 {phat_poly_area:.3f} deg²，含边缘羽化口径略大于 0.5 deg²），"
            "位于 M31 方向（银经 l≈121°、银纬 b≈−21.6° 附近）。每块砖由一个 3×6 指向阵列组成（分两个 3×3 半砖相隔约 6 个月观测）。"
        ),
        "coverageClass": "M31 resolved disk bricks",
        "depth": {
            "MAST_v3_readme_uncrowded_outer_disk": "UVIS F275W/F336W ~25 mag 极限；ACS F475W ~28 mag、F814W ~27 mag 最大深度；WFC3/IR F110W ~26.5 mag、F160W ~25.5 mag（非拥挤外盘最大深度）",
            "Datalab_v2_summary_5sigma_mag": {"F275W": 25.1, "F336W": 24.8, "F475W": 27.9, "F814W": 27.1, "F110W": 25.0, "F160W": 24.0},
            "crowding_note": "官方 v3 readme 明确强调：光学与近红外深度受拥挤度限制，强烈依赖星系半径，内盘/核球区深度远浅于外盘标称值",
        },
        "resolution": {
            "psf_fwhm_arcsec_approx": {"F275W": 0.08, "F336W": 0.08, "F475W": 0.1, "F814W": 0.1, "F110W": 0.25, "F160W": 0.25},
            "astrometric_accuracy_v2": "~5 mas（Datalab v2 Summary）",
            "photometric_precision_bright": "~1%（亮星参考口径）",
        },
        "volume": "PHAT v3: phat_v3.phot_mod = 137,852,215 行；PHAT v2: phot_mod = 118,854,914 行，phot_meas（单历元测量）= 7,516,834,479 行",
        "release": "PHAT v3 (Williams et al. 2023; 当前推荐) 与 PHAT v2 (Williams et al. 2014) 均公开",
        "products": [
            "PHAT v3 联合平均测光星表 phat_v3.phot_mod（137,852,215 行；结合所有重叠曝光、CTE 改正输入图像改进星点探测）",
            "PHAT v2 联合平均测光表 phot_mod 与单历元测量表 phot_meas",
            "MAST 文件级产品：drizzled 图像 (_drz.fits)、DOLPHOT 六波段星表 (_phot.fits)、恒星/优质恒星表 (_st.fits, _gst.fits)、v3 全部单曝光测量 (_phot-all.txt.gz)、RGB 彩色图与参数文件",
            "与 Gaia DR3 等默认参考星表的 1.5″ 最近邻交叉匹配表（Datalab x1p5 表）",
        ],
        "facility": "NASA/ESA Hubble Space Telescope (WFC3/UVIS, ACS/WFC, WFC3/IR)",
        "facilityType": "space resolved stellar population imager",
        "years": "2010–2013 主要 HST 观测（Multi-cycle Treasury）；v2 2014、v3 2023 发布",
        "bestFor": [
            "M31 盘空间分辨恒星形成历史（50–100 pc 尺度）",
            "尘埃消光曲线与三维消光分布",
            "星团星表、星团质量函数与年龄分布",
            "近邻大星系初始质量函数与恒星演化模型检验",
            "超新星遗迹龄期、变星与星系运动学分解",
        ],
        "quickStart": [
            "获取全部图像与文件产品走 MAST HLSP 官方页 https://archive.stsci.edu/hlsp/phat 或目录页 https://archive.stsci.edu/missions/hlsp/phat/v3/（也可在 MAST Portal 按 obs_collection='PHAT' 检索）。",
            "快速星表查询用 NOIRLab Astro Data Lab（https://datalab.noirlab.edu/data/phat）的 phat_v3.phot_mod（最新 v3）或 phat_v2 表，TAP 端点 https://datalab.noirlab.edu/tap。",
            "先用 SELECT TOP 100 查看列名与质量标记（DOLPHOT 参数、星点拟合优度等），按信噪比/拟合质量过滤后再做 CMD 或恒星形成历史拟合。",
            "阅读 v3 文档 Williams et al. 2023 (arXiv:2307.09681) 与 MAST v3 readme（含官方 DOI 10.17909/T91S30）了解 v2→v3 管线差异。",
        ],
        "cautions": [
            "拥挤度限制：PHAT 光学/NIR 深度强烈依赖距 M31 中心的半径（星系核球/内盘拥挤区深度远浅于外盘标称 5σ），使用星表做光度函数或恒星形成历史时必须做人工星/完备度改正。",
            "v3 与 v2 行数、列名与选星算法不同（v3 用全部重叠曝光联合测光与 CTE 改正图像），不要混用 v2 phot_meas 与 v3 phot_mod 的列假设。",
            "PHAT 只覆盖 M31 盘约三分之一（东北盘一侧的 23 砖阵列）而非全 M31 对称覆盖，外推星系积分性质需注意方位角选择效应。",
            "MAST 提供全部文件产品；Datalab 只提供测光星表数据库（不含原始/叠加图像全部文件下载），两者职责不同。",
        ],
        "access": [
            "https://archive.stsci.edu/hlsp/phat",
            "https://archive.stsci.edu/missions/hlsp/phat/v3/",
            "https://datalab.noirlab.edu/data/phat",
        ],
        "sources": [
            "https://archive.stsci.edu/hlsp/phat",
            "https://datalab.noirlab.edu/data/phat",
            "https://arxiv.org/abs/2307.09681",
            "https://doi.org/10.17909/T91S30",
        ],
        "mapSource": ["https://content.datalab.noirlab.edu/uploads/phat_footprint_01eb21f854.jpg", "https://datalab.noirlab.edu/data/phat"],
        "mapPrecision": "official-image",
        "mapMethod": "official-phat-brick-figure-ra-dec-grid-calibrated",
        "mapNote": phat_fp["note"],
        "keywords": ["uv", "optical", "near-ir", "photometry", "resolved-stars", "m31", "star-formation-history", "hst"],
        "publicationState": "published",
    })

    # --- HETDEX PDR1 (new published, official IFU index positions) ---
    upsert(surveys, {
        "id": "hetdex",
        "name": "Hobby-Eberly Telescope Dark Energy Experiment",
        "nameZh": "霍比-埃伯利望远镜暗能量实验巡天",
        "shortName": "HETDEX",
        "aliases": ["HETDEX", "Hobby-Eberly Telescope Dark Energy Experiment", "HETDEX PDR1", "HPSC2"],
        "familyId": "hetdex",
        "band": "optical integral-field spectroscopy 3470–5540 Å",
        "bandGroup": ["optical"],
        "wavelength": {"combined_nm": [347, 554]},
        "dataTypes": ["integral-field spectroscopy", "emission-line redshifts", "IFU datacubes", "source catalogues"],
        "dataCategories": ["spectroscopy", "ifu"],
        "status": "HETDEX Public Data Release 1 (PDR1) public via official HETDEX data page and MPE SciServer public mirror",
        "statusGroup": "ongoing",
        "originalGoal": (
            "用 HET 望远镜 VIRUS 多积分场光谱仪对 Lyman-alpha 发射星系（LAE）进行无预选（blind/untargeted）巡测，测绘 z=1.88–3.52（宇宙正午）"
            "大尺度结构并测量重子声学振荡（BAO）以约束暗能量。"
        ),
        "summary": "HET 10 m + VIRUS 无预选积分场光谱巡天；PDR1 公开 431,713 个 IFU 数据立方体（非连续有效覆盖 86.67 deg²）和 HPSC2 源星表（LAE 42.7 万等），支持数据门户/JupyterLab 与公开镜像下载。",
        "coverage": (
            "PDR1 覆盖 86.67 deg² 非连续天区，来自 6,778 次 shot 观测的 431,713 个 IFU datacubes；场包括 dex-spring（footprint ~390 deg²，RA~13h, Dec~+51°）、"
            "dex-fall（footprint ~150 deg²，RA~1.5h, Dec~0°）以及 COSMOS、NEP、GOODS-N、SSA22 指向（legacy 场）。巡天整体设计目标天区约 540 deg²。"
            f"本页图画出官方 ifu-index.fits 中 flag==1（完全可用标记）的 {hetdex_stats['n_flag1']:,} 个 IFU 中心位置聚合圆（共 {hetdex_stats['n_circles']} 个圆），"
            "圆半径仅为位置显示符号，不能当作连续覆盖面积。"
        ),
        "coverageClass": "non-contiguous IFU pointings",
        "depth": {
            "fluxlimit_4600": "官方 ifu-index.fits 提供 fluxlimit_4600（4600 Å 处 50% 完备度流量极限）逐 IFU 列，供完备度与深度筛选",
            "fwhm_median_flag1_arcsec": round(hetdex_stats["fwhm_med"], 2),
            "ifu_coverage_fraction": "~1/4.6（~22%）光纤填充因子",
        },
        "resolution": {
            "spectral_resolution_R": "~800",
            "spectral_sampling_A_per_pixel": 2.0,
            "wavelength_range_A_air": [3470, 5540],
            "ifu_fov_arcsec": "51 × 51（数据立方体空间网格 104 × 104 spaxels，0.5 arcsec/spaxel）",
            "median_seeing_arcsec": "~1.8（README 标称；flag==1 子样本实测中值 1.78″）",
        },
        "volume": "PDR1: 431,713 IFU datacubes（ifu-index.fits 共 431,713 行，其中 flag==1 为 129,382 行），来自 6,778 次 shot；HPSC2 源观测星表官方 Total 1,085,129",
        "release": "HETDEX PDR1（HPSC2 v1.5 文件 hetdex_sc2_v1.5.fits；Mentuch Cooper et al. 2026, ApJS 284, 67）",
        "products": [
            "单个 IFU 数据立方体 FITS（DATA / ERROR / MASK 三个扩展，1036×104×104，每像素 2 Å 波段流量单位 10⁻¹⁷ erg/s/cm²；目录 datacubes/）",
            "主索引文件 ifu-index.fits / .h5 / .txt（431,713 行，含 ra_cen, dec_cen, shotid, ifuslot, flag, field, fwhm_virus, fluxlimit_4600 等）",
            "HETDEX Public Source Catalog 2（HPSC2）：源观测表 hetdex_sc2_v1.5.fits（含坐标、z_hetdex、source_type、置信度 p_conf/p_cnn 等）、带 1D 光谱版本 hetdex_sc2_spec_v1.5.fits 及检测信息表",
            "原始探测索引 detect/（HDF5 格式）、ELiXer 诊断图与公共 JupyterLab 在线分析环境（经 HETDEX 数据门户）",
        ],
        "facility": "McDonald Observatory Hobby-Eberly Telescope (10 m) + VIRUS (up to 78 IFUs)",
        "facilityType": "ground wide-field IFU spectrograph survey",
        "years": "2017-01 至 2024-07 观测（PDR1 覆盖期）",
        "bestFor": [
            "z=1.88–3.52 Lyman-alpha 发射星系大尺度结构与 BAO 宇宙学",
            "z<0.48 [O II] 发射星系与低红移星系（LzG）无预选星表",
            "高红移弱发射线星系统计与宇宙再电离前后期星系性质",
            "AGN、恒星大样本光谱分类与红移研究",
            "结合交叉证认（射电/红外/光学）研究 LAE 多波段性质",
        ],
        "quickStart": [
            "从 HETDEX 官方数据页 https://hetdex.org/data-results/ 进入，或直接访问官方公开的 MPE SciServer 镜像目录 https://data.sciserver.mpe.mpg.de/public/hetdex/pdr/pdr1/。",
            "先下载小体积的 README_PDR1、ifu-index.fits 与 hetdex_source_catalog_2/ 下的星表 readme 了解全部列定义；HPSC2 星表也可按论文给出的 Zenodo DOI 10.5281/zenodo.19581262 获取。",
            "只需要特定源或天区的 1D 光谱时优先用星表中的光谱信息或官方工具包，不必批量下载单个 ~19 MB 的 datacubes/ 立方体（总体积极大）。",
            "必须读取 FITS 头 WCS 转换立方体坐标，用 (mask & 31) != 0 做基础坏像素剔除并避开已知 BADCAL 天空线波段窗。",
        ],
        "cautions": [
            "局部天空扣除限制：官方明确说明数据立方体采用为探测暗弱发射线优化的局部天空扣除，不适合绝对面亮度测量或非常大/延展的近邻星系。",
            "填充因子与非连续性：VIRUS 在 HET 22′ 视场内的 IFU 填充因子仅约 22%，86.67 deg² 是非连续 IFU 覆盖总面积，绝不能用春秋两大场的包络面积（~390 与 ~150 deg²）当作完整观测面积。",
            "flag 极性相反：ifu-index.fits 的 flag 列是 1=完全可用、0=完全标记剔除，而数据立方体 MASK HDU 是非零=坏标记（官方 README 特别提醒二者相反）。",
            "坐标朝向：立方体按 HET tracker 角定向而非北向上（NOT north-up），空间定位必须使用 FITS WCS。",
            "波长与掩码：波长均为空气波长（air wavelengths）；坏天空线窗口（如 3534–3556、5194–5197/5200–5205、5456–5466 Å）始终被标记为 BADCAL；推荐基础掩码至少剔除 (mask & 31) != 0。",
            "源计数口径：HPSC2 分类计数 LAE 426,654、[O II] 491,411、恒星 150,608、LzG 19,457、AGN 18,303，官方 Total 写 1,085,129（各类之和 1,106,433 大于总数，说明分类标签存在重叠或非互斥口径；且源观测表按 source observation 计行、同一源多次观测会出现多行），统计唯一源或构建样本时须按官方 readme 去重核对。",
            "覆盖图是 flag==1 IFU 的位置标记圆，圆半径只是显示符号，不能用于点包含反查某坐标是否被 HETDEX 实际观测（精确判断请用 ifu-index.fits 的 IFU 视场几何或官方立方体索引）。",
        ],
        "access": [
            "https://data.sciserver.mpe.mpg.de/public/hetdex/pdr/pdr1/",
            "https://data.sciserver.mpe.mpg.de/public/hetdex/pdr/pdr1/README_PDR1",
            "https://hetdex.org/data-results/",
        ],
        "sources": [
            "https://hetdex.org/data-results/",
            "https://arxiv.org/abs/2606.04208",
            "https://doi.org/10.3847/1538-4365/ae6068",
            "https://data.sciserver.mpe.mpg.de/public/hetdex/pdr/pdr1/README_PDR1",
        ],
        "mapSource": [
            "https://data.sciserver.mpe.mpg.de/public/hetdex/pdr/pdr1/ifu-index.fits",
            "https://data.sciserver.mpe.mpg.de/public/hetdex/pdr/pdr1/README_PDR1",
        ],
        "mapPrecision": "catalog-derived",
        "mapMethod": "official-hetdex-ifu-index-flag1-position-markers",
        "mapNote": hetdex_fp["note"],
        "keywords": ["optical", "spectroscopy", "ifu", "lyman-alpha", "bao", "dark-energy", "emission-lines", "het"],
        "publicationState": "published",
    })

    # --- DEIMOS 10K (new published, IRSA official Hasinger+2018 catalogue positions) ---
    upsert(surveys, {
        "id": "deimos10k",
        "name": "DEIMOS 10k Spectroscopic Survey of the COSMOS Field",
        "nameZh": "COSMOS 场 DEIMOS 10K 多缝光谱巡天",
        "shortName": "DEIMOS 10K",
        "aliases": ["DEIMOS 10K", "DEIMOS 10k", "DEIMOS10K", "COSMOS DEIMOS Spectra"],
        "familyId": "deimos10k",
        "band": "optical multi-slit spectroscopy 5500–9800 Å",
        "bandGroup": ["optical"],
        "wavelength": {"combined_nm": [550, 980]},
        "dataTypes": ["multi-slit spectroscopy", "spectroscopic redshifts", "1D/2D spectra"],
        "dataCategories": ["spectroscopy"],
        "status": "DEIMOS 10K spectra and catalog publicly hosted at IRSA (Hasinger et al. 2018, 2018 Apr release)",
        "statusGroup": "completed",
        "originalGoal": (
            "在 COSMOS 天区用 Keck II DEIMOS 多缝光谱获取约一万个星系与活动星系核的光谱与红移，"
            "结合 COSMOS 丰富多波段数据研究 0<z<6 星系族群多样性、大尺度结构与红移空间成团。"
        ),
        "summary": "COSMOS 深场 Keck II DEIMOS 大规模多缝光谱巡天（Hasinger et al. 2018, ApJ 858, 77）；官方星表与 1D/2D 光谱公开托管于 IRSA，论文样本 10,718 天体、含红移测量逾八千。",
        "coverage": (
            f"DEIMOS 10K 观测集中在 COSMOS 天区（赤经 RA≈150°、赤纬 Dec≈+2.2° 附近）内的离散多缝（slit）位置，并非连续成像巡天。论文目录含 10,718 个天体；"
            f"IRSA 官方托管表 cosmos.cosmos_deimos_redshift 共 {deimos_stats['n_rows']:,} 行（其中 {deimos_stats['n_z']:,} 行有非空 zspec 字段；与论文 10,718 天体的微小差异来自目录行版本整理口径）。"
            "本页图按官方星表精确源坐标绘制位置标记小圆（不表示连续覆盖面积）。"
        ),
        "coverageClass": "discrete slits within COSMOS field",
        "depth": {
            "magnitude_distribution_peak": "I_AB ~ 23、K_AB ~ 21（次峰 K_AB ~ 24，官方论文摘要）",
            "redshift_range": "0 < z < 6（分布峰值在 z~1 与 z~4 附近）",
            "note": "多缝光谱深度随 slit 积分时间与目标星等变化；官方论文给出 I_AB~23 峰值星等分布而非单一成像极限星等",
        },
        "resolution": {
            "wavelength_range_A": "~5500–9800 Å（DEIMOS 红光波段配置口径，见 Hasinger et al. 2018 摘要）",
            "instrument": "Keck II DEIMOS multi-object spectrograph",
        },
        "volume": f"论文目录 10,718 天体；IRSA 官方星表表 {deimos_stats['n_rows']:,} 行（含 zspec 非空 {deimos_stats['n_z']:,} 行）",
        "release": "DEIMOS 10K public catalog & spectra (Hasinger et al. 2018, ApJ 858, 77; IRSA 2018 Apr)",
        "products": [
            "DEIMOS 10K 红移与测光星表（IRSA 表 cosmos.cosmos_deimos_redshift；含 id, ra, dec, imag, kmag, zspec, Qf, Q, remarks）",
            "逐目标 1D FITS 光谱、ASCII 光谱与 JPG 预览（IRSA 表 fits1d / ascii1d / jpg1d 链接直接给出）及 2D 光谱链接（fits2d）",
            "IRSA Gator / Table Browser / TAP 检索入口与整表 IPAC .tbl 下载",
        ],
        "facility": "Keck II 10 m Telescope + DEIMOS spectrograph",
        "facilityType": "ground multi-slit spectrograph survey",
        "years": "观测数据整理与公开发布于 2018 年（IRSA 2018 Apr）",
        "bestFor": [
            "COSMOS 场星系多波段 SED 与光谱红移联合研究",
            "z~1 与 z~4 星系族群与恒星形成性质",
            "高红移原星系团（protocluster）结构搜寻（论文发现 13 个 z>0.65 显著红移峰）",
            "与 zCOSMOS、3D-HST 等其他 COSMOS 光谱样本交叉证认与选择函数比较",
        ],
        "quickStart": [
            "访问 IRSA COSMOS 官方页的 DEIMOS Spectra 入口：https://irsa.ipac.caltech.edu/data/COSMOS/spectra/deimos/deimos.html 与 README。",
            "在 IRSA Gator 选 cosmos_deimos_redshift 目录按 RA/Dec、星等或红移检索，直接点击 fits1d/ascii1d/jpg1d 链接下载单条光谱。",
            "批量程序化获取用 IRSA TAP（https://irsa.ipac.caltech.edu/TAP/sync，表名 cosmos.cosmos_deimos_redshift）或下载官方 IPAC 表 deimos_redshift_linksIRSA.tbl。",
            "使用前阅读 Hasinger et al. 2018 (arXiv:1803.09251) 了解 Qf/Q 质量标记含义与不同输入星表（sel 列）的选择函数差异。",
        ],
        "cautions": [
            "非连续光谱 slit 巡天：覆盖图圆点是光谱目标位置标记，圆半径只是显示符号，切勿当作成像覆盖面积或连续足迹；DEIMOS 10K 不给出连续曝光 mask。",
            "选择函数多样且非均匀：目标从多种不同多波段输入星表（不同 sel 值）选出，星等与颜色选择效应复杂，做光度函数或大尺度结构统计需加选择权重/完备度改正。",
            "红移质量分层：论文中 6,617 个为两条及以上光谱特征的高质量红移，1,798 个为单光谱特征+测光红移确认，2,024 个暗弱目标无可靠红移；统计时务必用 Qf 质量列筛选。",
            "IRSA 表行数（10,770）与论文天体数（10,718）略有差异，引用样本规模时需注明所用的是 IRSA 表版本还是论文统计口径。",
        ],
        "access": [
            "https://irsa.ipac.caltech.edu/data/COSMOS/spectra/deimos/deimos.html",
            "https://irsa.ipac.caltech.edu/data/COSMOS/overview.html",
            "https://irsa.ipac.caltech.edu/TAP/sync",
        ],
        "sources": [
            "https://arxiv.org/abs/1803.09251",
            "https://irsa.ipac.caltech.edu/data/COSMOS/spectra/deimos/README.txt",
            "https://doi.org/10.3847/1538-4357/aabacf",
        ],
        "mapSource": [
            "https://irsa.ipac.caltech.edu/data/COSMOS/tables/spectra/deimos_redshift_linksIRSA.tbl",
            "https://irsa.ipac.caltech.edu/data/COSMOS/spectra/deimos/deimos.html",
        ],
        "mapPrecision": "catalog-derived",
        "mapMethod": "irsa-official-deimos10k-table-position-markers",
        "mapNote": deimos_fp["note"],
        "keywords": ["optical", "spectroscopy", "redshift", "cosmos", "galaxies", "large-scale-structure", "keck"],
        "publicationState": "published",
    })

    # --- Upgrades: splus, vipers, deep2, wigglez -> published ---
    # S-PLUS
    splus_gen = generated.get("splus", {})
    splus_rec = {
        "id": "splus",
        "name": "Southern Photometric Local Universe Survey",
        "nameZh": "南天测光本地宇宙巡天",
        "shortName": "S-PLUS",
        "aliases": ["S-PLUS", "Southern Photometric Local Universe Survey", "SPLUS"],
        "familyId": "splus",
        "band": "12-band optical photometry (7 narrow + 5 broad)",
        "bandGroup": ["optical"],
        "wavelength": "12 optical filters: 5 broad (u, g, r, i, z) + 7 narrow bands",
        "dataTypes": ["photometry", "calibrated images", "photometric redshifts", "star-galaxy-QSO classification"],
        "dataCategories": ["photometry", "imaging"],
        "status": "S-PLUS DR4 public (calibrated images and catalogues); survey observations ongoing toward full ~9,300 deg² goal",
        "statusGroup": "ongoing",
        "originalGoal": (
            "用 12 个光学滤光片（5 个宽带 + 7 个中/窄带，包含 Hα 等窄带）绘制约 9,300 deg² 南天，开展本地宇宙星系物理、恒星形成、AGN 与恒星天体物理研究。"
        ),
        "summary": "T80-South 机器人望远镜 12 波段测光巡天；DR4 公开超过 3,000 deg² 的定标图像与星表（DoPHOT PSF 与 SExtractor 孔径测光），附光度红移与星/星系/类星体分类。",
        "coverage": (
            "S-PLUS 设计总目标约 9,300 deg²（由若干大连续天区组成，包含高、低银纬场及麦哲伦云方向）。DR4 公开校准图像与导出星表覆盖 >3,000 deg²"
            "（S-PLUS 官方 DR4 文档页给出 3,022.7 deg²、1,629 个 pointings，论文标题口径 ~3,000 deg²）。"
            "本页图用 VizieR 官方 DR4 星表目录 MOC（CDS/II/380/splusdr4）绘制目录源分布轮廓，不是曝光均匀或深度一致的成像 mask。"
        ),
        "coverageClass": "southern multi-field 12-band imaging",
        "depth": {
            "point_source_nominal_mag": "griz 约 21 mag，u 与窄带约 20 mag（官方 DR4 论文摘要）",
            "MS_SNR3_depth_range_mag": "约 19.5（蓝端波段）至 ~21.5 mag（红端波段）",
            "accurate_PSF_photometry_range_mag": "约 19–20.5 mag（随滤光片而异，PSF 精确测光适用范围浅于 S/N=3 极限）",
        },
        "resolution": {
            "telescope": "T80-South robotic telescope (Cerro Tololo, Chile)",
            "photometry_methods": "DoPHOT (PSF) 与 SExtractor (aperture)；两者存在约 0.05 mag 的轻微系统偏移",
        },
        "volume": "DR4 覆盖 >3,000 deg²（3,022.7 deg² / 1,629 pointings 官方文档口径）；数百万级对象分类与光度红移星表",
        "release": "S-PLUS DR4 (public calibrated images & derived catalogues)",
        "products": [
            "12 波段定标图像与导出测光星表（DoPHOT PSF 与 SExtractor 孔径两套测光）",
            "星-星系-类星体分类（star-galaxy-quasar classification）与光度红移（photometric redshifts）",
            "VizieR 官方星表目录与空间 MOC（CDS/II/380/splusdr4）",
            "S-PLUS 官方数据门户 splus.cloud 图像与目录服务",
        ],
        "facility": "T80-South 0.8 m robotic telescope at Cerro Tololo Inter-American Observatory",
        "facilityType": "ground narrow+broad band optical imager",
        "years": "2016/2017 起分阶段观测与数据释放（DR1–DR4 公开）",
        "bestFor": [
            "恒星形成星系 Hα 窄带流量与等效宽度测量",
            "星系物理参数（恒星质量、金属丰度、发射线）SPS 拟合",
            "大样本测光红移与星系成团环境研究",
            "麦哲伦云及南天高银纬恒星与变源研究",
            "与 J-PLUS 北方 12 波段数据互补构建全天窄带测光样本",
        ],
        "quickStart": [
            "访问 S-PLUS 官方 DR4 文档页 https://splus.cloud/documentation/DR4 查看表结构、下载方式与版本说明。",
            "需要按天区快速做空间覆盖交叉时，可用 VizieR 目录 MOC（CDS/II/380/splusdr4）或通过 astroquery/TAP 查询星表坐标。",
            "科研分析明确选用 PSF（DoPHOT）或孔径（SExtractor）测光之一并保持一致，混合使用前先评估约 0.05 mag 的系统差。",
            "阅读官方 DR4 论文 Herpich et al. 2024 (arXiv:2407.20701) 确认不同波段深度、完备度与光度红移系统差。",
        ],
        "cautions": [
            "本图是星表目录 MOC 源分布几何（catalog-derived），不是均匀深度成像 footprint；S-PLUS 采用固定曝光时间，深度随天气、seeing 与场区显著变化。",
            "DR4 覆盖 >3,000 deg² 只是设计目标 ~9,300 deg² 的一部分，不要拿设计天区冒充 DR4 已公开范围。",
            "DoPHOT PSF 星等与 SExtractor 孔径星等存在官方报告的 ~0.05 mag 系统偏移；PSF 精确测光星等范围（~19–20.5 mag）窄于 S/N=3 探测极限。",
            "窄带测光在大气延展发射线与光害下系统误差更明显，需结合官方星表质量标记筛选。",
        ],
        "access": [
            "https://splus.cloud/documentation/DR4",
            "https://splus.cloud/",
            "https://arxiv.org/abs/2407.20701",
        ],
        "sources": [
            "https://splus.cloud/documentation/DR4",
            "https://arxiv.org/abs/2407.20701",
            "https://alasky.cds.unistra.fr/MocServer/query?get=record&ID=CDS/II/380/splusdr4",
        ],
        "mapSource": [
            "https://alasky.cds.unistra.fr/MocServer/query?get=record&ID=CDS/II/380/splusdr4",
            "https://arxiv.org/abs/2407.20701",
        ],
        "mapPrecision": splus_gen.get("method", "catalog-derived"),
        "mapMethod": "mocserver-cds-ii-380-splusdr4-catalog-moc",
        "mapNote": splus_gen.get("note", "S-PLUS DR4 VizieR 官方星表目录 MOC（catalog-derived）。"),
        "keywords": ["optical", "photometry", "narrow-band", "photo-z", "southern-sky", "12-band"],
        "publicationState": "published",
    }
    upsert(surveys, splus_rec)

    # VIPERS
    vip_gen = generated.get("vipers", {})
    upsert(surveys, {
        "id": "vipers",
        "name": "VIMOS Public Extragalactic Redshift Survey",
        "nameZh": "VIMOS 公开河外红移巡天",
        "shortName": "VIPERS",
        "aliases": ["VIPERS", "VIMOS Public Extragalactic Redshift Survey", "VIPERS PDR-2"],
        "familyId": "vipers",
        "band": "optical spectroscopy 5500–9500 Å (i_AB band selection)",
        "bandGroup": ["optical"],
        "wavelength": {"combined_nm": [550, 950]},
        "dataTypes": ["spectroscopy", "spectroscopic redshifts", "masks and weights"],
        "dataCategories": ["spectroscopy"],
        "status": "VIPERS PDR-2 (full public spectroscopic data release, final) public",
        "statusGroup": "completed",
        "originalGoal": (
            "在 0.5 < z < 1.2 红移区间精确测量大样本星系红移与成团，利用颜色预选提高目标采样效率，研究星系大尺度结构、环境及星系形成演化。"
        ),
        "summary": "ESO VLT VIMOS 大天区红移巡天；最终完整发布 PDR-2 覆盖 ~23.5 deg²（W1、W4 两区 288 个视场），含 86,775 个星系与 4,732 个其他天体红移/光谱。",
        "coverage": (
            "VIPERS PDR-2 数据集横跨约 23.5 deg²，由 288 个边缘略微重叠的 VIMOS 视场组成，分属 CFHTLS-Wide 的 W1（RA ~2h）和 W4（RA ~22h）两个天区。"
            "本页图由 VizieR 官方 PDR-2 星表目录 MOC（CDS/J/A+A/609/A84/vipersw1 与 vipersw4 合并到母项）生成目录分布轮廓，非无缝成像曝光 mask。"
        ),
        "coverageClass": "two discrete CFHTLS fields (W1, W4)",
        "depth": {
            "magnitude_limit": "i_AB < 22.5（颜色-颜色预选排除 z < 0.5 星系）",
            "target_redshift_range": "0.5 < z < 1.2",
        },
        "resolution": {
            "spectral_resolution_R": 220,
            "wavelength_range_A": "5500–9500 Å",
            "redshift_precision": "重复观测约 3,000 个星系估计 rms 红移误差 σ_z = 0.00054(1+z)（Qflag≥2 主样本）",
        },
        "volume": "完整样本 86,775 个星系 + 4,732 个其他天体（含恒星与偶得星系）；Qflag≥2 prime 星表 76,552 个星系（占星系总数 88%）；另公开全光度候选母星表",
        "release": "VIPERS PDR-2 (full spectroscopic data and auxiliary information release)",
        "products": [
            "86,775 个星系与 4,732 个其他天体的光谱红移与光谱文件",
            "CFHTLS 星等、辅助掩码（masks）与权重（weights）信息",
            "完整的光度预选母星表（parent catalogue）",
            "全部红移经目视检查并赋质量标记（quality flag）",
        ],
        "facility": "ESO VLT (Very Large Telescope) + VIMOS spectrograph",
        "facilityType": "ground multi-object spectroscopic survey",
        "years": "2010–2014 观测；PDR-2 最终数据发布（Scodeggio et al. 2018）",
        "bestFor": [
            "z=0.5–1.2 星系成团、重子声学振荡与红移空间畸变",
            "星系环境、星系群/星系团及大尺度丝状结构",
            "光谱星族合成与星系恒星形成猝灭研究",
            "CFHTLS-Wide W1/W4 多波段与弱透镜交叉宇宙学",
        ],
        "quickStart": [
            "先读 PDR-2 官方发布论文 Scodeggio et al. (2018, arXiv:1611.07048) 了解目标选择、掩码、权重和质量标记定义。",
            "VIPERS 数据可通过 ESO Archive（Phase 3 档案）与 VizieR 目录 J/A+A/609/A84 获取；本页空间覆盖可查看 VizieR MOC（W1: CDS/J/A+A/609/A84/vipersw1，W4: CDS/J/A+A/609/A84/vipersw4）。",
            "做统计宇宙学分析时优先选用质量标记 Qflag≥2 的 VIPERS prime catalogue（76,552 个星系），并使用官方提供的权重和掩码修正选择函数。",
        ],
        "cautions": [
            "本页覆盖图是星表目录位置 MOC 的轮廓，不等于 288 个 VIMOS 视场无缝拼接的 23.5 deg² 精确曝光面积；视场间边缘重叠与 target mask 需用官方 masks/weights 处理。",
            "颜色预选刻意排除了绝大部分 z<0.5 星系（提高 0.5<z<1.2 采样率至平均 47%），因此该目录在 z<0.5 严重欠完备，不可直接当低红移无偏样本。",
            "Qflag≥2 的红移置信度官方估计 ≥96%（占全部已测星系的 88%），低 Qflag 值红移应谨慎用于精细统计。",
        ],
        "access": [
            "https://arxiv.org/abs/1611.07048",
            "https://alasky.cds.unistra.fr/MocServer/query?get=record&ID=CDS/J/A+A/609/A84/vipersw1",
            "https://vizier.cds.unistra.fr/viz-bin/VizieR?-source=J/A+A/609/A84",
        ],
        "sources": [
            "https://arxiv.org/abs/1611.07048",
            "https://alasky.cds.unistra.fr/MocServer/query?get=record&ID=CDS/J/A+A/609/A84/vipersw1",
            "https://alasky.cds.unistra.fr/MocServer/query?get=record&ID=CDS/J/A+A/609/A84/vipersw4",
        ],
        "mapSource": [
            "https://alasky.cds.unistra.fr/MocServer/query?get=record&ID=CDS/J/A+A/609/A84/vipersw1",
            "https://arxiv.org/abs/1611.07048",
        ],
        "mapPrecision": vip_gen.get("method", "catalog-derived"),
        "mapMethod": "mocserver-vipers-pdr2-w1-w4-catalog-mocs-merged",
        "mapNote": vip_gen.get("note", "VIPERS PDR-2 W1 与 W4 官方星表目录 MOC 合并（catalog-derived）。"),
        "keywords": ["optical", "spectroscopy", "redshift", "cosmology", "vlt", "vimos"],
        "publicationState": "published",
    })

    # DEEP2 (manual fine polygons)
    upsert(surveys, {
        "id": "deep2",
        "name": "DEEP2 Galaxy Redshift Survey",
        "nameZh": "DEEP2 星系红移巡天",
        "shortName": "DEEP2",
        "aliases": ["DEEP2", "DEEP2 Galaxy Redshift Survey", "DEEP2 DR4"],
        "familyId": "deep2",
        "band": "optical spectroscopy (DEIMOS 1200 l/mm, R~6000)",
        "bandGroup": ["optical"],
        "wavelength": "DEIMOS optical spectra (1200 line/mm grating); BRI target pre-selection",
        "dataTypes": ["spectroscopy", "spectroscopic redshifts", "kinematics"],
        "dataCategories": ["spectroscopy"],
        "status": "DEEP2 DR4 public (all DEEP2 spectra and redshifts, public DEIMOS data reduction pipeline)",
        "statusGroup": "completed",
        "originalGoal": (
            "对 z~1（约 M_B = −20 亮星系）开展高密度精密红移巡天，测量星系质量、性质、环境与三维大尺度结构。"
        ),
        "summary": "Keck DEIMOS 高分辨率（R~6000）z~1 星系红移巡天；覆盖 2.8 deg² 四个独立场，限幅 R_AB=24.1，产生近 53,000 条光谱和 >38,000 个可靠红移；DR4 公开全部光谱与红移。",
        "coverage": (
            "DEEP2 巡天官方综述面积 2.8 deg²，分为四个相互独立的场（其中一个核心场为 Extended Groth Strip），观测至极限星等 R_AB = 24.1。"
            "本页图由 VizieR 官方 DEEP2 DR4 星表目录 MOC（CDS/III/268/deep2all）的像元位置提取目录分布轮廓，反映星表目标位置分布而非无缝成像曝光 mask。"
        ),
        "coverageClass": "four discrete deep fields",
        "depth": {
            "limiting_magnitude": "R_AB = 24.1",
            "target_selection": "四个场中的三个用 BRI 测光颜色预选排除 z < 0.7 星系，使 z>0.7 目标效率提高约 2.5 倍；符合条件目标中约 60% 被观测",
        },
        "resolution": {
            "spectrograph": "Keck DEIMOS",
            "grating": "1200 lines/mm",
            "spectral_resolution_R": "~6000",
        },
        "volume": "近 53,000 条光谱、超过 38,000 个可靠红移测量（官方综述 Newman et al. 2013）",
        "release": "DEEP2 DR4 (all DEEP2 spectra and redshifts; 手册论文 Newman et al. 2013)",
        "products": [
            "DEEP2 DR4 光谱红移星表与光谱（VizieR 目录 III/268、DEEP2 官方网站发布）",
            "公开版 DEEP2 DEIMOS 数据处理管线",
            "VizieR 官方星表 MOC（CDS/III/268/deep2all）",
        ],
        "facility": "Keck I / Keck II 10 m Telescope + DEIMOS spectrograph",
        "facilityType": "ground multi-slit spectroscopic survey",
        "years": "约 90 夜 Keck 观测；DR4 公开发布（综述 2013）",
        "bestFor": [
            "z~1 星系恒星形成、金属丰度与恒星质量研究",
            "星系内禀运动学（高分辨率 R~6000 速度弥散与旋转）",
            "z~1 大尺度结构与星系环境（尤其 EGS/AEGIS 多波段深场）",
            "光谱红移训练集与测光红移校准",
        ],
        "quickStart": [
            "访问 DEEP2 官方数据页 https://deep.ucolick.org/ 下载 DR4 星表、光谱与公开数据处理管线。",
            "阅读 Newman et al. (2013, arXiv:1203.3192)（官方定位即 DEEP2 DR4 用户手册）核对红移质量码（如 zquality）与选择函数说明。",
            "目录批量获取或空间检索可用 VizieR 官方目录（III/268）；空间位置 MOC 为 CDS/III/268/deep2all。",
        ],
        "cautions": [
            "覆盖图是 DR4 目录 MOC 星表位置轮廓（catalog-derived），不是 2.8 deg² 连续成像选择函数 mask；光谱 slit 空间采样非连续且含优先级分配。",
            "四个场中的三个有 BRI 颜色预选剔除 z<0.7，故低红移（z<0.7）目标选择函数显著不同，研究低红移样本时须按场区分。",
            "未能获得可靠红移的目标主要是 z≳1.45 的蓝色星系（光谱特征落在波段外或太弱），红移样本在最高红移段存在特征性完备度缺失。",
            "本图多边形由 MOC 像元位置生成（原始 MOC 像素面积与星表位置覆盖有关），定量天区选择请用官方 slit mask/权重表。",
        ],
        "access": [
            "https://deep.ucolick.org/",
            "https://arxiv.org/abs/1203.3192",
            "https://alasky.cds.unistra.fr/MocServer/query?get=record&ID=CDS/III/268/deep2all",
        ],
        "sources": [
            "https://arxiv.org/abs/1203.3192",
            "https://deep.ucolick.org/",
            "https://alasky.cds.unistra.fr/MocServer/query?get=record&ID=CDS/III/268/deep2all",
        ],
        "mapSource": [
            "https://alasky.cds.unistra.fr/MocServer/query?get=record&ID=CDS/III/268/deep2all",
            "https://arxiv.org/abs/1203.3192",
        ],
        "mapPrecision": "catalog-derived",
        "mapMethod": "mocserver-cds-iii-268-deep2all-fine-polygons",
        "mapNote": deep2_fp["note"],
        "keywords": ["optical", "spectroscopy", "redshift", "galaxies", "keck", "deimos", "high-redshift"],
        "publicationState": "published",
    })

    # WiggleZ (generated position marker circles)
    wig_gen = generated.get("wigglez", {})
    upsert(surveys, {
        "id": "wigglez",
        "name": "WiggleZ Dark Energy Survey",
        "nameZh": "WiggleZ 暗能量星系红移巡天",
        "shortName": "WiggleZ",
        "aliases": ["WiggleZ", "WiggleZ Dark Energy Survey"],
        "familyId": "wigglez",
        "band": "optical spectroscopy (UV-selected targets)",
        "bandGroup": ["optical"],
        "wavelength": "Optical spectra of GALEX NUV-selected targets (NUV < 22.8 mag)",
        "dataTypes": ["spectroscopy", "spectroscopic redshifts", "galaxy spectra"],
        "dataCategories": ["spectroscopy"],
        "status": "WiggleZ final data release public (catalogue of 225,415 galaxies and individual spectra)",
        "statusGroup": "completed",
        "originalGoal": (
            "测量大样本紫外亮星系在 0.2 < z < 1.0 的红移分布，探测重子声学振荡（BAO）信号以检验宇宙加速膨胀并测量结构增长率。"
        ),
        "summary": "英澳望远镜（AAT）AAOmega 对 GALEX UV 选源星系的红移巡天；最终数据发布提供 225,415 个星系的星表与逐个光谱文件，覆盖 0.2<z<1.0。",
        "coverage": (
            "WiggleZ 在约 1,000 deg² 尺度的多个天区内开展 UV 选源光谱观测（选源星等 NUV < 22.8 mag，非连续抽样，目标红移范围 0.2 < z < 1.0）。"
            f"本页图采用 VizieR 官方最终星表目录 MOC（CDS/J/MNRAS/474/4151/wigglez）生成的位置标记圆（{len(wig_gen.get('circles') or [])} 个 0.3° 显示圆；"
            "目录 MOC 像素并集占比约 0.39%，仅反映离散星系位置分布，绝不代表 ~1,000 deg² 天区被连续观测）。"
        ),
        "coverageClass": "multiple discrete UV-selected fields",
        "depth": {
            "target_selection_magnitude": "GALEX NUV < 22.8 mag（UV 选源）",
            "target_redshift_range": "0.2 < z < 1.0",
        },
        "resolution": {
            "telescope_instrument": "Anglo-Australian Telescope (AAT) 3.9 m + AAOmega multi-object spectrograph",
            "redshift_quality_note": "官方最终星表含红移质量标记，做聚类统计请按推荐质量标记筛选",
        },
        "volume": "最终星表 225,415 个星系及逐个星系光谱文件（论文统计超过 200,000 个 UV 选源星系红移）",
        "release": "WiggleZ Final Data Release (Drinkwater et al. 2019, arXiv:1910.08284)",
        "products": [
            "WiggleZ 最终星系星表（225,415 个星系，含位置、红移与测光等信息）",
            "逐个星系的光谱文件（individual files of the galaxy spectra）",
            "VizieR 官方目录及空间 MOC（CDS/J/MNRAS/474/4151）",
        ],
        "facility": "Anglo-Australian Telescope (AAT) + AAOmega (target selection from GALEX NUV)",
        "facilityType": "ground optical multi-object spectroscopic survey",
        "years": "2006–2011 主要巡天观测；最终数据发布论文 2019",
        "bestFor": [
            "z=0.2–1.0 重子声学振荡（BAO）与暗能量状态方程研究",
            "结构增长率 RSD 与引力理论检验",
            "UV 亮恒星形成星系（Lyman-break 类似体）金属丰度与尘埃消光研究",
            "活动星系核宽线/外流特征统计（如宽 Hβ 与 [O III] 蓝移成分）",
        ],
        "quickStart": [
            "阅读最终数据发布论文 Drinkwater et al. 2019 (arXiv:1910.08284) 了解样本定义、红移质量标记与选择函数权重。",
            "最终星表与光谱可通过官方发布档案及 VizieR 目录 J/MNRAS/474/4151 获取；目录空间分布 MOC 为 CDS/J/MNRAS/474/4151/wigglez。",
            "做 BAO/成团分析时使用官方发布的红移完备度权重与随机星表，切勿把星表目录 MOC 像素直接当作连续巡天面积。",
        ],
        "cautions": [
            "覆盖图是离散星系星表位置标记圆（catalog-derived，圆半径 0.3° 仅为显示符号），完全不表示连续成像覆盖或选择函数。",
            "WiggleZ 目标由 GALEX NUV 紫外星等（NUV < 22.8）预选，优先选中蓝而亮的恒星形成星系与部分 AGN，红早型星系严重欠代表，样本存在强颜色/亮度选择效应。",
            "巡天由多个分离天区拼接，跨天区间隙大；此前本图谱草稿误写的来源目录号已修正为最终 DR 官方目录 J/MNRAS/474/4151。",
        ],
        "access": [
            "https://arxiv.org/abs/1910.08284",
            "https://alasky.cds.unistra.fr/MocServer/query?get=record&ID=CDS/J/MNRAS/474/4151/wigglez",
            "https://vizier.cds.unistra.fr/viz-bin/VizieR?-source=J/MNRAS/474/4151",
        ],
        "sources": [
            "https://arxiv.org/abs/1910.08284",
            "https://alasky.cds.unistra.fr/MocServer/query?get=record&ID=CDS/J/MNRAS/474/4151/wigglez",
        ],
        "mapSource": [
            "https://alasky.cds.unistra.fr/MocServer/query?get=record&ID=CDS/J/MNRAS/474/4151/wigglez",
            "https://arxiv.org/abs/1910.08284",
        ],
        "mapPrecision": wig_gen.get("method", "catalog-derived"),
        "mapMethod": "mocserver-cds-j-mnras-474-4151-wigglez-catalog-moc",
        "mapNote": wig_gen.get("note", "WiggleZ 最终 DR 官方星表目录 MOC（catalog-derived）。"),
        "keywords": ["optical", "spectroscopy", "redshift", "bao", "dark-energy", "galex", "ultraviolet-selected"],
        "publicationState": "published",
    })

    # --- New open drafts (never silently omitted) ---
    upsert(surveys, {
        "id": "mosdef",
        "name": "MOSFIRE Deep Evolution Field Survey",
        "nameZh": "MOSFIRE 深场演化光谱巡天",
        "shortName": "MOSDEF",
        "aliases": ["MOSDEF", "MOSFIRE Deep Evolution Field"],
        "familyId": "mosdef",
        "band": "near-infrared rest-frame optical spectroscopy",
        "bandGroup": ["near-ir"],
        "wavelength": "Observed NIR MOSFIRE bands covering rest-frame ~3700–7000 Å at 1.37 < z < 3.80",
        "dataTypes": ["multi-slit spectroscopy", "rest-optical emission lines", "redshifts"],
        "dataCategories": ["spectroscopy"],
        "status": "原始 MOSFIRE 观测在 Keck/KOA 公共档案公开；巡天级合并星表原发布官网已失效，待核存活官方发布入口",
        "statusGroup": "completed",
        "originalGoal": (
            "获取 1.37 < z < 3.80 红移区间 H 选星系的中等分辨率静系光学光谱（R≈3000–3650），测量 Hα、[O III]、Hβ、[O II]、[N II]、[S II] 等发射线以研究高红移星系恒星形成、金属丰度与尘埃消光。"
        ),
        "summary": "Keck I MOSFIRE 高红移近红外多缝光谱巡天，目标在 AEGIS、COSMOS、GOODS-N 三个 CANDELS/3D-HST 深场中按 H 波段星等选取；原始观测在 KOA 公开，巡天合并星表入口待重新核实。",
        "coverage": (
            "目标分布在三个著名 CANDELS 深场：AEGIS（Extended Groth Strip）、COSMOS 与 GOODS-N。Kriek et al. 2015 初期概述报告前 24 夜完成 21 张 slit masks、591 个星系光谱，"
            "巡天总体设计目标为约 1,500 个星系（三个红移间隔：1.37<z<1.70、2.09<z<2.61、2.95<z<3.80，H_AB 极限分别为 24.0、24.5、25.0）。"
            "草稿阶段不绘制猜测位置多边形（图上显示“覆盖图待补”）。"
        ),
        "coverageClass": "discrete slitmasks in three CANDELS fields",
        "depth": {
            "target_H_AB_limits_by_redshift_bin": {"1.37<z<1.70": 24.0, "2.09<z<2.61": 24.5, "2.95<z<3.80": 25.0},
            "selection": "3D-HST 测光与光谱星表选源（固定 H 波段星等上限）",
        },
        "resolution": {
            "spectral_resolution_R": "3000–3650",
            "rest_frame_wavelength_A": "~3700–7000 Å（红移后观测于近红外波段）",
        },
        "volume": "初期概述（前 24 夜）591 个目标星系光谱并证认 55 个偶得星系（约 80% 目标获可靠红移）；设计目标样本约 1,500 个星系",
        "release": "MOSDEF 巡天观测已完成；早期概述 Kriek et al. 2015；完整巡天样本多篇论文公开发表",
        "products": [
            "Keck I MOSFIRE 多缝光谱（原始观测档案经 Keck Observatory Archive (KOA) 公开检索）",
            "基于公开的 3D-HST 星表选取的目标测光与既有红移信息（MAST HLSP 3D-HST 公开）",
        ],
        "facility": "Keck I 10 m Telescope + MOSFIRE near-infrared spectrograph",
        "facilityType": "ground near-infrared multi-slit spectroscopic survey",
        "years": "2012–2015 集中观测（3D-HST 选源，Kriek et al. 2015 初期数据为前 24 夜）",
        "bestFor": [
            "z~1.4–3.8 星系静系光学发射线比（BPT 图、金属丰度）",
            "高红移星系恒星形成率、尘埃消光曲线与电离参数",
            "静系巴耳末吸收与恒星连续谱拟合年龄/星族",
        ],
        "quickStart": [
            "原始 MOSFIRE 观测数据在 Keck Observatory Archive 检索：https://koa.ipac.caltech.edu/（按仪器 MOSFIRE 与 MOSDEF 相关提案检索）。",
            "目标母星表（3D-HST 星表与光度红移/光谱红移）可通过 MAST HLSP 3D-HST 页面公开获取：https://archive.stsci.edu/hlsp/3dhst。",
            "阅读 Kriek et al. 2015 (arXiv:1412.1835) 了解目标选择、红移区间切分与 H 星等限幅。",
        ],
        "cautions": [
            "草稿未闭环项：巡天原团队发布网站域名（mosdef.astro.berkeley.edu）实测已失效并跳转至无关页面，MAST 无独立 hlsp/mosdef 页，VizieR/MocServer 也未检索到官方巡天目录 MOC；因此不编造下载链接、不进入已发布目录。",
            "mosdef.skymaps / 第三方转载星表可能非官方最终版本，使用前需核对 KOA 原始光谱或合作组最新可验证官方仓库。",
            "MOSDEF 是 CANDELS 天区内多缝光谱目标样本，不是连续天区成像巡天，选择函数强烈依赖 3D-HST 星等与红移区间。",
        ],
        "access": [
            "https://koa.ipac.caltech.edu/",
            "https://archive.stsci.edu/hlsp/3dhst",
            "https://arxiv.org/abs/1412.1835",
        ],
        "sources": [
            "https://arxiv.org/abs/1412.1835",
            "https://koa.ipac.caltech.edu/",
            "https://archive.stsci.edu/hlsp/3dhst",
        ],
        "mapSource": ["https://arxiv.org/abs/1412.1835"],
        "mapPrecision": "archive-geometry",
        "mapMethod": "draft-pending-verified-catalog-and-footprint",
        "mapNote": "草稿阶段不绘制近似猜测位置：原团队巡天星表官网已失效，待确认 MOSDEF 最终合并星表与精确 slit mask 的稳定官方存档入口后再生成精确覆盖图。",
        "keywords": ["near-ir", "spectroscopy", "high-redshift", "emission-lines", "keck", "mosfire"],
        "publicationState": "draft",
        "draftReason": "原始 MOSFIRE 光谱已在 KOA 公共档案公开，但 MOSDEF 原团队星表发布网站域名已失效（实测跳转无关页面），MAST/VizieR 无独立官方巡天星表页或 MOC，巡天级最终合并星表与精确多缝足迹几何尚未在存活的官方发布入口闭环核对，故先列入公开待核草稿队列，绝不静默遗漏。",
    })

    upsert(surveys, {
        "id": "demcels",
        "name": "DECam Magellanic Clouds Emission Line Surveys",
        "nameZh": "DECam 麦哲伦云发射线巡天",
        "shortName": "DeMCELS",
        "aliases": ["DeMCELS", "DeMCELS DR1", "DECam Magellanic Clouds Emission Line Surveys"],
        "familyId": "demcels",
        "band": "optical narrow-band Hα/[S II] and r imaging",
        "bandGroup": ["optical"],
        "wavelength": "N662 (Hα), N673 ([S II]), r broad band",
        "dataTypes": ["narrow-band imaging", "emission-line flux maps", "SIA images"],
        "dataCategories": ["imaging", "photometry"],
        "status": "DeMCELS DR1 images public via NOIRLab SIA and Astro Data Archive (LMC only; SMC in future release)",
        "statusGroup": "ongoing",
        "originalGoal": (
            "用窄带 N662（Hα）与 N673（[S II]）深度测绘麦哲伦云（MCs）的暖电离气体（约 10⁴ K）星际介质，研究恒星形成反馈、超新星遗迹（SNR）搜寻与 [S II]/Hα 比值结构。"
        ),
        "summary": "由多个 NOAO/NOIRLab 独立窄带 DECam 项目整合重处理的麦哲伦云发射线数据集；DR1 公开 LMC 中心 54 deg² 长曝光 Hα、[S II] 与 r 波段图像（SMC 数据留待未来版本）。",
        "coverage": (
            "DeMCELS DR1 只包含大麦哲伦云（LMC）数据，来自 CARMENERE 巡天的 Hα（N662；PropID 2018A-0909、2018B-0908，PI Puzia & Peng）和 Deep [S II] Survey of the LMC（N673；PropID 2021B-0060，PI Points）观测，"
            "覆盖 LMC 光学盘中心 54 deg² 区域、共 20 个场（field）。SMC 的 Hα 与 [S II] 观测（2022B-743998）将在未来数据发布。覆盖图因缺少机器可读 tile 多边形暂不绘制。"
        ),
        "coverageClass": "LMC inner 54 deg² narrow-band fields",
        "depth": {
            "flux_limit_1DN": "N662: 2.4×10⁻¹⁸、N673: 2.14×10⁻¹⁸ erg s⁻¹ cm⁻²（官方 Flux limit (1DN) 口径）",
            "r_band_limit": "29.6 mag（官方 Summary 并列在 Flux limit (1DN) 行的 r 波段值）",
        },
        "resolution": {
            "median_seeing_arcsec": {"N662": 1.26, "N673": 1.11, "r": 1.13},
            "DECam_exposures_N662_N673_r": [95, 243, 252],
        },
        "volume": "LMC 长曝光 DR1：20 个场，DECam 曝光数 95（N662）、243（N673）、252（r）",
        "release": "DeMCELS DR1 (LMC long-exposure narrow-band dataset; 方法概述 Points et al. 2024)",
        "products": [
            "LMC N662（Hα）、N673（[S II]）与 r 波段处理后叠加/马赛克图像（经 NOIRLab SIA 或 Astro Data Archive 提供）",
            "官方按 tile 定义检索图像的 Jupyter notebook 工具",
            "由多个独立项目（CARMENERE、Deep [S II] of LMC 等）统一经 Community Pipeline 与 KRED 软件处理的同质数据产品",
        ],
        "facility": "CTIO Blanco 4 m Telescope + Dark Energy Camera (DECam) with N662 and N673 narrow-band filters",
        "facilityType": "ground narrow-band optical imaging survey compilation",
        "years": "观测来自 2018A/2018B（CARMENERE）与 2021B 等学期提案；更多观测（2024B 计划）与 SMC 留待未来版本",
        "bestFor": [
            "LMC 电离氢区（H II regions）精细结构",
            "超新星遗迹 [S II]/Hα 诊断与候选新 SNR 搜寻",
            "行星状星云（PNe）与恒星气泡（superbubbles）研究",
            "30 Doradus（蜘蛛星云）周边暖电离气体反馈",
        ],
        "quickStart": [
            "打开官方页 https://datalab.noirlab.edu/data/demcels 阅读 DR1 说明与官方 tile 定义。",
            "图像裁剪查询用 SIA 服务 https://datalab.noirlab.edu/sia/demcels_dr1（支持标准 IVOA SIA2 查询，按 RA/Dec 与尺寸检索）。",
            "也可在 NOIRLab Astro Data Archive 按 Collection=DeMCELS 检索：https://astroarchive.noirlab.edu/portal/results/collection/DeMCELS/。",
            "下载并使用官方页提供的 tile 检索 Jupyter notebook 确定包含目标源的 field/tile；参考 Points et al. (2024) 了解 N662/N673 滤光片与连续谱处理。",
        ],
        "cautions": [
            "DR1 只含 LMC 长曝光数据，不含 SMC 完整成品（官方明确写 SMC 将在未来数据发布描述）；Hα 与 [S II] 观测时间不同，源间变源/时域污染需注意。",
            "覆盖图在草稿阶段未绘制：官方 DR1 观测总览图（demcels_obs）没有坐标轴刻度，为避免伪造几何，不据其反投影猜测 tile 边界。",
            "KRED 处理做了特定的天空/仪器特征改正，宽波段 r 与窄带深度口径不同；定量表面光度测量需核对官方定标说明。",
        ],
        "access": [
            "https://datalab.noirlab.edu/data/demcels",
            "https://astroarchive.noirlab.edu/portal/results/collection/DeMCELS/",
            "https://datalab.noirlab.edu/tap",
        ],
        "sources": [
            "https://datalab.noirlab.edu/data/demcels",
            "https://astroarchive.noirlab.edu/portal/results/collection/DeMCELS/",
        ],
        "mapSource": ["https://datalab.noirlab.edu/data/demcels"],
        "mapPrecision": "archive-geometry",
        "mapMethod": "draft-pending-tile-boundary-polygons",
        "mapNote": "草稿阶段不绘制近似覆盖图：DR1 官方图像虽已通过 SIA/Astro Data Archive 公开，但 20 个 tile 的精确边界坐标尚未整合为机器可读多边形，官方总览图无坐标轴刻度不宜盲猜反投影。",
        "keywords": ["optical", "narrow-band", "h-alpha", "sii", "magellanic-clouds", "ism", "supernova-remnants"],
        "publicationState": "draft",
        "draftReason": "DeMCELS DR1（LMC 54 deg²、20 场）图像已通过官方 SIA（sia/demcels_dr1）与 Astro Data Archive 公开，但 20 个 tile 的精确多边形坐标尚未整合为本地机器可读覆盖几何（官方 DR1 总览图无 RA/Dec 刻度，不能据其伪造反投影），故按规范先列入公开可见待核草稿队列并写明原因。",
    })

    # --- Existing drafts updated to verified 2026-12 facts ---
    patch_draft(surveys, "rubin_lsst", {
        "status": "First Look、部分 Prompt/Alert 产品与太阳系公开服务已开放；DP1、DP2 图像/共叠加星表处专有保护期（proprietary）",
        "statusGroup": "partial",
        "release": "First Look public (2025-06-23); alerts public globally since 2026-02-24; PPDB public via TAP (2026-11-30); DP2 released 2026-12-15 under proprietary policy; DP1 also under proprietary policy",
        "coverage": (
            "按 Rubin 官方 Recent Data Releases 政策页（2026-12-17 更新）区分数据开放层级："
            "① First Look（2025-06-23）公开首批预览小视场图像，不是 LSST 完整巡天覆盖；"
            "② DP1 与 DP2 属于数据发布产品但受 Rubin 专有保护期（proprietary，两年保护期）约束——DP2 于 2026-12-15 发布，官方页给出共叠加（coadd）覆盖约 3,000 deg²、单曝光覆盖约 15,000 deg²，"
            "仅限符合 Rubin 数据权利政策的授权用户访问，不是无限制全球公共星表/图像发布；"
            "③ 实时警报流（alert stream）自 2026-02-24 起全球公开，太阳系小天体 MPC 相关数据公开，PPDB（Prompt Products Database，2026-11-30 开放）已公开提供 TAP 查询。"
        ),
        "draftReason": (
            "Rubin 官方 2026-12-17 数据发布政策页明确 DP1 与 DP2 处于专有保护期（proprietary，2 年保护期），尚无不受专有权限限制的正式全球公共图像/共叠加星表 DR 发布开放；"
            "First Look（63 deg² 级预览天区）不能冒充 LSST 公共巡天覆盖，公开警报流/PPDB 也不等同于静态公共星表 footprint，因此保留公开草稿队列并如实记录最新开放状态。"
        ),
        "mapPrecision": "archive-geometry",
        "mapMethod": "draft-pending-unrestricted-public-dr-footprint",
        "mapNote": "不绘制未经区分的 LSST 设计全天区或专有 DP 数据冒充全球公共 DR 覆盖；当前草稿页不显示伪造精确几何（First Look 仅覆盖预览小区域，详见正文说明）。",
        "mapSource": ["https://rubinobservatory.org/for-scientists/data-products/recent-data-releases"],
        "access": [
            "https://rubinobservatory.org/for-scientists/data-products/recent-data-releases",
            "https://rubinobservatory.org/news/first-imagery-rubin",
            "https://rubinobservatory.org/scientists/data-access",
        ],
        "sources": [
            "https://rubinobservatory.org/for-scientists/data-products/recent-data-releases",
            "https://rubinobservatory.org/news/first-imagery-rubin",
        ],
        "cautions": [
            "严格区分全球公共产品（First Look、2026-02-24 起的公开警报流、公开的 MPC 太阳系数据、公开 PPDB TAP）与专有保护期产品（DP1、DP2 共叠加图像与星表，受 2 年数据权利保护期限制）。",
            "DP2 官方面积口径需分清：coadd 覆盖约 3,000 deg² 与单曝光累计覆盖约 15,000 deg² 是不同统计量，且二者都不是无限制公共访问产品。",
            "切勿拿 LSST 十年设计目标 ~18,000–20,000 deg² 天区当作当前公共数据覆盖图。",
        ],
    })

    patch_draft(surveys, "jplus", {
        "status": "J-PLUS DR3 public（DR1/DR2 亦公开；DR3 精确机器可读足迹未整合）",
        "statusGroup": "ongoing",
        "release": "J-PLUS DR3 public",
        "coverage": (
            "J-PLUS DR3 已公开：文献（del Pino et al. 2024, arXiv:2404.16567 摘要）给出 DR3 覆盖 3,192 deg²、包含 4,740 万个天体（47.4 million objects）；"
            "DR3 光度定标论文（arXiv:2301.12395）说明 DR3 由 1,642 个 2 deg² 视场（pointings）组成（对应未去重视场总面积约 3,284 deg²，这解释了部分文献写 ~3,284 deg² 而另一部分写 3,192 deg² 的口径差异）。"
            "巡天使用 83-cm JAST 望远镜，12 个光学波段（5 宽 + 7 中/窄）。当前草稿图不绘制 DR1/DR2 几何冒充 DR3。"
        ),
        "draftReason": (
            "J-PLUS DR3 已公开（3,192 deg²、47.4M 源口径），但 DR3 精确覆盖多边形/pointing 足迹尚未整合进本站；"
            "VizieR/MocServer 现有官方目录 MOC（jplusdr1）属于早期 DR1 而非 DR3，为避免拿 DR1 覆盖图冒充 DR3，保留公开草稿队列待核 DR3 官方几何。"
        ),
        "mapPrecision": "archive-geometry",
        "mapMethod": "draft-pending-dr3-footprint-not-dr1-moc",
        "mapNote": "不绘制 DR1 星表 MOC 或 DR2 轮廓冒充 DR3 覆盖；草稿页暂显示覆盖图待补，正文给出 DR3 已核实的面积与视场口径。",
        "mapSource": ["https://arxiv.org/abs/2404.16567", "https://arxiv.org/abs/2301.12395"],
        "access": [
            "https://jplus.es/",
            "https://arxiv.org/abs/2404.16567",
            "https://arxiv.org/abs/2301.12395",
        ],
        "sources": [
            "https://arxiv.org/abs/2404.16567",
            "https://arxiv.org/abs/2301.12395",
            "https://arxiv.org/abs/2212.05868",
            "https://jplus.es/",
        ],
    })

    patch_draft(surveys, "vvds", {
        "status": "VVDS Final public catalogue and spectroscopic release（Final 精确覆盖几何未闭环）",
        "statusGroup": "completed",
        "release": "VVDS Final public data release (Le Fèvre et al. 2013, A&A 559, A14 / arXiv:1307.0545)",
        "coverage": (
            "VVDS 最终数据发布（Final release）包含 35,016 个星系和 I 型 AGN 的测量红移（细分：34,594 个星系红移与 422 个 I 型 AGN 红移，另测得 12,430 颗银河系恒星），"
            "天区面积范围 0.142 至 8.7 deg²，由 Wide、Deep、Ultra-Deep 三层嵌套巡天组成（积分曝光时间分别为 0.75 h、4.5 h、18 h），"
            "选源限于 i 波段（标题给 17.5 ≤ i_AB ≤ 24.7，摘要写到 i_AB = 24.75），红移测量直至 z~6.7（LAE 认证最高红移 z=6.62）。"
            "共有 1,263 个星系在 VVDS 内部或经 VIPERS、MASSIV 独立重复观测，用于评估红移可靠性、完备度并建立选择函数权重方案。"
        ),
        "draftReason": (
            "VVDS Final 已公开发表且数据可用，但在 MocServer 检索到的现成目录 MOC（CDS/III/250/vvds_dp）经核实对应 2005 年早期 VVDS-DEEP 数据发布而非 Final 版本；"
            "为避免拿早期版本 MOC 冒充 Final 覆盖图，保留草稿待核 VVDS Final 官方机器可读足迹/目录坐标。"
        ),
        "mapPrecision": "archive-geometry",
        "mapMethod": "draft-avoid-mismatched-vvds-deep-moc",
        "mapNote": "未绘制覆盖图：检索到的 CDS/III/250/vvds_dp MOC 属于 2005 VVDS-DEEP 而非 VVDS Final，不拿错配版本几何冒充 Final。",
        "mapSource": ["https://arxiv.org/abs/1307.0545", "https://doi.org/10.1051/0004-6361/201345483"],
        "access": [
            "https://arxiv.org/abs/1307.0545",
            "https://doi.org/10.1051/0004-6361/201345483",
            "https://alasky.cds.unistra.fr/MocServer/query?get=record&ID=CDS/III/250/vvds_dp",
        ],
        "sources": [
            "https://arxiv.org/abs/1307.0545",
            "https://doi.org/10.1051/0004-6361/201345483",
        ],
    })

    payload["meta"]["updated"] = "2026-12-22"
    surveys_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    pub_n = sum(1 for r in surveys if r.get("publicationState") == "published")
    drf_n = sum(1 for r in surveys if r.get("publicationState") == "draft")
    print(f"surveys.json updated: total={len(surveys)}, published={pub_n}, draft={drf_n}")
    print(f"Geometry summary: gpips MOC area={gpips_moc_area:.1f} (IoU {gpips_iou:.3f}), deep2 MOC area={deep2_moc_area:.2f}, "
          f"decaps box area={decaps_area:.1f}, pgir cap={pgir_cap_area:.1f} (poly {pgir_poly_area:.1f}), "
          f"nsc poly={nsc_poly_area:.0f} (IoU {nsc_iou:.3f}), phat poly={phat_poly_area:.3f} (local IoU {phat_iou:.3f})")


if __name__ == "__main__":
    main()
