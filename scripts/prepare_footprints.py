#!/usr/bin/env python3
"""Build normalized galactic footprint geometry from a reviewed MOC manifest.

Raw downloads are isolated under 缓存/footprints/<id>/ and are treated as
untrusted data. The script never executes downloaded content.
"""
from __future__ import annotations

import concurrent.futures
import argparse
import io
import json
import math
import re
import time
from pathlib import Path
from typing import Iterable

import contourpy
import healpy as hp
import numpy as np
import requests
from astropy.io import fits
from matplotlib.path import Path as MplPath
from scipy.ndimage import binary_closing
from skimage.measure import approximate_polygon, find_contours

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "footprint_manifest.json"
OUTPUT = ROOT / "data" / "footprints.json"
CACHE = ROOT / "cache" / "footprints"
MOC_ENDPOINT = "https://alasky.cds.unistra.fr/MocServer/query"
TARGET_NSIDE = 2048
MAX_POLYGONS_PER_SURVEY = 160
TARGET_ORDER = int(round(math.log2(TARGET_NSIDE)))
# MocServer order=9 degradation keeps parent cells whole (0.052 deg² pixels) so
# isolated high-order pixels never get smeared or dropped unevenly.
MOC_QUERY_ORDER = "native"
GRID_LON = 2880
GRID_LAT = 1441
MIN_POLYGON_AREA_DEG2 = 0.12
CLOSING_RADIUS_PIXELS = 4
MOC_ORDER_OFFSETS = tuple(4 ** (order + 1) for order in range(30))


def uniq_from_order_ipix(order: int, ipix: int) -> int:
    """Encode a HEALPix cell using the IVOA MOC UNIQ convention."""
    return MOC_ORDER_OFFSETS[order] + ipix


def uniq_to_order_ipix(value: int) -> tuple[int, int]:
    """Decode an IVOA MOC UNIQ value into its zero-based order and pixel index."""
    if value < MOC_ORDER_OFFSETS[0]:
        raise ValueError(f"Invalid IVOA MOC UNIQ value: {value}")
    order = (value.bit_length() - 3) // 2
    return order, value - MOC_ORDER_OFFSETS[order]


def add_order_pixel(orders: dict[int, list[int]], order: int, start: int, end: int) -> None:
    if order < 0 or order > 29:
        raise ValueError(f"MOC order out of range: {order}")
    npix = 12 * (4 ** order)
    if start < 0 or end < start or end >= npix:
        raise ValueError(f"MOC pixel range out of bounds for order {order}: {start}-{end}")
    orders.setdefault(order, []).extend(range(start, end + 1))


def parse_ascii_moc(content: bytes) -> set[int]:
    """Parse IVOA MOC 2.0 ASCII SMOC syntax into NUNIQ UNIQ values.

    Grammar (IVOA REC MOC 2.0, section 4.3.2):
      smoc ::= 's'? moc
      moc ::= ordval (sep+ ordval)* [sep+ order]
      ordval ::= order sep* vals
      order ::= int '/'
      vals ::= val (sep+ val)*  where val is int or int-int

    Bare integers after ``order/`` belong to that order. A trailing bare
    ``order/`` terminator only records MOC order and adds no pixels. Commas are
    also accepted as separators for legacy ASCII tables.
    """
    text = content.decode("ascii", errors="strict").strip()
    if not text:
        raise RuntimeError("Empty ASCII MOC")
    # Reject STMOC time blocks instead of mixing time indices into space pixels.
    tokens = [t for t in re.split(r"[\s,]+", text) if t]
    if any(t.lower().startswith("t") for t in tokens):
        raise RuntimeError("STMOC time components in ASCII are not spatial-only; use JSON anymoc")

    orders: dict[int, list[int]] = {}
    current_order: int | None = None
    for token in tokens:
        if token in ("/",):
            current_order = None
            continue
        if token.startswith("s") and "/" in token:
            token = token[1:]
        if "/" in token:
            order_part, val_part = token.split("/", 1)
            if not order_part.isdigit():
                raise RuntimeError(f"Invalid MOC order token: {token}")
            current_order = int(order_part)
            if val_part == "":
                # Bare order/ is the MOC order terminator or an empty segment.
                continue
            for item in val_part.split(","):
                if not item:
                    continue
                if "-" in item:
                    a, b = item.split("-", 1)
                    add_order_pixel(orders, current_order, int(a), int(b))
                else:
                    add_order_pixel(orders, current_order, int(item), int(item))
        else:
            if current_order is None:
                raise RuntimeError(f"Pixel {token} appears before any order/")
            for item in token.split(","):
                if not item:
                    continue
                if "-" in item:
                    a, b = item.split("-", 1)
                    add_order_pixel(orders, current_order, int(a), int(b))
                else:
                    add_order_pixel(orders, current_order, int(item), int(item))
    uniq: set[int] = set()
    for order, pixels in orders.items():
        uniq.update(uniq_from_order_ipix(order, p) for p in pixels)
    if not uniq:
        raise RuntimeError("No HEALPix cells parsed from ASCII MOC")
    return uniq


