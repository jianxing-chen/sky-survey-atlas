#!/usr/bin/env python3
"""Wave-3 targeted official fetch for remaining gaps. Uses exact known official URLs
plus 1-hop specific links discovered from live HTML of index pages. Writes only to 缓存/wave3/."""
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
OUT = ROOT / "缓存" / "wave3"
OUT.mkdir(parents=True, exist_ok=True)
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) SurveyAtlasResearchAudit/1.3"
SAFE_TAG_RE = re.compile(r"</?[A-Za-z][A-Za-z0-9:-]*(?:\s[^>]*)?>", re.S)
BLOCK_HOSTS = ("arxiv.org", "api.crossref.org", "api.openalex.org", "vizier.", "cdsarc.", "science.nrao.edu", "ui.adsabs.harvard.edu")

W3B_TABLES = [
    "erass1main", "efedsmain", "ibiscat", "maxigsc7yr", "nustarssc", "ascagis", "einstein2e", "euvecat2",
    "uhuru4", "sax2to10", "saxwfccat", "saxhellas", "sumss", "wenss", "gb6", "pmn", "first", "nvss",
    "egret3", "lotssprcat", "sptszspsc", "actszclust", "xmmslewcln", "fermi3fgl", "swbat105m",
]

TARGETS: dict[str, list[str]] = {
    "xmm_newton": ["https://xmmssc.irap.omp.eu/Catalogue/5XMM-DR15/5XMM_DR15.html", "https://xmm-tools.cosmos.esa.int/external/xmm_user_support/documentation/uhb/"],
    "xmm_slew": ["https://xmmssc.irap.omp.eu/Catalogue/XMMSL3.1/XMMSL3.1.html"],
    "sdss": [
        "https://www.sdss4.org/dr17/imaging/", "https://www.sdss.org/dr12/imaging/", "https://www.sdss.org/dr20/imaging/",
        "https://skyserver.sdss.org/dr18/en/Photometry/Default.aspx",
    ],
    "manga": ["https://www.sdss4.org/dr17/manga/", "https://www.sdss.org/dr17/manga/"],
    "desi": ["https://data.desi.lbl.gov/doc/", "https://data.desi.lbl.gov/doc/releases/dr1/", "https://desi.lbl.gov/science/"],
    "califa": ["https://califa.caha.es/", "https://califa.caha.es/dr2-tables.html", "https://califa.caha.es/CALIFA_3rd_DATA_RELEASE.html"],
    "sami": ["https://sami-survey.org/"],
    "ogle": ["https://www.ogle.astrouw.edu.pl/"],
    "asas_sn": ["https://asas-sn.osu.edu/"],
    "ptf": ["https://www.ptf.caltech.edu/page/documentation", "https://www.ptf.caltech.edu/page/DR2", "https://www.ptf.caltech.edu/page/first_data_release"],
    "kmtnet": ["http://kmtnet.kasi.re.kr/"],
    "k2": ["https://archive.stsci.edu/files/live/sites/mast/files/home/missions-and-data/k2/_documents/KSCI-19116-003.pdf", "https://archive.stsci.edu/missions-and-data/k2"],
    "kepler": ["https://exoplanetarchive.ipac.caltech.edu/docs/KeplerMission.html"],
    "superwasp": ["https://exoplanetarchive.ipac.caltech.edu/docs/SuperWASPMission.html", "https://www.superwasp.org/"],
    "catalina": ["http://nesssi.cacr.caltech.edu/catalina/", "https://catalina.lpl.arizona.edu/facilities"],
    "s2cls": ["https://www.s2cls.info/data-products", "https://www.s2cls.info/"],
    "things": ["https://things.www3.mpia.de/Overview.html", "http://things.www3.mpia.de/Overview.html"],
    "xgass": ["https://www2.mpa-garching.mpg.de/xgass/"],
    "chiles": ["https://www.chiles-survey.org/"],
    "hawc": ["https://data.hawc-observatory.org/datasets/3hwc-survey/index.php", "https://data.hawc-observatory.org/datasets/2hwc-survey/index.php"],
    "artxc": ["https://wwwastro.msfc.nasa.gov/artxc/", "http://srg.iki.rssi.ru/?p=1238"],
    "help": ["https://hedam.lam.fr/"],
    "hermes": ["https://irsa.ipac.caltech.edu/data/Herschel/HerMES/overview.html", "https://hedam.lam.fr/"],
    "herschel_hrs": ["https://www.ias.u-psud.fr/herschel/", "https://www.ias.u-psud.fr/herschel/HRS/"],
    "herschel": [
        "https://www.cosmos.esa.int/web/herschel",
        "https://www.cosmos.esa.int/web/integral/instruments-spi",
    ],
    "integral_spi": ["https://www.cosmos.esa.int/web/integral/instruments-spi"],
    "integral_ibis": ["https://www.cosmos.esa.int/web/integral/instruments-ibis"],
    "denis": ["https://irsa.ipac.caltech.edu/Missions/denis.html"],
    "ptf_extra": [],
}

