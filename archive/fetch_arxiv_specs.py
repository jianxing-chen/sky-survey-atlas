#!/usr/bin/env python3
"""Fetch arXiv official overview/release abstracts for surveys missing specs.

Uses arxiv.org/search HTML pages (default relevance order, abstracts=show) with 4
polite worker threads, stream-limited reads (<=240 KB per response) so huge pages
never stall. Results are strictly filtered by survey keywords to avoid mismatches,
and also captures pre-linked arXiv IDs from survey sources/access/mapSource.
Writes plain-text JSON evidence into 缓存/spec_evidence/<id>.json (merges existing).
"""
from __future__ import annotations

import concurrent.futures
import html as ihtml
import json
import re
import threading
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "缓存" / "spec_evidence"
OUT_DIR.mkdir(parents=True, exist_ok=True)
UA = "Mozilla/5.0 (compatible; SurveySpecAudit/1.0; academic catalogue parameter verification)"

# (search phrase, must-have keyword substrings - at least one must appear in title+summary)
SEARCH_PHRASES: dict[str, tuple[str, list[str]]] = {
    "sdss": ('"Sloan Digital Sky Survey" survey', ["sloan digital sky survey"]),
    "panstarrs1": ('Pan-STARRS1 surveys photometric', ["pan-starrs"]),
    "des": ('"Dark Energy Survey" overview', ["dark energy survey"]),
    "gaia": ('"Gaia" early data release astrometry photometry', ["gaia"]),
    "lamost": ('"Large Sky Area Multi-Object Fiber Spectroscopic Telescope"', ["lamost", "large sky area"]),
    "legacy": ('"Legacy Surveys" DECam photometric', ["legacy survey"]),
    "twomass": ('"Two Micron All Sky Survey"', ["two micron all sky survey", "2mass"]),
    "wise_neowise": ('"Wide-field Infrared Survey Explorer" all-sky', ["wide-field infrared survey explorer"]),
    "nvss": ('"NRAO VLA Sky Survey"', ["nrao vla sky survey", "nvss"]),
    "first": ('"FIRST" "Faint Images of the Radio Sky at Twenty-cm"', ["faint images of the radio sky"]),
    "racs": ('"Rapid ASKAP Continuum Survey"', ["rapid askap continuum survey"]),
    "lotss": ('"LOFAR Two-metre Sky Survey"', ["lofar two-metre sky survey"]),
    "erosita": ('"eROSITA" "all-sky survey" sensitivity', ["erosita"]),
    "integral_ibis": ('"INTEGRAL" "IBIS" survey catalogue', ["integral"]),
    "rosat": ('"ROSAT" all-sky survey catalogue', ["rosat"]),
    "einstein": ('"Einstein Observatory" catalog', ["einstein"]),
    "heao1": ('"HEAO" "A-4" X-ray survey', ["heao"]),
    "asca": ('"ASCA" X-ray survey catalog', ["asca"]),
    "artxc": ('"ART-XC" survey', ["art-xc"]),
    "egret": ('"EGRET" all-sky survey catalog', ["egret"]),
    "comptel": ('"COMPTEL" all-sky survey', ["comptel"]),
    "vlass": ('"VLASS" "VLA Sky Survey"', ["vlass"]),
    "herschel": ('"Herschel" space observatory overview', ["herschel"]),
    "tgss_adr1": ('"TIFR GMRT Sky Survey"', ["tgss", "gmrt sky survey"]),
    "gleam": ('"GLEAM" "GaLactic and Extragalactic All-sky MWA"', ["gleam"]),
    "hipass": ('"HIPASS" "HI Parkes All Sky Survey"', ["hipass"]),
    "wallaby": ('"WALLABY" survey ASKAP', ["wallaby"]),
    "things": ('"THINGS" "HI Nearby Galaxy Survey"', ["things"]),
    "h_atlas": ('"H-ATLAS" Herschel survey overview', ["h-atlas"]),
    "hermes": ('"HerMES" Herschel survey overview', ["hermes"]),
    "help": ('"Herschel Extragalactic Legacy Project"', ["help"]),
    "iras": ('"IRAS" "Infrared Astronomical Satellite" catalog', ["iras"]),
    "planck": ('"Planck" "2018 results" cosmological parameters', ["planck"]),
    "wmap": ('"WMAP" nine-year microwave sky', ["wmap", "wilkinson microwave anisotropy"]),
    "cobe": ('"COBE" "DMR" anisotropy', ["cobe"]),
    "act": ('"Atacama Cosmology Telescope" "DR6" maps', ["atacama cosmology telescope"]),
    "spt": ('"South Pole Telescope" SPT-3G survey', ["south pole telescope"]),
    "bicep_keck": ('"BICEP" "Keck Array" degree-scale', ["bicep"]),
    "kids": ('"Kilo-Degree Survey" data release', ["kilo-degree survey", "kids"]),
    "hsc_ssp": ('"Hyper Suprime-Cam" Subaru Strategic Program', ["hyper suprime-cam"]),
    "ukidss": ('"UKIRT Infrared Deep Sky Survey"', ["ukirt infrared deep sky survey", "ukidss"]),
    "vista": ('"VISTA" public surveys ESO', ["vista"]),
    "gama": ('"Galaxy And Mass Assembly" survey', ["galaxy and mass assembly"]),
    "rave": ('"Radial Velocity Experiment" survey', ["radial velocity experiment"]),
    "galah": ('"GALAH" spectroscopic survey', ["galah"]),
    "apogee": ('"APOGEE" Apache Point Observatory Galactic Evolution Experiment', ["apogee"]),
    "ztf": ('"Zwicky Transient Facility" survey', ["zwicky transient facility"]),
    "ptf": ('"Palomar Transient Factory" survey', ["palomar transient factory"]),
    "ogle": ('"OGLE" survey optical gravitational lensing', ["ogle"]),
    "asas_sn": ('"All-Sky Automated Survey for SuperNovae"', ["asas-sn", "all-sky automated survey"]),
    "atlas": ('"Asteroid Terrestrial-impact Last Alert System"', ["atlas"]),
    "catalina": ('"Catalina Real-Time Transient Survey"', ["catalina real-time"]),
    "gaia_eso": ('"Gaia-ESO Survey" public spectroscopic', ["gaia-eso"]),
    "manga": ('"Mapping Nearby Galaxies at Apache Point Observatory"', ["manga"]),
    "califa": ('"Calar Alto Legacy Integral Field Area"', ["califa"]),
    "sami": ('"SAMI Galaxy Survey"', ["sami galaxy survey"]),
    "maxi": ('"Monitor of All-sky X-ray Image" MAXI', ["maxi"]),
    "xmm_slew": ('"XMM-Newton Slew Survey"', ["xmm-newton slew", "slew survey"]),
    "einstein_probe": ('"Einstein Probe" mission', ["einstein probe"]),
    "integral_spi": ('"INTEGRAL" "SPI" spectrometer', ["integral", "spi"]),
    "spitzer_swire": ('"SWIRE" "Spitzer Wide-area Infrared Extragalactic"', ["swire"]),
    "herschel_hrs": ('"Herschel Reference Survey"', ["herschel reference survey"]),
    "tess": ('"Transiting Exoplanet Survey Satellite" mission', ["tess", "transiting exoplanet survey"]),
    "kepler": ('"Kepler" mission photometry', ["kepler"]),
    "k2": ('"K2" "Kepler" extended mission', ["k2"]),
    "moa": ('"Microlensing Observations in Astrophysics" survey', ["microlensing observations in astrophysics", "moa"]),
    "viking": ('"VIKING" "VISTA Kilo-Degree Infrared Galaxy Survey"', ["viking"]),
    "vmc": ('"VISTA Magellanic Clouds" survey', ["vmc", "vista magellanic"]),
    "bolocam_gps": ('"Bolocam Galactic Plane Survey"', ["bolocam galactic plane"]),
    "hipparcos": ('"Hipparcos" astrometric catalogue precision', ["hipparcos"]),
    "xgass": ('"xGASS" HI galaxy', ["xgass"]),
    "euve": ('"Extreme Ultraviolet Explorer" survey', ["extreme ultraviolet explorer", "euve"]),
    "uhuru": ('"Uhuru" fourth catalog X-ray', ["uhuru", "4u"]),
    "exosat": ('"EXOSAT" X-ray mission', ["exosat"]),
    "insight_hxmt": ('"Insight-HXMT" catalog', ["insight-hxmt", "hxmt"]),
    "kmtnet": ('"KMTNet" microlensing survey', ["kmtnet"]),
    "bepposax": ('"BeppoSAX" X-ray astronomy', ["bepposax"]),
    "gecam": ('"GECAM" gamma-ray burst', ["gecam"]),
    "crafts": ('"CRAFTS" FAST HI survey', ["crafts"]),
    "skymapper": ('"SkyMapper Southern Sky Survey"', ["skymapper southern sky survey"]),
    "roman": ('"Roman Space Telescope" surveys', ["roman space telescope"]),
    "spherex": ('"SPHEREx" all-sky spectroscopic survey', ["spherex"]),
    "hi4pi": ('"HI4PI" survey', ["hi4pi"]),
    "wenss": ('"WENSS" "Westerbork Northern Sky Survey"', ["wenss", "westerbork northern"]),
    "pmn_gb6": ('"Parkes-MIT-NRAO" survey', ["parkes-mit-nrao", "pmn"]),
    "cgps": ('"Canadian Galactic Plane Survey"', ["canadian galactic plane survey"]),
    "mwisp": ('"Milky Way Imaging Scroll Painting"', ["milky way imaging scroll painting"]),
    "grs": ('"Galactic Ring Survey" 13CO', ["galactic ring survey"]),
    "sedigism": ('"SEDIGISM" survey', ["sedigism"]),
    "hawc": ('"High Altitude Water Cherenkov" survey catalog', ["hawc"]),
    "lhaaso": ('"LHAASO" gamma-ray catalog', ["lhaaso"]),
    "iphas": ('"IPHAS" "H-alpha" survey', ["iphas"]),
    "vphasplus": ('"VPHAS+" survey', ["vphas"]),
    "rxte": ('"Rossi X-ray Timing Explorer" mission', ["rossi x-ray timing", "rxte"]),
    "suzaku": ('"Suzaku" X-ray observatory mission', ["suzaku"]),
    "ixpe": ('"Imaging X-ray Polarimetry Explorer" mission', ["ixpe", "imaging x-ray polarimetry"]),
    "xrism": ('"X-Ray Imaging and Spectroscopy Mission" XRISM', ["xrism"]),
    "fermi_gbm": ('"Fermi Gamma-ray Burst Monitor"', ["gamma-ray burst monitor", "fermi-gbm"]),
    "batse": ('"BATSE" gamma-ray burst', ["batse"]),
    "1sax": ('"BeppoSAX" survey X-ray catalog', ["bepposax"]),
    "hff": ('"Hubble Frontier Fields"', ["hubble frontier fields"]),
    "candels_3dhst": ('"CANDELS" "3D-HST"', ["candels"]),
    "glimpse": ('"GLIMPSE" "Spitzer" survey', ["glimpse"]),
    "mipsgal": ('"MIPSGAL" survey', ["mipsgal"]),
    "denis": ('"DENIS" "DEep Near Infrared Survey"', ["denis"]),
    "superwasp": ('"SuperWASP" survey', ["superwasp"]),
    "clash": ('"Cluster Lensing And Supernova survey with Hubble"', ["clash"]),
    "legus": ('"LEGUS" "Legacy ExtraGalactic UV Survey"', ["legus"]),
    "nustar": ('"NuSTAR" mission hard X-ray', ["nustar"]),
    "chandra": ('"Chandra X-ray Observatory" calibration sensitivity', ["chandra x-ray observatory"]),
    "xmm_newton": ('"XMM-Newton" serendipitous source catalogue', ["xmm-newton", "xmm"]),
    "agile": ('"AGILE" gamma-ray mission catalog', ["agile"]),
}

SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z(0-9])")
NUM_KW = re.compile(
    r"(5σ|5-sigma|limiting|depth|sensitivity|flux limit|mJy|μJy|µJy|Jy\b|arcsec|arcmin|″|′|FWHM|seeing|beam|resolution|mag\b|point.source|R\s*[=~≈]\s*\d{3}|pixel)",
    re.I,
)


def read_limited(url: str, params: dict | None = None, max_bytes: int = 240_000, timeout: int = 16) -> str:
    with requests.get(url, params=params, headers={"User-Agent": UA}, stream=True, timeout=timeout) as r:
        if r.status_code != 200:
            return ""
        chunks = []
        n = 0
        for chunk in r.iter_content(16384):
            if not chunk:
                continue
            chunks.append(chunk)
            n += len(chunk)
            if n >= max_bytes:
                break
        raw = b"".join(chunks).decode("utf-8", errors="ignore")
    return raw


def clean_html(s: str) -> str:
    s = re.sub(r"<a[^>]*class=\"abstract-more-link\"[^>]*>.*?</a>", "", s, flags=re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    return " ".join(ihtml.unescape(s).split()).replace("△ Less", "").strip()


def parse_search_page(raw: str) -> list[dict]:
    out = []
    blocks = re.findall(r'<li class="arxiv-result">(.*?)(?=<li class="arxiv-result">|</ol>)', raw, re.S)
    for b in blocks:
        lm = re.search(r'href="https?://arxiv\.org/abs/([^"]+)"', b)
        tm = re.search(r'<p class="title[^"]*">(.*?)</p>', b, re.S)
        am = re.search(r'<span class="abstract-full[^"]*">(.*?)</span>', b, re.S)
        if not lm or not tm:
            continue
        aid = lm.group(1).split("v")[0]
        title = clean_html(tm.group(1))
        summ = clean_html(am.group(1)) if am else ""
        if summ:
            out.append({"id": aid, "url": f"https://arxiv.org/abs/{aid}", "title": title, "summary": summ})
    return out


def fetch_abs_direct(aid: str) -> dict | None:
    raw = read_limited(f"https://arxiv.org/abs/{aid}", max_bytes=140_000)
    if not raw or 'class="abstract' not in raw:
        return None
    tm = re.search(r'<h1 class="title[^"]*">(.*?)</h1>', raw, re.S)
    am = re.search(r'<blockquote class="abstract[^"]*">(.*?)</blockquote>', raw, re.S)
    if not am:
        return None
    title = clean_html(tm.group(1)).removeprefix("Title:").strip() if tm else ""
    summ = clean_html(am.group(1))
    return {"id": aid, "url": f"https://arxiv.org/abs/{aid}", "title": title, "summary": summ, "via": "linked"} if summ else None


def candidate_sentences(summary: str) -> list[str]:
    sents = SENT_SPLIT.split(summary)
    good = [s.strip() for s in sents if len(s) > 22 and NUM_KW.search(s) and re.search(r"\d", s)]
    return good[:8]


def save_hits(sid: str, hits: list[dict]) -> None:
    p = OUT_DIR / f"{sid}.json"
    d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"id": sid, "official_pages": [], "official_sentences": []}
    existing = d.get("arxiv_hits") or []
    merged = existing[:]
    for h in hits:
        if all(e["id"] != h["id"] for e in merged):
            merged.append(h)
    d["arxiv_hits"] = merged
    sents = []
    for h in merged:
        sents.extend(candidate_sentences(h["summary"]))
    d["arxiv_sentences"] = sents[:30]
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    t0 = time.time()
    surv = json.loads((ROOT / "源数据" / "surveys.json").read_text(encoding="utf-8"))["surveys"]
    pub = [s for s in surv if s.get("publicationState") != "draft"]
    need = {s["id"]: s for s in pub if not s.get("depth") or not s.get("resolution") or not s.get("volume")}

    # Linked arXiv IDs directly
    linked_tasks = []
    for sid, s in need.items():
        ids = []
        for u in (s.get("sources") or []) + (s.get("access") or []) + (s.get("mapSource") or []):
            for m in re.finditer(r"arxiv\.org/(?:abs|pdf)/([0-9]{4}\.[0-9]{4,5}|[a-z-]+/[0-9]{7})", str(u), re.I):
                if m.group(1) not in ids:
                    ids.append(m.group(1))
        for aid in ids[:2]:
            linked_tasks.append((sid, aid))

    def do_linked(task):
        sid, aid = task
        res = fetch_abs_direct(aid)
        time.sleep(0.5)
        return sid, res

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        for sid, res in ex.map(do_linked, linked_tasks):
            if res:
                save_hits(sid, [res])
    print(f"Phase 1 linked abs done: {len(linked_tasks)} requests in {round(time.time()-t0)}s", flush=True)

    # Search queries for those without any arXiv hits yet (or additional for core missing depth)
    search_items = []
    for sid, (q, kws) in SEARCH_PHRASES.items():
        if sid not in need:
            continue
        search_items.append((sid, q, kws))

    tls = threading.local()
    def get_sess():
        if not hasattr(tls, "sess"):
            tls.sess = requests.Session()
            tls.sess.headers.update({"User-Agent": UA})
        return tls.sess

    def do_search(item):
        sid, q, kws = item
        sess = get_sess()
        got = []
        for attempt in range(2):
            try:
                r = sess.get(
                    "https://arxiv.org/search/",
                    params={"query": q, "searchtype": "all", "abstracts": "show", "size": 10},
                    timeout=18,
                    stream=True,
                )
                raw = ""
                n = 0
                if r.status_code == 200:
                    with r:
                        for ch in r.iter_content(16384):
                            raw_bytes = ch
                            n += len(ch)
                            raw += ch.decode("utf-8", errors="ignore")
                            if n >= 320_000:
                                break
                time.sleep(0.8)
                if not raw:
                    continue
                cands = parse_search_page(raw)
                matched = []
                for c in cands[:8]:
                    blob = (c["title"] + " " + c["summary"]).lower()
                    if any(k in blob for k in kws):
                        # Prefer overview/release/strategy in title among matched ones
                        c["_score"] = (3 if re.search(r"(survey|overview|data release|release|description|strategy|mission)", c["title"], re.I) else 0)
                        matched.append(c)
                matched.sort(key=lambda c: -c["_score"])
                got = matched[:2]
                if got:
                    break
            except Exception:
                time.sleep(2.0)
        return sid, got

    ok_search = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        futs = [ex.submit(do_search, it) for it in search_items]
        for i, fut in enumerate(concurrent.futures.as_completed(futs), start=1):
            sid, got = fut.result()
            if got:
                for g in got:
                    g["via"] = "html-search"
                save_hits(sid, got)
                ok_search += 1
            if i % 20 == 0 or i == len(search_items):
                print(f"Search progress {i}/{len(search_items)}, got hits for {ok_search} ({round(time.time()-t0)}s)", flush=True)

    files = list(OUT_DIR.glob("*.json"))
    with_arxiv = sum(1 for f in files if json.loads(f.read_text(encoding="utf-8")).get("arxiv_hits"))
    with_any = sum(1 for f in files if (json.loads(f.read_text(encoding="utf-8")).get("arxiv_sentences") or json.loads(f.read_text(encoding="utf-8")).get("official_sentences")))
    print(f"ALL DONE in {round(time.time()-t0)}s: files={len(files)}, with arXiv={with_arxiv}, with any spec sentences={with_any}", flush=True)


if __name__ == "__main__":
    main()
