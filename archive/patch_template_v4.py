#!/usr/bin/env python3
"""Apply v4 frontend patches to template.html (TAP/ADQL detail section, Guide dialects, badges)."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TPL = ROOT / "工具" / "template.html"
ADQL_JSON = ROOT / "缓存" / "verified_tap_adql.json"


def must_replace(text: str, old: str, new: str, label: str, count: int = 1) -> str:
    found = text.count(old)
    assert found == count, f"Anchor {label!r} expected {count} occurrences, found {found}"
    return text.replace(old, new)


def js_str(s: str) -> str:
    # Python json.dumps produces a valid JS string literal for ASCII/Unicode strings (no lone surrogates)
    return json.dumps(s, ensure_ascii=False)


def main() -> None:
    t = TPL.read_text(encoding="utf-8")
    if "renderTapSection" in t and 'data-copy-adql' in t and 'id="adql-std-code"' in t:
        print("v4 patches already present; nothing to do.")
        return

    adql_db = json.loads(ADQL_JSON.read_text(encoding="utf-8"))
    gaia_sql = adql_db["gaia"]["adql"]
    sdss_sql = adql_db["sdss"]["adql"]
    assert "CONTAINS(" in gaia_sql and "POINT(" in gaia_sql
    assert "q3c_radial_query(" in sdss_sql and "= 't'" in sdss_sql
    print("Guide std ADQL anchor from gaia table:", adql_db["gaia"]["table"], "verified rows:", adql_db["gaia"].get("verifiedRows"))
    print("Guide Datalab ADQL anchor from table:", adql_db["sdss"]["table"], "verified rows:", adql_db["sdss"].get("verifiedRows"))

    # 1. CSS rules for ADQL blocks (insert before last </style>)
    css_anchor = "</style>"
    assert t.count(css_anchor) >= 1
    css_add = """
    .adql-meta { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px 14px; margin: 12px 0 14px; }
    .adql-meta-item { padding: 10px 12px; border: 1px solid var(--line); border-radius: var(--radius); background: var(--bg); font-size: 13.5px; }
    .adql-meta-item .micro { display: block; margin-bottom: 4px; color: var(--muted); }
    .adql-code-wrap pre { white-space: pre-wrap; word-break: break-word; overflow-wrap: anywhere; }
    .adql-dialects { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 16px; margin-top: 12px; }
    .adql-dialect-box { border: 1px solid var(--line); border-radius: var(--radius); padding: 14px 16px; background: var(--surface); }
    .adql-dialect-box h4 { margin: 0 0 6px; font-size: 15px; }
