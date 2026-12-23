#!/usr/bin/env python3
"""Use the official NASA LAMBDA QUIJOTE MFI DR1 footprint mask for map geometry.

CDS HiPS image MOCs for QUIJOTE report moc_sky_fraction = 1 because unobserved map
pixels are background-filled, so they do not show the survey footprint. LAMBDA's
official mask_quijote_satband_ncp86_nside512.fits is applied to all DR1 maps.
Note its FITS header: ORDERING='RING', COORDSYS='G' (Galactic pixel frame!), so we
must ravel the column, convert RING->NESTED, and sample with Galactic (l, b).
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import healpy as hp
import numpy as np
from astropy.io import fits

ROOT = Path(__file__).resolve().parents[1]
LAMBDA_BASE = "https://lambda.gsfc.nasa.gov/data/suborbital/QUIJOTE/QUIJOTE-MFI-Release1"
MASK_FILE = "mask_quijote_satband_ncp86_nside512.fits"
ANALYSIS_MASK_FILE = "mask_quijote_ncp_lowdec_satband_nside512.fits"
MASK_URL = f"{LAMBDA_BASE}/masks/{MASK_FILE}"
ANALYSIS_MASK_URL = f"{LAMBDA_BASE}/masks/{ANALYSIS_MASK_FILE}"
LAMBDA_PAGE = "https://lambda.gsfc.nasa.gov/product/quijote/"

spec = importlib.util.spec_from_file_location("prepare_footprints", ROOT / "工具" / "prepare_footprints.py")
pf = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(pf)


def load_mask_nested(fname: str, url: str) -> tuple[np.ndarray, int, float]:
    cache_dir = ROOT / "缓存" / "quijote_masks" / fname.replace(".fits", "")
    cache_dir.mkdir(parents=True, exist_ok=True)
    f = cache_dir / fname
    if f.exists() and f.stat().st_size > 1000000:
        raw = f.read_bytes()
    else:
        raw = pf.get_with_retry(url, timeout=180).content
        if not raw.startswith(b"SIMPLE"):
            raise RuntimeError(f"QUIJOTE mask download is not FITS: {fname}")
        f.write_bytes(raw)
    with fits.open(f) as hdul:
        hdr = hdul[1].header
        nside = int(hdr["NSIDE"])
        ordering = str(hdr.get("ORDERING", "RING")).strip().upper()
        coord = str(hdr.get("COORDSYS", "G")).strip().upper()
        vals = np.asarray(hdul[1].data.field(0), dtype=float).ravel()
    if coord != "G":
        raise RuntimeError(f"Expected COORDSYS='G' Galactic mask for QUIJOTE, got {coord}")
    if len(vals) != hp.nside2npix(nside):
        raise RuntimeError(f"Unexpected QUIJOTE mask length {len(vals)}")
    m_ring = vals > 0.5
    m_nest = hp.reorder(m_ring, r2n=True) if ordering == "RING" else m_ring
    frac = float(m_nest.mean())
    return m_nest, nside, frac


def main() -> None:
    m_nest, nside, frac = load_mask_nested(MASK_FILE, MASK_URL)
    _, _, analysis_frac = load_mask_nested(ANALYSIS_MASK_FILE, ANALYSIS_MASK_URL)

    lons = np.linspace(-180.0, 180.0, pf.GRID_LON + 1)
    lats = np.linspace(-90.0, 90.0, pf.GRID_LAT)
    L, B = np.meshgrid(lons, lats)
    # Mask pixels are already in Galactic coordinates (COORDSYS='G').
    pixels = hp.ang2pix(nside, L, B, nest=True, lonlat=True)
    grid = m_nest[pixels]
    grid[:, -1] = grid[:, 0]
    groups, outers = pf.extract_polygon_groups(
        grid, apply_closing=False, eps=0.15, min_outer_area=0.2, min_hole_area=0.2
    )
    iou, drawn_frac = pf.groups_containment_metrics(groups, grid, sample_n=60000)

    note = (
        f"NASA LAMBDA 官方 QUIJOTE MFI DR1 发布图默认施加的足迹掩膜 mask_quijote_satband_ncp86_nside512.fits"
        f"（银道坐标系、RING 存储已正确转 NESTED；精确掩膜像素天区占比 {frac:.4f} = {frac * 41253:.0f} deg²，"
        f"图上简化多边形约 {drawn_frac * 41253:.0f} deg²，与栅格 IoU≈{iou:.4f}）。"
        "注意：这是公开图像默认 mask，不是仪器裸巡天极限（官方说明书给出 Teide 仰角>30° 裸巡天 >29,000 deg²），"
        "也不等同于排除更多低赤纬/北极天的 CMB 分析 mask。"
    )
    footprint = {
        "type": "polygons",
        "frame": "galactic",
        "method": "official-footprint",
        "note": note,
        "polygons": outers,
        "polygonGroups": groups,
        "singlePath": True,
        "skyFraction": round(frac, 6),
    }

    manual_path = ROOT / "源数据" / "manual_footprints.json"
    manual = json.loads(manual_path.read_text(encoding="utf-8"))
    manual["footprints"]["quijote"] = footprint
    manual_path.write_text(json.dumps(manual, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Remove QUIJOTE from MOC manifest because CDS HiPS MOCs cover the whole sky.
    manifest_path = ROOT / "源数据" / "footprint_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["entries"] = [e for e in manifest["entries"] if e["id"] != "quijote"]
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    surveys_path = ROOT / "源数据" / "surveys.json"
    payload = json.loads(surveys_path.read_text(encoding="utf-8"))
    for row in payload["surveys"]:
        if row["id"] != "quijote":
            continue
        row["mapPrecision"] = "official-footprint"
        row["mapMethod"] = "lambda-official-map-mask"
        row["mapNote"] = note
        row["mapSource"] = [MASK_URL, LAMBDA_PAGE]
        row["coverage"] = (
            f"QUIJOTE MFI DR1 distinguishes three areas: (1) raw visible sky reach from Teide at elevation >30° per official LAMBDA "
            f"Explanatory Supplement is >29,000 deg² (nominal-mode mapped area ~29,000 deg² in literature); (2) the default official map mask "
            f"(satband_ncp86, drawn on map) covers {frac * 41253:.0f} deg² (sky fraction {frac:.4f}); (3) the standard CMB analysis mask "
            f"mask_quijote_ncp_lowdec_satband (additionally cutting north-polar/low-declination regions) covers {analysis_frac * 41253:.0f} deg² "
            f"(sky fraction {analysis_frac:.4f}). CDS HiPS MOCs are full-sky due to background-filled pixels and are not used."
        )
        for u in [LAMBDA_PAGE, MASK_URL, f"{LAMBDA_BASE}/QUIJOTE_MFI_DR1_Explanatory_Supplement_v1.2.pdf", "https://arxiv.org/abs/2301.05116"]:
            if u not in row["sources"]:
                row["sources"].append(u)
    surveys_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"QUIJOTE LAMBDA official mask footprint saved: default mask={frac * 41253:.1f} deg² ({frac:.4f}), "
        f"analysis mask={analysis_frac * 41253:.1f} deg², drawn={drawn_frac * 41253:.0f} deg², IoU={iou:.4f}, groups={len(groups)}"
    )


if __name__ == "__main__":
    main()
