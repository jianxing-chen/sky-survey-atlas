#!/usr/bin/env python3
"""Fetch primary official evidence (HTML pages + official PDFs) for weak survey specs.

Design rules:
- NEVER touches arxiv.org, api.crossref.org, api.openalex.org, semanticscholar,
  vizier/cdsarc (CDS maintenance), science.nrao.edu (NRAO maintenance).
- Concurrency: global ThreadPoolExecutor(max_workers=8), per-host max 2 in-flight.
- HTML read up to 1.5 MB (nav-heavy MAST/ESA pages hide content past 200 KB).
- PDF: full download (up to 45 MB), pdftotext -layout for faithful table extraction.
- Follows at most MAX_CHILD_LINKS same-project internal links matching spec keywords.
- Saves cleaned text + source URL into 缓存/round3_evidence/<survey_id>/*.json.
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
OUT = ROOT / "缓存" / "round3_evidence"
OUT.mkdir(parents=True, exist_ok=True)

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) SurveyAtlasResearchAudit/1.0"

BLOCK_HOST_PARTS = [
    "arxiv.org", "api.crossref.org", "api.openalex.org", "semanticscholar.org",
    "vizier.", "cdsarc.", "cdsportal", "ui.adsabs.harvard.edu", "scixplorer.org",
    "science.nrao.edu", "www.aanda.org",  # aanda returns JS challenge; skip to avoid noise
]

BLOCK_PATH_PARTS = [
    "/tap/", "mocserver", "/sia", "axis=", "get=", "projection=", "/cutout",
    "nph-query", "gator", "/form", "/search?", "login", "auth", "basket",
    "shoppingcart", "checkout", "wikisyntax", "print.html",
]

LINK_KEYWORD_RE = re.compile(
    r"sensitiv|depth|limiting|limit-mag|magnitude.?limit|catalog|explanatory|supplement|"
    r"overview|data.?release|documentation|instrument|readme|survey.?design|target.?selection|"
    r"products?|description|specifications?|flux|noise|rms|performance|capabilities|"
    r"数据说明|数据发布|巡天|灵敏度|深度|星等|参数|说明|手册",
    re.I,
)
HIGH_VALUE_LINK_RE = re.compile(
    r"sensitiv|depth|limiting|explanatory|supplement|overview|data.?release|handbook|"
    r"instrument|target.?selection|survey.?design|readme|specification|flux.?limit|noise",
    re.I,
)

ALLOW_CROSS_SUBDOMAIN_ROOTS = (
    "stsci.edu", "esa.int", "lbl.gov", "outerspace.stsci.edu",
)
ALLOW_CROSS_SUBDOMAIN_ROOTS = tuple(s.lower() for s in ALLOW_CROSS_SUBDOMAIN_ROOTS)

# Explicit extra starting URLs discovered during recon (IRSA overviews/PDFs, LAMBDA, MAST, HEASARC, mission docs)
EXTRA_SEEDS: dict[str, list[str]] = {
    "sdss": [
        "https://www.sdss.org/dr17/imaging/imaging_catalogs/",
        "https://www.sdss.org/dr17/imaging/",
        "https://www.sdss.org/dr20/imaging/",
        "https://www.sdss.org/dr12/imaging/",
        "https://skyserver.sdss.org/dr18/Help/Photo/PhotoObjects",
        "https://datalab.noirlab.edu/data/sdss",
    ],
    "lamost": [
        "https://www.lamost.org/dr11/v2.0/doc/lr-data-production-description",
        "https://www.lamost.org/dr11/v2.0/doc/mr-data-production-description",
        "https://www.lamost.org/dr11/",
    ],
    "euclid": ["https://datalab.noirlab.edu/data/euclid"],
    "ztf": [
        "https://irsa.ipac.caltech.edu/data/ZTF/docs/ztf_explanatory_supplement.pdf",
        "https://irsa.ipac.caltech.edu/data/ZTF/docs/ztf_data_releases.txt",
        "https://www.ztf.caltech.edu/page/survey-overview",
        "https://www.ztf.caltech.edu/page/data-release",
    ],
    "ptf": [
        "https://www.ptf.caltech.edu/page/documentation",
        "https://www.ptf.caltech.edu/page/first_data_release",
        "https://irsa.ipac.caltech.edu/data/PTF/",
    ],
    "denis": [
        "https://irsa.ipac.caltech.edu/data/DENIS/",
        "https://www-denis.iap.fr/",
        "https://datalab.noirlab.edu/data/denis",
    ],
    "akari": [
        "https://irsa.ipac.caltech.edu/data/AKARI/overview.html",
        "https://irsa.ipac.caltech.edu/data/AKARI/documentation/AKARI-IRC_PSC_V1_RN.pdf",
        "https://irsa.ipac.caltech.edu/data/AKARI/documentation/AKARI-FIS_BSC_V1_RN.pdf",
        "https://darts.isas.jaxa.jp/astro/akari/data-release/ac/IRC_PSC/",
    ],
    "iras": [
        "https://irsa.ipac.caltech.edu/data/IRAS/catalogs/overview.html",
        "https://irsa.ipac.caltech.edu/IRASdocs/iras.html",
    ],
    "spitzer": [
        "https://irsa.ipac.caltech.edu/Missions/spitzer.html",
        "https://irsa.ipac.caltech.edu/data/SPITZER/Enhanced/SEIP/overview.html",
        "https://irsa.ipac.caltech.edu/data/SPITZER/SWIRE/overview.html",
    ],
    "spitzer_swire": [
        "https://irsa.ipac.caltech.edu/data/SPITZER/SWIRE/overview.html",
        "https://irsa.ipac.caltech.edu/Missions/spitzer.html",
    ],
    "herschel": [
        "https://www.cosmos.esa.int/web/herschel",
        "https://irsa.ipac.caltech.edu/Missions/herschel.html",
    ],
    "h_atlas": ["https://irsa.ipac.caltech.edu/data/Herschel/H-ATLAS/overview.html"],
    "hermes": ["https://irsa.ipac.caltech.edu/data/Herschel/HerMES/overview.html"],
    "herschel_hrs": ["https://irsa.ipac.caltech.edu/data/Herschel/HRS/overview.html"],
    "higal": ["https://irsa.ipac.caltech.edu/data/Herschel/Hi-GAL/overview.html"],
    "hers": [
        "https://irsa.ipac.caltech.edu/data/Herschel/HERITAGE/overview.html",
        "https://irsa.ipac.caltech.edu/Missions/herschel.html",
    ],
    "help": [
        "https://irsa.ipac.caltech.edu/data/Herschel/",
        "https://help.hedam.lam.fr/",
    ],
    "s2cls": [
        "https://www.eaobservatory.org/jcmt/science/archive/s2cls/",
        "https://www.eaobservatory.org/?s=S2CLS",
        "https://www.jach.hawaii.edu/JCMT/SCUBA-2/",
    ],
    "jcmt_plane_survey": [
        "https://www.eaobservatory.org/jcmt/science/archive/s2cls/",
        "https://www.eaobservatory.org/jcmt/instrumentation/continuum/scuba-2/",
    ],
    "atlasgal": [
        "https://atlasgal.mpifrbonn.mpg.de/",
        "https://www.mpifr-bonn.mpg.de/...",
    ],
    "atlasgal_fix": [],
    "bolocam_gps": ["https://irsa.ipac.caltech.edu/data/BOLOCAM_GPS/overview.html"],
    "galex": [
        "https://archive.stsci.edu/missions-and-data/galex",
        "https://galex.stsci.edu/",
        "https://galex.stsci.edu/doc/CTM/wiki/public_documentation.html",
        "https://www.galex.caltech.edu/wiki/Public:Documentation/Chapter_105",
        "https://www.galex.caltech.edu/wiki/Public:Documentation/Chapter_9",
    ],
    "spherex": [
        "https://irsa.ipac.caltech.edu/data/SPHEREx/docs/overview_dr1.html",
        "https://irsa.ipac.caltech.edu/data/SPHEREx/docs/overview_qr.html",
        "https://irsa.ipac.caltech.edu/data/SPHEREx/docs/SPHEREx_Expsupp.pdf",
    ],
    "act": ["https://lambda.gsfc.nasa.gov/product/act/index.html"],
    "spt": ["https://lambda.gsfc.nasa.gov/product/spt/index.html"],
    "bicep_keck": ["https://lambda.gsfc.nasa.gov/product/bicepkeck/index.html"],
    "cobe": [
        "https://lambda.gsfc.nasa.gov/product/cobe/dmr_products.html",
        "https://lambda.gsfc.nasa.gov/product/cobe/firas_products.html",
    ],
    "planck": ["https://lambda.gsfc.nasa.gov/product/planck/curr/index.html"],
    "chandra": [
        "https://heasarc.gsfc.nasa.gov/W3Browse/all/csc.html",
        "https://heasarc.gsfc.nasa.gov/W3Browse/all/cscstack.html",
        "https://heasarc.gsfc.nasa.gov/W3Browse/all/chanmaster.html",
        "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/chandra.html",
    ],
    "xmm_newton": [
        "https://heasarc.gsfc.nasa.gov/W3Browse/all/xmmmaster.html",
        "https://heasarc.gsfc.nasa.gov/W3Browse/all/xmmstack.html",
        "https://www.cosmos.esa.int/web/xmm-newton",
        "https://xmmssc.irap.omp.eu/",
    ],
    "xmm_slew": [
        "https://heasarc.gsfc.nasa.gov/W3Browse/all/xmmslewcln.html",
        "https://heasarc.gsfc.nasa.gov/W3Browse/all/xmmslewful.html",
    ],
    "fermi_lat": [
        "https://heasarc.gsfc.nasa.gov/W3Browse/all/fermilasp.html",
        "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/fermi.html",
        "https://fermi.gsfc.nasa.gov/ssc/data/analysis/documentation/Cicerone/Cicerone_Data/LAT_Data.html",
    ],
    "rosat": [
        "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/rosat.html",
        "https://heasarc.gsfc.nasa.gov/docs/rosat/",
    ],
    "einstein": [
        "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/einstein.html",
        "https://heasarc.gsfc.nasa.gov/docs/einstein/",
    ],
    "heao1": ["https://heasarc.gsfc.nasa.gov/docs/heao1/heao1_about.html"],
    "asca": [
        "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/asca.html",
        "https://heasarc.gsfc.nasa.gov/docs/asca/asca.html",
    ],
    "bepposax": [
        "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/bepposax.html",
        "https://heasarc.gsfc.nasa.gov/docs/bepposax/bepposax.html",
        "https://heasarc.gsfc.nasa.gov/docs/bepposax/",
    ],
    "exosat": [
        "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/exosat.html",
        "https://heasarc.gsfc.nasa.gov/docs/exosat/",
    ],
    "suzaku": [
        "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/suzaku.html",
        "https://darts.isas.jaxa.jp/astro/suzaku/",
    ],
    "xrism": [
        "https://darts.isas.jaxa.jp/astro/xrism/",
        "https://heasarc.gsfc.nasa.gov/docs/xrism/",
    ],
    "integral_ibis": [
        "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/integral.html",
        "https://heasarc.gsfc.nasa.gov/docs/integral/",
        "https://www.cosmos.esa.int/web/integral",
    ],
    "integral_spi": [
        "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/integral.html",
        "https://heasarc.gsfc.nasa.gov/docs/integral/",
    ],
    "egret": ["https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/cgro.html", "https://heasarc.gsfc.nasa.gov/docs/cgro/egret/"],
    "comptel": ["https://heasarc.gsfc.nasa.gov/docs/cgro/comptel/"],
    "batse": ["https://heasarc.gsfc.nasa.gov/docs/cgro/batse/"],
    "agile": ["https://www.agilescienceapp.it/...","https://agile.ssdc.asi.it/"],
    "insight_hxmt": ["https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/hxmt.html", "http://hxmtweb.ihep.ac.cn/"],
    "gecam": ["https://nadc.china-vo.org/res/"],
    "lhaaso": ["https://nadc.china-vo.org/res/r100752/?lang=zh_CN"],
    "erosita": [
        "https://erosita.mpe.mpg.de/",
        "https://www.mpe.mpg.de/eROSITA",
        "https://erosita.mpe.mpg.de/dr1/",
        "https://erosita.mpe.mpg.de/dr1/eRositaDE/",
        "https://erosita.mpe.mpg.de/dr1/EROSITA_DE/",
    ],
    "artxc": ["https://hea.iki.rssi.ru/..."],
    "kepler": [
        "https://archive.stsci.edu/missions-and-data/kepler",
        "https://archive.stsci.edu/files/live/sites/mast/files/home/missions-and-data/kepler/_documents/KSCI-19033-002-instrument-hb.pdf",
    ],
    "k2": ["https://archive.stsci.edu/missions-and-data/k2"],
    "tess": [
        "https://archive.stsci.edu/missions-and-data/tess",
        "https://archive.stsci.edu/files/live/sites/mast/files/home/missions-and-data/active-missions/tess/_documents/TESS_Instrument_Handbook_v0.1.pdf",
    ],
    "roman": [
        "https://roman-docs.stsci.edu/",
        "https://roman.gsfc.nasa.gov/",
        "https://archive.stsci.edu/missions-and-data/roman",
    ],
    "clash": ["https://archive.stsci.edu/hlsp/clash", "https://archive.stsci.edu/prepds/clash/"],
    "legus": ["https://archive.stsci.edu/hlsp/legus", "https://archive.stsci.edu/prepds/legus/"],
    "hff": ["https://archive.stsci.edu/hlsp/frontier", "https://archive.stsci.edu/prepds/frontier/"],
    "candels_3dhst": ["https://archive.stsci.edu/hlsp/candels", "https://archive.stsci.edu/hlsp/3dhst", "https://3dhst.harvard.edu/"],
    "asas_sn": ["https://asas-sn.osu.edu/", "https://asas-sn.osu.edu/about", "https://asas-sn.osu.edu/data"],
    "atlas": ["https://atlas.fallingstar.com/", "https://atlas.ll.mit.edu/"],
    "catalina": ["https://crts.caltech.edu/", "http://nesssi.cacr.caltech.edu/catalina/"],
    "ogle": ["https://www.ogle.astrouw.edu.pl/"],
    "superwasp": ["https://www.superwasp.org/"],
    "moa": ["https://www.phys.canterbury.ac.nz/moa/"],
    "kmtnet": ["http://kmtnet.kasi.re.kr/", "https://kmtnet.kasi.re.kr/ulens/"],
    "desi": ["https://data.desi.lbl.gov/doc/releases/", "https://desi.lbl.gov/science/", "https://datalab.noirlab.edu/data/desi"],
    "manga": ["https://www.sdss.org/dr17/manga/manga-target-selection/", "https://www.sdss.org/dr17/manga/"],
    "califa": ["http://califa.caha.es/"],
    "sami": ["https://sami-survey.org/"],
    "gaia_eso": ["https://www.gaia-eso.eu/", "https://www.gaia-eso.eu/data-releases/"],
    "2dfgrs": ["https://www.mso.anu.edu.au/2dFGRS/"],
    "6dfgs": ["https://www.mso.anu.edu.au/6dFGS/"],
    "hipparcos": ["https://www.cosmos.esa.int/web/hipparcos", "https://datalab.noirlab.edu/data/hipparcos2"],
    "twomass": ["https://irsa.ipac.caltech.edu/Missions/2mass.html", "https://datalab.noirlab.edu/data/2mass"],
    "sumss": ["https://rsaa.anu.edu.au/science/projects/sumss", "http://sumss.anu.edu.au/"],
    "wenss": ["https://www.astron.nl/?s=WENSS"],
    "vlass": ["https://www.vlass.nrao.edu/"],
    "vlass_extra": [],
    "cgps": ["https://www.cadc-ccda.hia-iha.nrc-cnrc.gc.ca/en/cgps/", "https://www.ualberta.ca/en/physics/people/astronomical-research/galactic-and-extragalactic-radio-astronomy/index.html"],
    "hi4pi": ["https://www.mpia.de/news/science/2016-11-HI4PI", "https://www.astro.uni-bonn.de/hi4pi/"],
    "hipass": ["https://www.atnf.csiro.au/projects/hipass/"],
    "things": ["https://www.things.astro.cornell.edu/"],
    "cfhtls": ["https://www.cadc-ccda.hia-iha.nrc-cnrc.gc.ca/en/megapipe/cfhtls/"],
    "iphas": ["http://www.iphas.org/"],
    "vphasplus": ["http://www.vphasplus.org/"],
    "viking": [
        "https://www.eso.org/sci/observing/PublicSurveys/sciencePublicSurveys.html",
        "https://www.eso.org/sci/observing/phase3/data_releases.html",
    ],
    "vvv": ["https://www.eso.org/sci/observing/phase3/data_releases.html"],
    "vvvx": ["https://www.eso.org/sci/observing/phase3/data_releases.html"],
    "vmc": ["https://www.eso.org/sci/observing/phase3/data_releases.html"],
    "vhs_dr5": ["https://www.eso.org/sci/observing/phase3/data_releases.html"],
    "vvv_local_paper": [],
    "racs": ["https://research.csiro.au/racs/"],
    "mightee_early_science": ["https://www.mighteesurvey.org/"],
    "supermightee_dr1": ["https://www.mighteesurvey.org/"],
    "askap_flash_pilot": ["https://research.csiro.au/askap/"],
    "chiles": ["https://almascience.eso.org/"],
    "aspecs": ["https://almascience.eso.org/"],
    "a3cosmos_goodss": ["https://almascience.eso.org/"],
    "vla_cosmos": ["https://www.vla-cosmos.org/"],
    "higal_fix": [],
    "sedigism": ["https://www.sedigism.org/"],
    "mwisp": ["http://www.radioast.nsdc.cn/", "http://www.pmo.ac.cn/"],
    "grs": ["https://www.fa.its.umn.edu/"],
    "mgcls": ["https://www.sarao.ac.za/"],
    "crafts": ["https://nadc.china-vo.org/"],
    "euve": ["https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/euve.html", "https://heasarc.gsfc.nasa.gov/docs/euve/"],
    "chime_frb": ["https://chime-experiment.ca/"],
    "hawc": ["https://www.hawc-observatory.org/"],
    "hawc_lhaaso_fix": [],
}
# Remove non-URL placeholder seeds (containing '...')
EXTRA_SEEDS = {
    k: [u for u in v if "..." not in u and not k.endswith("_fix") and k not in ("vvv_local_paper", "hawc_lhaaso_fix", "vlass_extra")]
    for k, v in EXTRA_SEEDS.items()
}

SKIP_SURVEY_IDS = set()


def is_blocked_url(url: str) -> bool:
    try:
        p = urlparse(url)
        if p.scheme not in ("http", "https"):
            return True
        host = (p.hostname or "").lower()
        for bh in BLOCK_HOST_PARTS:
            if bh in host:
                return True
        low = url.lower()
        for bp in BLOCK_PATH_PARTS:
            if bp in low:
                return True
        return False
    except Exception:
        return True


def allowed_link(parent_url: str, child_url: str, root_url: str) -> bool:
    try:
        ph = (urlparse(parent_url).hostname or "").lower()
        ch = (urlparse(child_url).hostname or "").lower()
        rh = (urlparse(root_url).hostname or "").lower()
        if ch == ph or ch == rh:
            return True
        for root in ALLOW_CROSS_SUBDOMAIN_ROOTS:
            if ch.endswith("." + root) and (ph.endswith("." + root) or ph == root):
                return True
        return False
    except Exception:
        return False


def clean_html(raw: str) -> tuple[str, str, list[tuple[str, str]]]:
    raw = re.sub(r"<script\b[^>]*>.*?</script>", " ", raw, flags=re.S | re.I)
    raw = re.sub(r"<style\b[^>]*>.*?</style>", " ", raw, flags=re.S | re.I)
    raw = re.sub(r"<noscript\b[^>]*>.*?</noscript>", " ", raw, flags=re.S | re.I)
    title_m = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
    title = html.unescape(re.sub(r"\s+", " ", title_m.group(1)).strip()) if title_m else ""
    links: list[tuple[str, str]] = []
    for m in re.finditer(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', raw, re.S | re.I):
        href = html.unescape(m.group(1)).strip()
        label = html.unescape(re.sub(r"<[^>]+>", " ", m.group(2))).strip()
        label = re.sub(r"\s+", " ", label)
        links.append((href, label))
    # Preserve line breaks for block elements so numbers from separate rows don't glue
    text = re.sub(r"</(p|div|tr|li|h[1-6]|br|section|article)>", "\n", raw, flags=re.I)
    text = re.sub(r"</t[dh]>", " | ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return title, text.strip(), links


host_locks: dict[str, threading.Semaphore] = defaultdict(lambda: threading.Semaphore(2))
global_fetch_lock = threading.Lock()


def fetch_one(url: str, pdf_dir: Path, max_pdf_bytes: int = 45_000_000) -> dict:
    if is_blocked_url(url):
        return {"url": url, "status": "skipped", "text": "", "links": []}
    host = (urlparse(url).hostname or "").lower()
    sem = host_locks[host]
    t0 = time.time()
    with sem:
        try:
            with requests.get(
                url,
                headers={"User-Agent": UA, "Accept": "text/html,application/pdf,text/plain,*/*;q=0.8"},
                timeout=(7, 30),
                stream=True,
                allow_redirects=True,
            ) as r:
                final_url = r.url
                if is_blocked_url(final_url):
                    return {"url": url, "final_url": final_url, "status": "redirect-blocked", "text": "", "links": []}
                status = r.status_code
                ctype = (r.headers.get("Content-Type") or "").lower()
                clen = int(r.headers.get("Content-Length") or "0")
                if status != 200:
                    return {"url": url, "final_url": final_url, "status": status, "text": "", "links": []}
                is_pdf = "pdf" in ctype or final_url.lower().split("?")[0].endswith(".pdf")
                if is_pdf:
                    if clen > max_pdf_bytes:
                        return {"url": url, "final_url": final_url, "status": "pdf-too-large", "text": "", "links": []}
                    pdf_dir.mkdir(parents=True, exist_ok=True)
                    h = hashlib.md5(final_url.encode()).hexdigest()[:12]
                    ppath = pdf_dir / f"{h}.pdf"
                    n = 0
                    with open(ppath, "wb") as f:
                        for chunk in r.iter_content(262144):
                            n += len(chunk)
                            if n > max_pdf_bytes:
                                break
                            f.write(chunk)
                    if n > max_pdf_bytes or n < 1000:
                        ppath.unlink(missing_ok=True)
                        return {"url": url, "final_url": final_url, "status": "pdf-size-fail", "text": "", "links": []}
                    tpath = pdf_dir / f"{h}.txt"
                    try:
                        subprocess.run(
                            ["pdftotext", "-layout", str(ppath), str(tpath)],
                            check=True, timeout=90, capture_output=True,
                        )
                        text = tpath.read_text(encoding="utf-8", errors="replace")
                        tpath.unlink(missing_ok=True)
                    except Exception as e:
                        import fitz
                        try:
                            doc = fitz.open(str(ppath))
                            text = "\n".join(pg.get_text() for pg in doc)
                        except Exception as e2:
                            text = ""
                    ppath.unlink(missing_ok=True)
                    text = text[:2_500_000]
                    return {
                        "url": url, "final_url": final_url, "status": 200, "kind": "pdf",
                        "text": text, "title": Path(final_url).name, "links": [], "sec": round(time.time() - t0, 1),
                    }
                if not ("html" in ctype or "text" in ctype or "xml" in ctype or ctype == ""):
                    return {"url": url, "final_url": final_url, "status": f"skip-ctype:{ctype}", "text": "", "links": []}
                chunks, n = [], 0
                for c in r.iter_content(65536):
                    chunks.append(c)
                    n += len(c)
                    if n > 1_800_000:
                        break
                enc = r.encoding or "utf-8"
                raw = b"".join(chunks).decode(enc, errors="replace")
                title, text, raw_links = clean_html(raw)
                links = []
                for href, label in raw_links:
                    if href.startswith(("#", "javascript:", "mailto:", "tel:")):
                        continue
                    full = urljoin(final_url, href)
                    if not is_blocked_url(full) and allowed_link(final_url, full, url):
                        links.append((full, label))
                return {
                    "url": url, "final_url": final_url, "status": 200, "kind": "html",
                    "title": title, "text": text[:2_000_000], "links": links[:600],
                    "sec": round(time.time() - t0, 1),
                }
        except Exception as e:
            return {"url": url, "status": f"err:{type(e).__name__}", "text": "", "links": [], "sec": round(time.time() - t0, 1)}


def save_evidence(sid: str, rec: dict, tag: str = ""):
    sdir = OUT / sid
    sdir.mkdir(parents=True, exist_ok=True)
    key = rec.get("final_url") or rec.get("url") or ""
    h = hashlib.md5(key.encode()).hexdigest()[:12]
    fpath = sdir / f"{h}{('_' + tag) if tag else ''}.json"
    compact = {k: v for k, v in rec.items() if k != "links"}
    compact["links_count"] = len(rec.get("links") or [])
    fpath.write_text(json.dumps(compact, ensure_ascii=False, indent=1), encoding="utf-8")
    # cache raw links separately for parent-hop logic if needed
    (sdir / f"{h}.links.json").write_text(
        json.dumps(rec.get("links") or [], ensure_ascii=False), encoding="utf-8"
    )


def main():
    surveys = json.loads((ROOT / "源数据" / "surveys.json").read_text(encoding="utf-8"))["surveys"]
    published = {r["id"]: r for r in surveys if r.get("publicationState") != "draft"}

    # Determine weak survey ids: depth generic-only OR resolution generic-only
    generic_d = {"深度口径", "深度口径说明", "点源极限灵敏度口径", "选源星等限口径"}
    targets: dict[str, list[str]] = {}
    for sid, r in published.items():
        d = r.get("depth")
        dd = isinstance(d, dict) and not [k for k in d if k not in generic_d]
        res = r.get("resolution")
        rr = isinstance(res, dict) and not [k for k in res if k not in ("分辨率说明",)]
        if not (dd or rr):
            continue
        seeds = list(dict.fromkeys((r.get("access") or [])[:2] + (r.get("sources") or [])[:3] + EXTRA_SEEDS.get(sid, [])))
        seeds = [u for u in seeds if not is_blocked_url(u)]
        if seeds:
            targets[sid] = seeds

    print(f"Target weak surveys: {len(targets)}", flush=True)

    # Build one global job queue for round 0 (seed fetch), tagged by sid
    jobs: list[tuple[str, str]] = []
    seen_pair: set[tuple[str, str]] = set()
    for sid, urls in targets.items():
        for u in urls[:12]:
            key = (sid, u)
            if key not in seen_pair:
                seen_pair.add(key)
                jobs.append(key)

    # Also some EXTRA_SEEDS for surveys not in weak list (e.g. twomass already has good depth)
    for sid, urls in EXTRA_SEEDS.items():
        if sid in published and sid not in targets:
            for u in urls[:6]:
                if (sid, u) not in seen_pair and not is_blocked_url(u):
                    seen_pair.add((sid, u))
                    jobs.append((sid, u))

    pdf_dir = OUT / "_pdfs_tmp"
    ok_count = 0
    hop1_jobs: list[tuple[str, str]] = []
    hop1_seen: set[tuple[str, str]] = set()

    def run_batch(batch: list[tuple[str, str]], label: str, do_hop1: bool):
        nonlocal ok_count
        done = 0
        t_start = time.time()
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = {ex.submit(fetch_one, u, pdf_dir): (sid, u) for sid, u in batch}
            for fut in as_completed(futs):
                sid, u = futs[fut]
                done += 1
                try:
                    rec = fut.result()
                except Exception as e:
                    rec = {"url": u, "status": f"fut-err:{e}", "text": "", "links": []}
                save_evidence(sid, rec)
                if rec.get("status") == 200 and len(rec.get("text") or "") > 200:
                    ok_count += 1
                if done % 20 == 0 or done == len(batch):
                    print(f"[{label}] {done}/{len(batch)} done, total ok={ok_count}, elapsed={time.time()-t_start:.0f}s", flush=True)

                # Collect high-value child links for hop 1 (per sid cap)
                if do_hop1 and rec.get("kind") == "html" and rec.get("status") == 200:
                    root_u = rec.get("final_url") or u
                    cands = []
                    for child_u, label in rec.get("links") or []:
                        hay = f"{label} {child_u}"
                        if LINK_KEYWORD_RE.search(hay):
                            score = 2 if HIGH_VALUE_LINK_RE.search(hay) else 1
                            # avoid catalog row pages with numeric-only tails
                            if re.search(r"/\d{5,}(/|$)", child_u):
                                continue
                            cands.append((score, child_u, label))
                    cands.sort(key=lambda x: -x[0])
                    picked = 0
                    used_here: set[str] = set()
                    # cap child links per sid (track existing count)
                    sdir = OUT / sid
                    existing_children = 0
                    # simpler: allow max 5 child fetches per seed page, global per-sid cap below
                    for _, cu, _ in cands:
                        if picked >= 4:
                            break
                        if cu in used_here:
                            continue
                        key = (sid, cu)
                        if key in hop1_seen:
                            continue
                        used_here.add(cu)
                        hop1_seen.add(key)
                        hop1_jobs.append((sid, cu))
                        picked += 1

    run_batch(jobs, "seed", do_hop1=True)
    print(f"Seed phase done. Collected hop1 candidates: {len(hop1_jobs)}", flush=True)

    # Cap hop1 per survey at 14 pages and prioritize PDFs/high-value links
    from collections import defaultdict as _dd
    by_sid: dict[str, list[str]] = _dd(list)
    for sid, u in hop1_jobs:
        by_sid[sid].append(u)
    hop1_final: list[tuple[str, str]] = []
    for sid, urls in by_sid.items():
        for u in urls[:10]:
            hop1_final.append((sid, u))
    run_batch(hop1_final, "hop1", do_hop1=False)
    print(f"All fetching complete. Total successful pages: {ok_count}", flush=True)


if __name__ == "__main__":
    main()
