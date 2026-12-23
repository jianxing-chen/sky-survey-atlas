#!/usr/bin/env python3
"""Apply primary-source verified official-boundary geometries and coverage text.

All bounds below were read verbatim from peer-reviewed arXiv abstracts/full texts
or official data release documentation (sources appended to each survey entry).
"""
from __future__ import annotations

import importlib.util
import json
import math
from pathlib import Path

import numpy as np
from astropy.coordinates import SkyCoord
import astropy.units as u

ROOT = Path(__file__).resolve().parents[1]

spec = importlib.util.spec_from_file_location("prepare_footprints", ROOT / "工具" / "prepare_footprints.py")
pf = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(pf)


def sph_rect_area(l1: float, l2: float, b1: float, b2: float) -> float:
    return math.radians(l2 - l1) * (math.sin(math.radians(b2)) - math.sin(math.radians(b1))) * (180.0 / math.pi) ** 2


def closed_rect(l1: float, b1: float, l2: float, b2: float) -> list[list[float]]:
    return [[l1, b1], [l2, b1], [l2, b2], [l1, b2], [l1, b1]]


def mask_to_groups(mask_gal: np.ndarray, eps: float = 0.15):
    mask_gal = mask_gal.copy()
    mask_gal[:, -1] = mask_gal[:, 0]
    groups, outers = pf.extract_polygon_groups(
        mask_gal, apply_closing=False, eps=eps, min_outer_area=0.05, min_hole_area=0.05
    )
    iou, drawn_frac = pf.groups_containment_metrics(groups, mask_gal, sample_n=60000)
    return groups, outers, iou, drawn_frac


