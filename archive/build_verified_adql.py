#!/usr/bin/env python3
"""Build and LIVE-VERIFY runnable ADQL examples on official TAP endpoints.

Dialects are matched to each TAP service and verified by executing the exact SQL:
- NOIRLab Datalab: WHERE q3c_radial_query(ra, dec, ra0, dec0, rad) = 't' (degrees)
- IRSA / Gaia / Xamin: WHERE CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', ...)) = 1
- MAST TAP: CONTAINS(...), radius <= 0.2 deg (MAST hard limit is 0.25 deg)
"""
from __future__ import annotations

import json
import re
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urlparse

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tap_query import tap_query  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "缓存"
meta = json.loads((CACHE / "tap_metadata.json").read_text(encoding="utf-8"))
cols_meta = json.loads((CACHE / "tap_columns.json").read_text(encoding="utf-8"))

SVC_INFO = {
    "irsa": {"label": meta["irsa"]["label"], "endpoint": meta["irsa"]["endpoint"], "sync": meta["irsa"]["sync"]},
    "datalab": {"label": meta["datalab"]["label"], "endpoint": meta["datalab"]["endpoint"], "sync": meta["datalab"]["sync"]},
    "gaia": {"label": meta["gaia"]["label"], "endpoint": meta["gaia"]["endpoint"], "sync": meta["gaia"]["sync"]},
    "xamin": {"label": meta["heasarc_xamin"]["label"], "endpoint": meta["heasarc_xamin"]["endpoint"], "sync": meta["heasarc_xamin"]["sync"]},
}

MAST_ENDPOINTS = {
    "mast_catalogs": ("https://mast.stsci.edu/vo-tap/api/v0.1/mast_catalogs", "https://mast.stsci.edu/vo-tap/api/v0.1/mast_catalogs/sync"),
    "mast_candels": ("https://mast.stsci.edu/vo-tap/api/v0.1/candels", "https://mast.stsci.edu/vo-tap/api/v0.1/candels/sync"),
    "mast_3dhst": ("https://mast.stsci.edu/vo-tap/api/v0.1/3dhst", "https://mast.stsci.edu/vo-tap/api/v0.1/3dhst/sync"),
    "mast_skymapperdr4": ("https://mast.stsci.edu/vo-tap/api/v0.1/skymapperdr4", "https://mast.stsci.edu/vo-tap/api/v0.1/skymapperdr4/sync"),
    "mast_tic": ("https://mast.stsci.edu/vo-tap/api/v0.1/tic", "https://mast.stsci.edu/vo-tap/api/v0.1/tic/sync"),
}

