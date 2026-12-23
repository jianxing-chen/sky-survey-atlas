#!/usr/bin/env python3
"""Update Euclid footprint and metadata from Q1 (63.1 deg²) to Euclid DR1-Foundation.

Official sources (verified HTTP 200):
- IRSA Euclid DR1 overview: https://irsa.ipac.caltech.edu/data/Euclid/docs/overview_dr1.html
  DR1 released in two stages; DR1-Foundation on 2026-11-12, complete DR1 expected mid-2027.
  ~1.8 PB of imaging, catalogs and spectra; ~1,900 deg² Euclid Wide Survey in higher-level
  processing (plus Deep Fields, calibration and other fields).
- Euclid Collaboration (Tereno et al. 2026), arXiv:2611.17040: Wide Survey covers 2,100 deg²
  at DR1, of which 1,900 deg² corresponds to data validated in higher-level processing.
- ESA DR1 Explanatory Supplement: https://euclid.esac.esa.int/dr/dr1/expsup/
  Images, catalogs, spectra, photometric/spectroscopic redshifts over ~1,900 deg² of Wide
  Survey, multiple passes of Euclid Deep Fields, calibration observations, ground-based
  u,g,r,i,z photometry and masks. Complete DR1 adds shapes, WL/clustering selection functions,
  cluster catalogs and cosmology high-level products.

Geometry: official MER Wide+Deep mosaic tile polygons (10,990 unique EWKB polygons cached
from IRSA TAP at 缓存/euclid_dr1_polys.csv) unioned on a Galactic grid, converted to simplified
non-overlapping polygonGroups (singlePath=True). Their union area (~2,381 deg² on grid)
includes Wide + Deep mosaic tiles and is explicitly distinguished from the ~1,900 deg²
Wide-Survey validated area and the 2,100 deg² Wide-Survey total area.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import math
import struct
from pathlib import Path

import numpy as np
from matplotlib.path import Path as MplPath

ROOT = Path(__file__).resolve().parents[1]
CACHE_CSV = ROOT / "缓存" / "euclid_dr1_polys.csv"

PAGE_IRSA = "https://irsa.ipac.caltech.edu/data/Euclid/docs/overview_dr1.html"
PAGE_EXPSUP = "https://euclid.esac.esa.int/dr/dr1/expsup/"
URL_ARXIV = "https://arxiv.org/abs/2611.17040"
URL_TAP = "https://irsa.ipac.caltech.edu/TAP/sync"

spec = importlib.util.spec_from_file_location("prepare_footprints", ROOT / "工具" / "prepare_footprints.py")
pf = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(pf)


def parse_ewkb_polygon(hexstr: str) -> list[list[tuple[float, float]]]:
    b = bytes.fromhex(hexstr)
    endian = "<" if b[0] == 1 else ">"
    code, _srid = struct.unpack_from(endian + "II", b, 1)
    if (code & 0xFF) != 3:
        raise ValueError(f"Unexpected WKB geometry type {code}")
    pos = 9
    n_rings = struct.unpack_from(endian + "I", b, pos)[0]
    pos += 4
    rings: list[list[tuple[float, float]]] = []
    for _ in range(n_rings):
        npts = struct.unpack_from(endian + "I", b, pos)[0]
        pos += 4
        pts = [struct.unpack_from(endian + "dd", b, pos + 16 * i) for i in range(npts)]
        pos += 16 * npts
        rings.append([(float(x), float(y)) for x, y in pts])
    return rings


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
            # approximate outer area sign consistency by summing magnitudes (groups are non-overlapping outers + holes)
            area += spherical_ring_area_deg2(outer)
        for h in g.get("holes") or []:
            area -= spherical_ring_area_deg2(h)
    return area


def main() -> None:
    if not CACHE_CSV.exists():
        raise RuntimeError(f"Missing cached official IRSA DR1 tile polygons CSV: {CACHE_CSV}")

    with CACHE_CSV.open(encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        assert header and header[0].strip() == "poly", f"Unexpected CSV header {header}"
        hex_set = {row[0].strip() for row in reader if row and len(row[0]) > 40}
    hex_polys = sorted(hex_set)

    m = pf.gal_to_icrs_matrix()
    rings_gal: list[np.ndarray] = []
    for hx in hex_polys:
        rs = parse_ewkb_polygon(hx)
        outer = max(
            rs,
            key=lambda r: abs(sum(r[k][0] * r[(k + 1) % len(r)][1] - r[(k + 1) % len(r)][0] * r[k][1] for k in range(len(r)))),
        )
        arr = np.asarray(outer, dtype=float)
        ra = np.deg2rad(arr[:, 0])
        dec = np.deg2rad(arr[:, 1])
        cb = np.cos(dec)
        v = np.vstack([cb * np.cos(ra), cb * np.sin(ra), np.sin(dec)])
        vg = m.T @ v  # ICRS -> Galactic exact inverse
        l = np.degrees(np.arctan2(vg[1], vg[0])) % 360.0
        l = np.where(l > 180.0, l - 360.0, l)
        b = np.degrees(np.arcsin(np.clip(vg[2], -1.0, 1.0)))
        rings_gal.append(np.column_stack([l, b]))

    lons = np.linspace(-180.0, 180.0, pf.GRID_LON + 1)
    lats = np.linspace(-90.0, 90.0, pf.GRID_LAT)
    grid = np.zeros((len(lats), len(lons)), dtype=bool)
    for pts in rings_gal:
        l = pts[:, 0]
        if l.max() - l.min() > 180.0:
            med = float(np.median(l))
            u = ((l - med + 180.0) % 360.0) - 180.0 + med
            pts2 = np.column_stack([u, pts[:, 1]])
        else:
            pts2 = pts
        x0, x1 = float(pts2[:, 0].min()), float(pts2[:, 0].max())
        y0, y1 = float(pts2[:, 1].min()), float(pts2[:, 1].max())
        for shift in (0.0, -360.0):
            ix = np.flatnonzero((lons >= x0 + shift - 0.06) & (lons <= x1 + shift + 0.06))
            iy = np.flatnonzero((lats >= y0 - 0.06) & (lats <= y1 + 0.06))
            if not len(ix) or not len(iy):
                continue
            psh = pts2.copy()
            psh[:, 0] += shift
            SL, SB = np.meshgrid(lons[ix], lats[iy])
            inside = MplPath(psh).contains_points(np.column_stack([SL.ravel(), SB.ravel()])).reshape(SL.shape)
            view = grid[np.ix_(iy, ix)]
            view |= inside
            grid[np.ix_(iy, ix)] = view
    grid[:, -1] = grid[:, 0]

    groups, outers = pf.extract_polygon_groups(
        grid, apply_closing=False, eps=0.15, min_outer_area=0.05, min_hole_area=0.15
    )
    iou, _mc_frac = pf.groups_containment_metrics(groups, grid, sample_n=120000)
    poly_area = groups_exact_area_deg2(groups)
    db = 180.0 / (pf.GRID_LAT - 1)
    w_row = np.sin(np.deg2rad(np.clip(lats + db / 2, -90, 90))) - np.sin(np.deg2rad(np.clip(lats - db / 2, -90, 90)))
    grid_area = float((w_row[:, None] * grid[:, :-1]).sum() / (w_row.sum() * pf.GRID_LON)) * 41252.961
    tot_v = sum(len(g.get("outer") or []) for g in groups) + sum(len(h) for g in groups for h in (g.get("holes") or []))
    if iou < 0.95 or not (2000.0 < grid_area < 2600.0):
        raise RuntimeError(f"Unexpected Euclid DR1 union geometry quality: IoU={iou:.4f}, grid_area={grid_area:.1f}")

    note = (
        f"由 IRSA 官方 Euclid DR1 星表服务的 MER Wide+Deep mosaic 多边形元数据（{len(hex_polys):,} 个去重 tile 多边形）经精确 ICRS→银道转换后栅格化并集并提取简化多边形"
        f"（共 {len(groups)} 组非重叠外轮廓，{tot_v:,} 顶点，与栅格并集 IoU≈{iou:.3f}；栅格并集球面面积约 {grid_area:.0f} deg²，简化多边形精确球面面积约 {poly_area:.0f} deg²）。"
        "面积口径说明：官方 DR1-Foundation 的 Euclid Wide Survey 高级处理验证面积为 ~1,900 deg²（Wide Survey DR1 总覆盖约 2,100 deg²），本图多边形是 IRSA 当前已入库的 Wide 与 Deep Survey MER 拼接图 tile 集合（另含部分非 Wide 主巡天拼接块），"
        "因此并集面积（~2,380 deg²）大于纯 Wide Survey 的 1,900 deg²；不代表弱透镜形状测量完备区（形状与选择函数在后续完整 DR1 才发布），也不是逐像元曝光深度均匀性 mask。"
    )
    footprint = {
        "type": "polygons",
        "frame": "galactic",
        "method": "official-footprint",
        "note": note,
        "polygons": outers,
        "polygonGroups": groups,
        "singlePath": True,
        "skyFraction": round(poly_area / 41252.961, 6),
    }

    manual_path = ROOT / "源数据" / "manual_footprints.json"
    manual = json.loads(manual_path.read_text(encoding="utf-8"))
    manual["footprints"]["euclid"] = footprint
    manual_path.write_text(json.dumps(manual, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    surveys_path = ROOT / "源数据" / "surveys.json"
    payload = json.loads(surveys_path.read_text(encoding="utf-8"))
    for r in payload["surveys"]:
        if r["id"] != "euclid":
            continue
        r["status"] = "Euclid DR1-Foundation public (2026-11-12); complete DR1 expected mid-2027"
        r["statusGroup"] = "ongoing"
        r["release"] = "DR1-Foundation (2026-11-12; 第一部分主要数据产品公开); Q1 (2025-03-19) 与早期发布仍可查"
        r["years"] = "空间任务巡天观测 2024 起（含 Performance Verification、Phase-Diversity 校准及科学运行阶段）；DR1-Foundation 2026-11 公开"
        r["summary"] = (
            "ESA 空间巡天任务 Euclid 的首个正式大型数据发布 DR1 已分阶段开放：第一阶段 DR1-Foundation（2026-11-12）提供约 1.8 PB 图像、星表和光谱，"
            "Wide Survey 高级处理验证覆盖约 1,900 deg²，另含 Deep Fields 多次观测、校准场与地面 ugriz 测光；完整 DR1（预计 2027 年中）再补弱透镜形状与星系成团选择函数等宇宙学高层产品。"
        )
        r["coverage"] = (
            "DR1-Foundation（2026-11-12）总面积与口径分三层：① Euclid Wide Survey 高级处理验证数据面积约 1,900 deg²（ESA DR1 执行摘要与 IRSA 概述页口径；"
            "Euclid Collaboration Tereno et al. 2026 论文给出 Wide Survey DR1 总覆盖约 2,100 deg²，其中 1,900 deg² 为高级处理验证部分）；"
            "② 此外还包含 Euclid Deep Fields（EDFS/EDFN/EDFF 等多轮观测）、校准场、Performance Verification 与 Phase-Diversity 阶段场、Medium-Deep、Ecliptic 及 Independent Legacy Scientists' 等其他场；"
            f"③ 本页覆盖图由 IRSA 官方 MER Wide+Deep mosaic 的 {len(hex_polys):,} 个去重 tile 多边形并集绘制，多边形球面面积约 {poly_area:.0f} deg²（栅格并集约 {grid_area:.0f} deg²），包含 Wide 与 Deep 拼接块，"
            "故大于纯 Wide Survey 的 1,900 deg²。早期 Q1 的 63.1 deg²（EDFN 22.9、EDFF 12.1、EDFS 28.1）仅为深场快速预览子集，不代表 DR1。"
        )
        r["originalGoal"] = (
            "通过大天区 VIS 可见光宽波段成像、NISP 近红外 YJH 成像与无缝光谱（R~380）测绘数十亿星系的三维分布与弱引力透镜形状，"
            "约束暗能量与暗物质性质、检验引力理论并研究星系形成演化；DR1 还包含地面 ugriz 测光支持测光红移与多波段星表。"
        )
        r["products"] = [
            "VIS Level 2 叠加图像（VIS Stacked Imaging，IRSA DOI 10.26131/IRSA681）与 NISP 近红外叠加图像（NIR Stacked Imaging，DOI 10.26131/IRSA682）",
            "MER 多波段拼接图（VIS、NIR Y/J/H 及地面 u/g/r/i/z 波段图像与对应 masks；DOI 10.26131/IRSA683）",
            "MER 多波段测光星表（Wide Survey / Wide Mode / Deep Survey / Deep Mode / Deep Visits，DOI 10.26131/IRSA673–677）",
            "PHZ 测光红移星表（PHZ Photo-z 与 PHZ Classification，Wide/Deep，DOI 10.26131/IRSA687–690）",
            "SPE 光谱星表与 SIR 1D 合并光谱（SPE Lines、SPE Redshift 与 Galaxy Candidates/Quality，SIR DOI 10.26131/IRSA680；部分 DOI 10.26131/IRSA691–698）",
            "IRSA 生成的 HATS (parquet) 云端目录与云端数据访问；DR1 星表正由 IRSA 逐步上线（官方页注明 incremental rollout）",
            "历史 Q1（2025-03-19）深场快速预览产品（63.1 deg²，独立于 DR1 流程与处理版本）",
        ]
        r["depth"] = {
            "band_coverage": "空间 VIS (I_E 宽波段) 与 NISP (Y_E, J_E, H_E 近红外及 R~380 无缝光谱)，另含地面 u, g, r, i, z 五波段测光",
            "depth_note": (
                "DR1-Foundation 不同巡天成分（Wide Survey、Deep Fields 多轮观测、校准/其他场）曝光次数与深度不同，"
                "官方未在概述页给出单一统一 5σ 深度星等；精确逐点深度与限制星等请查官方 DR1 Explanatory Supplement 与 MER 深度图/掩码产品。"
            ),
        }
        r["resolution"] = {
            "imaging_bands": "空间 VIS (I_E 宽波段) 成像与 NISP 近红外 Y_E/J_E/H_E 成像，配 NISP R~380 无缝光谱",
            "ground_photometry": "地面 u, g, r, i, z 五波段测光（DR1-Foundation 官方执行摘要明确列出）",
            "psf_note": "Euclid 空间 VIS 衍射极限像质达亚角秒级，具体像素尺度与 PSF 模型见官方 DR1 Explanatory Supplement（VIS/NISP Instrument 章节）",
        }
        r["volume"] = "约 1.8 PB（图像、星表与光谱，IRSA DR1 官方概述页）；星表正逐步上线至 IRSA 服务"
        r["bestFor"] = [
            "千平方度尺度弱引力透镜与星系成团先期分析（注意形状/选择函数在完整 DR1 才齐）",
            "z~0.3–2 大样本星系多波段星表与测光红移统计",
            "深场（EDF）超深多波段测光与光谱红移联合研究",
            "NIR Y/J/H 与 VIS I_E 高分辨率空间形态研究",
            "基于地面 ugriz 与空间近红外的宽波段 SED 拟合",
        ]
        r["quickStart"] = [
            f"先读 IRSA DR1 官方概述页 {PAGE_IRSA} 与 ESA DR1 Explanatory Supplement（{PAGE_EXPSUP}），确认所需产品属于 DR1-Foundation 还是预计 2027 年中的后续完整 DR1。",
            "交互检索与可视化用 IRSA Euclid Data Explorer 或 Interactive Catalog Search（检索 MER、PHZ、SPE 星表与 mosaic 图像）。",
            "程序化访问用 Python astroquery.ipac.irsa（或 IRSA TAP https://irsa.ipac.caltech.edu/TAP/sync 跑 ADQL）；图像走 SIA/ObsTAP，1D 合并光谱走 SSA/ObsTAP。",
            "大规模统计优先使用 Fornax Science Platform 或 IRSA 云端 HATS (parquet) 星表，避免把数 PB 图像直接下载到本地。",
            "引用要求：引用官方指定的期刊论文与对应产品 DOI（如 IRSA681/682/683/680/673 等），并附 IRSA 要求的 ESA Euclid DR1 致谢文字。",
        ]
        r["cautions"] = [
            "DR1 分两阶段发布：DR1-Foundation（2026-11-12）不含弱透镜形状测量、弱透镜/星系成团选择函数、星系团星表等宇宙学高层产品（这些在预计 2027 年中的完整 DR1 才发布）。",
            "面积口径切勿混淆：~1,900 deg² 是 Wide Survey 高级处理验证面积（Wide 总 2,100 deg²），Deep Fields/校准场等是额外区域；本页图是 IRSA MER Wide+Deep mosaic tile 多边形并集（~2,380 deg²）。",
            "IRSA 官方注明 DR1 星表正逐步上线（incremental rollout），不同星表子表或高层产品的可查询状态以 IRSA 页面实时状态为准。",
            "覆盖图表示 MER 拼接图 tile 空间覆盖，不等于弱透镜形状可用面积、测光深度均匀性或选择函数；做宇宙学统计必须使用官方对应 masks 与选择函数产品。",
            "DR1 处理版本与早期 Q1 不同，Q1 与 DR1 星表不应直接混作同一处理版本使用。",
        ]
        r["access"] = [PAGE_IRSA, PAGE_EXPSUP, "https://irsa.ipac.caltech.edu/TAP/sync"]
        r["sources"] = [
            PAGE_IRSA,
            PAGE_EXPSUP,
            URL_ARXIV,
            "https://www.cosmos.esa.int/documents/10647/12245842/DR1-memo_260922.pdf",
        ]
        r["mapSource"] = [PAGE_IRSA, URL_TAP]
        r["mapPrecision"] = "official-footprint"
        r["mapMethod"] = "irsa-dr1-mer-wide-deep-mosaic-polygons-union"
        r["mapNote"] = note
        break

    surveys_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"Euclid updated to DR1-Foundation: {len(hex_polys)} tiles, {len(groups)} groups, {tot_v} vertices, "
        f"grid_area={grid_area:.1f} deg², poly_exact_area={poly_area:.1f} deg², IoU={iou:.4f}"
    )


if __name__ == "__main__":
    main()