def parse_orders_payload(payload) -> dict[int, np.ndarray]:
    """Extract spatial order -> NESTED ipix arrays from MocServer JSON.

    Handles pure SMOC dicts ({"order": [...]}) and MOC 2.1 SFMOC lists
    ([{"f": ..., "s": {...}}, ..., {"f": ..., "s": {"max": []}}]) by taking the
    union of spatial ('s') cells across all elements.
    """
    raw_orders: dict[int, list[int]] = {}

    def consume(mapping: dict) -> None:
        for key, values in mapping.items():
            if not str(key).lstrip("-").isdigit():
                continue
            order = int(key)
            if not isinstance(values, list):
                raise RuntimeError(f"Unexpected MOC pixel list for order {key}: {type(values)}")
            if values:
                raw_orders.setdefault(order, []).extend(int(v) for v in values)

    if isinstance(payload, dict):
        consume(payload)
    elif isinstance(payload, list):
        for element in payload:
            if not isinstance(element, dict):
                raise RuntimeError("Unexpected element in MocServer JSON list")
            if "s" in element and isinstance(element["s"], dict):
                consume(element["s"])
            elif all(str(k).isdigit() for k in element):
                consume(element)
            else:
                raise RuntimeError(f"No spatial 's' block in SFMOC element: {list(element)}")
    else:
        raise RuntimeError(f"Unexpected MocServer JSON type: {type(payload)}")

    orders: dict[int, np.ndarray] = {}
    for order, values in sorted(raw_orders.items()):
        if order < 0 or order > 29:
            raise RuntimeError(f"MOC order out of range: {order}")
        arr = np.asarray(values, dtype=np.int64)
        npix = 12 * (4 ** order)
        if int(arr.min()) < 0 or int(arr.max()) >= npix:
            raise RuntimeError(f"MOC ipix out of range for order {order}: max={arr.max()} npix={npix}")
        orders[order] = np.unique(arr)
    if not orders:
        raise RuntimeError("No spatial cells found in MocServer JSON response")
    return orders


def orders_to_uniq(orders: dict[int, np.ndarray]) -> set[int]:
    uniq: set[int] = set()
    for order, pixels in orders.items():
        uniq.update(int(uniq_from_order_ipix(order, p)) for p in np.asarray(pixels).tolist())
    return uniq


def parse_fits_moc(content: bytes) -> set[int]:
    """Read a NUNIQ FITS MOC (UNIQ or legacy NPIX column) into UNIQ values."""
    ordering = str(fits.getheader(io.BytesIO(content), 1).get("ORDERING", "NUNIQ")).strip().upper()
    if ordering != "NUNIQ":
        raise RuntimeError(f"FITS MOC uses ORDERING={ordering}, expected NUNIQ")
    # Read raw binary table bytes directly so unnamed TTYPE columns never break astropy.
    pos = 0
    hdus = 0
    while pos < len(content):
        header_end = pos
        while True:
            block = content[header_end:header_end + 2880]
            if len(block) < 2880:
                raise RuntimeError("Truncated FITS header")
            header_end += 2880
            if b"END" in [block[i:i + 8].strip() for i in range(0, 2880, 80)]:
                break
        header = fits.Header.fromstring(content[pos:header_end].decode("ascii"), sep="")
        if header.get("XTENSION", "").strip().upper() == "BINTABLE":
            nrows = int(header.get("NAXIS2", 0))
            row_bytes = int(header.get("NAXIS1", 0))
            ttype1 = str(header.get("TTYPE1", "UNIQ") or "UNIQ").strip().upper()
            tform1 = str(header.get("TFORM1", "1K")).strip().upper()
            dtype = ">i4" if "J" in tform1 and tform1.startswith("1J") else ">i8"
            width = 4 if dtype == ">i4" else 8
            if nrows == 0:
                raise RuntimeError("Empty FITS MOC table")
            raw = np.frombuffer(content, dtype=dtype, count=nrows, offset=header_end + (0 if ttype1 in {"UNIQ", "NPIX"} else 0))
            if row_bytes != width:
                raise RuntimeError(f"Unsupported FITS MOC row width {row_bytes} for {tform1}")
            values = np.unique(np.asarray(raw, dtype=np.int64))
            if not values.size:
                raise RuntimeError("FITS MOC table contained zero UNIQ rows")
            return {int(v) for v in values.tolist()}
        pos = header_end + int(header.get("NAXIS1", 0)) * int(header.get("NAXIS2", 0)) + int(header.get("PCOUNT", 0))
        hdus += 1
        if hdus > 5:
            break
    raise RuntimeError("No NUNIQ binary table HDU found in FITS MOC")


def _mask_from_order_pixel_arrays(o_arr: np.ndarray, p_arr: np.ndarray, nside: int) -> np.ndarray:
    npix = int(hp.nside2npix(nside))
    target_order = int(round(math.log2(nside)))
    if 2 ** target_order != nside:
        raise ValueError(f"nside must be a power of two, got {nside}")
    lo = np.zeros(npix + 1, dtype=np.int32)
    hi = np.zeros(npix + 1, dtype=np.int32)
    for order in np.unique(o_arr):
        sel = p_arr[o_arr == order]
        if order <= target_order:
            shift = 2 * (target_order - int(order))
            start = sel << shift
            stop = (sel + 1) << shift
        else:
            shift = 2 * (int(order) - target_order)
            start = sel >> shift
            stop = start + 1
        np.add.at(lo, start, 1)
        np.add.at(hi, stop, 1)
    diff = np.cumsum(lo - hi, dtype=np.int64)
    return diff[:npix] > 0