"""
    pos = t.rfind(css_anchor)
    t = t[:pos] + css_add + t[pos:]

    # 2. accessModeBadges: explicit TAP badge when survey.tap exists
    old_badges = """function accessModeBadges(survey) {
      const tags = [];
      const push = (label, url) => { if (!tags.some((t) => t.label === label)) tags.push({ label, url }); };"""
    new_badges = old_badges + """
      if (survey.tap && survey.tap.endpoint) push("TAP / ADQL", survey.tap.endpoint);"""
    t = must_replace(t, old_badges, new_badges, "accessModeBadges")

    # 3. renderTapSection helper before renderDetail
    tap_fn = """function renderTapSection(survey) {
      const tap = survey.tap;
      if (!tap || !tap.adql) return "";
      const metaCards = [];
      metaCards.push(`<div class="adql-meta-item"><span class="micro">TAP 服务</span><strong>${esc(tap.label || tap.service || "官方 TAP 服务")}</strong><div style="margin-top:4px">${external(tap.endpoint, "服务根地址 ↗")}</div></div>`);
      metaCards.push(`<div class="adql-meta-item"><span class="micro">查询目标表 (schema.table)</span><strong class="mono">${esc(tap.table || "")}</strong>${tap.columns && tap.columns.length ? `<div class="small muted" style="margin-top:4px">示例列：${esc(tap.columns.join(", "))}</div>` : ""}</div>`);
      const rowsInfo = tap.totalRowsCount != null
        ? `该表 COUNT(*) 实测 ${Number(tap.totalRowsCount).toLocaleString()} 行`
        : `本示例实测返回 ${tap.verifiedRows != null ? tap.verifiedRows : "—"} 行`;
      metaCards.push(`<div class="adql-meta-item"><span class="micro">线上实测验证</span><strong>${esc(tap.verifiedOn || "2026-12-22")}</strong><div class="small muted" style="margin-top:4px">${esc(rowsInfo)}</div></div>`);
      const hasAnchor = tap.anchorRa != null && tap.anchorDec != null;
      metaCards.push(`<div class="adql-meta-item"><span class="micro">示例中心天区 / 半径参考</span>${hasAnchor ? `<span class="mono">RA ${esc(tap.anchorRa)}°, Dec ${esc(tap.anchorDec)}°</span>` : `<span>见 WHERE 条件</span>`}${tap.radiusDeg != null ? `<div class="small muted" style="margin-top:4px">示例半径/区间尺度参考：${esc(tap.radiusDeg)}°</div>` : ""}</div>`);
      return `<section class="article-section" id="adql-tap" data-od-id="tap-adql-section">
            <p class="eyebrow">Live-verified ADQL · ${esc(tap.verifiedOn || "2026-12-22")}</p>
            <h2>ADQL / TAP 快速查询（已线上实测）</h2>
            <p class="small muted">下面这条示例查询已在对应官方 TAP 服务上真实执行并返回数据。首次上手建议先原样跑通，再把表名、列名和中心天区换成你的研究对象。</p>
            ${tap.tableLabel ? `<div class="callout" style="margin-top:12px"><strong>目标星表与版本提示</strong><p>${esc(tap.tableLabel)}</p></div>` : ""}
            <div class="adql-meta">${metaCards.join("")}</div>
            <div class="code-block adql-code-wrap"><button class="code-copy" type="button" data-copy-adql="${esc(survey.id)}">复制 ADQL</button><pre>${esc(tap.adql)}</pre></div>
            ${tap.dialectNote ? `<div class="callout" style="margin-top:12px"><strong>方言与执行注意</strong><p>${esc(tap.dialectNote)}</p></div>` : ""}
            <p class="small muted" style="margin-top:10px">在 TOPCAT（VO → Table Access Protocol）或 astroquery 中填写服务根地址 <span class="mono">${esc(tap.endpoint)}</span>（TOPCAT 会自动补 /sync，若手动粘贴完整 /sync 地址报 404，请去掉末尾 /sync）。正式样本请去掉示例中的 TOP 限制或改用官方异步查询与分页下载。</p>
          </section>`;
    }
    function renderDetail(id) {"""
    t = must_replace(t, "function renderDetail(id) {", tap_fn, "renderTapSection insert")

    # 4. Insert section after overview, before coverage-map
    old_sec = """            <div class="fact-group-label">覆盖、版本与数据获取</div>${group3}
          </section>
          <section class="article-section" id="coverage-map">"""
    new_sec = """            <div class="fact-group-label">覆盖、版本与数据获取</div>${group3}
          </section>
          ${renderTapSection(survey)}
          <section class="article-section" id="coverage-map">"""
    t = must_replace(t, old_sec, new_sec, "detail tap section slot")

    # 5. TOC button for ADQL
    old_toc = '<button type="button" data-scroll-target="overview">数据身份证</button>'
    new_toc = old_toc + "${survey.tap ? '<button type=\"button\" data-scroll-target=\"adql-tap\">ADQL 查询</button>' : ''}"
    t = must_replace(t, old_toc, new_toc, "detail TOC tap button", count=1)

    # 6. Click handler for [data-copy-adql]
    copy_anchor = '      if (target.matches("[data-copy-code]")) { const code = document.getElementById(`${target.dataset.copyCode}-code`); if (code) await copyText(code.textContent); return; }'
    copy_new = (
        '      if (target.matches("[data-copy-adql]")) {\n'
        '        const s = (typeof surveyById !== "undefined" && surveyById && typeof surveyById.get === "function") ? surveyById.get(target.dataset.copyAdql) : surveys.find((x) => x.id === target.dataset.copyAdql);\n'
        '        if (s && s.tap && s.tap.adql) await copyText(s.tap.adql);\n'
        '        return;\n'
        '      }\n' + copy_anchor
    )
    t = must_replace(t, copy_anchor, copy_new, "copy adql click handler")

    # 7. Replace Guide 01 Query card with two-dialect full-width card
    start_marker = '<article class="guide-card"><p class="eyebrow">01 · Query</p>'
    end_marker = '<article class="guide-card"><p class="eyebrow">02 · Inspect</p>'
    i0 = t.find(start_marker)
    i1 = t.find(end_marker, i0)
    assert i0 >= 0 and i1 > i0, "Guide ADQL card markers not found"

    guide_new = (
        '<article class="guide-card" style="grid-column:1 / -1">'
        '<p class="eyebrow">01 · Query · ADQL 多方言</p><h3>空间锥形查询要按 TAP 服务方言写（两套均已线上实测）</h3>'
        '<p>IVOA 各档案对 ADQL 几何函数和表名的支持并不统一。下面两段代码逐字取自本站已在线上执行并返回数据的实测示例，请对照使用：</p>'
        '<div class="adql-dialects">'
        '<div class="adql-dialect-box"><h4>标准 ADQL 几何（Gaia / IRSA / LAMOST / Xamin 实测可用）</h4>'
        '<div class="code-block adql-code-wrap"><button class="code-copy" type="button" data-copy-code="adql-std">复制</button><pre id="adql-std-code">${esc(adqlStd)}</pre></div>'
        '<ul class="small" style="margin-top:10px">'
        '<li>标准写法 <span class="mono">CONTAINS(POINT(\'ICRS\', ra, dec), CIRCLE(\'ICRS\', ra0, dec0, 半径度)) = 1</span>；Gaia、IRSA、LAMOST 与 Xamin 的实测示例均使用这一形式。</li>'
        '<li><strong>Gaia Archive</strong> 表名带 schema（DR4 为 <span class="mono">gaiadr4.gaia_source</span>，DR3 为 <span class="mono">gaiadr3.gaia_source</span>），BINARY2 解码特殊，直接下 CSV 更稳。</li>'
        '<li><strong>IRSA</strong> 表名用 <span class="mono">tap_schema.tables</span> 里的裸表名（如 <span class="mono">fp_psc</span>，自行加 <span class="mono">wise.</span> 前缀会报 ORA-00942），且不支持 OFFSET。</li>'
        '<li><strong>LAMOST</strong> 示例表 <span class="mono">"public".catalogue</span>（带双引号）；<strong>Xamin</strong> 部分表名也要双引号（如 <span class="mono">"first"</span>），不支持 FORMAT=csv，请用 TOPCAT 或默认 VOTable。</li>'
        '</ul></div>'
        '<div class="adql-dialect-box"><h4>NOIRLab Datalab 专用：q3c_radial_query</h4>'
        '<div class="code-block adql-code-wrap"><button class="code-copy" type="button" data-copy-code="adql-datalab">复制</button><pre id="adql-datalab-code">${esc(adqlDatalab)}</pre></div>'
        '<ul class="small" style="margin-top:10px">'
        '<li>Datalab <strong>不支持</strong> <span class="mono">POINT(\'ICRS\', ...)</span> / <span class="mono">CIRCLE(...)</span>，粘贴标准 ADQL 会报 <span class="mono">PSQLException: function point(...) does not exist</span>。</li>'
        '<li>必须写 <span class="mono">WHERE q3c_radial_query(ra, dec, ra0, dec0, 0.2) = \'t\'</span>（半径单位为度）；末尾 <span class="mono">= \'t\'</span> 不能省略，否则 JSQLParser 报错。</li>'
        '<li>Datalab 表名带 schema（如 <span class="mono">ls_dr10.tractor</span>、<span class="mono">phast_dr1.object</span>、<span class="mono">ks4_dr1.idual_master</span>）；坐标列不一定是 ra/dec（如 Hipparcos 是 <span class="mono">radeg, dedeg</span>），先用 tap_schema.columns 查列名。</li>'
        '</ul></div>'
        '</div>'
        '<div class="adql-meta" style="margin-top:14px">'
        '<div class="adql-meta-item"><span class="micro">MAST TAP（按子库分 endpoint）</span><p class="small" style="margin:0">地址形如 <span class="mono">https://mast.stsci.edu/vo-tap/api/v0.1/&lt;子库&gt;/sync</span>（如 caom、tic、hsc、candels）；锥形半径硬上限 <strong>0.25°</strong>（建议用 0.2°）；HSC 汇总星表坐标列是 <span class="mono">matchra/matchdec</span>；表名按元数据原样（常带 <span class="mono">dbo.</span>）。</p></div>'
        '<div class="adql-meta-item"><span class="micro">NASA Exoplanet Archive TAP（独立服务）</span><p class="small" style="margin:0">地址 <span class="mono">https://exoplanetarchive.ipac.caltech.edu/TAP/sync</span>；表名区分大小写（如 <span class="mono">KEPLERSTELLAR</span>、<span class="mono">superwasptimeseries</span>），K2 星等列常为 <span class="mono">k2_kepmag</span>；支持 ADQL 范围过滤或空间查询（本站已实测）。</p></div>'
        '<div class="adql-meta-item"><span class="micro">坐标参考系与单位</span><p class="small" style="margin:0">ADQL 中 RA/Dec 与 CIRCLE 半径均用<strong>十进制度</strong>。WENSS、PMN/GB6、Einstein 原始星表等坐标参考历元是 <strong>B1950</strong>，与 J2000/ICRS 星表交叉匹配前必须做岁差/参考系转换（Python 可用 astropy 的 FK5/B1950 → ICRS）。</p></div>'
        '<div class="adql-meta-item"><span class="micro">大表查询纪律</span><p class="small" style="margin:0">先加空间或星等约束再取数据，不做全表无约束扫描；<span class="mono">TOP</span> 仅用于测试语法，正式样本应去掉 TOP 或限制天区后分块下载，并核对列单位（如 μJy 与 mJy、ct/s 与 erg cm⁻² s⁻¹）。</p></div>'
        '</div>'
        '<p class="small" style="margin-top:10px">' + '${external("https://gea.esac.esa.int/archive/", "Gaia Archive")}' + ' · ' + '${external("https://datalab.noirlab.edu/tap", "NOIRLab Datalab TAP")}' + '</p>'
        '</article>\n        '
    )

    t = t[:i0] + guide_new + t[i1:]

    # Define adqlStd / adqlDatalab in renderGuide using exact verified strings
    guide_fn_anchor = "function renderGuide() {"
    guide_defs = (
        "function renderGuide() {\n"
        f"      const adqlStd = {js_str(gaia_sql)};\n"
        f"      const adqlDatalab = {js_str(sdss_sql)};"
    )
    t = must_replace(t, guide_fn_anchor, guide_defs, "renderGuide adql constants")

    # Enrich Guide 04 Photometry bullets with depth-criteria distinction
    phot_anchor = "<li>上层目录可能已做 forced photometry，但口径未必一致。</li></ul></article>"
    phot_new = (
        "<li>上层目录可能已做 forced photometry，但口径未必一致。</li>"
        "<li><strong>严格区分四种“深度”口径</strong>：5σ 极限星等、90%/95% 完备度星等、光谱选源阈值、星表 1σ 误差分位数——同一巡天的这几个数值可能相差 1–4 星等，不能直接当成同一“深度”横向比较。</li>"
        "<li>专用星等不能直接混：Hipparcos Hp、Kepler Kp、TESS Tmag、2MASS JHKs（Vega）与 SDSS/DES 的 AB 星等不同，拼接前做官方颜色变换。</li></ul></article>"
    )
    t = must_replace(t, phot_anchor, phot_new, "Guide photometry depth bullets")

    # 8. Roman zoom readout update
    t = t.replace(
        "DREAMS 为 DR1 源表重建 footprint；Roman 为 2026.4.3 spring/autumn 计划布局，尚未完成观测。",
        "DREAMS 为 DR1 源表重建 footprint；Roman GBTDS 为计划巡天布局（Roman 已于 2026-08-30 发射、2026-12 发布首批首光图像；GBTDS 巡天数据产品发布进度以官方说明为准）。"
    )
    assert "尚未完成观测" not in t, "Stale Roman unobserved phrase still present"

    # 9. Compact unitNote in compare table with full text tooltip
    old_cu = '<span style="font-size:12px">${esc(survey.unitNote)}</span>'
    new_cu = '<span style="font-size:12px" title="${esc(survey.unitNote)}">${esc(cleanInlineText(survey.unitNote, 110))}</span>'
    t = must_replace(t, old_cu, new_cu, "compare compact unitNote")

    TPL.write_text(t, encoding="utf-8")
    print("Wrote patched template.html, new size:", len(t))


if __name__ == "__main__":
    main()
