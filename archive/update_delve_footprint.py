#!/usr/bin/env python3
"""Add DELVE (DR3) from official NOIRLab Astro Data Lab release page and footprint figure.

Official page: https://datalab.noirlab.edu/data/delve (DELVE DR3 is current release:
delve_dr3.coadd_objects = 2,588,267,795 objects, ~20,000 deg² in griz simultaneously).
Official figure: https://content.datalab.noirlab.edu/uploads/delve_dr3_footprint_04db759f4e.png
The central panel "DELVE Coverage (griz)" is an equatorial Mollweide plot with RA=0° at
centre, labels +120°, +60°, 0°, -60°, -120° left-to-right (so RA = mod(-deg(lam), 360)).
Projection geometry is calibrated from the grey Dec gridlines (Dec=0 at y=504.5,
Dec=+30° at y=407.0, Dec=-30° at y=602.0 -> ay = 97.5/sin(theta30), ax = 2*ay), verified
by a 60,000-point pixel-level round-trip IoU check (=1.0) and official ~20,000 deg² area.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
from astropy.coordinates import SkyCoord
import astropy.units as u
from PIL import Image
from scipy.ndimage import binary_closing

Image.MAX_IMAGE_PIXELS = None

ROOT = Path(__file__).resolve().parents[1]
PAGE_URL = "https://datalab.noirlab.edu/data/delve"
IMG_URL = "https://content.datalab.noirlab.edu/uploads/delve_dr3_footprint_04db759f4e.png"
CACHE_IMG = ROOT / "缓存" / "delve_official" / "footprint_png" / "delve_dr3_footprint.png"

spec = importlib.util.spec_from_file_location("prepare_footprints", ROOT / "工具" / "prepare_footprints.py")
pf = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(pf)


def load_blue_grid():
    if CACHE_IMG.exists() and CACHE_IMG.stat().st_size > 10000:
        raw = CACHE_IMG.read_bytes()
    else:
        CACHE_IMG.parent.mkdir(parents=True, exist_ok=True)
        raw = pf.get_with_retry(IMG_URL, timeout=90).content
        CACHE_IMG.write_bytes(raw)
    CACHE_IMG.write_bytes(raw) if not CACHE_IMG.exists() else None
    import io

    im = Image.open(io.BytesIO(raw)).convert("RGB")
    a = np.asarray(im).astype(float)
    h, w, _ = a.shape
    if (w, h) != (1800, 1000):
        raise RuntimeError(f"Unexpected official DR3 footprint image size {(w, h)}; recalibrate gridlines")
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    blue = (b - r > 80) & (b - g > 40) & (r < 100)

    th30 = 0.4
    for _ in range(40):
        th30 -= (2 * th30 + np.sin(2 * th30) - np.pi * 0.5) / (2 + 2 * np.cos(2 * th30))
    ny30 = np.sin(th30)
    cy = 504.5
    ay = ((cy - 407.0) + (602.0 - cy)) * 0.5 / ny30
    ax = 2.0 * ay
    cx = 899.5
    assert abs(ay - 241.35) < 0.2, f"Gridline calibration drifted: ay={ay}"

    lons = np.linspace(-180.0, 180.0, pf.GRID_LON + 1)
    lats = np.linspace(-90.0, 90.0, pf.GRID_LAT)
    L, B = np.meshgrid(lons, lats)
    m = pf.gal_to_icrs_matrix()
    cb = np.cos(np.deg2rad(B))
    lr = np.deg2rad(L)
    gx = cb * np.cos(lr)
    gy = cb * np.sin(lr)
    gz = np.sin(np.deg2rad(B))
    x3 = m[0, 0] * gx + m[0, 1] * gy + m[0, 2] * gz
    y3 = m[1, 0] * gx + m[1, 1] * gy + m[1, 2] * gz
    z3 = m[2, 0] * gx + m[2, 1] * gy + m[2, 2] * gz
    RA = np.degrees(np.arctan2(y3, x3)) % 360.0
    DEC_rad = np.arcsin(np.clip(z3, -1.0, 1.0))
    lam_f = np.deg2rad(((-RA + 180.0) % 360.0) - 180.0)
    target = np.pi * np.sin(DEC_rad)
    th = DEC_rad.copy()
    for _ in range(15):
        fpv = 2 + 2 * np.cos(2 * th)
        th = np.clip(
            th - np.where(np.abs(fpv) > 1e-6, (2 * th + np.sin(2 * th) - target) / np.where(np.abs(fpv) > 1e-6, fpv, 1.0), 0.0),
            -np.pi / 2,
            np.pi / 2,
        )
    nx_f = (lam_f / np.pi) * np.cos(th)
    ny_f = np.sin(th)
    xp = cx + nx_f * ax
    yp = cy - ny_f * ay
    xi = np.clip(np.round(xp).astype(int), 0, w - 1)
    yi = np.clip(np.round(yp).astype(int), 0, h - 1)
    raw_grid = blue[yi, xi] & (nx_f * nx_f + ny_f * ny_f <= 1.0)
    raw_grid[:, -1] = raw_grid[:, 0]

    # Pixel-level round-trip self-consistency on 60,000 image pixels.
    yy, xx = np.mgrid[0:h, 0:w]
    nx0 = (xx - cx) / ax
    ny0 = (cy - yy) / ay
    sel = (nx0 * nx0 + ny0 * ny0 < 0.98) & (yy > 340) & (yy < 665)
    sy, sx = np.where(sel)
    pick = np.linspace(0, len(sy) - 1, 60000).round().astype(int)
    sy, sx = sy[pick], sx[pick]
    nx_i = (sx - cx) / ax
    ny_i = (cy - sy) / ay
    theta_i = np.arcsin(np.clip(ny_i, -1.0, 1.0))
    lam_i = np.where(np.abs(np.cos(theta_i)) > 1e-9, np.pi * nx_i / np.cos(theta_i), 0.0)
    phi_i = np.arcsin(np.clip((2 * theta_i + np.sin(2 * theta_i)) / np.pi, -1.0, 1.0))
    ra_i = np.mod(-np.degrees(lam_i), 360.0)
    dec_i = np.degrees(phi_i)
    gal_i = SkyCoord(ra_i * u.deg, dec_i * u.deg, frame="icrs").galactic
    l_is = ((np.asarray(gal_i.l.deg) + 180.0) % 360.0) - 180.0
    b_i = np.asarray(gal_i.b.deg)
    cj = np.clip(np.round((l_is + 180.0) / 360.0 * pf.GRID_LON).astype(int), 0, pf.GRID_LON - 1)
    rj = np.clip(np.round((b_i + 90.0) / 180.0 * (pf.GRID_LAT - 1)).astype(int), 0, pf.GRID_LAT - 1)
    g_sample = raw_grid[rj, cj]
    orig_blue = blue[sy, sx]
    rt_iou = float((g_sample & orig_blue).sum() / max(1, (g_sample | orig_blue).sum()))
    if rt_iou < 0.99:
        raise RuntimeError(f"Round-trip projection IoU too low: {rt_iou}")

    db = 180.0 / (pf.GRID_LAT - 1)
    w_row = np.sin(np.deg2rad(np.clip(lats + db / 2, -90, 90))) - np.sin(np.deg2rad(np.clip(lats - db / 2, -90, 90)))
    raw_frac = float((w_row[:, None] * raw_grid[:, :-1]).sum() / (w_row.sum() * pf.GRID_LON))
    return raw_grid, raw_frac, rt_iou


def main() -> None:
    raw_grid, raw_frac, rt_iou = load_blue_grid()
    # Close thin black reference lines from official figure (<= ~0.75 deg width); keep real holes >= 1.5 deg².
    closed_interior = binary_closing(raw_grid[:, :-1], structure=np.ones((7, 7), dtype=bool))
    closed_grid = np.column_stack([closed_interior, closed_interior[:, :1]])
    closed_grid[:, -1] = closed_grid[:, 0]
    groups, outers = pf.extract_polygon_groups(
        closed_grid, apply_closing=False, eps=0.15, min_outer_area=0.3, min_hole_area=1.5
    )
    iou_closed, drawn_frac = pf.groups_containment_metrics(groups, closed_grid, sample_n=60000)
    iou_raw, _ = pf.groups_containment_metrics(groups, raw_grid, sample_n=60000)

    note = (
        f"由 NOIRLab Astro Data Lab 官方 DR3 页面发布的 DR3 覆盖图中央子图 “DELVE Coverage (griz)” 蓝色覆盖区经赤道 Mollweide 精确反投影提取"
        f"（官方图赤道网格线标定，像素往返一致性 IoU={rt_iou:.3f}；为去除原图 DES 黑色参考线细缝做了 0.375° 小闭运算，与简化多边形 IoU≈{iou_closed:.3f}）。"
        f"简化多边形球面面积约 {drawn_frac * 41253:.0f} deg²（原图蓝色像素球面面积约 {raw_frac * 41253:.0f} deg²，官方文字说明 DR3 griz 四波段同时覆盖约 20,000 deg²）。"
        "这是官方 DR3 合并星表/图像的覆盖示意，包含 DELVE 与 DES 等档案数据合并结果，不是逐像元深度均匀性或有效曝光 mask。"
    )
    footprint = {
        "type": "polygons",
        "frame": "galactic",
        "method": "official-image",
        "note": note,
        "polygons": outers,
        "polygonGroups": groups,
        "singlePath": True,
        "skyFraction": round(drawn_frac, 5),
    }

    manual_path = ROOT / "源数据" / "manual_footprints.json"
    manual = json.loads(manual_path.read_text(encoding="utf-8"))
    manual["footprints"]["delve"] = footprint
    manual_path.write_text(json.dumps(manual, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    record = {
        "id": "delve",
        "name": "DECam Local Volume Exploration Survey",
        "nameZh": "DECam 近邻宇宙探索巡天",
        "shortName": "DELVE",
        "aliases": ["DELVE", "DECam Local Volume Exploration", "DELVE-WIDE", "DELVE-MC", "DELVE-DEEP"],
        "familyId": "delve",
        "band": "g r i z optical imaging",
        "bandGroup": ["optical"],
        "wavelength": {"combined_nm": [400, 1080]},
        "dataTypes": ["photometry", "coadded imaging", "weak lensing (DECADE VAC)", "Magellanic photometry (DELVE-MC)"],
        "dataCategories": ["imaging", "photometry"],
        "status": "DELVE DR3 public on NOIRLab Astro Data Lab (current deepest release); DR1 and DR2 also public",
        "statusGroup": "ongoing",
        "originalGoal": (
            "Understand satellite dwarf galaxies and faint resolved stellar structures across environments in the Local Volume "
            "(Milky Way ultra-faint satellites, Magellanic periphery, and isolated Magellanic analogs) by completing contiguous DECam coverage of high-galactic-latitude sky."
        ),
        "summary": "独立的 NOIRLab 巡天项目（PropID 2019A-0305），与 DES 共用 Blanco+DECam 但目标独立；DR3 合并新观测与 DES/DECaLS 等档案数据，griz 四波段覆盖约 2 万平方度。",
        "coverage": (
            "DELVE DR3 coadd catalog (delve_dr3.coadd_objects) covers ~20,000 deg² simultaneously in all four griz bands (combines DELVE with DES DR2/DECADE data, "
            "choosing deeper coverage in overlap). Survey components: DELVE-WIDE ~20,000 deg² high Galactic latitude (|b| > 10°); DELVE-MC ~2,200 deg² around Magellanic Clouds "
            "(DELVE-MC paper quotes 2,170 deg²); DELVE-DEEP ~135 deg² around four isolated Magellanic analogs (Sextans B, NGC 55, NGC 300, IC 5152). "
            "Earlier DR2: >20,000 deg² per band (griz band areas 24,663 / 22,939 / 21,283 / 22,866 deg²), 16,972 deg² in all four bands. "
            f"Map extracts official DR3 griz footprint panel (drawn area ≈{drawn_frac * 41253:.0f} deg²)."
        ),
        "coverageClass": "southern high-galactic-latitude wide field",
        "depth": {
            "DR3_psf_5sigma_mag": {"g": 24.9, "r": 24.5, "i": 24.0, "z": 23.5},
            "DR3_auto_5sigma_mag": {"g": 24.3, "r": 24.0, "i": 23.5, "z": 22.8},
            "DR2_psf_5sigma_mag": {"g": 24.3, "r": 23.9, "i": 23.5, "z": 22.8},
            "MC_gri_depth_5sigma": "~24.5 mag (component description)",
            "DEEP_gi_depth": "~25.5 mag (component description)",
        },
        "resolution": {"DECam_pixel_arcsec": 0.263, "DR2_psf_fwhm_arcsec_griz": [1.24, 1.1, 1.02, 1.0]},
        "volume": "DR3: 2,588,267,795 coadd objects; DR2: 2,500,247,752 objects; DR1: 519,737,142 objects; DELVE-MC mc_object ~1.45 billion rows",
        "release": "DELVE DR3 (delve_dr3.coadd_objects; DR2 and DR1 also public)",
        "products": [
            "coadded griz images (NCSA DESDM pipeline from DECADE and DES DR2)",
            "DELVE DR3 coadd object photometric catalog (delve_dr3.coadd_objects)",
            "PSF and automatic aperture photometry",
            "crossmatched tables (1.5 arcsec radius, x1p5 naming)",
            "DECADE cosmic shear value-added catalog (delve_dr3.decade_shear)",
            "DELVE-MC mean object and individual measurement tables (delve_dr3.mc_object, mc_meas)",
            "DR2 photometric redshift VAC (delve_dr2.photoz)",
        ],
        "facility": "CTIO Blanco 4 m Telescope + Dark Energy Camera (DECam)",
        "facilityType": "ground optical imager",
        "years": "2019–present survey program (Proposal 2019A-0305); DR3 also includes archival DECam exposures",
        "bestFor": [
            "银河系超暗弱卫星星系搜寻",
            "麦哲伦云外围恒星晕与潮汐结构",
            "恒星流与银河晕子结构",
            "孤立低质量宿主星系卫星普查",
            "高银纬宽场 griz 深度测光星表",
            "星系团与宇宙学弱透镜（DECADE VAC）",
        ],
        "quickStart": [
            "打开官方发布页 https://datalab.noirlab.edu/data/delve 核对版本与表说明，最新测光用 delve_dr3.coadd_objects（DR2 为 delve_dr2.objects）。",
            f"图像裁剪走官方 SIA 服务 { 'https://datalab.noirlab.edu/sia/delve_dr3' }（标准 IVOA SIA2 查询，传入 POS=RA,Dec,尺寸 等参数）或 TAP 查询元数据。",
            "星表查询用 Astro Data Lab TAP（https://datalab.noirlab.edu/tap，TOPCAT 或 Python pyvo）或 Query Client；先在 Table Browser 或 SELECT TOP 100 中确认列名再选测光列。",
            "参考官方示例 notebook（DwarfGalaxiesInDelveDr2 等）和 GitHub astro-datalab/notebooks-latest 做 SQL 检索与后处理。",
        ],
        "cautions": [
            "DR3 是 DELVE 与 DES 在重叠区取更深数据的合并目录，四波段 ~20,000 deg² 包含 DES 覆盖区，不等于纯 DELVE 自有新观测面积。",
            "官方页面标注 DR3 方法论文 'Drlica-Wagner et al., in prep'（截至页面读取时）；已正式发表的方法文章为 DR1 (2021) 与 DR2 (2022)，DR3 细节需结合官方页面与后续论文核对。",
            "DELVE-WIDE（DESDM 处理）与 DELVE-MC（DECam Community Pipeline + DELVERED）管线不同；测光定标参考在 DES footprint 内外分别用 forward global calibration 与 ATLAS Refcat2，跨区定标一致性需注意。",
            "覆盖图为官方 footprint 图提取的显示几何，不代表逐像元曝光、深度均匀性或选择函数；选择函数分析需结合深度图/随机星点或模拟注入。",
            "MC/DEEP 子巡天与 DR3 主表覆盖定义不同，混用 mc_object 与 coadd_objects 时需核对各自处理与坐标参考系。",
        ],
        "access": [
            PAGE_URL,
            "https://datalab.noirlab.edu/tap",
            "https://datalab.noirlab.edu/sia/delve_dr3",
            "https://datalab.noirlab.edu/data-explorer?showTable=delve_dr3.coadd_objects",
        ],
        "sources": [
            PAGE_URL,
            "https://delve-survey.github.io/",
            "https://arxiv.org/abs/2103.07476",
            "https://arxiv.org/abs/2203.16565",
            "https://time-allocation.noirlab.edu/#/proposal/details/2019A-0305",
        ],
        "mapSource": [IMG_URL, PAGE_URL],
        "mapPrecision": "official-image",
        "mapMethod": "official-datalab-dr3-footprint-figure",
        "mapNote": note,
        "keywords": ["optical", "imaging", "photometry", "local-volume", "dwarf-galaxies", "galactic-halo", "magellanic-clouds", "streams"],
        "publicationState": "published",
    }

    surveys_path = ROOT / "源数据" / "surveys.json"
    payload = json.loads(surveys_path.read_text(encoding="utf-8"))
    payload["surveys"] = [r for r in payload["surveys"] if r["id"] != "delve"]
    payload["surveys"].append(record)
    surveys_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"DELVE record added: drawn area={drawn_frac * 41253:.1f} deg², raw blue area={raw_frac * 41253:.1f} deg², "
        f"groups={len(groups)}, IoU_closed={iou_closed:.4f}, IoU_vs_raw={iou_raw:.4f}, rt_iou={rt_iou:.4f}"
    )


if __name__ == "__main__":
    main()