def moc_to_mask(uniq: Iterable[int], nside: int) -> np.ndarray:
    """Convert NESTED UNIQ cells to a NESTED boolean mask of the given nside.

    Children of a NESTED pixel occupy contiguous indices at finer orders, so a
    1D difference array builds the mask exactly and in O(N log N).
    """
    cells = np.asarray(sorted(set(int(v) for v in uniq)), dtype=np.int64)
    npix = int(hp.nside2npix(nside))
    if cells.size == 0:
        return np.zeros(npix, dtype=bool)
    o_arr = np.empty(cells.size, dtype=np.int64)
    p_arr = np.empty(cells.size, dtype=np.int64)
    for idx, value in enumerate(cells.tolist()):
        o, p = uniq_to_order_ipix(value)
        o_arr[idx] = o
        p_arr[idx] = p
    return _mask_from_order_pixel_arrays(o_arr, p_arr, nside)


def orders_to_mask(orders: dict[int, np.ndarray], nside: int) -> np.ndarray:
    o_parts = []
    p_parts = []
    for order, pixels in sorted(orders.items()):
        arr = np.asarray(pixels, dtype=np.int64)
        if arr.size:
            o_parts.append(np.full(arr.size, int(order), dtype=np.int64))
            p_parts.append(arr)
    if not o_parts:
        return np.zeros(int(hp.nside2npix(nside)), dtype=bool)
    return _mask_from_order_pixel_arrays(np.concatenate(o_parts), np.concatenate(p_parts), nside)


def orders_sky_fraction(orders: dict[int, np.ndarray]) -> float:
    """Exact sky fraction from interval union at the MOC's deepest order."""
    if not orders:
        return 0.0
    max_order = min(max(orders.keys()), 29)
    starts_all = []
    lens_all = []
    for order, pixels in orders.items():
        arr = np.asarray(pixels, dtype=np.int64)
        if arr.size == 0:
            continue
        shift = 2 * (max_order - order)
        starts_all.append(arr << shift)
        lens_all.append(np.full(arr.size, 1 << shift, dtype=np.int64))
    if not starts_all:
        return 0.0
    starts = np.concatenate(starts_all)
    lengths = np.concatenate(lens_all)
    order_idx = np.argsort(starts)
    s_sorted = starts[order_idx]
    e_sorted = s_sorted + lengths[order_idx]
    # Track runs: merge overlapping intervals, sum lengths of disjoint intervals.
    running_max = np.maximum.accumulate(e_sorted)
    # An interval starts a new disjoint interval iff its start exceeds all previous ends.
    prev_max_end = np.empty_like(running_max)
    prev_max_end[0] = -1
    prev_max_end[1:] = running_max[:-1]
    new_starts_mask = s_sorted > prev_max_end
    starts_idx = np.flatnonzero(new_starts_mask)
    # Find which merged block each interval belongs to.
    block_ids = np.cumsum(new_starts_mask) - 1
    block_end_max = np.zeros(int(block_ids.max()) + 1, dtype=np.int64)
    np.maximum.at(block_end_max, block_ids, e_sorted)
    block_start = s_sorted[starts_idx]
    total = int(np.sum(block_end_max - block_start, dtype=np.int64))
    full = 12 * (4 ** max_order)
    return total / float(full)


def merge_orders(target: dict[int, np.ndarray], extra: dict[int, np.ndarray]) -> None:
    for order, pixels in extra.items():
        if order in target:
            target[order] = np.unique(np.concatenate([target[order], pixels]))
        else:
            target[order] = np.asarray(pixels, dtype=np.int64)


_GAL_TO_ICRS_MATRIX: np.ndarray | None = None


def gal_to_icrs_matrix() -> np.ndarray:
    """Exact 3x3 Galactic-to-ICRS rotation matrix (columns are galactic basis vectors in ICRS)."""
    global _GAL_TO_ICRS_MATRIX
    if _GAL_TO_ICRS_MATRIX is None:
        from astropy.coordinates import SkyCoord
        import astropy.units as u

        axes = SkyCoord([0.0, 90.0, 0.0], [0.0, 0.0, 90.0], unit=u.deg, frame="galactic").icrs
        _GAL_TO_ICRS_MATRIX = np.asarray(axes.cartesian.xyz, dtype=np.float64)
    return _GAL_TO_ICRS_MATRIX


def sample_grid(mask: np.ndarray) -> np.ndarray:
    """Sample a NESTED ICRS HEALPix mask on Galactic l in [-180, 180], b in [-90, 90].

    healpy's ``lonlat=True`` only switches units to degrees; its default frame is
    still ICRS. Galactic (l, b) must therefore be rotated to ICRS (ra, dec) before
    calling ``hp.ang2pix``, otherwise the whole map is drawn in unrotated RA/Dec.
    """
    nside = int(round(math.sqrt(mask.size / 12.0)))
    lon = np.linspace(-180.0, 180.0, GRID_LON + 1)
    lat = np.linspace(-90.0, 90.0, GRID_LAT)
    lon_grid, lat_grid = np.meshgrid(lon, lat)
    l_rad = np.deg2rad(lon_grid)
    b_rad = np.deg2rad(lat_grid)
    cb = np.cos(b_rad)
    gx = cb * np.cos(l_rad)
    gy = cb * np.sin(l_rad)
    gz = np.sin(b_rad)
    m = gal_to_icrs_matrix()
    x = m[0, 0] * gx + m[0, 1] * gy + m[0, 2] * gz
    y = m[1, 0] * gx + m[1, 1] * gy + m[1, 2] * gz
    z = m[2, 0] * gx + m[2, 1] * gy + m[2, 2] * gz
    ra = np.degrees(np.arctan2(y, x)) % 360.0
    dec = np.degrees(np.arcsin(np.clip(z, -1.0, 1.0)))
    pixels = hp.ang2pix(nside, ra, dec, nest=True, lonlat=True)
    grid = mask[pixels]
    grid[:, -1] = grid[:, 0]
    return grid