HELP_LINK_FILTERS = {
    "help": r"help|hermes|herschel",
    "hermes": r"hermes",
    "s2cls": r"data|product|catalog|image|release|readme|readme|ftp",
    "things": r"data|catalog|release|download|paper|overview",
    "xgass": r"data|catalog|release|x_gass|xgass",
    "chiles": r"data|catalog|release|overview|science",
    "hawc": r"\.pdf|readme|catalog|fits|txt",
    "artxc": r"survey|catalog|data|sensitivity|about|doc",
    "herschel_hrs": r"hrs|reference|survey",
    "herschel": r"sensitivity|sensitivities|instrument|performance|herschel-archive|data-release",
    "sdss": r"depth|limiting|photometr|psf|photoobj|imaging",
    "manga": r"target|select|sample",
    "desi": r"target|select|magnitud",
    "califa": r"target|sample|select|paper|publi",
    "sami": r"data|release|survey|about",
    "ogle": r"ogle4|ogle-iv|data|photom|main",
    "asas_sn": r"about|survey|data|publicat|faq",
    "ptf": r"\.pdf|document|guide|release|observ",
    "xmm_newton": r"sensitivity\s+limits|angular\s+resolution|EPIC.{0,15}sensitivity",
}


def blocked(u: str) -> bool:
    try:
        h = (urlparse(u).hostname or "").lower()
        return any(b in h for b in BLOCK_HOSTS)
    except Exception:
        return True


host_sems: dict[str, threading.Semaphore] = defaultdict(lambda: threading.Semaphore(2))