CANDIDATES: dict[str, list[tuple]] = {
    "gaia": [("gaia", "gaiadr4.gaia_source", "Gaia DR4 主星表")],
    "twomass": [("irsa", "fp_psc", "2MASS 全天点源星表 PSC"), ("datalab", "twomass.psc", "Datalab 2MASS PSC")],
    "wise_neowise": [("datalab", "allwise.source", "AllWISE 主星表"), ("irsa", "allwise_p3as_psd", "IRSA AllWISE 主星表")],
    "catwise": [("datalab", "catwise2020.main", "CatWISE2020 主星表"), ("irsa", "catwise_2020", "IRSA CatWISE2020 主星表")],
    "ks4": [("datalab", "ks4_dr1.idual_master", "KS4 DR1 主星表 (I 检测 forced photometry)")],
    "vhs_dr5": [("datalab", "vhs_dr5.vhs_cat_v3", "VHS DR5 合并星表 vhs_cat_v3")],
    "vmc": [("datalab", "vmc_dr7.source", "VMC DR7 多波段合并星表（本条覆盖图为 Phase3/官方图口径）")],
    "des": [("datalab", "des_dr2.main", "DES DR2 主星表")],
    "legacy": [("datalab", "ls_dr10.tractor", "Legacy Surveys DR10 tractor 主星表")],
    "desi": [("datalab", "desi_dr1.zpix", "DESI DR1 zpix 光谱红移星表")],
    "euclid": [
        ("irsa", "euclid_dr1_mer_catalogue_wide_survey", "IRSA Euclid DR1 宽巡天 MER 星表"),
        ("datalab", "euclid_q1.object", "Datalab Euclid Q1 星表（Q1 数据，非 DR1 主巡天）"),
    ],
    "sdss": [("datalab", "sdss_dr17.specobj", "Datalab SDSS DR17 specobj 光谱主表（测光走 SkyServer）")],
    "hipparcos": [("datalab", "hipparcos.main", "Hipparcos 主星表")],
    "ukidss": [("datalab", "ukidss_dr11plus.lassource", "UKIDSS DR11PLUS LAS 源表（另有 DXS/UDS/GCS/GPS）")],
    "ukidss_las": [("datalab", "ukidss_dr11plus.lassource", "UKIDSS DR11PLUS LAS 源表")],
    "ukidss_uds": [("datalab", "ukidss_dr11plus.udssource", "UKIDSS DR11PLUS UDS 源表")],
    "ukidss_dxs": [("datalab", "ukidss_dr11plus.dxssource", "UKIDSS DR11PLUS DXS 源表")],
    "splus": [("datalab", "splus_dr4.psf", "S-PLUS DR4 PSF 测光星表")],
    "decaps": [("datalab", "decaps_dr2.object", "DECaPS DR2 主星表"), ("datalab", "decaps_dr1.object", "DECaPS DR1 主星表")],
    "delve": [("datalab", "delve_dr3.mc_object", "DELVE DR3 主星表 mc_object"), ("datalab", "delve_dr2.objects", "DELVE DR2 objects 主星表")],
    "smash": [("datalab", "smash_dr2.object", "SMASH DR2 星表"), ("datalab", "smash_dr1.object", "SMASH DR1 星表")],
    "nsc": [("datalab", "nsc_dr2.object", "NSC DR2 星表"), ("datalab", "nsc_dr1.object", "NSC DR1 星表")],
    "pgir": [("datalab", "pgir_dr1.sources", "PGIR DR1 源表")],
    "phat": [("datalab", "phat_v3.phot_mod", "PHAT v3 六波段测光主表")],
    "phast": [("datalab", "phast_dr1.object", "PHAST DR1 主星表（另有 phast_dr1.meas 单次曝光表）")],
    "phatter": [("datalab", "phatter.phot_mod", "PHATTER 六波段测光表")],
    "skymapper": [("datalab", "skymapper_dr4.master", "SkyMapper DR4 主星表（注意：查询目标为 DR4，本条几何为 DR2）")],
    "apogee": [("datalab", "sdss_dr17.apogee2_allstar", "SDSS DR17 apogee2_allstar 汇总星表")],
    "akari": [("irsa", "akari_irc", "IRSA AKARI IRC 点源星表"), ("xamin", "akaribsc", "AKARI FIS 亮源星表")],
    "iras": [("irsa", "iraspsc", "IRAS PSC 点源星表"), ("xamin", "iraspsc", "HEASARC IRAS PSC")],
    "ptf": [("irsa", "ptf_objects", "IRSA PTF 测光星表"), ("irsa", "ptfphotcalcat", "IRSA PTF 定标星表")],
    "ztf": [("irsa", "ztf_objects_dr24", "IRSA ZTF DR24 星表（IRSA 当前版本）"), ("irsa", "ztf_objects_dr22", "IRSA ZTF DR22 星表")],
    "denis": [("irsa", "denis3", "IRSA DENIS 主星表")],
    "bolocam_gps": [("irsa", "bolocamv21", "IRSA BGPS v2.1 星表")],
    "glimpse": [("irsa", "glimpse2_v2cat", "IRSA GLIMPSE II 星表")],
    "mipsgal": [("irsa", "mipsgala", "IRSA MIPSGAL 星表"), ("irsa", "mipslg", "IRSA MIPSGAL 表")],
    "herschel": [("irsa", "spsc250", "IRSA SPIRE 点源星表 SPSC 250 µm 通道（其他通道另有表）")],
    "h_atlas": [("irsa", "hatlas", "IRSA H-ATLAS 星表")],
    "hermes": [("irsa", "hermesscat250", "IRSA HerMES SPIRE 250 µm 星表")],
    "higal": [("irsa", "higal70", "IRSA Hi-GAL 70 µm 星表（其他波段另有表）")],
    "planck": [("irsa", "com_pccs_pcnt", "IRSA Planck 紧凑源星表 PCCS"), ("xamin", "plancksz", "HEASARC Planck SZ 星表")],
    "panstarrs1": [("mast_catalogs", "ps1_dr2.mean_object", "MAST Pan-STARRS1 DR2 mean_object 星表")],
    "hsc_ssp": [("mast_catalogs", "hsc4.sum_aper_2", "MAST HSC 2″ 孔径测光汇总表"), ("mast_catalogs", "hsc4.sum_auto", "MAST HSC AUTO 测光汇总表")],
    "candels_3dhst": [("mast_candels", "dbo.candels_photometry_view", "MAST CANDELS 多波段测光星表")],
    "tess": [("mast_tic", "dbo.catalogrecord", "MAST TESS Input Catalog (TIC) 目标星表")],
    "nvss": [("xamin", "nvss", "HEASARC Xamin NVSS 点源星表")],
    "first": [("xamin", '"first"', "HEASARC Xamin FIRST 点源星表")],
    "sumss": [("xamin", "sumss", "HEASARC Xamin SUMSS 星表")],
    "wenss": [("xamin", "wenss", "HEASARC Xamin WENSS 星表")],
    "pmn_gb6": [("xamin", "gb6", "HEASARC Xamin GB6 星表"), ("xamin", "pmn", "HEASARC Xamin PMN 星表")],
    "gleam": [("xamin", "gleamegcat", "HEASARC GLEAM 河外源星表")],
    "lotss": [("xamin", "lotssprcat", "HEASARC Xamin LoTSS Preliminary 初版源星表（注意：非 DR2，仅作 Xamin 上快速试查入口）")],
    "spt": [("xamin", "sptszspsc", "HEASARC SPT-SZ 巡天点源星表（95/150/220 GHz）")],
    "act": [("xamin", "actszclust", "HEASARC ACT DR5 SZ 星系团星表（星系团样本，非 CMB 点源）")],
    "erosita": [
        ("xamin", "erass1main", "HEASARC eROSITA eRASS1 主带 0.2–2.3 keV 源星表"),
        ("xamin", "efedsmain", "HEASARC eROSITA eFEDS 主带 0.2–2.3 keV 深场源星表"),
    ],
    "chandra": [("xamin", "csc", "HEASARC Chandra Source Catalog (CSC v2.2)")],
    "xmm_newton": [("xamin", "xmmssc", "HEASARC XMM 偶合源星表 5XMM-DR15（Xamin 当前版，比正文 4XMM 新）")],
    "xmm_slew": [("xamin", "xmmslewcln", "HEASARC XMM Slew 干净星表 v3.1")],
    "fermi_lat": [("xamin", "fermi3fgl", "HEASARC Fermi LAT 3FGL 星表")],
    "fermi_gbm": [("xamin", "fermigbrst", "HEASARC Fermi GBM 暴表")],
    "rosat": [("xamin", "hrasscat", "HEASARC Hamburg/RASS (HRASS) X 射线源星表（RASS 子集，非全 1RXS）")],
    "swift_bat": [("xamin", "swbat105m", "HEASARC Swift BAT 105 月星表")],
    "integral_ibis": [("xamin", "ibiscat", "HEASARC INTEGRAL 第 5 版 IBIS/ISGRI 巡天星表")],
    "agile": [("xamin", "agilecat", "HEASARC 第一版 AGILE 高置信伽马源星表")],
    "asca": [("xamin", "ascagis", "HEASARC ASCA GIS 源星表 (AMSS-I + AMSS-II)")],
    "bepposax": [("xamin", "sax2to10", "HEASARC BeppoSAX 2–10 keV 巡天星表"), ("xamin", "saxwfccat", "HEASARC BeppoSAX WFC 星表")],
    "wfc_survey": [("xamin", "saxwfccat", "HEASARC BeppoSAX WFC 星表")],
    "1sax": [],
    "hellas": [("xamin", "saxhellas", "HEASARC HELLAS 星表")],
    "egret": [("xamin", "egret3", "HEASARC 第三版 EGRET 源星表 (3EG)")],
    "batse": [("xamin", "batse4b", "HEASARC BATSE 4B GRB 星表"), ("xamin", "batsegrb", "HEASARC BATSE GRB 星表")],
    "uhuru": [("xamin", "uhuru4", "HEASARC Uhuru 4U 星表")],
    "maxi": [("xamin", "maxigsc7yr", "HEASARC MAXI GSC 7 年星表"), ("xamin", "maximaster", "HEASARC MAXI 主星表")],
    "nustar": [("xamin", "nustarssc", "HEASARC NuSTAR 偶合巡天 40 月星表")],
    "euve": [("xamin", "euvecat2", "HEASARC EUVE 第二版源星表 (2EUV)")],
    "heao1": [("xamin", "a1", "HEASARC HEAO-1 A1 星表")],
    "einstein": [("xamin", "einstein2e", "HEASARC Einstein 2E IPC X 射线源星表")],
}
CANDIDATES = {k: v for k, v in CANDIDATES.items() if v}