def polygon_area_deg2(points: list[list[float]]) -> float:
    """Planar area in (l, b) cut-map coordinates (l in [-180, 180])."""
    if len(points) < 3:
        return 0.0
    lons = [p[0] for p in points]
    lats = [p[1] for p in points]
    return abs(
        sum(lons[i - 1] * lats[i] - lons[i] * lats[i - 1] for i in range(len(lons)))
    ) / 2.0


def _rdp_open(coords: list[tuple[float, float]], eps: float) -> list[tuple[float, float]]:
    if len(coords) < 3:
        return list(coords)
    ax, ay = coords[0]
    bx, by = coords[-1]
    dx, dy = bx - ax, by - ay
    norm = math.hypot(dx, dy)
    best_dist = -1.0
    best_idx = 0
    for i in range(1, len(coords) - 1):
        px, py = coords[i]
        dist = math.hypot(px - ax, py - ay) if norm < 1e-12 else abs(dx * (py - ay) - dy * (px - ax)) / norm
        if dist > best_dist:
            best_dist, best_idx = dist, i
    if best_dist <= eps:
        return [coords[0], coords[-1]]
    left = _rdp_open(coords[:best_idx + 1], eps)
    right = _rdp_open(coords[best_idx:], eps)
    return left[:-1] + right


def _simplify_closed_ring(ring: np.ndarray, eps: float) -> list[tuple[float, float]]:
    pts = [(float(x), float(y)) for x, y in ring]
    clean: list[tuple[float, float]] = []
    for p in pts:
        if not clean or math.hypot(p[0] - clean[-1][0], p[1] - clean[-1][1]) > 1e-6:
            clean.append(p)
    if len(clean) > 1 and math.hypot(clean[0][0] - clean[-1][0], clean[0][1] - clean[-1][1]) < 1e-6:
        clean.pop()
    if len(clean) < 3:
        return []
    cx = sum(p[0] for p in clean) / len(clean)
    cy = sum(p[1] for p in clean) / len(clean)
    start = max(range(len(clean)), key=lambda i: (clean[i][0] - cx) ** 2 + (clean[i][1] - cy) ** 2)
    ordered = clean[start:] + clean[:start]
    open_list = _rdp_open(ordered + [ordered[0]], eps)
    if len(open_list) > 1 and math.hypot(open_list[0][0] - open_list[-1][0], open_list[0][1] - open_list[-1][1]) < 1e-6:
        open_list.pop()
    return open_list


def _simplify_ring_eps(ring: np.ndarray, eps: float) -> list[list[float]]:
    if len(ring) < 4:
        return []
    simplified = _simplify_closed_ring(ring, eps)
    for factor in (2.0, 6.0):
        if len(simplified) <= 700:
            break
        simplified = _simplify_closed_ring(ring, eps * factor)
    if len(simplified) < 3:
        return []
    points: list[list[float]] = []
    for lon_f, lat_f in simplified:
        lon = min(max(lon_f, -180.0), 180.0)
        lat = min(max(lat_f, -90.0), 90.0)
        pt = [round(lon, 3), round(lat, 3)]
        if not points or pt != points[-1]:
            points.append(pt)
    if len(points) > 1 and points[0] == points[-1]:
        points.pop()
    if len(points) < 3:
        return []
    points.append(points[0])
    return points


def spherical_ring_area_deg2(points: list[list[float]]) -> float:
    """Exact spherical polygon area in deg² from 3D unit vectors (pole-safe)."""
    vs = []
    for lon, lat in points:
        l, b = math.radians(lon), math.radians(lat)
        cb = math.cos(b)
        v = np.array([cb * math.cos(l), cb * math.sin(l), math.sin(b)], dtype=np.float64)
        if not vs or np.linalg.norm(v - vs[-1]) > 1e-7:
            vs.append(v)
    if len(vs) > 2 and np.linalg.norm(vs[0] - vs[-1]) < 1e-6:
        vs.pop()
    if len(vs) < 3:
        return 0.0
    c = sum(vs)
    norm = np.linalg.norm(c)
    if norm < 1e-9:
        return 0.0
    c = c / norm
    total = 0.0
    for i in range(len(vs)):
        a, b = vs[i - 1], vs[i]
        det = float(np.dot(c, np.cross(a, b)))
        den = 1.0 + float(np.dot(c, a)) + float(np.dot(a, b)) + float(np.dot(b, c))
        total += 2.0 * math.atan2(det, den)
    return abs(total) * (180.0 / math.pi) ** 2


