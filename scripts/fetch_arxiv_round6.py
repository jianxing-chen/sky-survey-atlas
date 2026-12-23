#!/usr/bin/env python3
"""Politely download verified arXiv PDFs into isolated per-paper directories.

Single-threaded, >=4.5s sleep between requests. Stops immediately on 429/503 or non-PDF response.
Each PDF lives in its own new empty directory. Never executed; only read later via `python3 -I`.
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def main() -> int:
    manifest_path = Path(sys.argv[1]).resolve()
    root = Path(sys.argv[2]).resolve()
    root.mkdir(parents=True, exist_ok=True)

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    headers = {
        "User-Agent": "SurveyAtlasResearchAudit/1.0 (academic astronomy paper verification; single-thread polite)"
    }

    results = []
    last_request_ts = 0.0

    def polite_get(url: str, timeout=(10, 120)) -> requests.Response:
        nonlocal last_request_ts
        delta = time.monotonic() - last_request_ts
        if delta < 4.5:
            time.sleep(4.5 - delta)
        resp = requests.get(url, headers=headers, timeout=timeout, stream=True, allow_redirects=True, verify=False)
        last_request_ts = time.monotonic()
        return resp

    # Move the already-downloaded official ESO VHS DR5 release description PDF into its own clean directory
    eso_bin = Path("缓存/eso_rd_144.bin")
    eso_dir = root / "vhs_dr5_official_eso"
    eso_dir.mkdir(parents=True, exist_ok=True)
    eso_target = eso_dir / "paper.pdf"
    if eso_bin.exists() and not eso_target.exists():
        shutil.move(str(eso_bin), str(eso_target))
    if eso_target.exists() and eso_target.read_bytes()[:5] == b"%PDF-":
        print(f"[vhs_dr5_official_eso] local ESO official PDF ready ({eso_target.stat().st_size} bytes)", flush=True)
        results.append({"key": "vhs_dr5_official_eso", "url": "https://www.eso.org/rm/api/v1/public/releaseDescriptions/144",
                        "dir": str(eso_dir), "ok": True, "versioned_id": None, "doi": None})

    for item in manifest:
        key = item["key"]
        vid = item["versioned_id"]
        url = f"https://arxiv.org/pdf/{vid}"
        pdir = root / key
        if pdir.exists():
            existing = list(pdir.iterdir())
            target = pdir / "paper.pdf"
            if target.exists() and target.read_bytes()[:5] == b"%PDF-" and target.stat().st_size > 20000:
                print(f"[{key}] already cached OK ({target.stat().st_size} bytes), skip download", flush=True)
                results.append({"key": key, "url": url, "dir": str(pdir), "ok": True,
                                "versioned_id": vid, "doi": item.get("doi"), "journal_ref": item.get("journal_ref")})
                continue
            if existing:
                print(f"[{key}] ERROR: directory exists non-empty without valid paper.pdf: {existing}", flush=True)
                return 2
        else:
            pdir.mkdir(parents=False, exist_ok=False)

        print(f"[{key}] GET {url} ...", flush=True)
        try:
            resp = polite_get(url)
        except Exception as exc:
            print(f"[{key}] NETWORK ERROR: {exc}; stopping batch", flush=True)
            results.append({"key": key, "url": url, "ok": False, "error": str(exc)})
            break

        if resp.status_code in (429, 503):
            print(f"[{key}] RATE LIMITED ({resp.status_code}); stopping batch immediately", flush=True)
            results.append({"key": key, "url": url, "ok": False, "status": resp.status_code})
            break
        if resp.status_code != 200:
            print(f"[{key}] HTTP {resp.status_code}; stopping batch", flush=True)
            results.append({"key": key, "url": url, "ok": False, "status": resp.status_code})
            break

        tmp = pdir / ".part"
        size = 0
        head = b""
        with tmp.open("wb") as fh:
            for chunk in resp.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                if not head:
                    head = chunk[:16]
                fh.write(chunk)
                size += len(chunk)
        if head[:5] != b"%PDF-" or size < 20000:
            print(f"[{key}] BAD CONTENT head={head!r} size={size}; stopping batch", flush=True)
            tmp.unlink(missing_ok=True)
            results.append({"key": key, "url": url, "ok": False, "error": "not_pdf", "head": repr(head), "size": size})
            break

        tmp.replace(pdir / "paper.pdf")
        print(f"[{key}] OK {size} bytes -> {pdir / 'paper.pdf'}", flush=True)
        results.append({"key": key, "url": url, "dir": str(pdir), "ok": True,
                        "versioned_id": vid, "doi": item.get("doi"), "journal_ref": item.get("journal_ref")})

        # Persist progress after every item
        (root / "download_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    (root / "download_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    ok_count = sum(1 for r in results if r.get("ok"))
    print(f"DONE: {ok_count}/{len(results)} PDFs downloaded/verified", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
