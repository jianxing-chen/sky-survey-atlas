#!/usr/bin/env python3
"""Build the self-contained Survey Atlas HTML page."""
from __future__ import annotations

import importlib.util
import json
import math
from pathlib import Path

from astropy.coordinates import SkyCoord
import astropy.units as u
import numpy as np
from matplotlib.path import Path as MplPath

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
TEMPLATE = ROOT / "scripts" / "template.html"
OUTPUT = ROOT / "index.html"

_spec = importlib.util.spec_from_file_location("prepare_footprints", ROOT / "scripts" / "prepare_footprints.py")
pf = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(pf)


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump_script(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

_GRID_CACHE = None


def _manual_grid():
    global _GRID_CACHE
    if _GRID_CACHE is None:
        nl, nb = 1801, 901
        lons = np.linspace(-180.0, 180.0, nl)
        lats = np.linspace(-90.0, 90.0, nb)
        lon_grid, lat_grid = np.meshgrid(lons, lats)
        _GRID_CACHE = (lons, lats, np.column_stack([lon_grid.ravel(), lat_grid.ravel()]), nl, nb)
    return _GRID_CACHE


def densify_equatorial_polygon(polygon: list[list[float]], step: float = 2.0) -> list[list[float]]:
    if len(polygon) < 2:
        return polygon
    output = [polygon[0]]
    prev_u = float(polygon[0][0])
    for start, end in zip(polygon, polygon[1:]):
        raw_d = float(end[0]) - float(start[0])
        dlon = raw_d if abs(raw_d) > 359.5 else ((raw_d + 180.0) % 360.0) - 180.0
        dlat = end[1] - start[1]
        distance = math.hypot(dlon, dlat)
        count = max(1, int(math.ceil(distance / step)))
        for index in range(1, count + 1):
            fraction = index / count
            output.append([prev_u + dlon * fraction, start[1] + dlat * fraction])
        prev_u += dlon
    return output


def equatorial_to_galactic(lon: float, lat: float) -> list[float]:
    coord = SkyCoord(lon, lat, unit="deg", frame="icrs").galactic
    return [round(float(coord.l.deg), 4), round(float(coord.b.deg), 4)]


def _clip_closed_u(pts, is_min: bool, bnd: float):
    out = []
    if not pts:
        return out
    inside = (lambda p: p[0] >= bnd - 1e-9) if is_min else (lambda p: p[0] <= bnd + 1e-9)
    for i in range(len(pts)):
        a, b = pts[i - 1], pts[i]
        ain, bin_ = inside(a), inside(b)
        if ain != bin_:
            t = 0.0 if abs(b[0] - a[0]) < 1e-12 else (bnd - a[0]) / (b[0] - a[0])
            out.append((bnd, a[1] + t * (b[1] - a[1])))
        if bin_:
            out.append(b)
    return out


def _unwrap_ring(ring):
    clean = []
    for lon, lat in ring:
        if not clean or math.hypot(lon - clean[-1][0], lat - clean[-1][1]) > 1e-7:
            clean.append((float(lon), float(lat)))
    if len(clean) > 1 and abs(((clean[0][0] - clean[-1][0] + 180.0) % 360.0) - 180.0) < 1e-5 and abs(clean[0][1] - clean[-1][1]) < 1e-5:
        clean.pop()
    if len(clean) < 3:
        return []
    out = []
    prev_raw = clean[0][0]
    u = ((prev_raw + 180.0) % 360.0) - 180.0
    out.append((u, clean[0][1]))
    for lon, lat in clean[1:]:
        d = ((lon - prev_raw + 180.0) % 360.0) - 180.0
        u += d
        prev_raw = lon
        out.append((u, lat))
    return out


def galactic_polygons_to_groups(polys_gal: list[list[list[float]]]) -> tuple[list[dict], list[list[list[float]]]]:
    """Convert Galactic rings into exact or seam-clipped standard [-180,180] groups.

    Small/local rings stay exact (preserving detector layouts like Roman's 240
    rectangles); seam-crossing or very large rings are Sutherland-Hodgman clipped
    to [-180, 180] and rasterized through contourpy to produce clean groups.
    """
    lons, lats, pts_grid, nl, nb = _manual_grid()
    direct_groups: list[dict] = []
    raster_mask = np.zeros(nl * nb, dtype=bool)
    for ring in polys_gal:
        raw_l = [float(p[0]) for p in ring]
        if max(raw_l) - min(raw_l) > 359.0:
            b_lo = round(min(float(p[1]) for p in ring), 4)
            b_hi = round(max(float(p[1]) for p in ring), 4)
            if b_hi - b_lo > 1e-4:
                strip = [[-180.0, b_lo], [180.0, b_lo], [180.0, b_hi], [-180.0, b_hi], [-180.0, b_lo]]
                direct_groups.append({"outer": strip, "holes": []})
            continue
        un = _unwrap_ring(ring)
        if len(un) < 3:
            continue
        us = [p[0] for p in un]
        # Shift unwrapped span so its midpoint lies inside [-180, 180]
        mid = 0.5 * (min(us) + max(us))
        shift = 360.0 * math.floor((mid + 180.0) / 360.0)
        un = [(p[0] - shift, p[1]) for p in un]
        us = [p[0] for p in un]
        if min(us) >= -180.0 and max(us) <= 180.0 and (max(us) - min(us)) < 170.0:
            closed_ring = [[round(p[0], 4), round(p[1], 4)] for p in un]
            if math.hypot(closed_ring[0][0] - closed_ring[-1][0], closed_ring[0][1] - closed_ring[-1][1]) > 1e-5:
                closed_ring.append(closed_ring[0])
            else:
                closed_ring[-1] = closed_ring[0]
            direct_groups.append({"outer": closed_ring, "holes": []})
        else:
            cl = _clip_closed_u(_clip_closed_u(un, True, -180.0), False, 180.0)
            if len(cl) >= 3:
                raster_mask |= MplPath([list(p) for p in cl]).contains_points(pts_grid, radius=1e-9)
    grid = raster_mask.reshape(nb, nl)
    grid[:, -1] = grid[:, 0]
    raster_groups, _ = pf.extract_polygon_groups(grid, apply_closing=False, eps=0.35, min_outer_area=0.15, min_hole_area=0.15)
    groups = direct_groups + raster_groups
    outers = [g["outer"] if "outer" in g else g.get("holes", [[]])[0] for g in groups]
    # For allsky groups use a full-strip compatible ring if needed; validator accepts allsky type.
    compat = []
    for g in groups:
        if "outer" in g:
            compat.append(g["outer"])
        else:
            compat.append([[-180, -90], [180, -90], [180, 90], [-180, 90], [-180, -90]])
    return groups, compat


def equatorial_polygons_to_groups(polys_eq: list[list[list[float]]]) -> tuple[list[dict], list[list[list[float]]]]:
    """Rasterize equatorial polygons on a fine RA/Dec grid then resample in Galactic frame."""
    nra, ndec = 3601, 1801
    ra = np.linspace(0.0, 360.0, nra)
    dec = np.linspace(-90.0, 90.0, ndec)
    eq_grid = np.zeros((ndec, nra), dtype=bool)
    for ring in polys_eq:
        # Densify along shortest RA arc and keep absolute RA modulo 360 (never subtract
        # per-polygon min RA, which would translate fields like ALFALFA/MGCLS to RA ~ 0).
        d = densify_equatorial_polygon(ring, step=0.5)
        if len(d) < 3:
            continue
        min_u = min(float(p[0]) for p in d)
        base = math.floor(min_u / 360.0) * 360.0
        u_pts = [[float(p[0]) - base, float(p[1])] for p in d]
        if math.hypot(u_pts[0][0] - u_pts[-1][0], u_pts[0][1] - u_pts[-1][1]) > 1e-9:
            u_pts.append(list(u_pts[0]))
        for shift in (0.0, -360.0):
            shifted = [[x + shift, y] for x, y in u_pts]
            xs = [p[0] for p in shifted]
            ys = [p[1] for p in shifted]
            ix0 = max(0, int(np.searchsorted(ra, max(0.0, min(xs) - 0.3), side="left")))
            ix1 = min(nra, int(np.searchsorted(ra, min(360.0, max(xs) + 0.3), side="right")))
            iy0 = max(0, int(np.searchsorted(dec, max(-90.0, min(ys) - 0.3), side="left")))
            iy1 = min(ndec, int(np.searchsorted(dec, min(90.0, max(ys) + 0.3), side="right")))
            if ix1 <= ix0 or iy1 <= iy0:
                continue
            sub_ra = ra[ix0:ix1]
            sub_dec = dec[iy0:iy1]
            SL, SD = np.meshgrid(sub_ra, sub_dec)
            pts = np.column_stack([SL.ravel(), SD.ravel()])
            sub = MplPath(shifted).contains_points(pts, radius=1e-9).reshape((iy1 - iy0, ix1 - ix0))
            eq_grid[iy0:iy1, ix0:ix1] |= sub
    eq_grid[:, -1] = eq_grid[:, 0]

    lons, lats, _, nl, nb = _manual_grid()
    L, B = np.meshgrid(lons, lats)
    eq_coords = SkyCoord(L * u.deg, B * u.deg, frame="galactic").icrs
    rr = np.mod(eq_coords.ra.deg, 360.0)
    dd = np.clip(eq_coords.dec.deg, -90.0, 90.0)
    # Nearest-neighbour lookup in equatorial grid
    col = np.floor(rr / 360.0 * (nra - 1) + 0.5).astype(int) % nra
    row = np.floor((dd + 90.0) / 180.0 * (ndec - 1) + 0.5).astype(int)
    gal_grid = eq_grid[row, col]
    gal_grid[:, -1] = gal_grid[:, 0]
    return pf.extract_polygon_groups(gal_grid, apply_closing=False, eps=0.12, min_outer_area=0.02, min_hole_area=0.05)


def convert_manual(entry: dict, survey: dict) -> dict:
    result = dict(entry)
    frame = entry.get("frame", "galactic")
    if frame == "equatorial":
        if entry.get("type") == "polygons":
            groups, outer_compat = equatorial_polygons_to_groups(entry.get("polygons", []))
            if groups and outer_compat:
                result["polygonGroups"] = groups
                result["polygons"] = outer_compat
                result["singlePath"] = True
            result["frame"] = "galactic"
            result["type"] = "polygons"
        elif entry.get("type") == "circles":
            result["circles"] = [[equatorial_to_galactic(lon, lat)[0], equatorial_to_galactic(lon, lat)[1], radius] for lon, lat, radius in entry.get("circles", [])]
            result["frame"] = "galactic"
    elif result.get("type") == "polygons" and not entry.get("polygonGroups"):
        groups, outer_compat = galactic_polygons_to_groups(result.get("polygons") or [])
        if groups and outer_compat:
            result["polygonGroups"] = groups
            result["polygons"] = outer_compat
    if result.get("polygonGroups"):
        result["type"] = "polygons"
    result.pop("holes", None)
    map_sources = survey.get("mapSource") or []
    if isinstance(map_sources, str):
        map_sources = [map_sources]
    result["source"] = map_sources[0] if map_sources else (survey.get("access") or [""])[0]
    result["rawFile"] = None
    if "skyFraction" not in result:
        result["skyFraction"] = None
    return result


def resolve_footprints(surveys: list[dict], generated: dict, manual: dict) -> dict:
    footprints = dict(generated.get("footprints", {}))
    by_id = {survey["id"]: survey for survey in surveys}
    for survey_id, entry in manual.get("footprints", {}).items():
        if survey_id in footprints and not footprints[survey_id].get("error"):
            continue
        if survey_id in by_id:
            footprints[survey_id] = convert_manual(entry, by_id[survey_id])
    for survey_id in list(footprints):
        if footprints[survey_id].get("error"):
            del footprints[survey_id]
    footprints = {survey_id: entry for survey_id, entry in footprints.items() if survey_id in by_id}
    for survey in surveys:
        footprint = footprints.get(survey["id"])
        if not footprint:
            continue
        if footprint.get("method") in {"official-moc", "official-footprint", "official-boundary", "catalog-derived", "official-image", "nominal-allsky", "archive-geometry"}:
            survey["mapPrecision"] = footprint["method"]
        if footprint.get("note"):
            survey["mapNote"] = footprint["note"]
    return footprints


def main() -> None:
    survey_payload = load(DATA / "surveys.json")
    generated = load(DATA / "footprints.json")
    manual = load(DATA / "manual_footprints.json")
    surveys = survey_payload["surveys"]
    original_map_metadata = {
        survey["id"]: (survey.get("mapPrecision"), survey.get("mapNote")) for survey in surveys
    }
    footprints = resolve_footprints(surveys, generated, manual)
    if any(
        (survey.get("mapPrecision"), survey.get("mapNote")) != original_map_metadata[survey["id"]]
        for survey in surveys
    ):
        survey_payload["surveys"] = surveys
        (DATA / "surveys.json").write_text(
            json.dumps(survey_payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        print("Synchronized survey map precision from resolved footprints")
    resolved = {
        "meta": {
            **generated.get("meta", {}),
            "updated": survey_payload["meta"]["updated"],
            "note": "Interactive display geometry. Official MOC/footprint where available; otherwise explicitly labelled boundary, catalog-derived, archive or nominal geometry.",
        },
        "footprints": footprints,
    }
    (DATA / "footprints.resolved.json").write_text(json.dumps(resolved, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    template = TEMPLATE.read_text(encoding="utf-8")
    html = template.replace("__SURVEYS_JSON__", dump_script(surveys))
    html = html.replace("__FOOTPRINTS_JSON__", dump_script(footprints))
    html = html.replace("__META_JSON__", dump_script(survey_payload["meta"]))
    html = html.replace("__UPDATED__", survey_payload["meta"]["updated"])
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(html, encoding="utf-8")
    missing = [survey["id"] for survey in surveys if survey.get("publicationState") != "draft" and survey["id"] not in footprints]
    print(f"Wrote {OUTPUT}")
    print(f"Surveys: {len(surveys)}; footprints: {len(footprints)}; missing: {missing}")


if __name__ == "__main__":
    main()