def extract_polygon_groups(
    grid: np.ndarray,
    apply_closing: bool = False,
    eps: float = 0.15,
    min_outer_area: float = 0.01,
    min_hole_area: float = 0.01,
    closing_radius: int | None = 0,
    max_groups: int | None = None,
) -> tuple[list[dict], list[list[list[float]]]]:
    """Return (polygonGroups, flattenedOuterRings) from a closed [-180,180] Galactic grid.

    contourpy ``OuterCode`` on binary masks emits (outer, hole...) rings in order with
    non-opposite winding directions, so groups must be drawn with fill-rule="evenodd"
    (or per-group outer-minus-hole containment) and must NOT be filtered with fixed
    ring-count caps that discard large fractions of real sky area. Chart-frame rings
    (all-sky minus holes) are detected by enclosed planar area >= 98.5% of the 360x180
    chart, not merely by bounding-box touch, and placed first in the list.
    """
    interior = grid[:, :-1]
    radius_px = (CLOSING_RADIUS_PIXELS if closing_radius is None else closing_radius)
    if apply_closing and radius_px > 0:
        w = radius_px + 2
        wrapped = np.concatenate([interior[:, -w:], interior, interior[:, :w]], axis=1)
        interior = binary_closing(wrapped, structure=np.ones((2 * radius_px + 1, 2 * radius_px + 1), dtype=bool))[:, w:w + interior.shape[1]]
    closed = np.column_stack([interior, interior[:, :1]])
    lons = np.linspace(-180.0, 180.0, closed.shape[1])
    lats = np.linspace(-90.0, 90.0, closed.shape[0])
    cg = contourpy.contour_generator(x=lons, y=lats, z=closed.astype(float), fill_type=contourpy.FillType.OuterCode)
    polys, codes = cg.filled(0.5, 2.0)
    allsky_items: list[tuple[float, dict, list]] = []
    outer_items: list[tuple[float, dict, list]] = []
    for rings_arr, rings_codes in zip(polys, codes):
        starts = [int(i) for i in np.flatnonzero(rings_codes == 1)]
        raw_outer = []
        holes = []
        for index, start in enumerate(starts):
            stop = starts[index + 1] if index + 1 < len(starts) else len(rings_arr)
            ring = _simplify_ring_eps(rings_arr[start:stop], eps)
            if not ring:
                continue
            if index == 0:
                raw_outer = ring
            elif polygon_area_deg2(ring) >= min_hole_area:
                holes.append(ring)
        if not raw_outer:
            continue
        bmin = min(p[1] for p in raw_outer)
        bmax = max(p[1] for p in raw_outer)
        area = polygon_area_deg2(raw_outer)
        is_chart_frame = area >= 0.985 * 64800.0 and bmin <= -89.9 and bmax >= 89.9
        if is_chart_frame:
            frame_ring = [[-180.0, -90.0], [180.0, -90.0], [180.0, 90.0], [-180.0, 90.0], [-180.0, -90.0]]
            allsky_items.append((4e5, {"allsky": True, "holes": holes}, frame_ring))
        elif area >= min_outer_area:
            outer_items.append((area, {"outer": raw_outer, "holes": holes}, raw_outer))
    allsky_items.sort(key=lambda item: item[0], reverse=True)
    outer_items.sort(key=lambda item: item[0], reverse=True)
    combined = allsky_items + outer_items
    if max_groups is not None and max_groups > 0:
        combined = combined[:max_groups]
    groups = [item[1] for item in combined]
    outers_only = [item[2] for item in combined]
    return groups, outers_only


def groups_containment_metrics(
    groups: list[dict],
    grid: np.ndarray,
    sample_n: int = 40000,
    seed: int = 12345,
) -> tuple[float, float]:
    """Solid-angle-weighted Monte Carlo IoU and drawn true sky fraction of polygonGroups.

    Samples grid nodes with probability proportional to their spherical cell solid
    angle (proportional to cos(b)), so equal sample weights represent true sky area.
    Non-overlapping outer rings and hole rings are tested via two combined matplotlib
    Path objects (nonzero winding on disjoint simple rings equals union membership).
    """
    lons = np.linspace(-180.0, 180.0, grid.shape[1])
    lats = np.linspace(-90.0, 90.0, grid.shape[0])
    L, B = np.meshgrid(lons, lats)
    db = 180.0 / (grid.shape[0] - 1)
    w_row = np.sin(np.deg2rad(np.clip(lats + db / 2.0, -90.0, 90.0))) - np.sin(np.deg2rad(np.clip(lats - db / 2.0, -90.0, 90.0)))
    w2 = np.broadcast_to(w_row[:, None], L.shape)
    rng = np.random.default_rng(seed)
    probs = w2.ravel() / w2.sum()
    idx = rng.choice(L.size, size=min(sample_n, L.size), replace=False, p=probs)
    pts = np.column_stack([L.ravel()[idx], B.ravel()[idx]])
    ref = grid.ravel()[idx]

    oa, oc, ha, hc = [], [], [], []

    def add_ring(ring: list, is_hole: bool) -> None:
        arr = np.asarray(ring, dtype=float)
        if len(arr) < 3:
            return
        codes = np.array([1] + [2] * (len(arr) - 2) + [79], dtype=np.uint8)
        if is_hole:
            ha.append(arr)
            hc.append(codes)
        else:
            oa.append(arr)
            oc.append(codes)

    for g in groups:
        if g.get("allsky"):
            add_ring([[-180.0, -90.0], [180.0, -90.0], [180.0, 90.0], [-180.0, 90.0], [-180.0, -90.0]], False)
        else:
            add_ring(g.get("outer") or [], False)
        for h in g.get("holes") or []:
            add_ring(h, True)

    in_o = MplPath(np.vstack(oa), np.concatenate(oc)).contains_points(pts) if oa else np.zeros(len(pts), dtype=bool)
    in_h = MplPath(np.vstack(ha), np.concatenate(hc)).contains_points(pts) if ha else np.zeros(len(pts), dtype=bool)
    out = in_o & ~in_h
    union_n = int(np.count_nonzero(out | ref))
    iou = float(np.count_nonzero(out & ref) / union_n) if union_n else 1.0
    drawn_frac = float(np.count_nonzero(out) / len(pts))
    return iou, drawn_frac