RA_CANDS = ["ra", "raj2000", "ra_icrs", "radeg", "ra_deg", "ramean", "alpha"]
DEC_CANDS = ["dec", "dej2000", "dec_icrs", "dedeg", "de", "decmean", "delta"]

SCI_PATTERNS = [
    r"^phot_g_mean_mag$", r"^phot_bp_mean_mag$", r"^phot_rp_mean_mag$", r"^hp_?mag$", r"^hmag$", r"^vmag$",
    r"^w1mpro$", r"^w2mpro$", r"^w1mag$", r"^w2mag$", r"^w1_?mag$", r"^w2_?mag$",
    r"^j_?m$", r"^h_?m$", r"^ks_?m$", r"^jmag$", r"^hmag$", r"^ksmag$",
    r"^j_m_2mass$", r"^h_m_2mass$", r"^ks_m_2mass$",
    r"^mag_?[ugrizy]$", r"^[ugrizy]_psf_?mag$", r"^[ugrizy]mag$", r"^[ugrizy]_auto_?mag$",
    r"^smss_[ugriz]$", r"^parallax$", r"^pmra$", r"^pmdec$",
    r"^flux$", r"^fx$", r"^flux_total$", r"^flux_soft$", r"^flux_hard$", r"^b1_flux$",
    r"^flux_[a-z0-9_]+$", r"^ep_flux$", r"^pn_flux$",
    r"^flux_20_cm$", r"^flux_36_cm$", r"^int_flux_150_mhz$", r"^count_rate$", r"^count_rate_total$",
    r"^s9w$", r"^l18w$", r"^rate_\d+a$", r"^y_c$",
    r"^(?:z|z_spec|z_best|redshift|zphot|z_phot|zph)$",
    r"^(?:teff|teff_adop|logg|mh|fe_h|abund|metallicity)$",
    r"^(?:tessmag|tmag|kp|flux_auto_g|flux_auto_r)$",
]


