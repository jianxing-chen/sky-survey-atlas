#!/usr/bin/env python3
"""Collect official evidence for survey depth / resolution / volume (no guessing).

Sources of truth fetched live:
1) Official web pages already listed in each survey's access/sources (HTTP 200 HTML text),
   plus up to 2 same-domain sub-pages whose link text mentions technical specifications,
   depth, observing strategy or survey overview.
2) arXiv papers already linked in survey sources/access/mapSource, fetched from arxiv.org/abs.
3) For surveys without an arXiv link, arXiv API search using specific full-name phrases
   (serial polite pacing); results are rejected unless title or summary contains the survey
   keywords to prevent mismatched same-name papers.

Outputs untrusted plain-text evidence only to 缓存/spec_evidence/<id>.json.
Never executes fetched content.
"""
from __future__ import annotations

import concurrent.futures
import html as ihtml
import json
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "缓存" / "spec_evidence"
OUT_DIR.mkdir(parents=True, exist_ok=True)

UA = "Mozilla/5.0 (compatible; SurveySpecAudit/1.0; astronomical data catalogue verification)"

# Specific arXiv queries for surveys without pre-existing arXiv links.
# tuple: (query, [keywords that must appear in title+summary to accept])
QUERY_MAP: dict[str, tuple[str, list[str]]] = {
    "sdss": ('ti:"Sloan Digital Sky Survey"', ["sloan digital sky survey", "sdss"]),
    "panstarrs1": ('ti:"Pan-STARRS1" AND ti:"Survey"', ["pan-starrs"]),
    "des": ('ti:"Dark Energy Survey" AND abs:"first year"', ["dark energy survey"]),
    "gaia": ('ti:"Gaia" AND ti:"release" AND abs:"astrometry"', ["gaia"]),
    "lamost": ('abs:"Large Sky Area Multi-Object Fiber Spectroscopic Telescope"', ["lamost", "large sky area"]),
    "legacy": ('ti:"Legacy Surveys" OR ti:"DESI Legacy Imaging Surveys"', ["legacy"]),
    "twomass": ('ti:"2MASS" OR abs:"Two Micron All Sky Survey"', ["2mass", "two micron"]),
    "wise_neowise": ('ti:"Wide-field Infrared Survey Explorer" OR ti:"WISE" AND abs:"all-sky"', ["wise", "wide-field infrared"]),
    "nvss": ('abs:"NRAO VLA Sky Survey"', ["nvss", "nrao vla sky survey"]),
    "first": ('ti:"FIRST" AND abs:"NRAO VLA" AND abs:"sky"', ["first", "radio"]),
    "racs": ('abs:"Rapid ASKAP Continuum Survey"', ["rapid askap continuum"]),
    "lotss": ('abs:"LOFAR Two-metre Sky Survey"', ["lotss", "lofar two-metre"]),
    "vlass": ('abs:"Very Large Array Sky Survey"', ["vlass", "very large array sky"]),
    "herschel": ('ti:"Herschel Space Observatory"', ["herschel"]),
    "tgss_adr1": ('abs:"TIFR GMRT Sky Survey"', ["tgss", "gmrt sky survey"]),
    "gleam": ('abs:"GaLactic and Extragalactic All-sky MWA" OR abs:"GLEAM" AND abs:"MWA"', ["gleam", "mwa"]),
    "hipass": ('abs:"HI Parkes All Sky Survey"', ["hipass", "parkes all sky"]),
    "wallaby": ('abs:"Widefield ASKAP L-band Legacy All-sky Blind surveY"', ["wallaby"]),
    "things": ('abs:"The HI Nearby Galaxy Survey" OR abs:"THINGS" AND abs:"H I"', ["things", "nearby"]),
    "h_atlas": ('abs:"Herschel Astrophysical Terahertz Large Area Survey"', ["h-atlas", "h-atlas"]),
    "hermes": ('abs:"Herschel Multi-tiered Extragalactic Survey"', ["hermes"]),
    "help": ('abs:"Herschel Extragalactic Legacy Project"', ["help"]),
    "iras": ('ti:"IRAS" AND abs:"infrared astronomical satellite"', ["iras"]),
    "planck": ('ti:"Planck" AND ti:"2018 results"', ["planck"]),
    "wmap": ('abs:"Wilkinson Microwave Anisotropy Probe"', ["wmap"]),
    "act": ('ti:"Atacama Cosmology Telescope" AND abs:"DR6"', ["atacama cosmology telescope", "act"]),
    "spt": ('ti:"South Pole Telescope" AND abs:"survey"', ["south pole telescope"]),
    "bicep_keck": ('abs:"BICEP" AND abs:"CMB" AND abs:"degree"', ["bicep"]),
    "kids": ('abs:"Kilo-Degree Survey" AND abs:"release"', ["kilo-degree survey", "kids"]),
    "hsc_ssp": ('abs:"Subaru Hyper Suprime-Cam" AND ti:"Survey"', ["hyper suprime-cam", "hsc"]),
    "ukidss": ('abs:"UKIRT Infrared Deep Sky Survey"', ["ukidss", "ukirt infrared deep"]),
    "vista": ('ti:"VISTA Public Surveys" OR abs:"VISTA hemisphere survey"', ["vista"]),
    "gama": ('abs:"Galaxy And Mass Assembly"', ["galaxy and mass assembly", "gama"]),
    "rave": ('abs:"Radial Velocity Experiment" AND abs:"survey"', ["radial velocity experiment", "rave"]),
    "galah": ('abs:"GALactic Archaeology with HERMES"', ["galah", "galactic archaeology"]),
    "apogee": ('ti:"APOGEE" AND abs:"Apache Point Observatory"', ["apogee"]),
    "ztf": ('ti:"Zwicky Transient Facility" AND abs:"survey"', ["zwicky transient facility", "ztf"]),
    "ptf": ('abs:"Palomar Transient Factory"', ["palomar transient factory", "ptf"]),
    "ogle": ('ti:"OGLE" AND ti:"Collection" OR ti:"OGLE-IV"', ["ogle"]),
    "asas_sn": ('abs:"All-Sky Automated Survey for Supernovae"', ["asas-sn"]),
    "atlas": ('abs:"Asteroid Terrestrial-impact Last Alert System"', ["atlas"]),
    "catalina": ('abs:"Catalina Real-Time Transient Survey"', ["catalina"]),
    "gaia_eso": ('abs:"Gaia-ESO Survey"', ["gaia-eso"]),
    "manga": ('abs:"Mapping Nearby Galaxies at Apache Point Observatory"', ["manga"]),
    "califa": ('abs:"Calar Alto Legacy Integral Field Area"', ["califa"]),
    "sami": ('abs:"SAMI Galaxy Survey"', ["sami galaxy"]),
    "moa": ('abs:"Microlensing Observations in Astrophysics"', ["moa"]),
    "viking": ('abs:"VISTA Kilo-Degree Infrared Galaxy Survey"', ["viking"]),
    "vmc": ('abs:"VISTA Magellanic Clouds Survey"', ["vmc"]),
    "bolocam_gps": ('abs:"Bolocam Galactic Plane Survey"', ["bolocam"]),
    "hipparcos": ('ti:"Hipparcos" AND abs:"astrometric catalogue"', ["hipparcos"]),
    "hi4pi": ('abs:"HI4PI" AND abs:"all-sky"', ["hi4pi"]),
    "wenss": ('abs:"Westerbork Northern Sky Survey"', ["wenss", "westerbork"]),
    "pmn_gb6": ('abs:"Parkes-MIT-NRAO" OR abs:"Green Bank 6 cm"', ["pmn", "gb6"]),
    "cgps": ('abs:"Canadian Galactic Plane Survey"', ["canadian galactic plane"]),
    "mwisp": ('abs:"Milky Way Imaging Scroll Painting"', ["milky way imaging scroll painting"]),
    "grs": ('abs:"Galactic Ring Survey"', ["galactic ring survey"]),
    "sedigism": ('abs:"SEDIGISM"', ["sedigism"]),
    "hawc": ('abs:"High Altitude Water Cherenkov" AND ti:"catalog"', ["hawc"]),
    "lhaaso": ('abs:"LHAASO" AND abs:"catalogue"', ["lhaaso"]),
    "iphas": ('abs:"INT Photometric H-alpha Survey"', ["iphas"]),
    "vphasplus": ('abs:"VST Photometric H-alpha Survey"', ["vphas"]),
    "skymapper": ('abs:"SkyMapper Southern Sky Survey"', ["skymapper"]),
    "spherex": ('ti:"SPHEREx" AND abs:"Spectrophotometer"', ["spherex"]),
    "euve": ('abs:"Extreme Ultraviolet Explorer"', ["euve", "extreme ultraviolet"]),
    "insight_hxmt": ('abs:"Insight-HXMT" AND abs:"catalog"', ["hxmt", "insight"]),
    "kmtnet": ('abs:"KMTNet" AND abs:"survey"', ["kmtnet"]),
    "crafts": ('abs:"CRAFTS" AND abs:"FAST"', ["crafts"]),
    "superwasp": ('abs:"Super Wide Angle Search for Planets" OR abs:"SuperWASP"', ["superwasp"]),
    "chiles": ('abs:"COSMOS HI Large Extragalactic Survey"', ["chiles"]),
    "hff": ('abs:"Hubble Frontier Fields"', ["hubbel frontier fields", "hubble frontier fields", "hff"]),
    "candels_3dhst": ('ti:"CANDELS" AND ti:"3D-HST"', ["candels", "3d-hst"]),
    "glimpse": ('abs:"Galactic Legacy Infrared Mid-Plane Survey Extraordinaire"', ["glimpse"]),
    "mipsgal": ('abs:"MIPSGAL"', ["mipsgal"]),
    "denis": ('abs:"DEep Near Infrared Survey of the Southern Sky"', ["denis"]),
    "clash": ('abs:"Cluster Lensing And Supernova survey with Hubble"', ["clash"]),
    "legus": ('abs:"Legacy ExtraGalactic UV Survey"', ["legus"]),
    "rxte": ('abs:"Rossi X-ray Timing Explorer" AND ti:"Mission"', ["rxte", "rossi x-ray"]),
    "suzaku": ('abs:"Suzaku" AND ti:"Astro-E2" OR ti:"Suzaku" AND abs:"X-ray"', ["suzaku"]),
    "fermi_gbm": ('abs:"Fermi Gamma-ray Burst Monitor"', ["fermi", "gbm"]),
    "erosita": ('abs:"eROSITA" AND ti:"survey" AND abs:"deg"', ["erosita"]),
    "nustar": ('abs:"NuSTAR" AND ti:"mission" OR ti:"NuSTAR mission"', ["nustar"]),
    "chandra": ('abs:"Chandra X-ray Observatory" AND ti:"overview"', ["chandra"]),
    "xmm_newton": ('abs:"XMM-Newton serendipitous source catalogue"', ["xmm"]),
    "swift_bat": ('abs:"Swift BAT" AND ti:"catalog"', ["swift", "bat"]),
    "fermi_lat": ('abs:"Fermi Large Area Telescope" AND ti:"catalog"', ["fermi", "lat"]),
    "maxi": ('abs:"Monitor of All-sky X-ray Image" AND abs:"MAXI"', ["maxi"]),
    "roman": ('ti:"Nancy Grace Roman Space Telescope" AND abs:"survey"', ["roman"]),
}