def clean_html(raw: str):
    links = []
    for m in re.finditer(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', raw, re.S | re.I):
        href = html.unescape(m.group(1)).strip()
        label = html.unescape(SAFE_TAG_RE.sub(" ", m.group(2))).strip()
        label = re.sub(r"\s+", " ", label)
        if href and not href.startswith(("#", "javascript:", "mailto:", "tel:")):
            links.append((urljoin_raw_placeholder(href), label))
    t = re.sub(r"<!--.*?-->|<!\[CDATA\[.*?\]\]>", " ", raw, flags=re.S)
    t = re.sub(r"<script\b[^>]*>.*?</script>|<style\b[^>]*>.*?</style>", " ", t, flags=re.S | re.I)
    t = re.sub(r"</(p|div|tr|li|h[1-6]|section|article|table)>", "\n", t, flags=re.I)
    t = re.sub(r"<br\s*/?>", "\n", t, flags=re.I)
    t = re.sub(r"</t[dh]>", " | ", t, flags=re.I)
    t = SAFE_TAG_RE.sub(" ", t)
    t = html.unescape(t)
    t = re.sub(r"[ \t\r\f\v]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n", t).strip()
    title = ""
    tm = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
    if tm:
        title = re.sub(r"\s+", " ", SAFE_TAG_RE.sub(" ", tm.group(1))).strip()
    return title, t, links


current_final_url = threading.local()


def urljoin_raw_placeholder(href: str) -> str:
    base = getattr(current_final_url, "value", "")
    return urljoin(base, href) if base else href


def fetch(url: str) -> dict:
    if blocked(url):
        return {"url": url, "status": "blocked", "text": "", "links": []}
    host = (urlparse(url).hostname or "").lower()
    t0 = time.time()
    with host_sems[host]:
        try:
            with requests.get(url, headers={"User-Agent": UA}, timeout=(8, 35), stream=True) as r:
                fu = r.url
                if r.status_code != 200:
                    return {"url": url, "final_url": fu, "status": r.status_code, "text": "", "links": []}
                it = r.iter_content(65536)
                first = next(it, b"")
                ctype = (r.headers.get("Content-Type") or "").lower()
                if first[:4] == b"%PDF":
                    body = bytearray(first)
                    for c in it:
                        body.extend(c)
                        if len(body) > 50_000_000:
                            break
                    pdf_dir = OUT / "_pdf_tmp"
                    pdf_dir.mkdir(exist_ok=True)
                    h = hashlib.md5(fu.encode()).hexdigest()[:12]
                    pp = pdf_dir / f"{h}.pdf"
                    tp = pdf_dir / f"{h}.txt"
                    pp.write_bytes(bytes(body))
                    try:
                        subprocess.run(["pdftotext", "-layout", str(pp), str(tp)], check=True, timeout=90, capture_output=True)
                        text = tp.read_text(encoding="utf-8", errors="replace")
                        tp.unlink(missing_ok=True)
                    except Exception:
                        text = ""
                    pp.unlink(missing_ok=True)
                    text = re.sub(r"[\x00-\x08\x0b\x0e-\x1f]", "", text.replace("\x0c", "\n"))
                    return {"url": url, "final_url": fu, "status": 200, "kind": "pdf", "text": text[:2_500_000], "links": []}
                chunks = [first]
                n = len(first)
                for c in it:
                    chunks.append(c)
                    n += len(c)
                    if n > 2_000_000:
                        break
                raw = b"".join(chunks).decode(r.encoding or "utf-8", errors="replace")
                current_final_url.value = fu
                title, text, links = clean_html(raw)
                current_final_url.value = None
                # Filter links to valid http(s)
                links = [(u2, lbl) for u2, lbl in links if u2.startswith(("http://", "https://")) and not blocked(u2)]
                return {"url": url, "final_url": fu, "status": 200, "kind": "html", "title": title, "text": text[:2_000_000], "links": links[:500], "sec": round(time.time() - t0, 1)}
        except Exception as e:
            return {"url": url, "status": f"err:{type(e).__name__}", "text": "", "links": [], "sec": round(time.time() - t0, 1)}


def save(sid: str, rec: dict):
    d = OUT / sid
    d.mkdir(parents=True, exist_ok=True)
    key = rec.get("final_url") or rec.get("url") or ""
    h = hashlib.md5(key.encode()).hexdigest()[:12]
    compact = {k: v for k, v in rec.items() if k != "links"}
    (d / f"{h}.json").write_text(json.dumps(compact, ensure_ascii=False), encoding="utf-8")
    (d / f"{h}.links.json").write_text(json.dumps(rec.get("links") or [], ensure_ascii=False), encoding="utf-8")


def main():
    # Build url -> set of sids
    u_map: dict[str, set[str]] = defaultdict(set)
    for t, sid in [(f"https://heasarc.gsfc.nasa.gov/W3Browse/all/{w}.html", w) for w in W3B_TABLES]:
        # Associate W3Browse pages with matching survey ids via table owner map below
        pass

    table_owner = {
        "erass1main": ["erosita"], "efedsmain": ["erosita"], "ibiscat": ["integral_ibis"],
        "maxigsc7yr": ["maxi"], "nustarssc": ["nustar"], "ascagis": ["asca"], "einstein2e": ["einstein"],
        "euvecat2": ["euve"], "uhuru4": ["uhuru"], "sax2to10": ["bepposax"], "saxwfccat": ["wfc_survey", "bepposax"],
        "saxhellas": ["hellas"], "sumss": ["sumss"], "wenss": ["wenss"], "gb6": ["pmn_gb6"], "pmn": ["pmn_gb6"],
        "first": ["first"], "nvss": ["nvss"], "egret3": ["egret"], "lotssprcat": ["lotss"],
        "sptszspsc": ["spt"], "actszclust": ["act"], "xmmslewcln": ["xmm_slew", "xmm_newton"],
        "fermi3fgl": ["fermi_lat"], "swbat105m": ["swift_bat"],
    }
    for w, owners in table_owner.items():
        u = f"https://heasarc.gsfc.nasa.gov/W3Browse/all/{w}.html"
        for sid in owners:
            u_map[u].add(sid)

    for sid, urls in TARGETS.items():
        for u in urls:
            if not blocked(u):
                u_map[u].add(sid)

    # Also target specific survey mappings for cross-cutting pages
    u_map["https://www.cosmos.esa.int/web/integral/instruments-ibis"].add("integral_ibis")

    jobs = sorted(u_map.keys())
    print(f"Wave3 primary URLs: {len(jobs)}", flush=True)
    hop2: dict[str, set[str]] = defaultdict(set)

    def run_jobs(jobs_list, tag):
        done = 0
        t0 = time.time()
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = {ex.submit(fetch, u): u for u in jobs_list}
            for fut in as_completed(futs):
                u = futs[fut]
                done += 1
                try:
                    rec = fut.result()
                except Exception as e:
                    rec = {"url": u, "status": f"err:{e}", "text": "", "links": []}
                for sid in u_map.get(u, set()):
                    save(sid, rec)
                    # Decide 1-hop follow for specific pages
                    pat_str = HELP_LINK_FILTERS.get(sid)
                    if tag == "p1" and pat_str and rec.get("kind") == "html" and rec.get("status") == 200 and sid not in ("herschel",):
                        pat = re.compile(pat_str, re.I)
                        cnt = 0
                        for cu, lbl in rec.get("links", []):
                            # stay on same host or allowed project subdomain
                            ph = urlparse(rec.get("final_url") or u).hostname or ""
                            ch = urlparse(cu).hostname or ""
                            if ph != ch:
                                continue
                            if not pat.search(lbl + " " + cu):
                                continue
                            if any(x in cu for x in ["/search", "login", "mailto", "#", "language=", "format=feed"]):
                                continue
                            hop2[cu].add(sid)
                            cnt += 1
                            if cnt >= 5:
                                break
                if done % 20 == 0 or done == len(jobs_list):
                    print(f"[{tag}] {done}/{len(jobs_list)} done, elapsed={time.time()-t0:.0f}s", flush=True)

    run_jobs(jobs, "p1")
    # Remove hop2 urls already fetched
    h2_jobs = sorted(u for u in hop2.keys() if u not in u_map)[:220]
    for u in h2_jobs:
        u_map[u] = hop2[u]
    print(f"Wave3 hop2 URLs: {len(h2_jobs)}", flush=True)
    if h2_jobs:
        run_jobs(h2_jobs, "p2")
    print("Wave3 complete.", flush=True)


if __name__ == "__main__":
    main()