def known_cols(service: str, table: str) -> list[str]:
    if service.startswith("mast_"):
        cmap = cols_meta["mast"].get(service, {})
    else:
        cmap = cols_meta.get(service, {})
    entries = cmap.get(table, [])
    cols = []
    for c in entries:
        raw = c[0] if isinstance(c, (list, tuple)) else str(c)
        name = raw.strip('"')
        if "__" in name or name.lower().startswith(("ra_error", "dec_error", "ra_err", "dec_err")):
            continue
        if name in ("time", "area", "zone", "class", "q", "id"):
            continue
        cols.append(name)
    return cols


def pick_columns(cols: list[str]) -> tuple[str | None, str | None, list[str]]:
    lowmap = {c.lower(): c for c in cols}
    ra_col = next((lowmap[k] for k in RA_CANDS if k in lowmap), None)
    dec_col = next((lowmap[k] for k in DEC_CANDS if k in lowmap), None)
    chosen = []
    for pat in SCI_PATTERNS:
        for c in cols:
            if c == ra_col or c == dec_col or c in chosen:
                continue
            if re.match(pat, c, re.I):
                chosen.append(c)
                break
        if len(chosen) >= 4:
            break
    return ra_col, dec_col, chosen[:4]


host_sems: dict[str, threading.Semaphore] = defaultdict(lambda: threading.Semaphore(2))


def run_q(sync: str, q: str, prefer_csv: bool, timeout: float = 55.0):
    host = urlparse(sync).hostname or ""
    with host_sems[host]:
        return tap_query(sync, q, timeout=timeout, prefer_csv=prefer_csv)


def qident(c: str) -> str:
    return c if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", c) and c.lower() not in ("time", "zone", "class", "user", "order") else f'"{c}"'


def build_sql(svc: str, table: str, qcols: list[str], ra_col: str, dec_col: str, ra0: float, dec0: float, rad: float) -> str:
    cols_str = ", ".join(qident(c) for c in qcols)
    if svc == "datalab":
        return (
            f"SELECT TOP 50 {cols_str}\n"
            f"FROM {table}\n"
            f"WHERE q3c_radial_query({qident(ra_col)}, {qident(dec_col)}, {ra0:.4f}, {dec0:.4f}, {rad}) = 't'"
        )
    return (
        f"SELECT TOP 50 {cols_str}\n"
        f"FROM {table}\n"
        f"WHERE CONTAINS(\n"
        f"  POINT('ICRS', {qident(ra_col)}, {qident(dec_col)}),\n"
        f"  CIRCLE('ICRS', {ra0:.4f}, {dec0:.4f}, {rad})\n"
        f") = 1"
    )