SKIP_URL_PAT = re.compile(
    r"(\.fits?(\.gz|\.fz)?$|\.csv$|\.tsv$|\.tbl$|\.moc$|\.zip$|\.tar\.gz$|\.xml$|doi\.org/10\.(?!.*html)|viz-bin|cdsarc|zenodo\.org|javascript:|^mailto:)",
    re.I,
)

SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z(0-9])")
NUM_KW = re.compile(
    r"(\d+\.\d+|\b\d{1,4}\b).{0,90}(mag\b|mJy|μJy|µJy|uJy|Jy\b|erg\s|arcsec|arcmin|″|′|FWHM|seeing|pixel|m\.Jy|nJy|Jy/|beam|keV|MeV|GHz|MHz|resolution\b|R\s*[=~≈]\s*\d{3,}|limit|depth|sensitivity)",
    re.I,
)
DEPTH_HINT = re.compile(r"(mag\b|mJy|μJy|µJy|Jy\b|depth|limiting|limit\s|sensitivity|flux|point.source|5σ|5-sigma|5 sigma|10σ)", re.I)
RES_HINT = re.compile(r"(arcsec|arcmin|FWHM|seeing|PSF|resolution|beam|pixel|R\s*[=~≈]\s*\d|spectral resolution|spaxel|velocity resolution)", re.I)