def get_with_retry(url: str, params: dict | None = None, timeout: int = 120, attempts: int = 4):
    last_exc: Exception | None = None
    for attempt in range(attempts):
        try:
            response = requests.get(url, params=params, timeout=timeout)
            response.raise_for_status()
            return response
        except Exception as exc:
            last_exc = exc
            time.sleep(2.0 * (attempt + 1))
    raise last_exc if last_exc else RuntimeError("request failed")


def get_record(mocserver_id: str, expr: str | None = None) -> dict:
    params = {"get": "record", "fmt": "json", "MAXREC": 1}
    if expr:
        params["expr"] = expr
    else:
        params["ID"] = mocserver_id
    response = get_with_retry(MOC_ENDPOINT, params=params, timeout=60)
    rows = response.json()
    if not rows:
        raise RuntimeError(f"No MOC record for {mocserver_id}")
    return rows[0]


def fetch_mocserver_orders(entry: dict, cache_dir: Path, use_cache: bool) -> tuple[dict[int, np.ndarray], str, str]:
    cache_file = cache_dir / "coverage_native.json"
    params: dict[str, str] = {"get": "anymoc", "fmt": "json"}
    if entry.get("mocserverId"):
        params["ID"] = entry["mocserverId"]
    elif entry.get("mocserverExpr"):
        params["expr"] = entry["mocserverExpr"]
    else:
        raise RuntimeError("Manifest entry has neither mocserverId/mocserverExpr nor supported mocUrl")

    if use_cache:
        if not cache_file.exists():
            raise RuntimeError(f"No cached native JSON MOC at {cache_file}; run without --use-cache once")
        content = cache_file.read_bytes()
        source_url = MOC_ENDPOINT + "?" + requests.compat.urlencode(params)
    else:
        response = get_with_retry(MOC_ENDPOINT, params=params, timeout=120)
        content = response.content
        source_url = response.url
        # Validate before writing cache so bad responses never overwrite good cache.
        parse_orders_payload(json.loads(content))
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file.write_bytes(content)
    orders = parse_orders_payload(json.loads(content))
    return orders, source_url, str(cache_file.relative_to(ROOT))


def fetch_direct_fits_orders(entry: dict, cache_dir: Path, use_cache: bool) -> tuple[dict[int, np.ndarray], str, str]:
    cache_file = cache_dir / "coverage.fits"
    if use_cache:
        if not cache_file.exists():
            raise RuntimeError(f"No cached FITS MOC at {cache_file}; run without --use-cache once")
        content = cache_file.read_bytes()
        source_url = entry["mocUrl"]
    else:
        response = get_with_retry(entry["mocUrl"], timeout=180)
        content = response.content
        source_url = response.url
        parse_fits_moc(content)
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file.write_bytes(content)
    uniq = np.fromiter(parse_fits_moc(content), dtype=np.int64)
    # Vectorized UNIQ decode: order = floor(log2(uniq/4) / 2)
    orders_arr = np.floor(np.log2(uniq / 4.0) / 2.0).astype(np.int64)
    offsets = np.asarray([4 ** (o + 1) for o in orders_arr], dtype=np.int64)
    ipix_arr = uniq - offsets
    return {int(o): np.unique(ipix_arr[orders_arr == o]) for o in np.unique(orders_arr)}, source_url, str(cache_file.relative_to(ROOT))


def fetch_entry(entry: dict, use_cache: bool) -> dict:
    survey_id = entry["id"]
    try:
        cache_dir = CACHE / survey_id
        if entry.get("mocUrl"):
            orders, source_url, raw_path = fetch_direct_fits_orders(entry, cache_dir, use_cache)
            exact_fraction = orders_sky_fraction(orders)
        else:
            orders, source_url, raw_path = fetch_mocserver_orders(entry, cache_dir, use_cache)
            exact_fraction = orders_sky_fraction(orders)
        return {
            "id": survey_id,
            "parentId": entry.get("parentId"),
            "orders": orders,
            "exactFraction": exact_fraction,
            "method": entry.get("method", "official-moc"),
            "source": source_url,
            "rawFile": raw_path,
            "note": entry.get("note", ""),
        }
    except Exception as exc:
        return {"id": survey_id, "parentId": entry.get("parentId"), "error": str(exc)}


