#!/usr/bin/env python3
"""Harvest live official TAP table and column metadata for our surveys.

Queries ONLY tap_schema metadata views (lightweight) on public official TAP services.
Never guesses table or column names. Output: 缓存/tap_metadata.json
"""
from __future__ import annotations

import json
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "缓存" / "tap_metadata.json"

SERVICES = {
    "irsa": {
        "label": "IRSA TAP (NASA/IPAC Infrared Science Archive)",
        "endpoint": "https://irsa.ipac.caltech.edu/TAP",
        "sync": "https://irsa.ipac.caltech.edu/TAP/sync",
        "skip_schemas": {"TAP_SCHEMA", "tap_schema", "tap_ancillary", "ivoa", "caom", "simulated"},
    },
    "datalab": {
        "label": "NOIRLab Astro Data Lab TAP",
        "endpoint": "https://datalab.noirlab.edu/tap",
        "sync": "https://datalab.noirlab.edu/tap/sync",
        "skip_schemas": {"TAP_SCHEMA", "tap_schema", "ivoa_calibrated", "ivoa_coadd", "ivoa_raw", "dltest", "tap_upload"},
    },
    "mast": {
        "label": "MAST TAP (STScI Mikulski Archive)",
        "endpoint": "https://mast.stsci.edu/vo-tap/api/v0.1",
        "sync": "https://mast.stsci.edu/vo-tap/api/v0.1/sync",
        "skip_schemas": {"TAP_SCHEMA", "tap_schema", "ivoa", "vo", "TAP_UPLOAD", "tap_upload"},
    },
    "gaia": {
        "label": "Gaia Archive TAP (ESA)",
        "endpoint": "https://gea.esac.esa.int/tap-server/tap",
        "sync": "https://gea.esac.esa.int/tap-server/tap/sync",
        "skip_schemas": {"TAP_SCHEMA", "tap_schema", "tap_upload", "job_upload", "tap_config", "public", "external"},
    },
    "heasarc_xamin": {
        "label": "HEASARC Xamin TAP (NASA)",
        "endpoint": "https://heasarc.gsfc.nasa.gov/xamin/vo/tap",
        "sync": "https://heasarc.gsfc.nasa.gov/xamin/vo/tap/sync",
        "skip_schemas": {"TAP_SCHEMA", "tap_schema", "xamin", "tap_upload"},
    },
}


def parse_votable(text: str) -> list[dict]:
    root = ET.fromstring(text.encode("utf-8") if isinstance(text, str) else text)
    # Find fields and rows regardless of namespace prefix version
    fields = []
    for f in root.iter():
        if f.tag.endswith("FIELD"):
            fields.append(f.attrib.get("name") or f.attrib.get("ID") or "")
    rows = []
    for tr in root.iter():
        if tr.tag.endswith("TR"):
            vals = []
            for td in tr:
                if td.tag.endswith("TD"):
                    vals.append(td.text or "")
            if vals:
                rows.append(dict(zip(fields, vals)))
    return rows


def query(svc: dict, adql: str, retries: int = 2) -> list[dict]:
    for attempt in range(retries + 1):
        try:
            r = requests.get(
                svc["sync"],
                params={"REQUEST": "doQuery", "LANG": "ADQL", "QUERY": adql},
                headers={"User-Agent": "SurveyAtlasResearchAudit/1.0"},
                timeout=(10, 45),
            )
            if r.status_code == 200 and "<VOTABLE" in r.text:
                return parse_votable(r.text)
            print(f"  WARN status={r.status_code} msg={r.text[:160].replace(chr(10), ' ')}")
        except Exception as e:
            print(f"  WARN attempt {attempt+1} err: {type(e).__name__} {str(e)[:100]}")
        time.sleep(1.5 * (attempt + 1))
    return []


def main() -> None:
    result = {}
    for key, svc in SERVICES.items():
        print(f"=== Harvesting {key} ({svc['label']}) ===", flush=True)
        schemas_rows = query(svc, "SELECT schema_name FROM tap_schema.schemas")
        all_schemas = [r.get("schema_name", "") for r in schemas_rows if r.get("schema_name")]
        keep_schemas = [s for s in all_schemas if s not in svc["skip_schemas"] and not s.lower().startswith("ivoa_")]
        print(f"  schemas: total={len(all_schemas)}, non-system={len(keep_schemas)}")
        tables = []
        # Query tables in chunks of schemas to avoid overly long SQL IN clauses or response limits
        for i in range(0, len(keep_schemas), 40):
            chunk = keep_schemas[i:i + 40]
            in_list = ",".join("'" + s.replace("'", "''") + "'" for s in chunk)
            q = f"SELECT schema_name, table_name, description FROM tap_schema.tables WHERE schema_name IN ({in_list})"
            rows = query(svc, q)
            tables.extend(rows)
            time.sleep(0.3)
        # For services without tap_schema.schemas or partial, fallback to all non-system tables
        if not tables:
            rows = query(svc, "SELECT schema_name, table_name, description FROM tap_schema.tables")
            tables = [r for r in rows if r.get("schema_name", "").lower() not in {s.lower() for s in svc["skip_schemas"]} and not r.get("schema_name", "").lower().startswith("ivoa_")]
        print(f"  tables retrieved: {len(tables)}")
        result[key] = {
            "label": svc["label"], "endpoint": svc["endpoint"], "sync": svc["sync"],
            "schemas": keep_schemas, "tables": tables, "columns": {},
        }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Saved", OUT)


if __name__ == "__main__":
    main()