def verify_one(sid: str, cand_list: list[tuple]) -> tuple[str, dict | None]:
    for item in cand_list:
        svc, table, tlabel = item[0], item[1], item[2]
        prefer_csv = svc != "xamin"
        if svc.startswith("mast_"):
            endpoint, sync = MAST_ENDPOINTS[svc]
            label = f"MAST TAP ({tlabel[:4]} 子库 TAP)"
        else:
            endpoint = SVC_INFO[svc]["endpoint"]
            sync = SVC_INFO[svc]["sync"]
            label = SVC_INFO[svc]["label"]

        cols = known_cols(svc, table)
        ra_col, dec_col, sci_cols = pick_columns(cols) if cols else (None, None, [])
        if not ra_col or not dec_col:
            rows_all, err_a, _ = run_q(sync, f"SELECT TOP 1 * FROM {table}", prefer_csv, timeout=40)
            if not rows_all or err_a:
                continue
            keys = [k for k in rows_all[0].keys() if k != "__row"]
            ra_col, dec_col, sci_cols = pick_columns(keys)
            if not ra_col or not dec_col:
                continue
            r0 = rows_all[0]
        else:
            qcols_p = [ra_col, dec_col] + sci_cols[:3]
            rows0, err0, _ = run_q(sync, f"SELECT TOP 1 {', '.join(qident(c) for c in qcols_p)} FROM {table}", prefer_csv, timeout=40)
            if not rows0 or err0:
                continue
            r0 = rows0[0]
        try:
            ra0 = float(r0[ra_col])
            dec0 = float(r0[dec_col])
        except Exception:
            continue
        if not (0.0 <= ra0 <= 360.0 and -90.0 <= dec0 <= 90.0):
            continue
        qcols = [ra_col, dec_col] + sci_cols[:4]
        max_rad = 0.2 if svc.startswith("mast_") else 0.2
        rad_list = [0.2, 0.6] if not svc.startswith("mast_") else [0.2]
        for rad in rad_list:
            sql = build_sql(svc, table, qcols, ra_col, dec_col, ra0, dec0, rad)
            rows_v, err_v, _ = run_q(sync, sql, prefer_csv, timeout=55)
            if err_v or not rows_v:
                continue
            try:
                vr = float(rows_v[0][ra_col])
                vd = float(rows_v[0][dec_col])
                if not (0 <= vr <= 360 and -90 <= vd <= 90):
                    continue
            except Exception:
                continue
            # Optional row count on Xamin & IRSA (fast indexed catalogs; skip heavy unindexed counts)
            nrows_total = None
            if svc == "xamin":
                try:
                    cnt_rows, cnt_err, _ = run_q(sync, f"SELECT COUNT(*) AS n FROM {table}", prefer_csv=False, timeout=25)
                    if cnt_rows and not cnt_err:
                        key_n = "n" if "n" in cnt_rows[0] else next(iter(cnt_rows[0]))
                        nrows_total = int(float(cnt_rows[0][key_n]))
                except Exception:
                    pass
            dialect_note = (
                "使用 Datalab 原生空间索引函数 q3c_radial_query（半径单位为度；Datalab 不支持标准 ADQL POINT/CIRCLE 几何函数）"
                if svc == "datalab"
                else "使用标准 ADQL 几何 CONTAINS(POINT, CIRCLE)（半径单位为度）"
            )
            return sid, {
                "service": svc, "label": label, "endpoint": endpoint, "sync": sync,
                "table": table, "tableLabel": tlabel, "adql": sql,
                "columns": qcols, "anchorRa": round(ra0, 4), "anchorDec": round(dec0, 4), "radiusDeg": rad,
                "verifiedRows": len(rows_v), "verifiedOn": "2026-12-22", "dialectNote": dialect_note,
                "totalRowsCount": nrows_total,
            }
    return sid, None


def main() -> None:
    out_path = CACHE / "verified_tap_adql.json"
    out = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {}
    # Re-run everything fresh with corrected dialects so stale successes aren't kept blindly (they were mostly IRSA and are valid, overwrite all anyway)
    out = {}
    t0 = time.time()
    items = list(CANDIDATES.items())
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(verify_one, sid, cands) for sid, cands in items]
        for i, fut in enumerate(as_completed(futs), 1):
            sid, res = fut.result()
            if res:
                out[sid] = res
                print(f"[{i}/{len(items)}] OK   {sid}: {res['table']} ({res['verifiedRows']} rows, n={res['totalRowsCount']})", flush=True)
            else:
                print(f"[{i}/{len(items)}] MISS {sid}", flush=True)
            if i % 12 == 0:
                out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Done in {time.time()-t0:.0f}s: {len(out)} surveys have live-verified ADQL", flush=True)


if __name__ == "__main__":
    main()
