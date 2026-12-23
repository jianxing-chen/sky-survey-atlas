#!/usr/bin/env python3
"""Query CDS MOCServer for candidate coverage records.

This is a discovery aid, not an automatic selector.  A human must choose the
record that actually matches the survey/release before it enters the manifest.
"""
from __future__ import annotations

import concurrent.futures
import json
import re
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "https://alasky.cds.unistra.fr/MocServer/query"

NAMES = [
    "SDSS", "Pan-STARRS1", "Dark Energy Survey", "Gaia", "LAMOST",
    "DESI Legacy Imaging Surveys", "KiDS", "HSC", "UKIDSS", "VISTA",
    "2MASS All-Sky", "WISE", "GALEX", "Zwicky Transient Facility",
    "Palomar Transient Factory", "OGLE", "ASAS-SN", "ATLAS", "Catalina Sky Survey",
    "2dF Galaxy Redshift Survey", "6dF Galaxy Survey", "GAMA", "RAVE", "GALAH",
    "APOGEE", "Gaia-ESO", "DESI", "MaNGA", "CALIFA", "SAMI",
    "Fermi LAT", "Chandra", "eROSITA", "XMM-Newton", "Swift BAT", "AGILE",
    "NuSTAR", "ROSAT", "Einstein", "HEAO-1", "ASCA", "ART-XC", "EGRET", "COMPTEL",
    "Spitzer", "Herschel", "AKARI", "NVSS", "FIRST", "RACS", "EMU", "LoTSS",
    "TGSS-ADR1", "GLEAM", "QUIJOTE", "ALFALFA", "HIPASS", "WALLABY", "THINGS",
    "H-ATLAS", "HerMES", "HELP", "S2CLS", "IRAS", "Planck", "WMAP", "COBE",
    "ACT", "SPT", "BICEP", "TESS", "Kepler", "MOA", "KMTNet", "VST ATLAS",
    "MAXI", "XMM Slew", "Einstein Probe", "SVOM", "INTEGRAL SPI", "SWIRE",
    "Herschel Reference Survey", "VVV", "VIKING", "VMC", "JCMT Plane Survey",
    "Bolocam", "C-BASS", "MIGHTEE", "LADUMA", "xGASS", "CHIP", "FLASH",
]


def query(name: str) -> dict:
    expr = f"obs_title='*{name}*'"
    try:
        response = requests.get(
            ENDPOINT,
            params={"get": "record", "fmt": "json", "expr": expr, "MAXREC": 50},
            timeout=45,
        )
        response.raise_for_status()
        rows = response.json()
    except Exception as exc:  # discovery may be partial; keep the error visible
        return {"name": name, "error": str(exc), "candidates": []}

    def score(row: dict) -> tuple[float, int]:
        title = row.get("obs_title", "").lower()
        fraction = float(row.get("moc_sky_fraction") or 0)
        bonus = 0
        if name.lower() in title:
            bonus += 2
        if row.get("dataproduct_type") == "catalog":
            bonus += 1
        if any(word in title for word in ("counterpart", "match", "companion", "candidate")):
            bonus -= 2
        return fraction + bonus * 0.01, bonus

    rows = sorted(rows, key=score, reverse=True)
    keep = []
    for row in rows[:12]:
        keep.append({
            "id": row.get("ID"),
            "title": row.get("obs_title"),
            "type": row.get("dataproduct_type"),
            "moc_type": row.get("moc_type"),
            "sky_fraction": row.get("moc_sky_fraction"),
            "moc_url": row.get("moc_access_url"),
            "description_url": row.get("obs_description_url"),
            "collection": row.get("obs_collection"),
        })
    return {"name": name, "candidates": keep}


def main() -> None:
    output = ROOT / "工具" / "moc_candidates.json"
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(query, NAMES))
    output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {output} ({len(results)} queries)")


if __name__ == "__main__":
    main()