def point_catalog_circles_from_orders(
    orders: dict[int, np.ndarray],
    bin_deg: float = 0.4,
    radius: float = 0.3,
    max_count: int = 1600,
) -> list[list[float]]:
    """Small marker circles at real MOC cell positions for sparse point catalogues.

    Marker radius is a display symbol only, not a field-of-view, beam or exposure radius.
    """
    gl_parts, gb_parts = [], []
    for order, pixels in sorted(orders.items()):
        if order > 20:
            continue
        arr = np.asarray(pixels, dtype=np.int64)
        if arr.size == 0:
            continue
        if arr.size > 300_000:
            idx = np.linspace(0, arr.size - 1, 300_000).round().astype(int)
            arr = arr[idx]
        ra, dec = hp.pix2ang(1 << order, arr, nest=True, lonlat=True)
        a = np.deg2rad(np.asarray(ra, dtype=float))
        d = np.deg2rad(np.asarray(dec, dtype=float))
        x = np.cos(d) * np.cos(a)
        y = np.cos(d) * np.sin(a)
        z = np.sin(d)
        xg = -0.0548755604 * x - 0.8734370902 * y - 0.4838350155 * z
        yg = 0.4941094279 * x - 0.4448296300 * y + 0.7469822445 * z
        zg = -0.8676661490 * x - 0.1980763734 * y + 0.4559837762 * z
        gl_parts.append(np.mod(np.degrees(np.arctan2(yg, xg)), 360.0))
        gb_parts.append(np.degrees(np.arcsin(np.clip(zg, -1.0, 1.0))))
    if not gl_parts:
        return []
    l_arr = np.concatenate(gl_parts)
    b_arr = np.concatenate(gb_parts)
    nlon = max(1, int(round(360.0 / bin_deg)))
    nlat = max(1, int(round(180.0 / bin_deg)))
    il = np.floor(l_arr / bin_deg).astype(int) % nlon
    ib = np.clip(np.floor((b_arr + 90.0) / bin_deg).astype(int), 0, nlat - 1)
    keys = np.unique(np.column_stack([il, ib]), axis=0)
    centers = np.column_stack([
        (keys[:, 0] + 0.5) * (360.0 / nlon) % 360.0,
        (keys[:, 1] + 0.5) * (180.0 / nlat) - 90.0,
    ])
    if len(centers) > max_count:
        idx = np.linspace(0, len(centers) - 1, max_count).round().astype(int)
        centers = centers[idx]
    return [[round(float(l), 4), round(float(b), 4), radius] for l, b in centers]


def sparse_circles_from_grid(grid: np.ndarray, radius: float = 0.7, max_count: int = 260) -> list[list[float]]:
    """Represent sparse point-catalogue detections as display circles on covered Galactic grid cells."""
    from astropy.coordinates import SkyCoord
    import astropy.units as u

    lon = np.linspace(-180.0, 180.0, grid.shape[1])
    lat = np.linspace(-90.0, 90.0, grid.shape[0])
    lon_grid, lat_grid = np.meshgrid(lon, lat)
    icrs = SkyCoord(lon_grid[grid] * u.deg, lat_grid[grid] * u.deg, frame="galactic").icrs
    nside = 64
    pix = hp.ang2pix(nside, np.asarray(icrs.ra.deg), np.asarray(icrs.dec.deg), nest=True, lonlat=True)
    covered = np.unique(pix)
    if covered.size == 0:
        return []
    if covered.size > max_count:
        # Keep a deterministic subset so sparse maps stay readable.
        idx = np.linspace(0, covered.size - 1, max_count).round().astype(int)
        covered = covered[idx]
    ra, dec = hp.pix2ang(nside, covered, nest=True, lonlat=True)
    gal = SkyCoord(np.asarray(ra) * u.deg, np.asarray(dec) * u.deg, frame="icrs").galactic
    cl = np.mod(np.asarray(gal.l.deg, dtype=float), 360.0)
    cb = np.asarray(gal.b.deg, dtype=float)
    return [[round(float(l), 4), round(float(b), 4), radius] for l, b in zip(cl.tolist(), cb.tolist())]


