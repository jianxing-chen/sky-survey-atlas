#!/usr/bin/env python3
"""Validate survey metadata and resolved footprint geometry."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
REQUIRED = [
    "id", "name", "nameZh", "bandGroup", "dataTypes", "status", "originalGoal",
    "summary", "coverage", "release", "access", "sources", "mapSource", "mapPrecision",
    "mapNote", "bestFor", "quickStart", "cautions", "publicationState",
]
VALID_BANDS = {"optical", "near-ir", "mid-ir", "far-ir", "uv", "x-ray", "gamma-ray", "radio", "mm-submm", "cmb"}
VALID_TYPES = {"imaging", "photometry", "spectroscopy", "astrometry", "time-domain", "events", "hi", "polarization", "ifu"}
VALID_METHODS = {"official-moc", "official-footprint", "official-boundary", "catalog-derived", "official-image", "nominal-allsky", "archive-geometry", "planned-footprint"}
VALID_REGION_TYPES = {"all-sky", "wide-field", "fields", "pointed"}
PLACEHOLDER_DEPTH_KEYS = {"深度口径", "深度口径说明", "点源极限灵敏度口径", "选源星等限口径", "说明", "口径说明"}
PLACEHOLDER_RES_KEYS = PLACEHOLDER_DEPTH_KEYS | {"分辨率说明", "分辨率口径说明", "角分辨率说明"}
BANNED_TEMPLATE_SNIPPETS = [
    "事件/暂现源巡天的灵敏度以触发阈值",
    "点源极限随天区位置、积分曝光次数与 seeing/波束条件变化",
]
# Verified via doi.org CSL metadata to be completely unrelated papers or unregistered handles (2026-12-23 audit).
KNOWN_WRONG_OR_UNREGISTERED_DOIS = [
    "10.1051/0004-6361/202038879",   # white dwarf C/O phase diagram, was on sedigism
    "10.1051/0004-6361:20041514",    # GRB synchro-curvature, was on hellas
    "10.1086/511270",                # NLTE B-star atmosphere grid, was on grs
    "10.1088/0004-637x/746/2/188",   # GCLASS paper, was on clash
    "10.1088/0004-637x/754/1/71",    # Orion cluster RHD simulations, was on mipsgal
    "10.1088/0004-637x/772/1/77",    # HerMES anisotropies paper, was on hers (HerS Stripe 82)
    "10.1088/0004-637x/784/2/104",   # exoplanet orbital dynamics, was on glimpse
    "10.1093/mnras/staa2567",        # GRB jet structure, was on iphas
    "10.71621/n9hd-sj09",            # unregistered handle (404 at doi.org), was on supermightee_dr1
    "10.1111/j.1365-2966.2010.17238.x",  # defocusing photometry, was on draft s4g
    "10.1093/mnras/stx1902",         # PAH-merger relation, was on draft taipan
    "10.1051/0004-6361/201345483",   # unregistered A&A handle (404), was on draft vvds
    "10.1093/mnras/stae1142",        # TRAPPIST-1e biosignatures, was on draft mals
    "10.1086/384444",                # medieval Liber Aristotilis review in Isis, was on draft dame_co
    "10.1086/425050",                # SDSS low-latitude imaging, was on draft sgps
]
BANNED_WRONG_NAMES = ["Southern External Galaxy Infrared Milky Way Survey"]
OPTICAL_ONLY_UNITNOTE_SNIPPETS = ["s⁻¹ cm⁻² Å⁻¹", "波长单位 Å", "选源星等不等于单谱"]


def as_list(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def valid_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def validate_geometry(footprint: dict) -> list[str]:
    errors = []
    kind = footprint.get("type")
    if kind not in {"allsky", "polygons", "circles", "cells"}:
        return [f"invalid geometry type {kind!r}"]
    if kind in {"polygons", "circles", "cells"}:
        key = {"polygons": "polygons", "circles": "circles", "cells": "cells"}[kind]
        items = footprint.get(key) or []
        if not items:
            errors.append(f"empty {key}")
        for index, item in enumerate(items):
            if kind == "polygons":
                if len(item) < 3:
                    errors.append(f"polygon {index} has <3 points")
                for lon, lat in item:
                    if not (-180.0 <= lon <= 360.0 and -90 <= lat <= 90):
                        errors.append(f"polygon {index} coordinate out of range: {lon},{lat}")
            else:
                if len(item) != 3:
                    errors.append(f"{kind} {index} must have lon,lat,radius")
                    continue
                lon, lat, radius = item
                if not (0 <= lon <= 360 and -90 <= lat <= 90 and radius > 0):
                    errors.append(f"{kind} {index} value out of range")
    for h_index, hole in enumerate(footprint.get("holes") or []):
        if len(hole) < 3:
            errors.append(f"hole {h_index} has <3 points")
        for lon, lat in hole:
            if not (-180.0 <= lon <= 360.0 and -90 <= lat <= 90):
                errors.append(f"hole {h_index} coordinate out of range: {lon},{lat}")
    for g_index, group in enumerate(footprint.get("polygonGroups") or []):
        rings = list(group.get("holes") or [])
        if not group.get("allsky"):
            outer = group.get("outer")
            if not outer or len(outer) < 3:
                errors.append(f"polygonGroup {g_index} missing outer ring")
                rings.extend([outer] if outer else [])
            else:
                rings.append(outer)
        for ring in rings:
            if len(ring) < 3:
                errors.append(f"polygonGroup {g_index} ring has <3 points")
            for lon, lat in ring:
                if not (-180.0 <= lon <= 360.0 and -90 <= lat <= 90):
                    errors.append(f"polygonGroup {g_index} coordinate out of range: {lon},{lat}")
    return errors


def validate_metadata_rules(survey: dict) -> list[str]:
    """Guard against placeholder depth/resolution shells, missing unitNote and dialect-wrong ADQL."""
    errors = []
    sid = survey.get("id", "<missing>")
    if survey.get("regionType") not in VALID_REGION_TYPES:
        errors.append(f"{sid}: invalid regionType {survey.get('regionType')!r}")
    d = survey.get("depth")
    r = survey.get("resolution")
    if survey.get("publicationState") != "draft":
        if not isinstance(survey.get("unitNote"), str) or not survey["unitNote"].strip():
            errors.append(f"{sid}: published entry missing unitNote")
        if not d or (isinstance(d, dict) and set(d.keys()).issubset(PLACEHOLDER_DEPTH_KEYS)):
            errors.append(f"{sid}: depth is missing or placeholder-only")
        d_txt = json.dumps(d, ensure_ascii=False) if d is not None else ""
        for snippet in BANNED_TEMPLATE_SNIPPETS:
            if snippet in d_txt:
                errors.append(f"{sid}: depth contains generic template phrase")
        if (
            not r
            or (isinstance(r, dict) and set(r.keys()).issubset(PLACEHOLDER_RES_KEYS))
            or (isinstance(r, str) and not any(ch.isdigit() for ch in r))
        ):
            errors.append(f"{sid}: resolution is missing or placeholder-only")
    name_blob = json.dumps([survey.get("name"), survey.get("shortName"), survey.get("aliases"), survey.get("summary")], ensure_ascii=False)
    for bad_name in BANNED_WRONG_NAMES:
        if bad_name in name_blob:
            errors.append(f"{sid}: known wrong survey full name present ({bad_name})")
    url_blob = " ".join(as_list(survey.get("sources")) + as_list(survey.get("access"))).lower()
    for bad_doi in KNOWN_WRONG_OR_UNREGISTERED_DOIS:
        if bad_doi.lower() in url_blob:
            errors.append(f"{sid}: known wrong/unregistered DOI present in sources/access ({bad_doi})")
    bands = set(as_list(survey.get("bandGroup")))
    un = str(survey.get("unitNote") or "")
    if un and not (bands & {"optical", "uv", "near-ir", "mid-ir"}):
        for snip in OPTICAL_ONLY_UNITNOTE_SNIPPETS:
            if snip in un:
                errors.append(f"{sid}: optical-only unitNote phrase {snip!r} on bandGroup {sorted(bands)}")
    tap = survey.get("tap")
    if tap is not None:
        if not isinstance(tap, dict):
            errors.append(f"{sid}: tap must be an object")
        else:
            for key in ("endpoint", "sync", "table", "adql", "verifiedOn"):
                if not tap.get(key):
                    errors.append(f"{sid}: tap missing {key}")
            if tap.get("sync") and not valid_url(str(tap["sync"])):
                errors.append(f"{sid}: invalid tap.sync URL")
            adql = str(tap.get("adql") or "")
            if "SELECT" not in adql.upper():
                errors.append(f"{sid}: tap.adql must contain SELECT")
            if tap.get("service") == "datalab" and ("q3c_radial_query" not in adql or "POINT(" in adql):
                errors.append(f"{sid}: Datalab tap ADQL must use q3c_radial_query instead of POINT/CIRCLE")
    return errors


def main() -> int:
    surveys = json.loads((DATA / "surveys.json").read_text(encoding="utf-8"))["surveys"]
    resolved = json.loads((DATA / "footprints.resolved.json").read_text(encoding="utf-8"))["footprints"]
    errors = []
    warnings = []
    ids = set()
    for survey in surveys:
        survey_id = survey.get("id", "<missing>")
        if survey_id in ids:
            errors.append(f"duplicate id: {survey_id}")
        ids.add(survey_id)
        for field in REQUIRED:
            if field not in survey or survey[field] in (None, "", []):
                errors.append(f"{survey_id}: missing {field}")
        if "shortName" in survey and (not isinstance(survey["shortName"], str) or not survey["shortName"].strip()):
            errors.append(f"{survey_id}: shortName must be a non-empty string")
        for band in as_list(survey.get("bandGroup")):
            if band not in VALID_BANDS:
                errors.append(f"{survey_id}: invalid bandGroup {band}")
        for data_type in as_list(survey.get("dataCategories")):
            if data_type not in VALID_TYPES:
                errors.append(f"{survey_id}: invalid dataCategory {data_type}")
        if survey.get("mapPrecision") not in VALID_METHODS:
            errors.append(f"{survey_id}: invalid mapPrecision {survey.get('mapPrecision')}")
        if survey.get("statusGroup") not in {"completed", "ongoing", "archive", "partial", "planned"}:
            errors.append(f"{survey_id}: invalid statusGroup {survey.get('statusGroup')}")
        errors.extend(validate_metadata_rules(survey))
        references = {url for url in as_list(survey.get("sources")) + as_list(survey.get("access")) if valid_url(url)}
        if len(references) < 2:
            errors.append(f"{survey_id}: fewer than 2 valid official references")
        for url in as_list(survey.get("sources")) + as_list(survey.get("access")) + as_list(survey.get("mapSource")):
            if url and not valid_url(url):
                errors.append(f"{survey_id}: invalid URL {url}")
        if survey.get("publicationState") != "draft":
            footprint = resolved.get(survey_id)
            if not footprint:
                errors.append(f"{survey_id}: no resolved footprint")
            else:
                errors.extend(f"{survey_id}: {message}" for message in validate_geometry(footprint))
                if survey.get("mapPrecision") != footprint.get("method"):
                    errors.append(f"{survey_id}: mapPrecision does not match resolved footprint method")
                if footprint.get("note") and survey.get("mapNote") != footprint.get("note"):
                    errors.append(f"{survey_id}: mapNote does not match resolved footprint note")
        elif not survey.get("draftReason"):
            warnings.append(f"{survey_id}: draft entry has no draftReason")
        if survey.get("mapPrecision") in {"official-boundary", "catalog-derived", "nominal-allsky", "archive-geometry"}:
            warnings.append(f"{survey_id}: {survey.get('mapPrecision')} geometry is not an exact exposure mask")
    extra_footprints = sorted(set(resolved) - ids)
    if extra_footprints:
        warnings.append(f"resolved footprints without survey records: {', '.join(extra_footprints)}")
    manifest = json.loads((DATA / "footprint_manifest.json").read_text(encoding="utf-8"))
    for entry in manifest.get("entries", []):
        entry_id = entry.get("id", "<missing>")
        parent_id = entry.get("parentId")
        if parent_id and parent_id not in ids:
            errors.append(f"footprint manifest {entry_id}: unknown parentId {parent_id}")
        elif entry_id not in ids and not parent_id:
            warnings.append(f"footprint manifest {entry_id}: no survey record or parentId")
    print(f"Surveys: {len(surveys)}; footprints: {len(resolved)}")
    print(f"Errors: {len(errors)}; precision notices: {len(warnings)}")
    for error in errors:
        print(f"ERROR {error}")
    for warning in warnings:
        if "footprint manifest" in warning:
            print(f"WARNING {warning}")
    if not errors:
        print("Validation passed")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
