#!/usr/bin/env python3
"""Rebuild K2's full C0–C19 footprint from official MAST per-campaign FFI MOCs."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = ROOT / "缓存" / "k2_footprints"
BASE_URL = "https://archive.stsci.edu/missions/k2/ffi_footprints"

spec = importlib.util.spec_from_file_location("prepare_footprints", ROOT / "工具" / "prepare_footprints.py")
pf = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(pf)


def orders_from_uniq(uniq) -> dict[int, np.ndarray]:
    orders: dict[int, list[int]] = {}
    for value in uniq:
        o, p = pf.uniq_to_order_ipix(value)
        orders.setdefault(o, []).append(p)
    return {o: np.asarray(v, dtype=np.int64) for o, v in orders.items()}


def main() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    merged: dict[int, np.ndarray] = {}
    for c in range(20):
        cc = f"{c:02d}"
        url = f"{BASE_URL}/k2-footprint-c{cc}.moc"
        cache = CACHE_DIR / f"k2-footprint-c{cc}.moc"
        if cache.exists():
            raw = cache.read_bytes()
        else:
            raw = pf.get_with_retry(url, timeout=120).content
            cache.write_bytes(raw)
        if not raw.startswith(b"SIMPLE"):
            raise RuntimeError(f"K2 campaign C{c} response is not FITS: {raw[:60]!r}")
        uniq = pf.parse_fits_moc(raw)
        pf.merge_orders(merged, orders_from_uniq(uniq))

    frac = pf.orders_sky_fraction(merged)
    mask = pf.orders_to_mask(merged, pf.TARGET_NSIDE)
    grid = pf.sample_grid(mask)
    groups, outer_compat = pf.extract_polygon_groups(
        grid, apply_closing=False, eps=0.12, min_outer_area=0.05, min_hole_area=0.05
    )
    iou, drawn_frac = pf.groups_containment_metrics(groups, grid, sample_n=60000)
    note = (
        f"K2 全部 20 个已执行观测 Campaign（C0–C19）官方 FFI footprint MOC（MAST ffi_footprints）逐像素取并集；"
        f"精确并集天区面积 {frac * 41253:.1f} deg²（占全天 {frac * 100:.2f}%），简化轮廓球面面积 {drawn_frac * 41253:.0f} deg²"
        f"（与栅格 IoU≈{iou:.3f}）。各 Campaign 沿黄道带分布且部分重叠，非连续全天覆盖。"
    )
    footprint = {
        "type": "polygons",
        "frame": "galactic",
        "method": "official-footprint",
        "note": note,
        "polygons": outer_compat,
        "polygonGroups": groups,
        "singlePath": True,
        "skyFraction": round(frac, 6),
    }

    manual_path = ROOT / "源数据" / "manual_footprints.json"
    manual = json.loads(manual_path.read_text(encoding="utf-8"))
    manual["footprints"]["k2"] = footprint
    manual_path.write_text(json.dumps(manual, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    manifest_path = ROOT / "源数据" / "footprint_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["entries"] = [e for e in manifest["entries"] if e["id"] != "k2"]
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    surveys_path = ROOT / "源数据" / "surveys.json"
    payload = json.loads(surveys_path.read_text(encoding="utf-8"))
    for row in payload["surveys"]:
        if row["id"] != "k2":
            continue
        row["mapPrecision"] = "official-footprint"
        row["mapMethod"] = "official-campaign-moc-union"
        row["mapNote"] = note
        row["mapSource"] = [f"{BASE_URL}/", "https://archive.stsci.edu/missions/k2"]
        row["coverage"] = (
            f"K2 observed Campaigns C0–C19 along the ecliptic (union of official MAST FFI footprint MOCs, "
            f"≈{frac * 41253:.0f} deg² unique sky area); campaign fields differ and partly overlap."
        )
        if f"{BASE_URL}/" not in row["sources"]:
            row["sources"].append(f"{BASE_URL}/")
    surveys_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"K2 full C0–C19 union updated: area={frac * 41253:.1f} deg², skyFraction={frac:.5f}, groups={len(groups)}")


if __name__ == "__main__":
    main()
