#!/usr/bin/env python3
"""Write explicit sky-region type (regionType) and short official areaLabel to surveys.

Fixes the legacy heuristic coverageGroup() that scanned Chinese coverage text with
regexes like /field/ or /archive/, misclassifying SDSS/DES as 'fields' and Kepler/OGLE
as 'all-sky'. regionType uses the four UI filter keys:
  all-sky   全天/近全天（南北广覆盖或全天扫描）
  wide-field 大片天区（连续大天区、银道面条带、南北几片大宽场）
  fields    离散场/样本（分离视场、深场、目标星系样本）
  pointed   点源/指向目录（点源目录或独立定点观测汇编，非连续面覆盖）
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REGION_TYPE_MAP: dict[str, list[str]] = {
    "all-sky": [
        "gaia", "twomass", "wise_neowise", "fermi_lat", "swift_bat", "agile", "akari", "rosat",
        "heao1", "egret", "comptel", "planck", "wmap", "cobe", "iras", "galex", "maxi", "tess",
        "hipparcos", "euve", "uhuru", "fermi_gbm", "batse", "gecam", "chime_frb", "spherex",
        "panstarrs1", "atlas", "asas_sn", "nvss", "hipass", "racs", "erosita", "hi4pi",
        "pmn_gb6", "superwasp",
    ],
    "wide-field": [
        "sdss", "des", "legacy", "desi", "euclid", "kids", "hsc_ssp", "ztf", "skymapper", "delve",
        "nsc", "decaps", "pgir", "gpips", "splus", "lamost", "rave", "galah", "apogee", "6dfgs",
        "2dfgrs", "viking", "ukidss", "ukidss_las", "vvv", "vvvx", "vmc", "vista",
        "first", "lotss", "vlass", "wallaby", "emu", "chipass", "sumss", "tgss_adr1", "gleam",
        "wenss", "act", "spt", "bicep_keck", "quijote", "cgps", "mwisp", "grs", "sedigism",
        "higal", "jcmt_plane_survey", "bolocam_gps", "atlasgal", "glimpse", "mipsgal", "iphas",
        "vphasplus", "denis", "kmtnet", "catalina", "xmm_slew", "integral_ibis", "artxc",
        "integral_spi", "alfalfa", "crafts", "hawc", "lhaaso",
    ],
    "fields": [
        "spitzer", "herschel", "herschel_hrs", "hermes", "help", "h_atlas", "hers", "s2cls",
        "cfhtls", "gama", "manga", "califa", "sami", "gaia_eso", "k2", "moa", "ogle", "kepler",
        "ptf", "roman", "dreams", "hff", "candels_3dhst", "clash", "legus", "vla_cosmos",
        "aspecs", "a3cosmos_goodss", "chiles", "mightee_early_science", "askap_flash_pilot",
        "supermightee_dr1", "xgass", "vipers", "deep2", "wigglez", "hetdex", "deimos10k",
        "phat", "smash", "ukidss_uds", "ukidss_dxs", "einstein_probe", "mgcls", "spitzer_swire",
        "things",
    ],
    "pointed": [
        "chandra", "xmm_newton", "nustar", "einstein", "asca", "exosat", "rxte", "suzaku",
        "ixpe", "xrism", "bepposax", "1sax", "hellas", "wfc_survey", "insight_hxmt",
    ],
}

AREA_LABEL_OVERRIDES: dict[str, str] = {
    "sdss": "Legacy ~14,555 deg²", "panstarrs1": "3π ~30,000 deg²", "des": "~5,000 deg²",
    "gaia": "全天", "twomass": "全天", "wise_neowise": "全天", "legacy": "南北 ~20,000 deg²",
    "desi": "DR1 包络 ~12,121 deg²", "euclid": "Wide ~1,900 deg²", "nvss": "北天 ~34,000 deg²",
    "first": "南北 ~8,000 deg²", "planck": "全天", "wmap": "全天", "cobe": "全天",
    "irasskip": "全天", "iras": "全天（~98%）", "rosat": "全天软 X", "hipass": "南天近全天",
    "gleam": "南天 ~24,000 deg²", "chime_frb": "北天可及区", "kepler": "单视场 ~105 deg²",
    "k2": "C0–C19 ~1,759 deg²", "roman": "计划两季 ~1.88 deg²", "phat": "M31 盘 0.5 deg²",
    "hetdex": "非连续 IFU 86.67 deg²", "deimos10k": "COSMOS 内离散缝", "decaps": "官方 2,700 deg²",
    "pgir": "官方 30,470 deg²（包络）", "gpips": "官方 76 deg²", "nsc": "官方 35,273 deg²",
    "delve": "DR3 griz ~20,000 deg²", "smash": "DR2 成像 480 deg²", "splus": "DR4 >3,000 deg²",
    "vipers": "PDR-2 ~23.5 deg²", "deep2": "综述 2.8 deg²（四场）", "wigglez": "设计 ~1,000 deg²",
    "hsc_ssp": "多层天区（Wide 为主）", "kids": "南北场 ~1,350 deg²", "ztf": "北天可及 ~31,392 deg²（图示）",
}


def auto_area_label(s: dict, fp: dict | None) -> str:
    sid = s["id"]
    if sid in AREA_LABEL_OVERRIDES:
        return AREA_LABEL_OVERRIDES[sid]
    cov = str(s.get("coverage") or "")
    # Look for an explicit deg² figure in the first sentence of official coverage text
    first_sent = re.split(r"[。.;]\s*", cov)[0] if cov else ""
    m = re.search(r"([~≈]?\s*\d[\d,\.]*)\s*deg²", first_sent)
    if m:
        val = m.group(1).replace(" ", "")
        if val not in {"1", "2"} or "deg²" in first_sent[:20]:
            return f"{val} deg²" + ("（正文）" if len(first_sent) > 40 else "")
    m2 = re.search(r"(\d{1,2})\s*sq\.?\s*deg|\b(\d+(?:\.\d+)?)\s*deg\s*squared", first_sent, re.I)
    if m2:
        num = m2.group(1) or m2.group(2)
        return f"{num} deg²"
    sf = (fp or {}).get("skyFraction")
    if s.get("mapPrecision") == "catalog-derived":
        return "目录位置分布"
    if sf is not None and sf > 0:
        pct = sf * 100
        txt = f"{pct:.1f}%" if pct >= 0.1 else f"{pct:.3f}%"
        return f"图示占比 {txt}"
    return "面积口径见详情"


def main() -> None:
    path = ROOT / "源数据" / "surveys.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = payload["surveys"]
    by_id = {r["id"]: r for r in rows}
    fp = json.loads((ROOT / "源数据" / "footprints.resolved.json").read_text(encoding="utf-8"))["footprints"]

    assigned: dict[str, str] = {}
    for region, ids in REGION_TYPE_MAP.items():
        for rid in ids:
            assert rid not in assigned, f"Duplicate region assignment for {rid}"
            assigned[rid] = region

    pub_ids = {r["id"] for r in rows if r.get("publicationState") != "draft"}
    missing_pub = sorted(pub_ids - set(assigned.keys()))
    assert not missing_pub, f"Published surveys missing explicit regionType: {missing_pub}"

    for r in rows:
        sid = r["id"]
        r["regionType"] = assigned.get(sid, "wide-field")
        r["areaLabel"] = auto_area_label(r, fp.get(sid))

    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    from collections import Counter
    counts = Counter(by_id[i]["regionType"] for i in pub_ids)
    print("Published regionType distribution:", dict(counts))


if __name__ == "__main__":
    main()