def html_to_text(raw: str) -> tuple[str, list[tuple[str, str]]]:
    # Collect links before stripping tags
    links: list[tuple[str, str]] = []
    for m in re.finditer(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', raw, re.S | re.I):
        href = m.group(1).strip()
        label = " ".join(ihtml.unescape(re.sub(r"<[^>]+>", " ", m.group(2))).split())
        links.append((href, label))
    cleaned = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    text = " ".join(ihtml.unescape(cleaned).split())
    return text, links


def extract_candidate_sentences(text: str, cap: int = 25) -> list[str]:
    chunks = SENT_SPLIT.split(text)
    # Also split long blocks on ';' if > 350 chars
    out = []
    seen = set()
    for c in chunks:
        for sub in ([c] if len(c) < 380 else c.split(";")):
            s = sub.strip()
            if len(s) < 25 or len(s) > 600:
                continue
            if s in seen:
                continue
            if NUM_KW.search(s) and (DEPTH_HINT.search(s) or RES_HINT.search(s)):
                # skip pure navigation / boilerplate sentences
                if re.search(r"(cookie|copyright|subscribe|skip to main|privacy policy|all rights reserved)", s, re.I):
                    continue
                seen.add(s)
                out.append(s)
            if len(out) >= cap:
                return out
    return out


def get_text(url: str, timeout: int = 12) -> tuple[str, list[tuple[str, str]], str]:
    r = requests.get(url, headers={"User-Agent": UA}, timeout=timeout, allow_redirects=True)
    ctype = r.headers.get("Content-Type", "").lower()
    if r.status_code != 200 or ("html" not in ctype and "text" not in ctype and not r.text.lstrip().startswith("<")):
        return "", [], r.url
    txt, links = html_to_text(r.text[:400_000])
    return txt, links, r.url


def fetch_one_survey_pages(s: dict) -> tuple[str, dict]:
    sid = s["id"]
    urls = []
    for u in (s.get("access") or []) + (s.get("sources") or []):
        if not isinstance(u, str) or not u.startswith("http"):
            continue
        if "arxiv.org" in u or SKIP_URL_PAT.search(u):
            continue
        if u not in urls:
            urls.append(u)
    page_texts = []
    cand_sents = []
    used_urls = []
    sub_cands = []
    for u in urls[:4]:
        try:
            txt, links, final_u = get_text(u, timeout=11)
            if len(txt) < 300:
                continue
            used_urls.append(final_u)
            page_texts.append({"url": final_u, "text": txt[:45_000]})
            cand_sents.extend(extract_candidate_sentences(txt, cap=20))
            from urllib.parse import urljoin, urlparse
            base_host = urlparse(final_u).netloc
            for href, label in links:
                full = urljoin(final_u, href)
                if urlparse(full).netloc != base_host or SKIP_URL_PAT.search(full):
                    continue
                if re.search(r"(specif|depth|strategy|overview|release|sensitivity|resolution|calibrat|technical|about)", label + " " + href, re.I):
                    if full not in urls and all(full != x[0] for x in sub_cands):
                        sub_cands.append((full, label))
        except Exception:
            continue
    for full, label in sub_cands[:3]:
        try:
            txt, _, final_u = get_text(full, timeout=9)
            if len(txt) < 300:
                continue
            used_urls.append(final_u)
            page_texts.append({"url": final_u, "text": txt[:40_000]})
            cand_sents.extend(extract_candidate_sentences(txt, cap=20))
        except Exception:
            continue
    # dedupe sentences preserve order
    ded = []
    ss = set()
    for c in cand_sents:
        if c not in ss:
            ss.add(c)
            ded.append(c)
    payload = {"id": sid, "official_pages": page_texts, "official_sentences": ded[:45], "page_urls": used_urls}
    (OUT_DIR / f"{sid}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return sid, {"pages": len(page_texts), "sents": len(ded[:45])}


def arxiv_ids_from_survey(s: dict) -> list[str]:
    urls = (s.get("sources") or []) + (s.get("access") or []) + (s.get("mapSource") or [])
    ids: list[str] = []
    for u in urls:
        for m in re.finditer(r"arxiv\.org/(?:abs|pdf)/([0-9]{4}\.[0-9]{4,5}|[a-z-]+/[0-9]{7})", str(u), re.I):
            aid = m.group(1)
            if aid not in ids:
                ids.append(aid)
    return ids[:3]


def fetch_abs_html(aid: str) -> dict | None:
    url = f"https://arxiv.org/abs/{aid}"
    for _ in range(2):
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=15)
            if r.status_code == 200 and 'class="abstract' in r.text:
                tm = re.search(r'<h1 class="title[^"]*">(.*?)</h1>', r.text, re.S)
                am = re.search(r'<blockquote class="abstract[^"]*">(.*?)</blockquote>', r.text, re.S)
                title = " ".join(ihtml.unescape(re.sub(r"<[^>]+>", " ", tm.group(1))).split()).removeprefix("Title:").strip() if tm else ""
                summ = " ".join(ihtml.unescape(re.sub(r"<[^>]+>", " ", am.group(1))).split()) if am else ""
                if summ:
                    return {"id": aid, "url": url, "title": title, "summary": summ, "via": "linked-abs"}
        except Exception:
            time.sleep(1.0)
    return None


def search_arxiv_for(sid: str, query: str, must_kws: list[str]) -> list[dict]:
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    url = "https://export.arxiv.org/api/query"
    for attempt in range(2):
        try:
            r = requests.get(url, params={"search_query": query, "max_results": 3}, headers={"User-Agent": UA}, timeout=16)
            if r.status_code == 200 and "<feed" in r.text:
                root = ET.fromstring(r.text)
                hits = []
                for e in root.findall("atom:entry", ns):
                    eid = e.find("atom:id", ns).text.rsplit("/", 1)[-1].split("v")[0]
                    title = " ".join(e.find("atom:title", ns).text.split())
                    summ = " ".join(e.find("atom:summary", ns).text.split())
                    blob = (title + " " + summ).lower()
                    if any(k in blob for k in must_kws):
                        hits.append({"id": eid, "url": f"https://arxiv.org/abs/{eid}", "title": title, "summary": summ, "via": "api-search"})
                return hits
        except Exception:
            pass
        time.sleep(2.0)
    return []


def main() -> None:
    t_start = time.time()
    surv = json.loads((ROOT / "源数据" / "surveys.json").read_text(encoding="utf-8"))["surveys"]
    pub = [s for s in surv if s.get("publicationState") != "draft"]
    need = [s for s in pub if not s.get("depth") or not s.get("resolution") or not s.get("volume")]
    print(f"Collecting evidence for {len(need)} surveys...", flush=True)

    # Phase 1: concurrent official page fetches
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(fetch_one_survey_pages, s) for s in need]
        done = 0
        for fut in concurrent.futures.as_completed(futs):
            done += 1
            try:
                sid, st = fut.result()
                if done % 20 == 0:
                    print(f"  official pages {done}/{len(need)} ({round(time.time()-t_start)}s elapsed)", flush=True)
            except Exception as e:
                print("  page worker error", type(e).__name__, flush=True)

    # Phase 2: linked arXiv abs pages (parallel, fast, not API)
    linked_items = []
    api_items = []
    for s in need:
        linked = arxiv_ids_from_survey(s)
        if linked:
            linked_items.append((s["id"], linked))
        elif s["id"] in QUERY_MAP:
            api_items.append((s["id"], QUERY_MAP[s["id"]]))
    arxiv_out = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs_map = {}
        for sid, ids in linked_items:
            for aid in ids[:2]:
                futs_map[ex.submit(fetch_abs_html, aid)] = sid
        for fut in concurrent.futures.as_completed(futs_map):
            sid = futs_map[fut]
            res = fut.result()
            if res:
                arxiv_out.setdefault(sid, []).append(res)
    print(f"Linked arXiv fetched for {len(arxiv_out)} surveys; starting API searches for {len(api_items)}...", flush=True)

    # Merge linked arXiv into per-survey files
    for sid, hits in arxiv_out.items():
        p = OUT_DIR / f"{sid}.json"
        payload = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"id": sid, "official_pages": [], "official_sentences": []}
        payload["arxiv_hits"] = hits
        extra = []
        for h in hits:
            extra.extend(extract_candidate_sentences(h["summary"], cap=12))
        payload["arxiv_sentences"] = extra[:25]
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # Phase 3: serial polite API queries
    for i, (sid, (q, kws)) in enumerate(api_items, start=1):
        hits = search_arxiv_for(sid, q, kws)
        p = OUT_DIR / f"{sid}.json"
        payload = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"id": sid, "official_pages": [], "official_sentences": []}
        payload["arxiv_hits"] = hits
        extra = []
        for h in hits:
            extra.extend(extract_candidate_sentences(h["summary"], cap=12))
        payload["arxiv_sentences"] = extra[:25]
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        if i % 10 == 0 or i == len(api_items):
            with_hits = sum(1 for fn in OUT_DIR.glob("*.json") if json.loads(fn.read_text(encoding="utf-8")).get("arxiv_hits"))
            print(f"  arXiv API {i}/{len(api_items)} ({round(time.time()-t_start)}s elapsed, total files with arXiv={with_hits})", flush=True)
        time.sleep(2.0)

    print(f"DONE in {round(time.time()-t_start)}s; files in {OUT_DIR}: {len(list(OUT_DIR.glob('*.json')))}", flush=True)


if __name__ == "__main__":
    main()