def build_parent_geometry(rows: list[dict]) -> tuple[dict[str, dict], dict[str, str]]:
    """Merge child MOCs (parentId) into their parent survey before polygon extraction."""
    errors = {row["id"]: row["error"] for row in rows if "error" in row}
    standalone: dict[str, dict] = {}
    children_map: dict[str, list[dict]] = {}
    for row in rows:
        if "error" in row:
            continue
        pid = row.get("parentId")
        if pid and pid != row["id"]:
            children_map.setdefault(pid, []).append(row)
        else:
            standalone[row["id"]] = row

    for pid, children in children_map.items():
        child_ids = sorted(c["id"] for c in children)
        if pid in standalone:
            base = standalone[pid]
            merged_orders = {o: arr.copy() for o, arr in base["orders"].items()}
            for child in children:
                merge_orders(merged_orders, child["orders"])
            base["orders"] = merged_orders
            base["exactFraction"] = orders_sky_fraction(merged_orders)
            base["note"] = f"{base.get('note', '').rstrip('.')} [merged component MOCs: {', '.join(child_ids)}]"
        else:
            merged_orders: dict[int, np.ndarray] = {}
            for child in children:
                merge_orders(merged_orders, child["orders"])
            methods = {c["method"] for c in children}
            method = "official-moc" if methods == {"official-moc"} else "catalog-derived"
            note = f"Merged component MOCs ({', '.join(child_ids)}): " + " ".join(
                sorted({str(c.get("note", "")).strip() for c in children if c.get("note")})
            )
            standalone[pid] = {
                "id": pid,
                "orders": merged_orders,
                "exactFraction": orders_sky_fraction(merged_orders),
                "method": method,
                "source": children[0]["source"],
                "rawFile": children[0]["rawFile"],
                "note": note,
            }

    final_rows = list(standalone.values())

    footprints: dict[str, dict] = {}
    for row in final_rows:
        try:
            mask = orders_to_mask(row["orders"], TARGET_NSIDE)
            grid = sample_grid(mask)
            fraction = row["exactFraction"]
            note = row["note"]
            method_out = row["method"]
            if fraction >= 0.985:
                geometry = {"type": "allsky", "frame": "galactic", "singlePath": True}
                note = (
                    f"{note.rstrip('.')} MOC 天区占比约 {fraction:.1%}（接近全天），图上以虚线全天外框示意；"
                    "实际灵敏度与曝光高度非均匀，正式分析请使用原始 MOC 或产品 mask。"
                )
            else:
                # Keep all simplified rings and tune detail (eps) only through vertex budget;
                # verify geometric fidelity against the sampled MOC mask before drawing polygons.
                best = None
                chosen = None
                for eps in (0.08, 0.15, 0.25, 0.4):
                    groups, polygons = extract_polygon_groups(
                        grid,
                        apply_closing=False,
                        eps=eps,
                        min_outer_area=0.01,
                        min_hole_area=0.01,
                    )
                    if not groups:
                        continue
                    tot_v = sum(len(g.get("outer") or []) for g in groups) + sum(
                        len(h) for g in groups for h in (g.get("holes") or [])
                    )
                    iou, drawn_frac = groups_containment_metrics(groups, grid, sample_n=30000)
                    area_ratio = drawn_frac / fraction if fraction > 0 else 0.0
                    cand = (eps, groups, polygons, tot_v, iou, drawn_frac, area_ratio)
                    if best is None or iou > best[4]:
                        best = cand
                    if tot_v <= 45000 and iou >= 0.88 and 0.85 <= area_ratio <= 1.18:
                        chosen = cand
                        break
                if chosen is not None:
                    eps, groups, polygons, tot_v, iou, drawn_frac, _ = chosen
                    geometry = {
                        "type": "polygons",
                        "frame": "galactic",
                        "polygons": polygons,
                        "polygonGroups": groups,
                        "singlePath": True,
                    }
                    extra = "目录检测天区分布，不是曝光 mask。" if row["method"] == "catalog-derived" else "不代表曝光均匀性或灵敏度。"
                    note = (
                        f"{note.rstrip('.')} 绘制为 MOC 简化空间轮廓（简化多边形球面面积 {drawn_frac * 41253:.0f} deg²，"
                        f"原始 MOC 像素精确面积 {fraction * 41253:.0f} deg²，轮廓与栅格 IoU≈{iou:.2f}），{extra}"
                    )
                else:
                    markers = point_catalog_circles_from_orders(row["orders"])
                    if not markers:
                        raise RuntimeError("MOC mask produced neither faithful polygonGroups nor marker positions")
                    geometry = {"type": "circles", "frame": "galactic", "circles": markers}
                    method_out = "catalog-derived"
                    iou_txt = f"{best[4]:.2f}" if best is not None else "无有效轮廓"
                    note = (
                        f"{note.rstrip('.')} 该 MOC 为离散源/碎块型点源分布，连成实心多边形会失真（轮廓 IoU 仅 {iou_txt}），"
                        f"故改用 {len(markers)} 个 0.3° 小圆标记其空间位置分布（圆半径仅为可见显示符号，不代表视场、束团或曝光大小；"
                        f"原始 MOC 像素面积占比 {fraction:.3%}），图上反映目录/像素位置而非曝光范围。"
                    )
            footprints[row["id"]] = {
                "id": row["id"],
                **geometry,
                "method": method_out,
                "source": row["source"],
                "rawFile": row["rawFile"],
                "skyFraction": round(fraction, 6),
                "note": note,
            }
        except Exception as exc:
            errors[row["id"]] = str(exc)
    return footprints, errors


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--use-cache", action="store_true", help="Rebuild geometry from cached MOC downloads without network access")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(lambda entry: fetch_entry(entry, args.use_cache), manifest["entries"]))
    footprints, errors = build_parent_geometry(results)
    payload = {
        "meta": {
            "updated": manifest["meta"]["updated"],
            "projection": "Mollweide",
            "frame": "galactic",
            "targetNside": TARGET_NSIDE,
            "mocQueryOrder": MOC_QUERY_ORDER,
            "note": "Geometry is simplified for interactive display. Use the linked official product for quantitative footprint work.",
        },
        "footprints": footprints,
        "errors": errors,
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {OUTPUT}: {len(footprints)} footprints, {len(errors)} errors")
    for survey_id, error in errors.items():
        print(f"  {survey_id}: {error}")


if __name__ == "__main__":
    main()
