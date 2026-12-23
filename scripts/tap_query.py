#!/usr/bin/env python3
"""Universal IVOA TAP query helper with VOTable TABLEDATA and BINARY2 decoding."""
from __future__ import annotations

import base64
import math
import struct
import xml.etree.ElementTree as ET
from typing import Any

import requests

UA = "Mozilla/5.0 SurveyAtlasResearchAudit/1.2"


def local(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _read_primitive(buf: bytes, pos: int, dt: str, n: int) -> tuple[Any, int]:
    if dt == "boolean":
        if n == 1:
            return buf[pos] != 0, pos + 1
        nbytes = (n + 7) // 8
        raw = buf[pos:pos + nbytes]
        vals = []
        for i in range(n):
            vals.append(bool((raw[i // 8] >> (7 - (i % 8))) & 1))
        return vals, pos + nbytes
    fmt = {
        "short": ("h", 2), "int": (">i", 4), "long": (">q", 8),
        "float": (">f", 4), "double": (">d", 8),
    }.get(dt)
    if dt in ("short", "int"):
        fmt = ("h" if dt == "short" else "i", 2 if dt == "short" else 4)
        code, size = fmt
        vals = [struct.unpack_from(">" + code, buf, pos + i * size)[0] for i in range(n)]
    elif dt in ("long", "float", "double"):
        code, size = {"long": ("q", 8), "float": ("f", 4), "double": ("d", 8)}[dt]
        vals = [struct.unpack_from(">" + code, buf, pos + i * size)[0] for i in range(n)]
    elif dt in ("char", "unicodeChar"):
        if dt == "char":
            return buf[pos:pos + n].decode("utf-8", errors="replace").rstrip("\x00 "), pos + n
        raw = buf[pos:pos + 2 * n]
        return raw.decode("utf-16-be", errors="replace").rstrip("\x00 "), pos + 2 * n
    elif dt == "floatComplex":
        return None, pos + 8 * n
    elif dt == "doubleComplex":
        return None, pos + 16 * n
    elif dt == "bit":
        nbytes = (n + 7) // 8
        return None, pos + nbytes
    else:
        raise ValueError(f"Unsupported datatype {dt}")
    return (vals[0] if n == 1 else vals), pos + (size * n if dt in ("long", "float", "double", "short", "int") else 0)


def parse_votable(content: bytes | str) -> tuple[list[dict], str | None]:
    text = content.decode("utf-8", errors="replace") if isinstance(content, (bytes, bytearray)) else content
    root = ET.fromstring(text)
    info_msg = None
    for el in root.iter():
        if local(el.tag) == "INFO" and el.attrib.get("name") == "QUERY_STATUS":
            val = el.attrib.get("value", "")
            if val.upper() == "ERROR":
                info_msg = "".join(el.itertext()).strip()
    # Find result TABLE
    table = None
    for el in root.iter():
        if local(el.tag) == "TABLE":
            table = el
            break
    if table is None:
        return [], info_msg or "No TABLE element"
    fields = []
    for f in table:
        if local(f.tag) == "FIELD":
            dt = f.attrib.get("datatype", "char")
            asize = f.attrib.get("arraysize")
            n = None
            if asize:
                parts = asize.rstrip("*").split("x")
                if "*" in asize:
                    n = -1  # variable length
                else:
                    try:
                        n = 1
                        for p in parts:
                            n *= int(p)
                    except Exception:
                        n = 1
            fields.append((f.attrib.get("name") or f.attrib.get("ID") or "", dt, n))
    rows = []
    for data in table:
        if local(data.tag) != "DATA":
            continue
        for child in data:
            ctag = local(child.tag)
            if ctag == "TABLEDATA":
                for tr in child:
                    if local(tr.tag) == "TR":
                        vals = ["".join(td.itertext()) if td.text is None and len(list(td)) == 0 else ("".join(td.itertext()) or "") for td in tr if local(td.tag) == "TD"]
                        # For null TD, text is None -> '' (keep simple)
                        clean_vals = []
                        for v in vals:
                            clean_vals.append(v if v is not None else "")
                        rows.append(dict(zip([f[0] for f in fields], clean_vals)))
            elif ctag == "BINARY" or ctag == "BINARY2":
                for stream in child:
                    if local(stream.tag) != "STREAM":
                        continue
                    b64 = "".join(stream.itertext()).strip()
                    raw = base64.b64decode(b64)
                    pos = 0
                    while pos < len(raw):
                        row = {}
                        ok = True
                        for fname, dt, n in fields:
                            try:
                                cnt = n
                                if cnt == -1:
                                    cnt = struct.unpack_from(">i", raw, pos)[0]
                                    pos += 4
                                if cnt is None:
                                    cnt = 1
                                val, newpos = _read_primitive(raw, pos, dt, cnt)
                                pos = newpos
                                row[fname] = val
                            except Exception:
                                ok = False
                                break
                        if not ok:
                            break
                        rows.append(row)
    return rows, info_msg


def tap_query(sync_url: str, adql: str, timeout: float = 50.0, maxrec: int | None = None, method: str = "GET", prefer_csv: bool = True) -> tuple[list[dict], str | None, int]:
    import csv as _csv
    import io as _io

    def run_once(fmt: str | None):
        params = {"REQUEST": "doQuery", "LANG": "ADQL", "QUERY": adql}
        if fmt:
            params["FORMAT"] = fmt
        if maxrec is not None:
            params["MAXREC"] = str(maxrec)
        if method == "POST":
            r = requests.post(sync_url, data=params, headers={"User-Agent": UA}, timeout=(10, timeout))
        else:
            r = requests.get(sync_url, params=params, headers={"User-Agent": UA}, timeout=(10, timeout))
        return r

    try:
        r = run_once("csv" if prefer_csv else None)
        if r.status_code == 200 and prefer_csv:
            head = r.text.lstrip()
            if not head.startswith("<?xml") and not head.startswith("<") and not head.startswith("{"):
                # Strip potential trailing warnings lines after clean CSV? Use strict DictReader on first block
                lines = r.text.splitlines()
                rows = []
                if lines:
                    reader = _csv.reader(lines)
                    try:
                        header = next(reader)
                    except Exception:
                        header = []
                    for vals in reader:
                        if len(vals) != len(header) or len(vals) == 0:
                            continue
                        rows.append(dict(zip(header, vals)))
                return rows, None, r.status_code
        if not r.text.lstrip().startswith("<?xml") and "<VOTABLE" not in r.text[:2000] and "<vosi:" not in r.text[:500]:
            return [], f"HTTP {r.status_code}: {r.text[:200]}", r.status_code
        rows, err = parse_votable(r.text)
        return rows, err, r.status_code
    except Exception as e:
        return [], f"{type(e).__name__}: {str(e)[:180]}", -1