def main() -> None:
    lons = np.linspace(-180.0, 180.0, pf.GRID_LON + 1)
    lats = np.linspace(-90.0, 90.0, pf.GRID_LAT)
    L, B = np.meshgrid(lons, lats)
    icrs = SkyCoord(L * u.deg, B * u.deg, frame="galactic").icrs
    DEC = np.asarray(icrs.dec.deg, dtype=float)
    RA = np.asarray(icrs.ra.deg, dtype=float)

    manual_path = ROOT / "源数据" / "manual_footprints.json"
    manual = json.loads(manual_path.read_text(encoding="utf-8"))["footprints"]

    # Remove manual entries for surveys now backed by MOC manifest or dedicated scripts,
    # except where kept intentionally (manual is ignored when generated footprints exist).
    manifest_path = ROOT / "源数据" / "footprint_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    # Remove quijote, k2, sumss from manifest (they use official mask/manual geometry).
    manifest["entries"] = [e for e in manifest["entries"] if e["id"] not in {"quijote", "k2", "sumss"}]
    for e in manifest["entries"]:
        if e["id"] == "act":
            e["note"] = (
                "CDS MocServer 官方 ACT DR5 f150（150 GHz）巡天图 MOC（DR5 产品；本条目主 release 为 ACT DR6，"
                "版本口径需区分）。替代此前误用的 ACT-PLANCK 联合全天产品 MOC（skyFraction=1）。"
            )
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 1. SUMSS main survey: dec <= -30 and |b| > 10 (MGPS covers |b| <= 10).
    sumss_mask = (DEC <= -30.0) & (np.abs(B) > 10.0)
    groups, outers, iou, drawn_frac = mask_to_groups(sumss_mask)
    sumss_note = (
        f"SUMSS 主巡天正式公开覆盖边界（δ ≤ −30° 且 |b| > 10°，排除银道面 |b|≤10° 的 MGPS 区域）简化几何包络；"
        f"边界几何球面面积约 8,100–8,114 deg²（图上简化轮廓约 {drawn_frac * 41253:.0f} deg²，与栅格 IoU≈{iou:.3f}）。"
        "文献 v2.0/v2.1 口径为约 8,000–8,100 deg²（629 块马赛克）；2003 年 v1.0 初版星表的 ~3,500 deg² 仅为早期子集。"
    )
    manual["sumss"] = {
        "type": "polygons", "frame": "galactic", "method": "official-boundary", "note": sumss_note,
        "polygons": outers, "polygonGroups": groups, "singlePath": True, "skyFraction": round(drawn_frac, 6),
    }

    # 2. 6dFGS: southern sky delta < 0 and |b| > 10 (DR3 verified max Dec = -0.0004).
    six_mask = (DEC < 0.0) & (np.abs(B) > 10.0)
    groups6, outers6, iou6, drawn_frac6 = mask_to_groups(six_mask)
    six_note = (
        f"6dFGS 主巡天官方边界（南天 δ < 0° 且银纬 |b| > 10°）简化几何包络；几何面积约 17,033 deg²，"
        f"图上简化轮廓约 {drawn_frac6 * 41253:.0f} deg²（与栅格 IoU≈{iou:.3f}）。官方文献给出目标天区 17,046 deg²，"
        "DR3 星表实测最大赤纬 −0.0004°（严格 δ<0°）。非逐视场曝光 mask。"
    )
    manual["6dfgs"] = {
        "type": "polygons", "frame": "galactic", "method": "official-boundary", "note": six_note,
        "polygons": outers6, "polygonGroups": groups6, "singlePath": True, "skyFraction": round(drawn_frac6, 6),
    }

    # 3. EMU Pilot Survey: 10 tiles at exact Table 3 pointing centres (Norris et al. 2021).
    emu_centres_hms = [
        ("21:00:00.00", "-51:07:06.4"), ("20:34:17.14", "-60:19:18.2"), ("20:42:00.00", "-55:43:29.4"),
        ("21:15:25.71", "-60:19:18.2"), ("21:32:43.64", "-51:07:06.4"), ("20:27:16.36", "-51:07:06.4"),
        ("21:18:00.00", "-55:43:29.4"), ("21:56:34.29", "-60:19:18.2"), ("21:54:00.00", "-55:43:29.4"),
        ("22:05:27.27", "-51:07:06.4"),
    ]

    def hms_deg(s: str) -> float:
        h, m, sec = map(float, s.split(":"))
        return 15.0 * (h + m / 60.0 + sec / 3600.0)

    def dms_deg(s: str) -> float:
        d, m, sec = map(float, s.split(":"))
        return -(abs(d) + m / 60.0 + sec / 3600.0)

    emu_centres = [(hms_deg(a), dms_deg(b)) for a, b in emu_centres_hms]
    emu_grid = np.zeros(L.shape, dtype=bool)
    hw_ra, hw_dec = 3.95, 3.85
    for lon, lat in emu_centres:
        emu_grid |= (np.abs(((RA - lon + 180.0) % 360.0) - 180.0) <= hw_ra) & (np.abs(DEC - lat) <= hw_dec)
    groups_e, outers_e, iou_e, drawn_frac_e = mask_to_groups(emu_grid, eps=0.12)
    emu_note = (
        f"EMU Pilot Survey（EMU-PS）10 个 ASKAP 瓦片位置与包络重建：中心取 Norris et al. (2021) Table 3 公布的 10 个精确 J2000 指向坐标"
        f"（中心场附近 RA≈21h、Dec≈−55°，位于 DES 天区内），每块瓦片用 ΔRA≈7.9°、ΔDec≈7.7° 的矩形近似其 closepack36 视场包络，"
        f"使 10 块瓦片重叠并集面积匹配官方 Table 1 的 270 deg²（图上简化多边形约 {drawn_frac_e * 41253:.0f} deg²，与栅格 IoU≈{iou_e:.3f}）。"
        "边界为包络示意，不代表逐像元灵敏度；不等于规划的全 EMU 巡天（δ<+30° 南天大片天区）。"
    )
    manual["emu"] = {
        "type": "polygons", "frame": "galactic", "method": "official-boundary", "note": emu_note,
        "polygons": outers_e, "polygonGroups": groups_e, "singlePath": True, "skyFraction": round(drawn_frac_e, 6),
    }

    # 4. Hi-GAL DR1 exact bounds (-70 < l < +68, |b| < 1), continuous across l=0.
    higal_area = sph_rect_area(-70.0, 68.0, -1.0, 1.0)
    manual["higal"] = {
        "type": "polygons", "frame": "galactic", "method": "official-boundary",
        "note": (
            f"Hi-GAL DR1 官方内银道面边界（Molinari et al. 2016, arXiv:1604.05911 原文：−70° < l < +68°、|b| < 1° 纬度带）精确矩形边界；"
            f"几何包络面积约 {higal_area:.0f} deg²。实际瓦片拼接、边缘与产品 mask 以 HSA/IPAC 发布数据为准。"
        ),
        "polygons": [closed_rect(-70.0, -1.0, 68.0, 1.0)],
        "skyFraction": round(higal_area / 41253.0, 6),
    }

    # 5. HerS exact RA/Dec bounds from Viero et al. 2014 section 2.
    hers_env_area = sph_rect_area(13.0, 37.0, -2.0, 2.0)
    manual["hers"] = {
        "type": "polygons", "frame": "equatorial", "method": "official-boundary",
        "note": (
            f"HerS 官方观测范围边界（Viero et al. 2014, arXiv:1308.4399 §2 原文：RA 13°–37°（0h54m–2h24m）、Dec −2° 至 +2°）"
            f"沿赤经赤纬绘制的精确包络；矩形外包络球面面积约 {hers_env_area:.0f} deg²，论文给出的实际 SPIRE 成像覆盖面积为 79 deg²"
            "（成像覆盖率/扫描边缘差使净面积小于矩形包络；精确有效 mask 请用 HSA 覆盖图）。"
        ),
        "polygons": [closed_rect(13.0, -2.0, 37.0, 2.0)],
        "skyFraction": round(hers_env_area / 41253.0, 6),
    }

    # 6. VVV original coverage (Saito et al. 2024 section 3 exact bounds).
    vvv_bulge = closed_rect(-10.0, -10.3, 10.4, 5.1)
    vvv_disk = closed_rect(-65.3, -2.25, -10.0, 2.25)  # l 294.7°..350° == -65.3°..-10°
    vvv_area = sph_rect_area(-10.0, 10.4, -10.3, 5.1) + sph_rect_area(-65.3, -10.0, -2.25, 2.25)
    manual["vvv"] = {
        "type": "polygons", "frame": "galactic", "method": "official-boundary",
        "note": (
            f"VVV 原始巡天官方分区边界（Saito et al. 2024, arXiv:2406.16646 §3：瓦片边平行银道坐标；核球 l∈[−10.0°,+10.4°]、"
            f"b∈[−10.3°,+5.1°] 与银盘 l∈[294.7°,350°]（即 l∈[−65.3°,−10.0°]）、b∈[−2.25°,+2.25°]）精确多边形绘制；"
            f"两区几何面积合计约 {vvv_area:.1f} deg²，与文献 VVV 总面积 ∼562 deg² 一致。边界不代表低消光完备度或曝光均匀性。"
        ),
        "polygons": [vvv_bulge, vvv_disk],
        "skyFraction": round(vvv_area / 41253.0, 6),
    }

    # 7. VVV + VVVX combined footprint (non-overlapping decomposition of Saito section 3 regions).
    # Sub-regions from paper: VVV bulge, Disk-low/high (l 230..350, |b| 2.25..4.5), Disk230 (l 230..295, |b|<=2.25),
    # VVV Disk (l 294.7..350, |b|<=2.25) -> combined continuous inner disk l∈[-130,-10], |b|<=4.5;
    # Disk20 (l 10..20, |b|<=4.5); Bulge-low (l |l|<10, b -15..-10) & Bulge-high (b +5..+10).
    vvvx_polys = [
        closed_rect(-10.0, -10.3, 10.4, 5.1),      # VVV Bulge core
        closed_rect(-10.0, -15.0, 10.0, -10.3),    # Bulge-low below VVV bulge
        closed_rect(-10.0, 5.1, 10.0, 10.0),       # Bulge-high above VVV bulge
        closed_rect(-130.0, -4.5, -10.0, 4.5),     # merged Disk230 + VVV Disk + Disk-low/high
        closed_rect(10.0, -4.5, 20.0, 4.5),        # Disk20
    ]
    vvvx_area = sum(sph_rect_area(p[0][0], p[2][0], p[0][1], p[2][1]) for p in vvvx_polys)
    manual["vvvx"] = {
        "type": "polygons", "frame": "galactic", "method": "official-boundary",
        "note": (
            f"VVV+VVVX 合并足迹的官方分区简化边界（Saito et al. 2024, arXiv:2406.16646 §3 各分区精确 l/b 范围；"
            f"将相接的 Disk230、VVV Disk、Disk-low/high 合并不重叠矩形，核球上下扩展与 VVV 核球相邻拼接，避免重叠重复计数）；"
            f"图示包络球面面积合计约 {vvvx_area:.0f} deg²，对应文献 VVV+VVVX 总覆盖约 1,700 deg²（核球约 480 + 内银盘约 1,170 deg²；"
            "论文分区面积均为取整约数）。包含原 VVV 区域，非 VVVX 纯新增区单独面积。"
        ),
        "polygons": vvvx_polys,
        "skyFraction": round(vvvx_area / 41253.0, 6),
    }

    # 8. LAMOST / PMN-GB6 envelope clarity in note & coverage.
    lamost_area = 0.5 * (math.sin(math.radians(90.0)) - math.sin(math.radians(-10.0))) * 41253.0
    manual["lamost"]["note"] = (
        f"LAMOST 从兴隆观测站可见天区的简化赤纬包络（Dec ≳ −10°，包络面积约 {lamost_area:.0f} deg²）；"
        "实际覆盖是离散 plate/天区并集，本包络不是实测曝光范围，也不能用于完备度计算。"
    )
    pmn_area = 0.5 * (math.sin(math.radians(75.0)) - math.sin(math.radians(-87.5))) * 41253.0
    manual["pmn_gb6"]["note"] = (
        f"PMN（δ≈−87.5° 至 +10°）与 GB6（约 0° 至 +75°）组合赤纬范围的简化包络（Dec −87.5° 至 +75°，"
        f"几何包络面积约 {pmn_area:.0f} deg²、接近全天）；两巡天各自独立覆盖面积与 mask 均不同。"
    )

    manual_path.write_text(
        json.dumps({"footprints": manual} | {k: v for k, v in json.loads(manual_path.read_text(encoding="utf-8")).items() if k != "footprints"}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # Sync surveys.json descriptive text and sources.
    sp = ROOT / "源数据" / "surveys.json"
    payload = json.loads(sp.read_text(encoding="utf-8"))
    by_id = {r["id"]: r for r in payload["surveys"]}

    def add_sources(sid: str, urls: list[str]) -> None:
        for u in urls:
            if u not in by_id[sid]["sources"]:
                by_id[sid]["sources"].append(u)

    s = by_id["sumss"]
    s["release"] = "SUMSS V2.1 / v2.0 public catalogues and mosaics (early v1.0 catalogue 2003 also documented)"
    s["status"] = "Public SUMSS catalogues/mosaics (v2.1 in VizieR VIII/81B; v2.0 announced 2007; v1.0 was 2003 initial subset)"
    s["coverage"] = (
        "SUMSS main extragalactic survey covers dec ≤ −30° and |b| > 10°, ≈8,100 deg² (VizieR v2.1 ReadMe quotes ~8,000 deg²; "
        "629 mosaics in v2.0). The Galactic plane |b| ≤ 10° within dec ≤ −30° is covered by MGPS instead. "
        "The early v1.0 catalogue (Mauch et al. 2003, 271 mosaics, ~3,500 deg², 43% of survey) is only an initial subset. "
        f"Map draws the simplified official boundary (δ≤−30°, |b|>10°; ≈{drawn_frac * 41253:.0f} deg²). The CDS HiPS image MOC "
        "spans ~10,369 deg² because mosaic edges extend into low-|b|/Dec regions and is not the main-catalogue boundary."
    )
    add_sources("sumss", ["https://arxiv.org/abs/0708.3092", "https://vizier.cds.unistra.fr/viz-bin/VizieR?-source=VIII/81B", "https://alasky.cds.unistra.fr/SUMSS/Moc.fits"])
    s["mapSource"] = ["https://arxiv.org/abs/0708.3092", "https://vizier.cds.unistra.fr/viz-bin/VizieR?-source=VIII/81B"]

    s = by_id["6dfgs"]
    s["coverage"] = (
        "6dFGS main survey covers the southern sky at |b| > 10°, with DR3 pointings strictly south of δ = 0° "
        "(max Dec = −0.0004° in DR3 catalogue); official design area 17,046 deg² (Jones et al. 2004; final DR3 Jones et al. 2009). "
        f"Map shows simplified boundary δ < 0° and |b| > 10° (geometric ≈17,033 deg², drawn ≈{drawn_frac6 * 41253:.0f} deg²); "
        "tiling completeness is ~95% and nonuniform, so use official survey masks/catalogues for quantitative work."
    )
    add_sources("6dfgs", ["https://arxiv.org/abs/astro-ph/0403501", "https://arxiv.org/abs/astro-ph/0903.5451", "http://www-wfau.roe.ac.uk/6dFGS/", "http://www.6dfgs.net/"])
    s["mapSource"] = ["https://arxiv.org/abs/astro-ph/0403501", "https://arxiv.org/abs/astro-ph/0903.5451"]

    s = by_id["emu"]
    s["coverage"] = (
        f"EMU Pilot Survey (EMU-PS, 944 MHz, observed 2019) covers 270 deg² in DES sky (Norris et al. 2021 Table 1 and emu-survey.org; "
        f"centred near RA 21h, Dec −55°, made of 10 closepack36 ASKAP pointings). Map plots the 10 official Table 3 pointing positions "
        f"with simplified tile envelopes (union ≈{drawn_frac_e * 41253:.0f} deg²). This is only the pilot, not the full EMU survey planned south of δ ≈ +30°."
    )
    add_sources("emu", ["https://arxiv.org/abs/2108.00569", "http://emu-survey.org/surveydesign.html", "https://doi.org/10.25919/5f27829da27ba", "https://doi.org/10.25919/5f27823fa37e2"])
    s["mapSource"] = ["https://arxiv.org/abs/2108.00569", "http://emu-survey.org/surveydesign.html"]

    s = by_id["higal"]
    s["coverage"] = (
        f"Hi-GAL DR1 inner Galactic Plane strip: −70° < l < +68°, |b| < 1° (Molinari et al. 2016, arXiv:1604.05911). "
        f"Geometric boundary area ≈{higal_area:.0f} deg²; actual maps/tile edges and masks follow HSA/IPAC products."
    )
    add_sources("higal", ["https://arxiv.org/abs/1604.05911"])
    s["mapSource"] = ["https://arxiv.org/abs/1604.05911", "https://www.ipac.caltech.edu/project/higal"]

    s = by_id["hers"]
    s["coverage"] = (
        "HerS covers 79 deg² of actual SPIRE imaging along SDSS Stripe 82 (Viero et al. 2014 abstract & §2), "
        "spanning RA 13°–37° (0h54m–2h24m), Dec −2° to +2°. Map draws the exact RA/Dec bounding envelope (~96 deg²) "
        "because HerS's 79 deg² net SPIRE footprint is non-rectangular; use HSA coverage maps for exact masks."
    )
    add_sources("hers", ["https://arxiv.org/abs/1308.4399"])

    s = by_id["vvv"]
    s["coverage"] = (
        f"Original VVV survey (2009–2015/DR4) covers ~562 deg²: VVV Bulge (l∈[−10.0°,+10.4°], b∈[−10.3°,+5.1°]) plus "
        f"VVV Disk (l∈[294.7°,350°], |b|≲2.25°) per Saito et al. 2024 (arXiv:2406.16646 §3). Map draws these exact official "
        f"region bounds (geometric union ≈{vvv_area:.0f} deg²), distinct from VVV+VVVX (~1,700 deg²)."
    )
    add_sources("vvv", ["https://arxiv.org/abs/2406.16646"])

    s = by_id["vvvx"]
    s["coverage"] = (
        f"VVVX extended the original VVV footprint from 562 to ~1,700 deg² in total combined VVV+VVVX area (Saito et al. 2024, "
        f"arXiv:2406.16646; observations completed in 2023): bulge extension (~480 deg² including VVV bulge) plus inner southern "
        f"plane from l = −130° to +20° (~1,170 deg² including VVV disk). Map draws the non-overlapping merged official region bounds "
        f"(≈{vvvx_area:.0f} deg² geometric area). This is the combined footprint, not pure VVVX-only additions."
    )
    add_sources("vvvx", ["https://arxiv.org/abs/2406.16646"])
    s["mapSource"] = ["https://arxiv.org/abs/2406.16646", "https://vvvsurvey.org/about/survey-area/"]

    s = by_id["lamost"]
    s["coverage"] = s["coverage"].rstrip(".") + f". Map shows the simplified δ ≳ −10° visibility envelope (≈{lamost_area:.0f} deg²), not the observed plate union area."

    s = by_id["pmn_gb6"]
    s["coverage"] = s["coverage"].rstrip(".") + f". Map draws the combined Dec envelope (−87.5° to +75°, ≈{pmn_area:.0f} deg²), not the area of either individual survey."

    s = by_id["act"]
    s["coverage"] = (
        "ACT survey sky coverage is commonly quoted around ~19,000 deg² depending on release and mask. "
        "Map shows the official CDS MOC of ACT DR5 f150 (150 GHz survey map), exact pixel sky fraction 0.4857 (≈20,036 deg²); "
        "this is DR5 map geometry while the survey entry release is ACT DR6 — use each product's own mask/weight for quantitative work."
    )
    add_sources("act", ["https://alasky.cds.unistra.fr/MocServer/query?ID=CDS/P/ACT/DR5/f150&get=record"])
    s["mapSource"] = ["https://alasky.cds.unistra.fr/MocServer/query?ID=CDS/P/ACT/DR5/f150&get=record", "https://lambda.gsfc.nasa.gov/product/act/actadv_prod_table.html"]

    # Clarify coverage text for surveys whose map now shows point-catalogue markers rather than exposure footprints.
    for sid, extra in [
        ("fermi_lat", " Note: map shows marker positions from a point-source catalogue MOC (not the all-sky instrument exposure footprint)."),
        ("artxc", " Note: map shows marker positions from the point-source catalogue MOC, not the continuous scanning exposure pattern."),
        ("asas_sn", " Note: map shows point-source catalogue MOC markers (source positions), not nightly exposure coverage."),
        ("first", " Map uses small source-position marker circles from the FIRST catalogue MOC (display symbols, not beam or exposure footprints); physical survey area is ~9,000–10,000 deg²."),
        ("2dfgrs", " Map uses small source-position marker circles from the 2dFGRS parent catalogue MOC (not the physical ~1,500 deg² strip footprint envelope)."),
    ]:
        if extra.strip() not in by_id[sid]["coverage"]:
            by_id[sid]["coverage"] = by_id[sid]["coverage"].rstrip(".") + "." + extra

    sp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Verified official-boundary geometries and survey texts updated successfully.")


if __name__ == "__main__":
    main()
