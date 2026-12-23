#!/usr/bin/env python3
"""Build ZTF's Galactic coverage geometry from the official IRSA DR25 exposure map.

Source: https://irsa.ipac.caltech.edu/data/ZTF/docs/releases/dr25/covmaps/sciimg_equcov_dr25_r.fits.gz
The official AIT image stores cumulative science-image exposure counts. We
inverse-project a uniform Galactic (l, b) grid onto the AIT image with wcslib
(wcs.set() called explicitly) and extract outer/hole rings with contourpy.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import astropy.units as u
from astropy.coordinates import SkyCoord
from astropy.io import fits
from astropy.wcs import WCS
import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates

ROOT = Path(__file__).resolve().parents[1]
CACHE_FILE = ROOT / "缓存" / "ztf_covmaps" / "sciimg_equcov_dr25_r.fits.gz"
URL = "https://irsa.ipac.caltech.edu/data/ZTF/docs/releases/dr25/covmaps/sciimg_equcov_dr25_r.fits.gz"
DOCS_URL = "https://irsa.ipac.caltech.edu/data/ZTF/docs/"

spec = importlib.util.spec_from_file_location("prepare_footprints", ROOT / "工具" / "prepare_footprints.py")
pf = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(pf)


def load_map(use_cache: bool = True) -> np.ndarray:
    if use_cache and CACHE_FILE.exists():
        with fits.open(CACHE_FILE) as hdul:
            return np.asarray(hdul[0].data, dtype=float)
    response = pf.get_with_retry(URL, timeout=60)
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_bytes(response.content)
    with fits.open(CACHE_FILE) as hdul:
        return np.asarray(hdul[0].data, dtype=float)


def main() -> None:
    data = load_map(use_cache=True)
    ny, nx = data.shape
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---AIT", "DEC--AIT"]
    w.wcs.crpix = [162.5, 80.5]
    w.wcs.cdelt = [-1.0, 1.0]
    w.wcs.crval = [0.0, 0.0]
    w.wcs.cunit = ["deg", "deg"]
    w.wcs.set()

    lons = np.linspace(-180.0, 180.0, pf.GRID_LON + 1)
    lats = np.linspace(-90.0, 90.0, pf.GRID_LAT)
    lon_grid, lat_grid = np.meshgrid(lons, lats)
    icrs = SkyCoord(lon_grid * u.deg, lat_grid * u.deg, frame="galactic").icrs
    wx, wy = np.asarray(w.all_world2pix(icrs.ra.deg, icrs.dec.deg, 0))
    wx_raw = np.nan_to_num(wx, nan=-999.0)
    wy_raw = np.nan_to_num(wy, nan=-999.0)
    wx_c = np.clip(wx_raw, 0.0, nx - 1.0)
    wy_c = np.clip(wy_raw, 0.0, ny - 1.0)
    values = map_coordinates(data, [wy_c, wx_c], order=1, mode="nearest")
    valid = (wx_raw >= -1.0) & (wx_raw <= nx) & (wy_raw >= -1.0) & (wy_raw <= ny)
    covered = np.where(valid, values, 0.0) >= 1.0
    covered[:, -1] = covered[:, 0]

    weights = np.broadcast_to(np.cos(np.deg2rad(lats))[:, None], covered.shape)
    sky_fraction = float(np.sum(weights * covered) / np.sum(weights))

    # Light smoothing merges sub-degree gaps between neighbouring ZTF fields.
    smoothed = gaussian_filter(covered.astype(float), sigma=(4.0, 4.0), mode="nearest")
    groups, outer_compat = pf.extract_polygon_groups(smoothed > 0.35, apply_closing=False, eps=0.35, min_outer_area=0.5, min_hole_area=25.0)
    note = (
        "ZTF DR25 官方 r 波段科学图像曝光覆盖图（IRSA sciimg_equcov_dr25_r.fits.gz，曝光次数 ≥ 1 像素）"
        "经 AIT WCS 反投影双线性采样到银道网格重建的 footprint；为显示做了平滑（小于 25 deg² 的细小内孔已合并）与简化，不是逐曝光完备度或检测灵敏度 mask。"
    )
    footprint = {
        "type": "polygons",
        "frame": "galactic",
        "method": "official-footprint",
        "note": note,
        "polygons": outer_compat,
        "polygonGroups": groups,
        "singlePath": True,
        "skyFraction": round(sky_fraction, 6),
    }

    manual_path = ROOT / "源数据" / "manual_footprints.json"
    manual = json.loads(manual_path.read_text(encoding="utf-8"))
    manual["footprints"]["ztf"] = footprint
    manual_path.write_text(json.dumps(manual, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    surveys_path = ROOT / "源数据" / "surveys.json"
    payload = json.loads(surveys_path.read_text(encoding="utf-8"))
    for row in payload["surveys"]:
        if row["id"] != "ztf":
            continue
        row["status"] = "Ongoing; cumulative IRSA releases (DR24 object catalogues, DR25 coverage maps on IRSA)"
        row["release"] = "IRSA DR24 catalogues / DR25 coverage maps"
        row["coverage"] = (
            f"ZTF public r-band science-image coverage from the official IRSA DR25 exposure map "
            f"(pixels with ≥1 exposure, ≈{sky_fraction * 41253:.0f} deg² including high-cadence, Galactic-plane and special public fields)."
        )
        row["mapPrecision"] = "official-footprint"
        row["mapMethod"] = "official-exposure-coverage-map"
        row["mapSource"] = [URL, DOCS_URL]
        row["mapNote"] = note
        for link in (URL, DOCS_URL):
            if link not in row["sources"]:
                row["sources"].append(link)
    surveys_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"ZTF footprint updated: skyFraction={sky_fraction:.4f} ({sky_fraction * 41253:.0f} deg²), groups={len(groups)}")


if __name__ == "__main__":
    main()
