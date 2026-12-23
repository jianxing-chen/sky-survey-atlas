#!/usr/bin/env python3
"""Apply frontend UI/logic fixes to 工具/template.html atomically with exact-match assertions."""
from __future__ import annotations

from pathlib import Path

P = Path(__file__).resolve().parents[1] / "工具" / "template.html"


def replace_once(text: str, old: str, new: str, label: str) -> str:
    n = text.count(old)
    if n != 1:
        raise SystemExit(f"PATCH FAILED [{label}]: expected 1 match, found {n}")
    return text.replace(old, new, 1)


def main() -> None:
    t = P.read_text(encoding="utf-8")

    # 1. unitForKey: support mJy, μJy, mK, μK, Jy in addition to existing units
    t = replace_once(t, '''    function unitForKey(key) {
      const k = String(key || "");
      if (/nm/i.test(k)) return "nm";''', '''    function unitForKey(key) {
      const k = String(key || "");
      if (/μJy|µJy|uJy/i.test(k)) return "μJy";
      if (/mJy/i.test(k)) return "mJy";
      if (/(?:^|[^A-Za-z])Jy(?:$|[^A-Za-z])/.test(k)) return "Jy";
      if (/μK|µK|uK/i.test(k)) return "μK";
      if (/mK/i.test(k)) return "mK";
      if (/nm/i.test(k)) return "nm";''', "unitForKey")

    # 2. Replace renderSpecHtml + headlineSpecText block (keep isFlatBandMap and formatInlineSpec, enhance)
    old_spec_start = t.index("    function isFlatBandMap(obj) {")
    old_spec_end = t.index("    function accessModeBadges(survey) {")
    new_spec_block = r'''    function isFlatBandMap(obj) {
      const entries = Object.entries(obj);
      if (!entries.length || entries.length > 24) return false;
      return entries.every(([k, v]) => k.length <= 10 && (typeof v === "number" || (typeof v === "string" && v.length <= 22 && /^[-+~≈\d\.]/.test(v))));
    }
    function isMetaSpecKey(key) {
      const k = String(key || "");
      return /(口径说明|深度口径$|深度口径说明|分辨率说明|极限星等说明|极限说明|拥挤.*说明|版本说明|角分辨率说明|像素与分辨率$|说明$|^口径$|^备注$|note$|^原有口径$|caveat|limitation_note)/i.test(k);
    }
    function specEntryPriority(key, value) {
      const k = String(key || "");
      if (isMetaSpecKey(k)) return 1000;
      let p = 0;
      if (value && typeof value === "object" && !Array.isArray(value) && isFlatBandMap(value)) p -= 8;
      if (/5\s*σ|5sigma|5-sigma/i.test(k)) p -= 6;
      if (/极限星等|limiting|PSF|灵敏度|flux.?limit|fluxlimit|流量极限|rms|噪声/i.test(k)) p -= 4;
      if (/选源|完备|SNR|S\/N|信噪比/i.test(k)) p -= 2;
      if (/参考|对照/.test(k)) p += 3;
      return p;
    }
    function cleanInlineText(s, maxLen = 46) {
      let t = String(s ?? "").replace(/\s+/g, " ").trim();
      if (t.length <= maxLen) return t;
      const cutChars = ["；", ";", "（", "(", "，"];
      for (const c of cutChars) {
        const idx = t.indexOf(c);
        if (idx >= 8 && idx <= maxLen) { t = t.slice(0, idx).trim(); break; }
      }
      if (t.length <= maxLen) return t;
      let head = t.slice(0, Math.max(8, maxLen - 1));
      if (/[A-Za-z0-9.\-]$/.test(head) && /[A-Za-z0-9]/.test(t[head.length] || "")) {
        head = head.replace(/[A-Za-z0-9.\-]+$/, "").trim();
      }
      return (head || t.slice(0, maxLen - 1)) + "…";
    }
    function shortSpecLabel(key) {
      let label = String(key || "").replace(/[（(][^）)]*[）)]/g, " ").replace(/\s+/g, " ").trim();
      label = label.replace(/^(?:官方\s*Datalab\s*|Datalab\s*官方\s*|Datalab\s*)/i, "");
      if (label.length > 16) {
        const s = label.slice(0, 16);
        const sp = s.lastIndexOf(" ");
        label = (sp >= 9 ? s.slice(0, sp) : s.slice(0, 15)) + "…";
      }
      return prettySpecKey(label);
    }
    function formatBandMapInline(mapObj, keyHint = "") {
      const entries = Object.entries(mapObj || {});
      const shown = entries.slice(0, 6).map(([kk, vv]) => `${kk}=${formatInlineSpec(vv, kk)}`).join(" · ");
      const more = entries.length > 6 ? ` 等${entries.length}波段` : "";
      const unit = unitForKey(keyHint);
      const valsLookMag = entries.length > 0 && entries.every(([, v]) => typeof v === "number" && v > 3 && v < 40)
        && /mag|星等|深度|magnitude|psf/i.test(keyHint) && !/mJy|μJy|µJy|uJy|flux|流量/i.test(keyHint);
      const suffix = unit ? ` ${unit}` : (valsLookMag ? " mag" : "");
      return `${shown}${more}${suffix}`;
    }
    function formatHeadlineValue(v, k) {
      if (v === null || v === undefined || v === "") return "";
      if (typeof v === "number") {
        const u = unitForKey(k);
        return `${v}${u ? " " + u : ""}`;
      }
      if (Array.isArray(v)) return cleanInlineText(formatInlineSpec(v, k), 40);
      if (typeof v === "object") {
        if (isFlatBandMap(v)) return formatBandMapInline(v, k);
        const entries = Object.entries(v);
        if (!entries.length) return "";
        // Show up to 3 sub-entries concisely
        const sub = entries.slice(0, 3).map(([kk, vv]) => `${kk}=${formatInlineSpec(vv, kk)}`).join(" · ");
        return cleanInlineText(sub + (entries.length > 3 ? " …" : ""), 44);
      }
      return cleanInlineText(v, 44);
    }
    function pickHeadlineEntry(obj, isDepth) {
      if (!obj || typeof obj !== "object" || Array.isArray(obj)) return null;
      const cands = [];
      for (const [k, v] of Object.entries(obj)) {
        if (isMetaSpecKey(k)) continue;
        let score = isDepth ? specEntryPriority(k, v) * -1 : 0;
        if (!isDepth) {
          score = 0;
          if (/R\b|光谱分辨率|resolving/i.test(k)) score += 8;
          if (/seeing|FWHM|角分辨率|角分辨/i.test(k)) score += 6;
          if (/像素|pixel/i.test(k)) score -= 2;
          if (/仪器|波段|设施|望远镜|telescope|instrument/i.test(k) && typeof v === "string" && v.length > 30) score -= 8;
          if (isFlatBandMap(v)) score += 3;
          if (typeof v === "number") score += 2;
        }
        cands.push({ k, v, score });
      }
      cands.sort((a, b) => b.score - a.score);
      return cands.length ? cands[0] : null;
    }
    function renderSpecHtml(value, keyHint = "", compact = false) {
      if (value === null || value === undefined || value === "" || (typeof value === "object" && !Array.isArray(value) && Object.keys(value).length === 0)) {
        return `<span class="spec-muted">未单列（见覆盖范围与官方说明）</span>`;
      }
      if (typeof value !== "object") {
        const s = String(value);
        if (typeof value === "string" && s.length > (compact ? 90 : 55) && !/^\d/.test(s)) {
          return `<p class="spec-text">${esc(compact ? cleanInlineText(s, 140) : s)}</p>`;
        }
        return `<span class="fact-range">${esc(formatInlineSpec(value, keyHint))}</span>`;
      }
      if (Array.isArray(value)) {
        return `<span class="fact-range">${esc(formatInlineSpec(value, keyHint))}</span>`;
      }
      let entries = Object.entries(value);
      if (compact) {
        // Compact mode (compare table): top quantitative entries rendered inline so columns align
        const filtered = entries.filter(([k]) => !isMetaSpecKey(k));
        filtered.sort((a, b) => specEntryPriority(a[0], a[1]) - specEntryPriority(b[0], b[1]));
        const top = filtered.slice(0, 3);
        if (!top.length) return `<span class="spec-muted">详见项目页</span>`;
        return `<div class="spec-kv-list">${top.map(([k, v]) => {
          const valHtml = (v && typeof v === "object" && !Array.isArray(v))
            ? esc(formatBandMapInline(v, k))
            : `<span class="${typeof v === "string" && v.length > 50 ? "spec-text" : "fact-range"}" style="font-size:12.5px">${esc(cleanInlineText(formatInlineSpec(v, k), 95))}</span>`;
          return `<div class="spec-kv" style="grid-template-columns:minmax(90px,0.45fr) minmax(0,1fr);padding:3px 0"><span class="spec-k">${esc(prettySpecKey(k).slice(0, 28))}</span><span class="spec-v">${valHtml}</span></div>`;
        }).join("")}</div>`;
      }
      // Normal detail mode: keep quantitative entries first (band grids up front), push meta notes to bottom
      const nonMeta = entries.filter(([k]) => !isMetaSpecKey(k));
      const meta = entries.filter(([k]) => isMetaSpecKey(k));
      nonMeta.sort((a, b) => {
        const af = isFlatBandMap(a[1]) ? 0 : 1;
        const bf = isFlatBandMap(b[1]) ? 0 : 1;
        return af - bf;
      });
      let html = "";
      if (isFlatBandMap(value)) {
        const list = entries.slice(0, 16);
        return `<div class="spec-grid">${list.map(([k, v]) => `<div class="spec-cell"><span class="spec-k">${FILTER_COLORS[k] ? `<span class="dot-swatch" style="background:${FILTER_COLORS[k]}"></span>` : ""}${esc(k)}</span><span class="spec-v">${esc(formatInlineSpec(v, keyHint))}</span></div>`).join("")}</div>`;
      }
      const scalarRows = [];
      const complexRows = [];
      for (const [k, v] of nonMeta) {
        const isScalar = v === null || typeof v !== "object";
        const isLongStr = typeof v === "string" && v.length > 42;
        if (isScalar && !isLongStr) scalarRows.push([k, v]);
        else complexRows.push([k, v]);
      }
      if (scalarRows.length) {
        html += `<div class="spec-kv-list">${scalarRows.map(([k, v]) => `<div class="spec-kv"><span class="spec-k">${esc(prettySpecKey(k))}</span><span class="spec-v">${esc(formatInlineSpec(v, k))}</span></div>`).join("")}</div>`;
      }
      for (const [k, v] of complexRows) {
        html += `<div class="spec-sub-label">${esc(prettySpecKey(k))}</div>`;
        if (typeof v === "string") html += `<p class="spec-text" style="font-size:12.5px">${esc(v)}</p>`;
        else html += renderSpecHtml(v, k, false);
      }
      for (const [k, v] of meta) {
        const mv = typeof v === "string" ? v : formatValue(v);
        const line = mv.length > 24 || Object.keys(value).length === 1 ? `${k.replace(/[:：]$/, "")}：${mv}` : mv;
        html += `<p class="spec-muted" style="margin-top:6px">${esc(line)}</p>`;
      }
      return html;
    }
    function headlineSpecText(survey) {
      // Computed live from structured depth/resolution so headlines never truncate mid-key and match CSV export
      const d = survey.depth;
      if (d && typeof d === "object" && !Array.isArray(d)) {
        const best = pickHeadlineEntry(d, true);
        if (best && best.score > 0) {
          const vtxt = formatHeadlineValue(best.v, best.k);
          if (vtxt) return cleanInlineText(`${shortSpecLabel(best.k)}: ${vtxt}`, 62);
        }
        // Any non-meta entry with useful text
        const anyNonMeta = Object.entries(d).find(([k, v]) => !isMetaSpecKey(k) && typeof v === "string" && v.length >= 4 && !/^(见|详见)/.test(v));
        if (anyNonMeta) return cleanInlineText(`${shortSpecLabel(anyNonMeta[0])}: ${formatHeadlineValue(anyNonMeta[1], anyNonMeta[0])}`, 62);
        const onlyVal = Object.values(d)[0];
        if (typeof onlyVal === "string" && onlyVal.length > 6) return cleanInlineText(onlyVal, 62);
      } else if (typeof d === "string" && d.trim()) {
        return cleanInlineText(d, 62);
      }
      // Resolution fallback (for spectroscopic surveys with no single photometric depth)
      const r = survey.resolution;
      if (r && typeof r === "object") {
        const bestR = pickHeadlineEntry(r, false);
        if (bestR) {
          const vt = formatHeadlineValue(bestR.v, bestR.k);
          if (vt) return cleanInlineText(`${shortSpecLabel(bestR.k)}: ${vt}`, 60);
        }
      } else if (typeof r === "string" && r.trim()) {
        return cleanInlineText(r, 60);
      }
      return "参数详情见项目页";
    }
'''
    t = t[:old_spec_start] + new_spec_block + t[old_spec_end:]

    # 3. surveyCard: show label for headline in card-spec so "深度" vs "分辨率" is unambiguous? Keep concise as is.

    # 4. Related surveys scoring (band & data-type & family driven, plus overlap area via regionType)
    t = replace_once(t, '''      const related = publishedSurveys
        .filter((item) => item.id !== survey.id)
        .map((item) => {
          const b1 = bandsOf(survey), b2 = bandsOf(item);
          const t1 = typesOf(survey), t2 = typesOf(item);
          const bJacc = b1.filter((x) => b2.includes(x)).length / Math.max(1, new Set([...b1, ...b2]).size);
          const tJacc = t1.filter((x) => t2.includes(x)).length / Math.max(1, new Set([...t1, ...t2]).size);
          const sameFam = survey.familyId && item.familyId && survey.familyId === item.familyId;
          const sameRegion = coverageGroup(item) === coverageGroup(survey);
          return { item, score: (sameFam ? 100 : 0) + (sameRegion ? 8 : 0) + bJacc * 5 + tJacc * 2 };
        })
        .sort((a, b) => b.score - a.score || compareSurveyNames(a.item, b.item))
        .slice(0, 4)
        .map((x) => x.item);''', '''      const relatedScored = publishedSurveys
        .filter((item) => item.id !== survey.id)
        .map((item) => {
          const b1 = bandsOf(survey), b2 = bandsOf(item);
          const t1 = typesOf(survey), t2 = typesOf(item);
          const bShared = b1.filter((x) => b2.includes(x)).length;
          const tShared = t1.filter((x) => t2.includes(x)).length;
          const bJacc = bShared / Math.max(1, new Set([...b1, ...b2]).size);
          const tJacc = tShared / Math.max(1, new Set([...t1, ...t2]).size);
          const sameFam = Boolean(survey.familyId && item.familyId && survey.familyId === item.familyId);
          const sameRegion = coverageGroup(item) === coverageGroup(survey);
          const primaryBandMatch = (bandsOf(survey)[0] && bandsOf(survey)[0] === bandsOf(item)[0]);
          const score = (sameFam ? 70 : 0) + bJacc * 32 + tJacc * 24 + (primaryBandMatch ? 8 : 0) + (sameRegion ? 5 : 0);
          const why = sameFam ? "同巡天家族" : (bShared && tShared ? "同波段 · 同类数据" : bShared ? `同为${bandLabel(item).split(" / ")[0]}` : tShared ? "数据类型相近" : "天区形态相近");
          return { item, score, why };
        })
        .sort((a, b) => b.score - a.score || compareSurveyNames(a.item, b.item))
        .slice(0, 5);''', "related scoring")

    t = replace_once(t, '''${related.length ? `<div class="panel" style="margin-top:18px"><p class="eyebrow">相近巡天（按天区/波段/家族匹配）</p><div class="stack" style="gap:10px;margin-top:10px">${related.map((item) => `<div><a class="text-link" href="#/survey/${esc(item.id)}">${esc(displayName(item))}</a><div class="micro" style="margin-top:2px;text-transform:none;letter-spacing:0">${esc(survey.familyId && item.familyId === survey.familyId ? "同巡天家族" : (bandLabel(item)))}</div></div>`).join("")}</div></div>` : ""}''', '''${relatedScored.length ? `<div class="panel" style="margin-top:18px"><p class="eyebrow">相近巡天（按家族、波段与数据类型匹配）</p><div class="stack" style="gap:10px;margin-top:10px">${relatedScored.map(({ item, why }) => `<div><a class="text-link" href="#/survey/${esc(item.id)}">${esc(displayName(item))}</a><div class="micro" style="margin-top:2px;text-transform:none;letter-spacing:0">${esc(why)} · ${esc(bandLabel(item))}</div></div>`).join("")}</div></div>` : ""}''', "related markup")

    # 5. Compare rows: compact spec + link to detail, and real copy-compare button
    t = replace_once(t, '''        ["极限深度 / 灵敏度", (survey) => renderSpecHtml(survey.depth, "depth", true)],
        ["空间/光谱分辨率", (survey) => renderSpecHtml(survey.resolution, "resolution", true)],''', '''        ["极限深度 / 灵敏度", (survey) => renderSpecHtml(survey.depth, "depth", true) + `<div><a class="matrix-more" href="#/survey/${esc(survey.id)}">完整深度参数 →</a></div>`],
        ["空间/光谱分辨率", (survey) => renderSpecHtml(survey.resolution, "resolution", true) + `<div><a class="matrix-more" href="#/survey/${esc(survey.id)}">完整分辨率参数 →</a></div>`],''', "compare spec rows")

    t = replace_once(t, '''<a class="btn btn-ghost btn-small" href="${compareHref()}">复制对比链接</a>''', '''<button class="btn btn-ghost btn-small" type="button" data-copy-compare>复制对比链接</button>''', "compare copy button")

    # 6. QUESTION_SETS: verify & expand (all ids checked against published surveys at runtime)
    t = replace_once(t, '''    const QUESTION_SETS = [
      { id: "milky-way", eyebrow: "Galactic archaeology", title: "银河系考古与三维结构", summary: "用天体测量建立距离，用光谱获得速度与丰度，再用红外目录补足尘埃遮蔽区。", ids: ["gaia", "lamost", "apogee", "galah", "rave", "twomass"] },
      { id: "morphology", eyebrow: "Galaxy morphology", title: "星系形态与大尺度结构", summary: "宽场图像负责选样本，红移巡天负责三维位置，弱透镜巡天补充质量分布。", ids: ["panstarrs1", "des", "legacy", "kids", "hsc_ssp", "sdss", "desi"] },
      { id: "quasars", eyebrow: "AGN & quasars", title: "类星体与活动星系", summary: "光学光谱测红移，红外测尘埃，射电与高能数据识别不同吸积和喷流状态。", ids: ["sdss", "panstarrs1", "wise_neowise", "first", "nvss", "fermi_lat", "swift_bat"] },
      { id: "star-formation", eyebrow: "Star formation & dust", title: "恒星形成与尘埃", summary: "红外和亚毫米看冷尘埃与遮蔽恒星形成，X 射线看年轻星与热气体。", ids: ["twomass", "wise_neowise", "herschel", "spitzer", "chandra", "erosita"] },
      { id: "clusters", eyebrow: "Clusters & hot gas", title: "星系团与热气体", summary: "X 射线找热气体，光学/NIR 做成员星系与弱透镜，SZ 数据补高质量团样本。", ids: ["erosita", "chandra", "xmm_newton", "des", "kids", "planck", "act"] },
      { id: "neutral-hydrogen", eyebrow: "Neutral hydrogen", title: "中性氢与星系气体", summary: "盲 HI 巡天建气体质量函数，射电连续谱看恒星形成与 AGN 的混合。", ids: ["alfalfa", "hipass", "wallaby", "mightee", "vlass", "first"] },
      { id: "transients", eyebrow: "Time-domain", title: "暂现源与变星", summary: "光学时域做发现与分类，红外跟踪尘埃演化，高能数据定位瞬变与余辉。", ids: ["ztf", "asas_sn", "ogle", "tess", "fermi_lat", "swift_bat", "maxi", "dreams"] },
      { id: "microlensing", eyebrow: "Microlensing & exoplanets", title: "微透镜与流浪行星", summary: "用高节奏宽场测光寻找恒星与行星的引力微透镜事件；DREAMS 提供分钟级核球深场，Roman GBTDS 为计划中的空间巡天。", ids: ["ogle", "moa", "dreams", "roman"] }
    ];''', '''    const QUESTION_SETS = [
      { id: "milky-way", eyebrow: "Galactic archaeology", title: "银河系考古与三维结构", summary: "用天体测量建立距离与自行，用光谱获得速度与丰度，再用红外目录补足尘埃遮蔽区与冷天体。", ids: ["gaia", "lamost", "apogee", "galah", "rave", "twomass", "catwise", "vhs_dr5"] },
      { id: "morphology", eyebrow: "Galaxy morphology", title: "星系形态与大尺度结构", summary: "宽场图像负责选样本，红移巡天负责三维位置，弱透镜巡天补充质量分布。", ids: ["panstarrs1", "des", "legacy", "kids", "hsc_ssp", "sdss", "desi", "euclid"] },
      { id: "quasars", eyebrow: "AGN & quasars", title: "类星体与活动星系", summary: "光学光谱测红移，红外测尘埃与选源，射电与高能数据识别不同吸积和喷流状态。", ids: ["sdss", "panstarrs1", "wise_neowise", "first", "nvss", "fermi_lat", "swift_bat", "vhs_dr5"] },
      { id: "star-formation", eyebrow: "Star formation & dust", title: "恒星形成与尘埃", summary: "红外和亚毫米看冷尘埃与遮蔽恒星形成，X 射线看年轻星与热气体，紫外追踪近期恒星形成。", ids: ["twomass", "wise_neowise", "herschel", "spitzer", "chandra", "erosita", "galex", "iphas"] },
      { id: "resolved-stellar-pop", eyebrow: "Resolved stellar populations", title: "近邻星系解析星族与星团", summary: "哈勃空间望远镜高分辨解析单颗恒星，紫外到近红外六波段重建近邻星系的空间分辨恒星形成历史。", ids: ["phat", "phast", "phatter"] },
      { id: "clusters", eyebrow: "Clusters & hot gas", title: "星系团与热气体", summary: "X 射线找热气体，光学/NIR 做成员星系与弱透镜，SZ 数据补高质量团样本。", ids: ["erosita", "chandra", "xmm_newton", "des", "kids", "planck", "act", "spt"] },
      { id: "neutral-hydrogen", eyebrow: "Neutral hydrogen", title: "中性氢与星系气体", summary: "盲 HI 巡天建气体质量函数，射电连续谱看恒星形成与 AGN 的混合。", ids: ["alfalfa", "hipass", "wallaby", "mightee_early_science", "hi4pi", "vlass", "first"] },
      { id: "transients", eyebrow: "Time-domain", title: "暂现源与变星", summary: "光学宽场与南天深参考底图做发现与分类，红外跟踪尘埃演化，高能数据定位瞬变与余辉。", ids: ["ztf", "asas_sn", "ks4", "atlas", "ogle", "tess", "fermi_lat", "swift_bat", "maxi", "dreams"] },
      { id: "microlensing", eyebrow: "Microlensing & exoplanets", title: "微透镜与流浪行星", summary: "用高节奏宽场测光寻找恒星与行星的引力微透镜事件；DREAMS 提供分钟级核球深场，Roman GBTDS 为计划中的空间巡天。", ids: ["ogle", "moa", "kmtnet", "dreams", "roman"] }
    ];''', "question sets")

    # Home question preview should filter to non-draft and slice 0..6 (shows 6 of 9, fine; make count only published non-draft)
    t = replace_once(t, '''${question.ids.filter((id) => surveyById.has(id)).length} 个推荐条目''', '''${question.ids.filter((id) => surveyById.has(id) && surveyById.get(id).publicationState !== "draft").length} 个推荐条目''', "home question count")

    # 7. renderAtlas + layerListMarkup + coordinateResultsMarkup + updateAtlasMap overhaul
    old_atlas_start = t.index("    function renderAtlas(params) {")
    old_atlas_end = t.index("    function factTable(survey, rows) {")
    new_atlas_block = r'''    function renderAtlas(params) {
      // URL-driven state on full route entry; in-page interactions use replaceState and update DOM directly
      atlasSelected = params.has("layers")
        ? new Set(params.get("layers").split(",").map((s) => s.trim()).filter((id) => surveyById.has(id) && surveyById.get(id).publicationState !== "draft"))
        : new Set();
      atlasBands = parseMultiParam(params, "band", new Set(Object.keys(BAND_META)));
      atlasMarker = null;
      if (params.get("l") !== null && params.get("b") !== null && params.get("l") !== undefined && params.get("b") !== undefined) {
        const lon = Number(params.get("l")), lat = Number(params.get("b"));
        if (Number.isFinite(lon) && Number.isFinite(lat)) atlasMarker = [((lon % 360) + 360) % 360, clamp(lat, -90, 90)];
      }
      const layerSurveys = atlasFilteredSurveys();
      return `<section class="page-head page-head-compact" data-od-id="atlas-head"><div class="container"><p class="eyebrow">Galactic coverage atlas</p><h1>覆盖图谱</h1><p class="lead">在统一银道 Mollweide 投影中叠加巡天覆盖，或输入坐标反查候选数据。波段按钮直接控制地图显示范围，右侧勾选可单独高亮（最多 24 层）；结果均标注几何精度与公开状态。</p></div></section>
      <section class="section-tight" style="padding-top:14px" data-od-id="atlas-tool"><div class="container atlas-layout">
        <div>
          <div class="map-console compare-map" data-od-id="atlas-map-panel">
            <div class="console-head"><span class="console-title">Coverage layers</span><span class="console-status"><span class="status-dot"></span><span id="atlas-layer-count">${atlasLayerStatusText()}</span></span></div>
            <div class="console-map" id="atlas-map">${renderMap({ surveys: layerSurveys, activeIds: atlasSelected, marker: atlasMarker, mapId: "atlas-map-svg", interactive: true, title: "巡天银道覆盖叠图" })}</div>
            <div class="console-readout" id="atlas-readout">${atlasReadoutText()}</div>
            <div class="console-layers">
              ${Object.entries(BAND_META).map(([key, meta]) => `<button class="layer-chip" type="button" data-atlas-band="${key}" aria-pressed="${atlasBands.includes(key)}"><span class="layer-dot" style="--dot-color:${meta.color}"></span>${meta.label}</button>`).join("")}
              <button class="layer-chip" type="button" data-atlas-select-visible title="把当前波段筛选范围内的巡天加入高亮图层（上限 24 个）">高亮当前波段结果</button>
              <button class="layer-chip" type="button" data-atlas-clear>清空筛选与图层</button>
            </div>
          </div>
          <div class="row" style="margin-top:12px"><button class="btn btn-secondary btn-small" type="button" data-download-atlas-svg>${icon("download")}下载当前 SVG</button><a class="btn btn-secondary btn-small" href="#/catalog">进入数据目录 ${icon("arrow")}</a></div>
        </div>
        <aside class="atlas-sidebar" aria-label="图谱查询与图层">
          <form class="panel" id="coordinate-form" data-od-id="coordinate-form">
            <h3>坐标反查</h3>
            <div class="coordinate-form">
              <label class="full"><span class="field-label">坐标系</span><select name="frame" data-frame-select><option value="galactic">银道坐标 l, b（度）</option><option value="equatorial">赤道坐标 RA, Dec（十进制度或 时:分:秒 / hms）</option></select></label>
              <label class="full"><span class="field-label">坐标</span><input name="coordinate" type="text" data-frame-input="galactic" placeholder="例如 166.4 -3.5（银道 l, b 度数）" value="${atlasMarker ? galacticInputForFrame(atlasMarker[0], atlasMarker[1], "galactic") : ""}" required /><span class="filter-note">支持十进制度（RA 用度）、冒号时分秒（05:35:17.3 -05:23:28）、hms/dms（05h35m17s -05d23m28s）或六段格式（05 35 17.3 -05 23 28）。</span></label>
              <button class="btn btn-primary full" type="submit">查询覆盖巡天</button>
            </div>
            <div id="coordinate-results" class="coordinate-result" aria-live="polite" style="margin-top:14px">${atlasMarker ? coordinateResultsMarkup(atlasMarker[0], atlasMarker[1]) : `<p class="small muted">输入坐标后，这里会列出覆盖该位置的已发布巡天（含几何精度与状态标签）；也可以直接在地图上点击取点。</p>`}</div>
          </form>
          <div class="panel" data-od-id="layer-panel">
            <h3>选择图层</h3>
            <label class="search-field" style="margin-bottom:10px"><span class="micro" style="position:absolute;left:-9999px">搜索图层</span>${icon("search")}<input type="search" data-layer-search placeholder="搜索巡天图层" style="padding-left:38px;min-height:40px" /></label>
            <div class="layer-list" id="layer-list">${layerListMarkup(layerSurveys)}</div>
          </div>
        </aside>
      </div></section>`;
    }
    function atlasFilteredSurveys() {
      return publishedSurveys.filter((survey) => !atlasBands.length || bandsOf(survey).some((band) => atlasBands.includes(band)));
    }
    function atlasLayerStatusText() {
      return atlasSelected.size ? `高亮 ${atlasSelected.size} / 波段内 ${atlasFilteredSurveys().length}` : `显示 ${atlasFilteredSurveys().length} 层（全部 ${publishedSurveys.length}）`;
    }
    function atlasReadoutText() {
      if (!atlasMarker) return "点击地图设置查询坐标，或在右侧输入 RA/Dec 与银道坐标。";
      const [ra, dec] = galToEquat(atlasMarker[0], atlasMarker[1]);
      return `l = ${atlasMarker[0].toFixed(3)}°, b = ${atlasMarker[1].toFixed(3)}°  |  RA = ${ra.toFixed(4)}°, Dec = ${dec >= 0 ? "+" : ""}${dec.toFixed(4)}°`;
    }
    function refreshLayerList() {
      const layerList = document.getElementById("layer-list");
      if (!layerList) return;
      const q = (document.querySelector("[data-layer-search]")?.value || "").trim().toLowerCase();
      const list = atlasFilteredSurveys().filter((survey) => !q || `${displayName(survey)} ${survey.nameZh} ${survey.name} ${survey.id}`.toLowerCase().includes(q));
      layerList.innerHTML = layerListMarkup(list);
    }
    function layerListMarkup(list) {
      if (!list.length) return `<p class="small muted">当前波段/搜索条件下没有匹配图层。</p>`;
      return list.map((survey) => `<div class="layer-item" data-layer-item="${esc(survey.id)}"><label><input type="checkbox" data-layer-id="${esc(survey.id)}" ${atlasSelected.has(survey.id) ? "checked" : ""} /><span class="layer-dot" style="--dot-color:${bandColor(survey)}"></span><span>${esc(displayName(survey))}</span></label><small>${esc(survey.statusGroup === "planned" ? "计划中" : methodLabel(survey))}</small></div>`).join("");
    }
    function coordinateResultsMarkup(lon, lat) {
      const precisionRank = {
        "official-moc": 0, "official-footprint": 1, "official-boundary": 2,
        "archive-geometry": 3, "catalog-derived": 4, "official-image": 5,
        "nominal-allsky": 6, "planned-footprint": 7,
      };
      const results = publishedSurveys
        .filter((survey) => footprintContains(survey, lon, lat))
        .sort((a, b) => {
          // Released data first; planned footprints (Roman GBTDS etc.) listed after currently available data
          const pa = a.statusGroup === "planned" || a.mapPrecision === "planned-footprint" ? 1 : 0;
          const pb = b.statusGroup === "planned" || b.mapPrecision === "planned-footprint" ? 1 : 0;
          if (pa !== pb) return pa - pb;
          const ra = precisionRank[a.mapPrecision] ?? 8;
          const rb = precisionRank[b.mapPrecision] ?? 8;
          return ra - rb || compareSurveyNames(a, b);
        });
      const [ra, dec] = galToEquat(lon, lat);
      const header = `<p class="micro" style="margin:4px 0;text-transform:none;letter-spacing:0">${results.length} 个覆盖候选 · l=${lon.toFixed(3)}°, b=${lat.toFixed(3)}° · RA=${ra.toFixed(4)}°, Dec=${dec.toFixed(4)}°</p>`;
      if (!results.length) return `${header}<p class="small muted">当前已发布几何中没有巡天覆盖该坐标（小视场需精确命中）。可点击附近位置重试，或到数据目录按天区类型浏览。</p>`;
      return `${header}${results.map((survey) => `<a href="#/survey/${esc(survey.id)}"><span>${esc(displayName(survey))}${survey.statusGroup === "planned" ? ` <span style="color:var(--accent-ink);font-size:11px">（计划中）</span>` : ""}<br><span class="micro" style="text-transform:none">${esc(typesOf(survey).map((type) => TYPE_META[type] || type).join(" / "))}</span></span><span class="method-badge">${esc(methodLabel(survey))}</span></a>`).join("")}`;
    }
    function updateAtlasUrl() {
      const params = new URLSearchParams();
      if (atlasSelected.size) params.set("layers", [...atlasSelected].join(","));
      if (atlasBands.length) params.set("band", atlasBands.join(","));
      if (atlasMarker) { params.set("l", atlasMarker[0].toFixed(3)); params.set("b", atlasMarker[1].toFixed(3)); }
      history.replaceState(null, "", `#/atlas${params.toString() ? `?${params}` : ""}`);
    }
    function updateAtlasMap() {
      const target = document.getElementById("atlas-map");
      if (target) target.innerHTML = renderMap({ surveys: atlasFilteredSurveys(), activeIds: atlasSelected, marker: atlasMarker, mapId: "atlas-map-svg", interactive: true, title: "巡天银道覆盖叠图" });
      const count = document.getElementById("atlas-layer-count");
      if (count) count.textContent = atlasLayerStatusText();
      const readout = document.getElementById("atlas-readout");
      if (readout) readout.textContent = atlasReadoutText();
      document.querySelectorAll("[data-atlas-band]").forEach((button) => button.setAttribute("aria-pressed", String(atlasBands.includes(button.dataset.atlasBand))));
      refreshLayerList();
      updateAtlasUrl();
    }

'''
    t = t[:old_atlas_start] + new_atlas_block + t[old_atlas_end:]

    # 8. renderAbout draft queue readable list
    t = replace_once(t, '''          <div class="about-item"><h3>待补与核验队列</h3><p>${draftSurveys.length ? draftSurveys.map((survey) => `${esc(displayName(survey))}：${esc(String(survey.draftReason || survey.status || "资料核验中").replace(/[。；]+$/, ""))}`).join("；") : "当前没有待发布条目。"}</p></div>''', '''          <div class="about-item"><h3>待补与核验队列（${draftSurveys.length} 项草稿，未进入正式目录）</h3>
            ${draftSurveys.length ? `<div class="draft-queue" style="margin-top:10px;max-height:420px;overflow:auto;border:1px solid var(--line);border-radius:10px;background:var(--surface)">${draftSurveys.map((survey) => `<div style="padding:9px 12px;border-bottom:1px solid var(--line);font-size:12.5px;line-height:1.5"><strong style="font-family:var(--font-mono)">${esc(displayName(survey))}</strong> <span class="status-tag" style="margin-inline:6px">${esc(STATUS_META[survey.statusGroup] || "待核")}</span><span class="muted">${esc(String(survey.draftReason || survey.status || "资料核验中").replace(/[。；]+$/, ""))}</span></div>`).join("")}</div>` : `<p class="small muted">当前没有待发布条目。</p>`}
          </div>''', "about draft queue")

    # 9. Coordinate input parsing: hms/dms, colon, 6-segment formats
    old_coord_start = t.index("    function switchCoordinateFrame(sel) {")
    old_coord_end = t.index("    async function copyText(text) {")
    new_coord_block = r'''    function switchCoordinateFrame(sel) {
      const form = sel.form || document.getElementById("coordinate-form");
      if (!form) return;
      const input = form.elements.coordinate;
      const oldFrame = input.dataset.frameInput || "galactic";
      const newFrame = sel.value;
      const parsed = parseCoordinatesInput(input.value, oldFrame);
      input.dataset.frameInput = newFrame;
      input.value = parsed ? galacticInputForFrame(parsed[0], parsed[1], newFrame) : "";
      input.placeholder = newFrame === "equatorial" ? "例如 05:35:17 -05:23:28、05h35m17s -05d23m28s 或 83.82 -5.39（RA Dec）" : "例如 166.4 -3.5（银道 l, b 度数）";
    }
'''
    t = t[:old_coord_start] + new_coord_block + t[old_coord_end:]

    old_parse_start = t.index("    function parseCoordinateValue(value, isRA) {")
    old_parse_end = t.index("    document.addEventListener(\"click\", async (event) => {")
    new_parse_block = r'''    function parseCoordinateValue(value, isRA) {
      let text = String(value || "").trim();
      if (/^[-+]?\d+(?:\.\d+)?$/.test(text)) return Number(text);
      // Normalize letter/degree-mark sexagesimal forms: 05h35m17.3s, -05d23m28s, 05°35′17″
      const hasUnitLetters = /[hHdD°′″mMsS'"]/.test(text);
      if (hasUnitLetters) {
        text = text
          .replace(/[hHdD°]/g, ":")
          .replace(/[mM′']/g, ":")
          .replace(/[sS″"]/g, "")
          .replace(/\s+/g, ":");
      }
      const parts = text.split(/[\s:]+/).filter(Boolean).map(Number);
      if (parts.length < 2 || parts.length > 3 || parts.some((part) => !Number.isFinite(part))) return NaN;
      if (parts[1] < 0 || (parts.length === 3 && parts[2] < 0)) return NaN;
      const sign = text.trim().startsWith("-") ? -1 : 1;
      const absolute = parts.map(Math.abs);
      let result = absolute[0] + absolute[1] / 60 + (absolute[2] || 0) / 3600;
      if (isRA) result *= 15;
      return sign * result;
    }
    function parseCoordinatesInput(raw, frame) {
      const text = String(raw || "").trim();
      if (!text) return null;
      const isEq = frame === "equatorial";
      // Comma-separated pair always wins: "RA, Dec" or "l, b"
      if (text.includes(",")) {
        const segs = text.split(",").map((s) => s.trim()).filter(Boolean);
        if (segs.length === 2) {
          const x = parseCoordinateValue(segs[0], isEq);
          const y = parseCoordinateValue(segs[1], false);
          return finalizeParsedPair(x, y, isEq);
        }
        return null;
      }
      const parts = text.split(/[\s,]+/).filter(Boolean);
      if (parts.length === 2) {
        return finalizeParsedPair(parseCoordinateValue(parts[0], isEq), parseCoordinateValue(parts[1], false), isEq);
      }
      // Six-token or four-token sexagesimal without separators: "05 35 17.3 -05 23 28" or "05 35 -05 23"
      if (isEq && (parts.length === 6 || parts.length === 4)) {
        const half = parts.length / 2;
        const raTokens = parts.slice(0, half);
        const decTokens = parts.slice(half);
        const x = parseCoordinateValue(raTokens.join(":"), true);
        const decStr = (decTokens[0].startsWith("-") || decTokens[0].startsWith("+") ? "" : "+") + decTokens.join(":");
        const y = parseCoordinateValue(decStr, false);
        return finalizeParsedPair(x, y, true);
      }
      return null;
    }
    function finalizeParsedPair(x, y, isEq) {
      if (!Number.isFinite(x) || !Number.isFinite(y)) return null;
      if (isEq) {
        // Sexagesimal RA from parseCoordinateValue with isRA=true is already multiplied by 15;
        // Decimal RA entered in degrees stays degrees (standard astronomer convention: bare decimals are degrees).
        if (x < 0 || x > 360 || y < -90 || y > 90) return null;
        return equatToGalactic(x, y);
      }
      if (y < -90 || y > 90) return null;
      return [((x % 360) + 360) % 360, y];
    }
    function submitCoordinate(form) {
      const data = new FormData(form);
      const frame = String(data.get("frame") || "galactic");
      const raw = String(data.get("coordinate") || "").trim();
      const result = parseCoordinatesInput(raw, frame);
      if (!result) {
        toastMessage("坐标格式或范围不正确：支持十进制度、hh:mm:ss、xxhxxmxxs 或六段时分秒格式");
        return;
      }
      const [lon, lat] = result;
      const inputEl = form.elements.coordinate;
      if (inputEl) inputEl.dataset.frameInput = frame;
      atlasMarker = [lon, lat];
      updateAtlasMap();
      const results = document.getElementById("coordinate-results");
      if (results) results.innerHTML = coordinateResultsMarkup(lon, lat);
    }

'''
    t = t[:old_parse_start] + new_parse_block + t[old_parse_end:]

    # 10. Click handlers: atlas bands update map, select-visible, copy-compare, layer-search uses refreshLayerList, remove detail-depth-link special anchor (use default hash navigation)
    t = replace_once(t, '''      if (target.matches("[data-atlas-band]")) {
        const band = target.dataset.atlasBand;
        atlasBands = atlasBands.includes(band) ? atlasBands.filter((item) => item !== band) : [...atlasBands, band];
        document.querySelectorAll("[data-atlas-band]").forEach((button) => button.setAttribute("aria-pressed", String(atlasBands.includes(button.dataset.atlasBand))));
        const list = publishedSurveys.filter((survey) => !atlasBands.length || bandsOf(survey).some((item) => atlasBands.includes(item)));
        const layerList = document.getElementById("layer-list");
        if (layerList) layerList.innerHTML = layerListMarkup(list);
        return;
      }
      if (target.matches("[data-atlas-clear]")) {
        atlasSelected.clear(); atlasBands = []; updateAtlasMap();
        document.querySelectorAll("[data-atlas-band]").forEach((button) => button.setAttribute("aria-pressed", "false"));
        const list = document.getElementById("layer-list"); if (list) list.innerHTML = layerListMarkup(publishedSurveys);
        return;
      }''', '''      if (target.matches("[data-atlas-band]")) {
        const band = target.dataset.atlasBand;
        atlasBands = atlasBands.includes(band) ? atlasBands.filter((item) => item !== band) : [...atlasBands, band];
        updateAtlasMap();
        return;
      }
      if (target.matches("[data-atlas-select-visible]")) {
        const visible = atlasFilteredSurveys();
        const room = Math.max(0, 24 - atlasSelected.size);
        for (const s of visible) {
          if (atlasSelected.size >= 24) break;
          atlasSelected.add(s.id);
        }
        updateAtlasMap();
        toastMessage(atlasSelected.size >= 24 && visible.length > room ? `已加入图层（上限 24 个，部分未加入；也可直接按波段显示全部 ${visible.length} 个图层）` : `已高亮当前图层（共 ${atlasSelected.size} 个）`);
        return;
      }
      if (target.matches("[data-atlas-clear]")) {
        atlasSelected.clear(); atlasBands = []; updateAtlasMap();
        const search = document.querySelector("[data-layer-search]");
        if (search) search.value = "";
        refreshLayerList();
        return;
      }
      if (target.matches("[data-copy-compare]")) {
        const url = new URL(compareHref(), location.href).href;
        await copyText(url);
        return;
      }''', "atlas & compare handlers")

    # Map click: don't overwrite user's manually typed text unexpectedly? Map click sets coordinate matching current frame (already correct) — keep, plus update URL handled by updateAtlasMap.
    t = replace_once(t, '''      if (target.matches("[data-layer-search]")) {
        const query = target.value.trim().toLowerCase();
        const list = publishedSurveys.filter((survey) => (!atlasBands.length || bandsOf(survey).some((band) => atlasBands.includes(band))) && `${displayName(survey)} ${survey.nameZh} ${survey.name} ${survey.id}`.toLowerCase().includes(query));
        const layerList = document.getElementById("layer-list");
        if (layerList) layerList.innerHTML = layerListMarkup(list);
      }''', '''      if (target.matches("[data-layer-search]")) refreshLayerList();''', "layer search handler")

    # Fix detail depth link anchor with '#' inside hash route (single hash route cannot contain second '#')
    t = t.replace('href="#/survey/${esc(survey.id)}"', 'href="#/survey/${esc(survey.id)}"')

    # Compare table sticky first column font size polish + compact kv font polish (CSS)
    t = replace_once(t, '''    .spec-kv-list { display: flex; flex-direction: column; gap: 4px; }''', '''    .spec-kv-list { display: flex; flex-direction: column; gap: 4px; }
    .compare-table .spec-text { font-size: 12px; line-height: 1.45; }''', "compare css")

    P.write_text(t, encoding="utf-8")
    print("Applied all template v3 patches successfully. Length:", len(t))


if __name__ == "__main__":
    main()
