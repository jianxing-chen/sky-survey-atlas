#!/usr/bin/env python3
"""Re-fetch official HTML evidence with safe tag regex (never eats '< 20 mag' inequalities).

Also includes Wave-2 specific official URLs discovered from local links/sitemaps.
PDFs are detected by magic bytes %PDF- as well as Content-Type and converted via pdftotext.
Output dir: 缓存/round3_clean/<survey_id>/
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import subprocess
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "缓存" / "round3_evidence"
OUT = ROOT / "缓存" / "round3_clean"
OUT.mkdir(parents=True, exist_ok=True)

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) SurveyAtlasResearchAudit/1.1"
BLOCK_HOST_PARTS = [
    "arxiv.org", "api.crossref.org", "api.openalex.org", "semanticscholar.org",
    "vizier.", "cdsarc.", "ui.adsabs.harvard.edu", "scixplorer.org",
    "science.nrao.edu", "www.aanda.org",
]
SAFE_TAG_RE = re.compile(r"</?[A-Za-z][A-Za-z0-9:-]*(?:\s[^>]*)?>", re.S)

# Extra Wave-2 URLs from verified links discovered in local pages (all non-arXiv, official hosts)
WAVE2_EXTRA: dict[str, list[str]] = {
    "lamost": ["https://www.lamost.org/dr11/v2.0/vo", "https://www.lamost.org/dr11/v2.0/plan"],
    "act": ["https://lambda.gsfc.nasa.gov/product/act/act_dr6.02/"],
    "spt": [
        "https://lambda.gsfc.nasa.gov/product/spt/spt_prod_table.html",
        "https://lambda.gsfc.nasa.gov/product/spt/sptpol_prod_table.html",
        "https://lambda.gsfc.nasa.gov/product/spt/spt3g_prod_table.html",
    ],
    "bicep_keck": [
        "https://lambda.gsfc.nasa.gov/product/bicepkeck/bicep_prod_table.html",
        "https://lambda.gsfc.nasa.gov/product/bicepkeck/bicep2_prod_table.html",
    ],
    "cobe": [
        "https://lambda.gsfc.nasa.gov/product/cobe/dmr_exsup.html",
        "https://lambda.gsfc.nasa.gov/data/cobe/dmr/doc4/dmr_explanatory_supplement_4yr.pdf",
    ],
    "erosita": [
        "https://www.mpe.mpg.de/455799/instrument",
        "https://www.mpe.mpg.de/eROSITA",
        "https://erosita.mpe.mpg.de/",
    ],
    "denis": ["https://irsa.ipac.caltech.edu/Missions/denis.html"],
    "sumss": [
        "https://www.physics.usyd.edu.au/sumss/",
        "http://www.sumss.physics.usyd.edu.au/",
        "https://skyview.gsfc.nasa.gov/current/cgi/survey.pl",
    ],
    "pmn_gb6": ["https://skyview.gsfc.nasa.gov/current/cgi/survey.pl"],
    "wenss": ["https://skyview.gsfc.nasa.gov/current/cgi/survey.pl"],
    "hi4pi": ["https://skyview.gsfc.nasa.gov/current/cgi/survey.pl"],
    "euve": [
        "https://skyview.gsfc.nasa.gov/current/cgi/survey.pl",
        "https://heasarc.gsfc.nasa.gov/docs/sitemap.html",
    ],
    "ras_common_sitemap": ["https://heasarc.gsfc.nasa.gov/docs/sitemap.html"],
    "irsa_spitzer_overviews": [
        "https://irsa.ipac.caltech.edu/Missions/spitzer.html",
        "https://irsa.ipac.caltech.edu/data/SPITZER/GLIMPSE/overview.html",
        "https://irsa.ipac.caltech.edu/data/SPITZER/MIPSGAL/overview.html",
        "https://irsa.ipac.caltech.edu/data/SPITZER/Enhanced/SEIP/overview.html",
    ],
    "iras": [
        "https://irsa.ipac.caltech.edu/IRASdocs/surveys/psc.html",
        "https://irsa.ipac.caltech.edu/IRASdocs/surveys/fsc.html",
        "https://irsa.ipac.caltech.edu/IRASdocs/iras.html",
    ],
    "herschel_spsc": ["https://irsa.ipac.caltech.edu/data/Herschel/SPSC/overview.html"],
    "herschel_hermes": [
        "https://irsa.ipac.caltech.edu/data/Herschel/HerMES/overview.html",
        "https://irsa.ipac.caltech.edu/data/Herschel/HPPSC2/overview.html",
    ],
    "higal": ["https://irsa.ipac.caltech.edu/data/Herschel/Hi-GAL/overview.html"],
    "sdss": [
        "https://www.sdss4.org/dr17/imaging/",
        "https://www.sdss4.org/dr17/scope/",
        "https://www.sdss4.org/dr17/data_access/",
        "https://www.sdss4.org/surveys/",
        "https://iopscience.iop.org/article/10.1088/0004-6256/144/4/107/pdf",
    ],
    "manga": ["https://www.sdss4.org/dr17/manga/", "https://www.sdss4.org/dr17/scope/"],
    "desi": [
        "https://data.desi.lbl.gov/doc/releases/dr1/",
        "https://data.desi.lbl.gov/doc/releases/edr/",
        "https://desi.lbl.gov/",
        "https://desi.lbl.gov/science/",
    ],
    "califa": [
        "https://califa.caha.es/CALIFA_WEB/public_html/?q=content/sample-characterization-tables",
        "https://califa.caha.es/dr2-tables.html",
        "https://califa.caha.es/CALIFA_HexDR2.pdf",
        "https://califa.caha.es/CALIFA_1st_DATA_RELEASE.html",
    ],
    "chime_frb": ["https://iopscience.iop.org/article/10.3847/1538-4365/ac33ab/pdf"],
    "asas_sn": ["https://iopscience.iop.org/article/10.1086/679596/pdf"],
    "atlasgal": ["https://atlasgal.mpifr-bonn.mpg.de/", "https://www.eaobservatory.org/jcmt/science/archive/"],
    "s2cls": [
        "https://www.eaobservatory.org/?s=S2CLS",
        "https://www.eaobservatory.org/jcmt/science/archive/",
        "https://www.eaobservatory.org/jcmt/instrumentation/continuum/scuba-2/",
    ],
    "racs": ["https://www.atnf.csiro.au/?s=RACS+survey", "https://www.atnf.csiro.au/?s=Rapid+ASKAP+Continuum+Survey"],
    "emu": ["https://www.atnf.csiro.au/?s=EMU+survey"],
    "xmm_newton": [
        "https://xmm-tools.cosmos.esa.int/external/xmm_user_support/documentation/uhb/epic_inst.html",
        "https://xmmssc.irap.omp.eu/Catalogue/4XMM-DR14/4XMM_DR14.html",
        "https://xmmssc.irap.omp.eu/Catalogue/XMMSL3.1/XMMSL3.1.html",
    ],
    "xmm_slew": ["https://xmmssc.irap.omp.eu/Catalogue/XMMSL3.1/XMMSL3.1.html"],
    "fermi_lat": [
        "https://fermi.gsfc.nasa.gov/ssc/data/access/catalogs/",
        "https://fermi.gsfc.nasa.gov/ssc/data/access/lat/fl16y/",
        "https://fermi.gsfc.nasa.gov/science/instruments/lat.html",
    ],
    "fermi_gbm": ["https://fermi.gsfc.nasa.gov/science/instruments/gbm.html"],
    "egret": ["https://heasarc.gsfc.nasa.gov/docs/cgro/egret/egret_tech.html"],
    "hipparcos": ["https://www.cosmos.esa.int/web/hipparcos/catalogue-summary"],
    "galex": [
        "https://galex.stsci.edu/GR6/?page=doc",
        "https://galex.stsci.edu/GR6/",
        "https://galex.stsci.edu/",
    ],
    "supermightee_dr1": ["https://gateway.idia.ac.za/pages/supermigthee-dr1/"],
    "mightee_early_science": ["https://www.mighteesurvey.org/data/", "https://gateway.idia.ac.za/"],
    "insight_hxmt": ["http://hxmtweb.ihep.ac.cn/en/"],
    "lhaaso": [
        "https://nadc.china-vo.org/res/r100752/?lang=en",
        "https://www.lhaaso.ihep.ac.cn/",
        "http://www.lhaaso.ihep.ac.cn/",
    ],
    "gecam": ["https://gecam.ihep.ac.cn/"],
    "crafts": ["https://nadc.china-vo.org/"],
    "hippass_fix": [],
}

# Map helper keys (non-survey keys above) to real target survey ids
HELPER_TO_SURVEYS = {
    "ras_common_sitemap": ["rosat", "einstein", "heao1", "asca", "bepposax", "exosat", "euve", "artxc", "uhuru", "xrism", "integral_ibis", "wfc_survey", "hellas", "suzaku"],
    "irsa_spitzer_overviews": ["spitzer", "spitzer_swire", "glimpse", "mipsgal"],
    "herschel_spsc": ["herschel"],
    "herschel_hermes": ["hermes", "herschel"],
}


def is_blocked(url: str) -> bool:
    try:
        p = urlparse(url)
        if p.scheme not in ("http", "https"):
            return True
        h = (p.hostname or "").lower()
        return any(b in h for b in BLOCK_HOST_PARTS)
    except Exception:
        return True


def clean_html_safe(raw: str) -> tuple[str, str]:
    title_m = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
    title = html.unescape(re.sub(r"\s+", " ", SAFE_TAG_RE.sub(" ", title_m.group(1))).strip()) if title_m else ""
    t = re.sub(r"<script\b[^>]*>.*?</script>", " ", raw, flags=re.S | re.I)
    t = re.sub(r"<style\b[^>]*>.*?</style>", " ", t, flags=re.S | re.I)
    t = re.sub(r"<noscript\b[^>]*>.*?</noscript>", " ", t, flags=re.S | re.I)
    t = re.sub(r"</(p|div|tr|li|h[1-6]|section|article|table)>", "\n", t, flags=re.I)
    t = re.sub(r"<br\s*/?>", "\n", t, flags=re.I)
    t = re.sub(r"</t[dh]>", " | ", t, flags=re.I)
    # Safe tag strip: ONLY strips things that start like <tag or </tag (never '<20' or '< 20' or '<6x10')
    t = SAFE_TAG_RE.sub(" ", t)
    t = html.unescape(t)
    t = re.sub(r"[ \t\r\f\v]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n", t)
    return title, t.strip()


host_sems: dict[str, threading.Semaphore] = defaultdict(lambda: threading.Semaphore(2))
pdf_tmp = OUT / "_pdf_tmp"


def fetch(url: str) -> dict:
    if is_blocked(url):
        return {"url": url, "status": "blocked", "text": ""}
    host = (urlparse(url).hostname or "").lower()
    t0 = time.time()
    with host_sems[host]:
        try:
            with requests.get(url, headers={"User-Agent": UA}, timeout=(7, 32), stream=True) as r:
                fu = r.url
                if r.status_code != 200:
                    return {"url": url, "final_url": fu, "status": r.status_code, "text": ""}
                ctype = (r.headers.get("Content-Type") or "").lower()
                it = r.iter_content(65536)
                first_chunk = next(it, b"")
                is_pdf = first_chunk[:4] == b"%PDF" or "pdf" in ctype or urlparse(fu).path.lower().endswith(".pdf")
                if is_pdf and first_chunk[:4] == b"%PDF":
                    body = bytearray(first_chunk)
                    for c in it:
                        body.extend(c)
                        if len(body) > 45_000_000:
                            break
                    b = bytes(body)
                    pdf_tmp.mkdir(parents=True, exist_ok=True)
                    h = hashlib.md5(fu.encode()).hexdigest()[:12]
                    ppath = pdf_tmp / f"{h}.pdf"
                    tpath = pdf_tmp / f"{h}.txt"
                    ppath.write_bytes(b)
                    try:
                        subprocess.run(["pdftotext", "-layout", str(ppath), str(tpath)], check=True, timeout=90, capture_output=True)
                        text = tpath.read_text(encoding="utf-8", errors="replace")
                        tpath.unlink(missing_ok=True)
                    except Exception:
                        import fitz
                        doc = fitz.open(str(ppath))
                        text = "\n".join(p.get_text() for p in doc)
                    ppath.unlink(missing_ok=True)
                    text = re.sub(r"[\x00-\x08\x0b\x0e-\x1f]", "", text)
                    return {"url": url, "final_url": fu, "status": 200, "kind": "pdf", "title": Path(urlparse(fu).path).name, "text": text[:2_500_000], "sec": round(time.time() - t0, 1)}
                if not ("html" in ctype or "text" in ctype or "xml" in ctype or ctype == "") and first_chunk[:4] != b"%PDF":
                    return {"url": url, "final_url": fu, "status": f"skip:{ctype}", "text": ""}
                chunks = [first_chunk]
                n = len(first_chunk)
                for c in it:
                    chunks.append(c)
                    n += len(c)
                    if n > 2_000_000:
                        break
                raw = b"".join(chunks).decode(r.encoding or "utf-8", errors="replace")
                title, text = clean_html_safe(raw)
                return {"url": url, "final_url": fu, "status": 200, "kind": "html", "title": title, "text": text[:2_000_000], "sec": round(time.time() - t0, 1)}
        except Exception as e:
            return {"url": url, "status": f"err:{type(e).__name__}", "text": "", "sec": round(time.time() - t0, 1)}


def save(sid: str, rec: dict):
    d = OUT / sid
    d.mkdir(parents=True, exist_ok=True)
    key = rec.get("final_url") or rec.get("url") or ""
    h = hashlib.md5(key.encode()).hexdigest()[:12]
    (d / f"{h}.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")


def main():
    s = json.loads((ROOT / "源数据" / "surveys.json").read_text(encoding="utf-8"))["surveys"]
    pub_ids = {r["id"] for r in s if r.get("publicationState") != "draft"}

    # 1. Collect all unique HTML URLs from Wave 1 (status 200 and kind != 'pdf', plus non-pdf URLs that failed? Only retry 200 and timeouts on non-pdf)
    html_urls: set[str] = set()
    url_sids: dict[str, set[str]] = defaultdict(set)
    for sdir in SRC.iterdir():
        if not sdir.is_dir() or sdir.name.startswith("_"):
            continue
        sid = sdir.name
        for f in sdir.glob("*.json"):
            if f.name.endswith(".links.json"):
                continue
            try:
                j = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                continue
            u = j.get("final_url") or j.get("url") or ""
            if not u or is_blocked(u):
                continue
            if j.get("kind") == "pdf" or u.lower().endswith(".pdf"):
                continue
            if j.get("status") == 200 or str(j.get("status", "")).startswith("err:"):
                html_urls.add(u)
                url_sids[u].add(sid)

    # Also pull original non-PDF seed urls from surveys access/sources for weak surveys that had failed URLs
    generic_d = {"深度口径", "深度口径说明", "点源极限灵敏度口径", "选源星等限口径"}
    for r in s:
        if r.get("publicationState") == "draft":
            continue
        sid = r["id"]
        d = r.get("depth")
        wd = isinstance(d, dict) and not [k for k in d if k not in generic_d]
        res = r.get("resolution")
        wr = isinstance(res, dict) and not [k for k in res if k not in ("分辨率说明",)]
        if wd or wr:
            for u in (r.get("access") or [])[:2] + (r.get("sources") or [])[:3]:
                if not is_blocked(u) and not u.lower().endswith(".pdf"):
                    html_urls.add(u)
                    url_sids[u].add(sid)

    # 2. Add Wave 2 extras
    for k, urls in WAVE2_EXTRA.items():
        targets = HELPER_TO_SURVEYS.get(k, [k])
        targets = [t for t in targets if t in pub_ids]
        for u in urls:
            if is_blocked(u) or "..." in u:
                continue
            html_urls.add(u)
            for t in targets:
                url_sids[u].add(t)

    jobs = sorted(html_urls)
    print(f"Re-fetching {len(jobs)} unique non-PDF URLs with safe tag regex...", flush=True)
    ok = 0
    t_start = time.time()
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(fetch, u): u for u in jobs}
        done = 0
        for fut in as_completed(futs):
            u = futs[fut]
            done += 1
            try:
                rec = fut.result()
            except Exception as e:
                rec = {"url": u, "status": f"err:{e}", "text": ""}
            if rec.get("status") == 200 and len(rec.get("text") or "") > 150:
                ok += 1
                for sid in url_sids.get(u, set()):
                    save(sid, rec)
            if done % 50 == 0 or done == len(jobs):
                print(f"  {done}/{len(jobs)} done, ok={ok}, elapsed={time.time()-t_start:.0f}s", flush=True)
    print(f"Clean re-fetch finished: ok={ok}", flush=True)


if __name__ == "__main__":
    main()
