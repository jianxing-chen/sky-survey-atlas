#!/usr/bin/env python3
"""Add SMASH DR2 from official Astro Data Lab field table (197 fields, 480 deg²).

Official page: https://datalab.noirlab.edu/data/smash
Official table: smash_dr2.field (197 rows, exact RA/Dec field centres, TAP endpoint
https://datalab.noirlab.edu/tap/sync). SMASH DR2 covers 480 deg² of actual ugriz imaging
distributed across discrete fields spanning ~2,400 deg². We draw 197 equal-area discs
at the exact official field centres, calibrating disc radius so their union area equals
480 deg², and state explicitly that discs are field envelopes, not exact hex footprints.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import math
import time
from pathlib import Path

import numpy as np
import healpy as hp
import requests
from astropy.coordinates import SkyCoord
import astropy.units as u

ROOT = Path(__file__).resolve().parents[1]
PAGE_URL = "https://datalab.noirlab.edu/data/smash"
TAP_SYNC = "https://datalab.noirlab.edu/tap/sync"
MAP_IMG_URL = "https://content.datalab.noirlab.edu/uploads/smash_map_dr2_edb3c52f80.jpg"
CACHE_CSV = ROOT / "缓存" / "smash_official" / "smash_dr2_field.csv"

spec = importlib.util.spec_from_file_location("prepare_footprints", ROOT / "工具" / "prepare_footprints.py")
pf = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(pf)


def load_fields() -> list[dict]:
    if CACHE_CSV.exists():
        rows = list(csv.DictReader(CACHE_CSV.read_text(encoding="utf-8").splitlines()))
        if len(rows) >= 190 and "ra" in rows[0] and "dec" in rows[0]:
            return rows
    CACHE_CSV.parent.mkdir(parents=True, exist_ok=True)
    query = "SELECT name, ra, dec, nchips, nexp, nobj FROM smash_dr2.field"
    for attempt in range(15):
        try:
            resp = requests.post(
                TAP_SYNC,
                data={"REQUEST": "doQuery", "LANG": "ADQL", "QUERY": query, "FORMAT": "csv"},
                timeout=25,
            )
            lines = resp.text.splitlines()
            if resp.status_code == 200 and lines and lines[0].startswith("name,") and len(lines) >= 190:
                CACHE_CSV.write_text(resp.text, encoding="utf-8")
                return list(csv.DictReader(lines))
        except Exception:
            pass
        time.sleep(3.0 + attempt * 1.5)
    raise RuntimeError("Could not fetch smash_dr2.field from Astro Data Lab TAP")


class DiscAreaModel:
    """Fast exact-on-sphere union area of discs around field centres.

    Uses equal-area HEALPix nside=1024 pixels restricted to the vicinity of fields
    (a few tens of thousands of pixels). Angular distances are computed in ICRS,
    which is rotation-invariant on the sphere (no projection distortion).
    """

    def __init__(self, ra: np.ndarray, dec: np.ndarray, max_search_r: float = 2.3):
        self.ra = ra
        self.dec = dec
        nside = 1024
        npix = hp.nside2npix(nside)
        pix_area = hp.nside2pixarea(nside, degrees=True)
        # Select all pixel centres within max_search_r of any field centre (in ICRS).
        # Build via angular distance in chunks over all sky pixels (vectorized per chunk).
        keep = np.zeros(npix, dtype=bool)
        sin_t = np.sin(np.deg2rad(dec))[:, None]
        cos_t = np.cos(np.deg2rad(dec))[:, None]
        cosr = math.cos(math.radians(max_search_r))
        for start in range(0, npix, 50_000):
            end = min(npix, start + 50_000)
            pra, pdec = hp.pix2ang(nside, np.arange(start, end), nest=False, lonlat=True)
            pl = np.deg2rad(np.asarray(pdec))
            pr = np.deg2rad(np.asarray(pra))
            s_pl = np.sin(pl)[None, :]
            c_pl = np.cos(pl)[None, :]
            cr = np.cos(pr)[None, :]
            sr = np.sin(pr)[None, :]
            # cos angular distance = s_pl*s_t + c_pl*c_t*cos(pr - r_t)
            cos_d = s_pl * sin_t + c_pl * cos_t * (cr * np.cos(np.deg2rad(ra))[:, None] + sr * np.sin(np.deg2rad(ra))[:, None])
            keep[start:end] = np.any(cos_d >= cosr, axis=0)
        idx = np.flatnonzero(keep)
        self.p_ra_rad = np.deg2rad(hp.pix2ang(nside, idx, nest=False, lonlat=True)[0])
        self.p_dec_rad = np.deg2rad(hp.pix2ang(nside, idx, nest=False, lonlat=True)[1])
        self.cos_pdec = np.cos(self.p_dec_rad)
        self.sin_pdec = np.sin(self.p_dec_rad)
        self.pix_area = pix_area
        # Precompute per-centre trig and pixel index subsets near each centre for extra speed
        self.per_center = []
        for lon, lat in zip(ra, dec):
            a = math.radians(lon)
            d = math.radians(lat)
            sub = np.abs(self.p_dec_rad - d) <= math.radians(max_search_r + 0.2)
            sel = np.flatnonzero(sub)
            sel = sel[np.abs(((np.degrees(self.p_ra_rad[sel]) - lon + 180) % 360) - 180) <= (max_search_r * 2 + 2)]
            self.per_center.append((math.cos(a), math.sin(a), math.cos(d), math.sin(d), sel))

    def union_area(self, radius_deg: float) -> float:
        cosr = math.cos(math.radians(radius_deg))
        inside = np.zeros(len(self.p_dec_rad), dtype=bool)
        for ca, sa, cd, sd, sel in self.per_center:
            if not len(sel):
                continue
            sub = sd * self.sin_pdec[sel] + cd * self.cos_pdec[sel] * (np.cos(self.p_ra_rad[sel]) * ca + np.sin(self.p_ra_rad[sel]) * sa)
            inside[sel] |= sub >= cosr
        return float(inside.sum()) * self.pix_area


def main() -> None:
    rows = load_fields()
    ra = np.array([float(r["ra"]) for r in rows], dtype=float)
    dec = np.array([float(r["dec"]) for r in rows], dtype=float)
    gal = SkyCoord(ra * u.deg, dec * u.deg, frame="icrs").galactic
    l_gal = np.mod(np.asarray(gal.l.deg, dtype=float), 360.0)
    b_gal = np.asarray(gal.b.deg, dtype=float)

    # Bisect disc radius so union area matches official 480 deg² (accounting for slight overlap).
    model = DiscAreaModel(ra, dec)
    target_area = 480.0
    lo, hi = 0.3, 2.0
    for _ in range(18):
        mid = 0.5 * (lo + hi)
        a = model.union_area(mid)
        if a < target_area:
            lo = mid
        else:
            hi = mid
    r_disc = round(0.5 * (lo + hi), 4)
    union_a = model.union_area(r_disc)

    circles = [[round(float(l), 4), round(float(b), 4), r_disc] for l, b in zip(l_gal.tolist(), b_gal.tolist())]
    note = (
        f"由 NOIRLab Astro Data Lab 官方 TAP 的 SMASH DR2 场表 smash_dr2.field（{len(rows)} 个场精确 J2000 中心）"
        f"转换为银道坐标后，以等面积示意圆盘绘制（每盘半径 {r_disc}°，{len(rows)} 盘并集球面面积约 {union_a:.1f} deg²，校准到官方实际成像总面积 480 deg²）。"
        "圆盘仅代表各 DECam 场的位置与平均有效面积包络，不是精确六边形视场轮廓或曝光 mask；"
        "197 个离散场散布在约 2,400 deg² 区域内（麦哲伦云周围及外围流区域），并非连续覆盖。"
    )
    footprint = {
        "type": "circles",
        "frame": "galactic",
        "method": "official-footprint",
        "note": note,
        "circles": circles,
        "skyFraction": round(480.0 / 41253.0, 6),
    }

    manual_path = ROOT / "源数据" / "manual_footprints.json"
    manual = json.loads(manual_path.read_text(encoding="utf-8"))
    manual["footprints"]["smash"] = footprint
    manual_path.write_text(json.dumps(manual, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    record = {
        "id": "smash",
        "name": "Survey of the Magellanic Stellar History",
        "nameZh": "麦哲伦恒星历史巡天",
        "shortName": "SMASH",
        "aliases": ["SMASH", "Survey of the Magellanic Stellar History"],
        "familyId": "smash",
        "band": "u g r i z optical imaging",
        "bandGroup": ["optical"],
        "wavelength": {"combined_nm": [320, 1050]},
        "dataTypes": ["photometry", "imaging", "star formation histories"],
        "dataCategories": ["imaging", "photometry"],
        "status": "SMASH DR2 public on NOIRLab Astro Data Lab (all 197 fields); DR1 also public",
        "statusGroup": "completed",
        "originalGoal": (
            "Map broadly distributed, low surface brightness stellar populations associated with the Magellanic Clouds' stellar halos, "
            "tidal debris, Magellanic Stream/Leading Arm, and spatially resolved star formation histories."
        ),
        "summary": "用 DECam 以 ugriz 深测光观测麦哲伦系晕与潮汐结构的独立巡天；DR2 发布 197 个场、480 deg² 实际成像、约 3.6 亿源。",
        "coverage": (
            "SMASH DR2 publicly releases 197 fields (5,982 DECam exposures) with 480 deg² of actual ugriz imaging distributed across discrete fields "
            "spanning ~2,400 deg² around and surrounding the Magellanic Clouds (some DR1 fields excluded/updated between releases: DR1 had 61 fields). "
            f"Map draws the {len(rows)} official smash_dr2.field positions as area-equivalent discs of union area ≈{union_a:.0f} deg² (field envelopes, not exact hex footprints)."
        ),
        "coverageClass": "discrete Magellanic fields",
        "depth": {
            "ugriz_5sigma_mag": {"u": 23.9, "g": 24.8, "r": 24.5, "i": 24.2, "z": 23.5},
        },
        "resolution": {
            "DECam_pixel_arcsec": 0.263,
            "seeing_fwhm_arcsec_ugriz": {"u": 1.22, "g": 1.13, "r": 1.01, "i": 0.95, "z": 0.90},
        },
        "volume": "360,201,921 mean objects (object/deep ~357.4M) and 4,155,114,664 individual source measurements in DR2; 5,982 exposures",
        "release": "SMASH DR2 (smash_dr2 schema; DR1 also public)",
        "products": [
            "object mean photometry table (smash_dr2.object, 360,201,921 rows)",
            "deep-exposure mean table (smash_dr2.deep)",
            "individual source measurements (smash_dr2.source, ~4.16 billion rows)",
            "field summary table (smash_dr2.field, 197 rows), exposure and chip metadata tables",
            "crossmatches with Gaia DR2, 2MASS and AllWISE (xmatch and x1p5 tables)",
            "science VAC/results including star formation histories and Hydra II, SMASH 1 studies",
        ],
        "facility": "CTIO Blanco 4 m Telescope + Dark Energy Camera (DECam)",
        "facilityType": "ground optical imager",
        "years": "2013–2018 (survey observations; DR1 and DR2 public releases)",
        "bestFor": [
            "麦哲伦系恒星晕与外盘结构",
            "麦哲伦流与引导臂恒星成分搜寻",
            "矮星系与麦哲伦周边子结构发现（如 Hydra II）",
            "麦哲伦系空间分辨恒星形成历史",
            "深场 ugriz 多波段测光研究",
        ],
        "quickStart": [
            "打开官方 SMASH 页面 https://datalab.noirlab.edu/data/smash 查看 DR2 表结构与访问入口。",
            "通过 Astro Data Lab Table Browser（smash_dr2.object、smash_dr2.deep、smash_dr2.field）或 TAP（https://datalab.noirlab.edu/tap）运行 ADQL 查询，优先用 object/deep 均值表而非直接扫 source 全表。",
            "交叉匹配利用官方 xmatch / x1p5 表（已与 Gaia DR2、2MASS、AllWISE 匹配），避免自行重复大表 join。",
            "在 Data Lab Notebook 参考官方示例 notebook（DwarfGalaxiesInSmash.ipynb）与 SMASH 网站 https://smashsurvey.github.io/。",
        ],
        "cautions": [
            "覆盖是分立场采样（480 deg² 成像散布在约 2,400 deg² 区域），场之间有大片未观测间隙；图上圆盘为面积等效包络，不可当作精确视场 mask。",
            "官方按视场平均的对象表 object 与按最深曝光的对象表 deep、以及单次测量表 source 口径不同；后两种文件量很大（>40 亿行），查询需加分区/空间限制。",
            "DR2 包含 197 场（官方文字说明其中部分为子巡天样本与最深曝光组合），与 DR1（61 场）场集不同，不要混用 DR1/DR2 星表。",
            "场中心图不含覆盖完备度与测光误差信息，测光定标误差约 1.3%、测光精度 u ~1%、griz ~0.5–0.7%（官方页面给出），精细恒星形成历史需回到官方完整星表与红化校正。",
        ],
        "access": [
            PAGE_URL,
            "https://datalab.noirlab.edu/tap",
            "https://datalab.noirlab.edu/data-explorer?showTable=smash_dr2.object",
        ],
        "sources": [
            PAGE_URL,
            "https://smashsurvey.github.io/",
            "https://arxiv.org/abs/1701.00502",
            "https://arxiv.org/abs/2011.13943",
        ],
        "mapSource": [PAGE_URL, "https://datalab.noirlab.edu/tap"],
        "mapPrecision": "official-footprint",
        "mapMethod": "official-dr2-field-table-discs",
        "mapNote": note,
        "keywords": ["optical", "photometry", "imaging", "magellanic-clouds", "stellar-halo", "star-formation-history", "tidal-debris"],
        "publicationState": "published",
    }

    surveys_path = ROOT / "源数据" / "surveys.json"
    payload = json.loads(surveys_path.read_text(encoding="utf-8"))
    payload["surveys"] = [r for r in payload["surveys"] if r["id"] != "smash"]
    payload["surveys"].append(record)
    surveys_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"SMASH record added: {len(rows)} fields, disc radius={r_disc} deg, union area={union_a:.2f} deg², b range=[{b_gal.min():.1f}, {b_gal.max():.1f}]")


if __name__ == "__main__":
    main()
