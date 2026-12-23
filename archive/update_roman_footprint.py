#!/usr/bin/env python3
"""Build exact detector-level Roman GBTDS spring+autumn layout from local reference files.

Reproduces the exact 18-detector WFI focal-plane polygons placed at each GBTDS field
centre (gbtds_spring/autumn_2026.4.3.centers) used by the user's reference script
plot_dreams_roman.py (roman_season). Writes all 216 individual detector rectangles
directly without re-contouring overlapping union fragments.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
# Set ROMAN_LAYOUT_DIR environment variable to your local Roman GBTDS layout directory.
DEFAULT_LAYOUT_DIR = os.environ.get("ROMAN_LAYOUT_DIR", "")


def parse_detector_polygons(path: Path) -> list[np.ndarray]:
    polys: list[np.ndarray] = []
    cur: list[list[float]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        s = raw.strip()
        if not s:
            if len(cur) >= 3:
                polys.append(np.asarray(cur, dtype=float))
            cur = []
            continue
        parts = s.split()
        if len(parts) >= 3:
            cur.append([float(parts[1]), float(parts[2])])
    if len(cur) >= 3:
        polys.append(np.asarray(cur, dtype=float))
    return polys


def load_centres(path: Path) -> list[tuple[str, float, float]]:
    out: list[tuple[str, float, float]] = []
    for i, raw in enumerate(path.read_text(encoding="utf-8").splitlines()):
        if i == 0 or not raw.strip():
            continue
        parts = raw.split()
        if len(parts) >= 3:
            out.append((parts[0], float(parts[1]), float(parts[2])))
    return out


def season_rectangles(data_dir: Path, season: str) -> tuple[list[list[list[float]]], list[np.ndarray]]:
    det = parse_detector_polygons(data_dir / f"sca_layout_{season}.txt")
    centres = load_centres(data_dir / f"gbtds_{season}_2026.4.3.centers")
    closed_rings: list[list[list[float]]] = []
    raw_arrays: list[np.ndarray] = []
    for _, l0, b0 in centres:
        for r in det:
            shifted = r + np.array([l0, b0])
            arr = np.column_stack([((shifted[:, 0] + 180.0) % 360.0) - 180.0, shifted[:, 1]])
            raw_arrays.append(arr)
            ring = [[round(float(x), 5), round(float(y), 5)] for x, y in arr]
            if math_dist(ring[0], ring[-1]) > 1e-9:
                ring.append(list(ring[0]))
            else:
                ring[-1] = list(ring[0])
            closed_rings.append(ring)
    return closed_rings, raw_arrays


def math_dist(a: list[float], b: list[float]) -> float:
    return float(np.hypot(a[0] - b[0], a[1] - b[1]))


def union_area_deg2(arrays: list[np.ndarray]) -> float:
    # Fine local Galactic grid over bulge footprint region, weighted by cos(b).
    ls = np.arange(-1.5, 2.5, 0.0015)
    bs = np.arange(-3.0, 0.5, 0.0015)
    L, B = np.meshgrid(ls, bs)
    inside = np.zeros(L.shape, dtype=bool)
    for arr in arrays:
        inside |= (
            (L >= arr[:, 0].min())
            & (L <= arr[:, 0].max())
            & (B >= arr[:, 1].min())
            & (B <= arr[:, 1].max())
        )
    cell_sr = (0.0015 * np.pi / 180.0) ** 2
    return float((inside * np.cos(np.deg2rad(B))).sum() * cell_sr * (180.0 / np.pi) ** 2)


def main() -> None:
    if not DEFAULT_LAYOUT_DIR:
        raise RuntimeError("Set ROMAN_LAYOUT_DIR to your local Roman GBTDS layout directory")
    data_dir = Path(DEFAULT_LAYOUT_DIR)
    if not (data_dir / "sca_layout_spring.txt").exists():
        raise RuntimeError(f"Roman layout directory not found: {data_dir}; set ROMAN_LAYOUT_DIR")

    s_rings, s_arr = season_rectangles(data_dir, "spring")
    a_rings, a_arr = season_rectangles(data_dir, "autumn")
    all_rings = s_rings + a_rings
    s_area = union_area_deg2(s_arr)
    a_area = union_area_deg2(a_arr)
    tot_area = union_area_deg2(s_arr + a_arr)

    note = (
        f"Roman GBTDS 2026.4.3 官方参考布局（18 个 WFI 探测器焦平面多边形 × 春季 fields 1–5+GC 6 场与秋季 6 场，"
        f"逐探测器平移精确绘制，与本地参考脚本 roman_season 定义一致）。春季探测器并集 {s_area:.2f} deg²、"
        f"秋季 {a_area:.2f} deg²、两季合并唯一覆盖面积 {tot_area:.2f} deg²（探测器与视场重叠导致并集小于简单相加）。"
        "这是官方计划/参考布局（planned），不是已完成观测覆盖，最终布局仍可能调整。"
    )
    footprint = {
        "type": "polygons",
        "frame": "galactic",
        "method": "planned-footprint",
        "note": note,
        "polygons": all_rings,
        "singlePath": False,
        "skyFraction": round(tot_area / 41253.0, 7),
    }

    manual_path = ROOT / "源数据" / "manual_footprints.json"
    manual = json.loads(manual_path.read_text(encoding="utf-8"))
    manual["footprints"]["roman"] = footprint
    manual_path.write_text(json.dumps(manual, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    surveys_path = ROOT / "源数据" / "surveys.json"
    payload = json.loads(surveys_path.read_text(encoding="utf-8"))
    for row in payload["surveys"]:
        if row["id"] != "roman":
            continue
        row["mapPrecision"] = "planned-footprint"
        row["mapNote"] = note
        row["coverage"] = (
            f"Planned Roman GBTDS 2026.4.3 detector-level layout (fields 1–5 plus GC, spring and autumn 18-detector WFI mosaics): "
            f"spring union ≈{s_area:.2f} deg², autumn ≈{a_area:.2f} deg², unique combined union ≈{tot_area:.2f} deg² "
            "(computed from the 216 individual detector polygons). Planned reference geometry, not completed observations."
        )
    surveys_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Roman exact 216 detector polygons saved: spring={s_area:.4f}, autumn={a_area:.4f}, union={tot_area:.4f} deg²")


if __name__ == "__main__":
    main()
