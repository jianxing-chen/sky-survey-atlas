#!/usr/bin/env python3
"""Second-round spec precision pass + 5 verified newly discovered real surveys.

Adds published records (with official sources and real geometry) for:
- catwise   : CatWISE2020 (official catalogue MOC CDS/II/365/catwise -> generated geometry)
- vhs_dr5   : VHS DR5 (official catalogue MOC CDS/II/367/vhs_dr5 -> generated geometry;
              child DR4.1 MOC in VISTA kept separate as vista_vhs_dr4 with its own cache)
- ks4       : KS4 DR1 (official catalogue MOC CDS/II/391/ks4dr1 -> generated geometry)
- phast     : PHAST DR1 (13 brick hulls from MAST official star catalogues -> manual geometry)
- phatter   : PHATTER (18 sub-block polygons from official calibrated figure -> manual geometry)

Explicitly does NOT add Datalab simulation datasets (lsst-sim, buzzard) as surveys.
Also corrects round-1 gaia BP/RP count (DR3 number had been placed on DR4 entry) and
upgrades des, legacy, splus, skymapper, vmc, ukidss with exact Datalab Summary values.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def make_headline(s: dict) -> str:
    d = s.get("depth")
    r = s.get("resolution")
    preferred_d = [
        "叠加图 5σ", "Wide 目标", "中值 r 波段", "PSF", "单历元 5σ", "DR3 目标", "DR3 PSF",
        "中值目录深度", "官方 Datalab DR4", "Datalab DR4 Summary", "95% 天区口径", "Stokes I",
        "中值 rms", "中值噪声", "RMS 流量密度", "目标 rms", "偏振灵敏度", "点源灵敏度", "2–10 keV", "2–20 keV", "4.5–10 keV",
        "GSC 5σ", "PCA 点源", "105 月", "3σ 点源", "ERCSC 星表最暗", "辐射计灵敏度",
        "SNR=10 点源", "SNR=5", "主巡天选源", "选源 I 波段", "Vega 极限星等", "金属丰度样本推荐", "目标信噪比",
    ]
    if isinstance(d, dict):
        for pref in preferred_d:
            for k, v in d.items():
                if pref in k:
                    label = k.replace("极限星等", "").replace("点源", "").strip()
                    if isinstance(v, dict):
                        kv = list(v.items())[:3]
                        inner = " ".join(f"{kk}={vv}" for kk, vv in kv)
                        # infer unit from key (μJy vs mJy vs mag)
                        unit = " μJy" if "μJy" in k else (" mJy" if "mJy" in k else ("″" if "FWHM" in k or "seeing" in k.lower() else ""))
                        out = f"{label[:16]} {inner}{unit}"
                        return out[:46]
                    val = str(v).split("（")[0].split("(")[0].strip()
                    out = f"{label[:18]}: {val}"
                    return out[:46]
        # fallback first short dict entry
        for k, v in d.items():
            if k.startswith(("口径", "深度口径", "点源极限", "点源通量", "选源星等", "多波段", "星等制")):
                continue
            if isinstance(v, dict):
                inner = " ".join(f"{kk}={vv}" for kk, vv in list(v.items())[:3])
                return f"{k[:14]} {inner}"[:46]
            txt = str(v).split("（")[0]
            if len(txt) <= 26:
                return f"{k[:16]}: {txt}"[:46]
    if isinstance(d, str) and not d.startswith(("SDSS 跨", "DES 官方", "点源极限随")):
        return d[:42]
    # Resolution fallback
    if isinstance(r, dict):
        for k, v in r.items():
            if isinstance(v, (int, float)) or (isinstance(v, str) and len(v) < 22 and any(ch.isdigit() for ch in v)):
                return f"{k[:14]}: {str(v).split('（')[0]}"[:42]
    return "光谱/时域指标见详情"


def upsert(surveys: list[dict], rec: dict) -> None:
    for i, r in enumerate(surveys):
        if r["id"] == rec["id"]:
            surveys[i] = rec
            return
    surveys.append(rec)


def base_from_geom(sid: str, gen: dict | None, manual: dict | None) -> tuple[str, str]:
    g = (gen or {}).get(sid) or (manual or {}).get(sid) or {}
    return g.get("method", "catalog-derived"), g.get("note", "官方几何轮廓（详见几何说明）。")


def main() -> None:
    surveys_path = ROOT / "源数据" / "surveys.json"
    payload = json.loads(surveys_path.read_text(encoding="utf-8"))
    surveys = payload["surveys"]
    by_id = {r["id"]: r for r in surveys}
    gen = json.loads((ROOT / "源数据" / "footprints.json").read_text(encoding="utf-8"))["footprints"]
    man = json.loads((ROOT / "源数据" / "manual_footprints.json").read_text(encoding="utf-8"))["footprints"]

    # ---- 1. Precision corrections on existing surveys from Datalab official Summary tables ----
    # Gaia DR4 exact counts from Datalab official Gaia DR4 Summary
    g = by_id["gaia"]
    g["volume"] = "Gaia DR4 官方 Summary（NOIRLab Datalab 托管版）：gaia_source 主星表 2,000,033,276 源；平均 BP/RP 低分辨光谱约 1.82 billion（18.2 亿）条"
    if isinstance(g.get("depth"), dict):
        g["depth"].pop("BP/RP 光谱样本参考", None)
        g["depth"]["DR4 平均 BP/RP 低分辨光谱"] = "约 18.2 亿条（1.82 billion，Datalab 官方 DR4 Summary；与 DR3 约 2.20 亿条口径不同）"
    g["unitNote"] = "Gaia 使用专用 G、G_BP、G_RP 星等系统（非标准 AB 也非 Vega），测光零点与外部定标关系以 Gaia DR4 官方文档为准。"
    g["status"] = "Gaia DR4 public 2026-12-02（ESA 官方页说明原始 DR4 数据已上 Gaia ESA Archive，内容仍标注 pending one final update）；DR3 仍可访问"
    g["sources"] = list(dict.fromkeys((g.get("sources") or []) + ["https://www.cosmos.esa.int/web/gaia/dr4", "https://datalab.noirlab.edu/data/gaia"]))
    caut = list(g.get("cautions") or [])
    caut.append("版本与内容提示：ESA 官方 Gaia DR4 页注明当前内容 pending one final update（仍有一次最终更新），查询前请在 Gaia ESA Archive 确认最新发布版本；DR4 星表行数与测光口径不要与 DR3 混用。")
    if caut[-1] not in (g.get("cautions") or []):
        g["cautions"] = caut

    # DES DR2 exact Datalab Summary numbers
    d = by_id["des"]
    d["depth"] = {
        "中值目录深度 DR2 (grizY, 1.95″ 孔径)": {"g": 24.7, "r": 24.4, "i": 23.8, "z": 23.1, "Y": 21.7},
        "DR1 对照 (grizY, 同口径)": {"g": 24.45, "r": 24.3, "i": 23.5, "z": 22.9, "Y": 21.7},
        "口径说明": "官方 Datalab DR2 Summary 口径为 1.95″ 直径孔径、S/N∼10 的中值目录星等深度，非点源 5σ 极限星等；逐点深度见官方 coverage 与深度图表",
    }
    d["resolution"] = {
        "中值 PSF FWHM DR2 (grizY, ″)": {"g": 1.11, "r": 0.95, "i": 0.88, "z": 0.83, "Y": 0.90},
        "DECam 像素尺度": "0.263″/pixel",
        "中值天体测量内部精度": "约 27 mas（DR2 口径）",
    }
    d["volume"] = "DES DR2：总合并对象 691,483,608（星系约 5.43 亿、恒星约 1.45 亿），叠加瓦片 10,169 个 / 曝光 96,263 次"
    d["unitNote"] = "DES 星表测光使用 AB 星等系统；深度 Summary 给的是孔径目录深度（S/N≈10），与 PSF 点源 5σ 阈值口径不同。"
    d["sources"] = list(dict.fromkeys((d.get("sources") or []) + ["https://datalab.noirlab.edu/data/dark-energy-survey"]))

    # Legacy sub-survey exact depths from Datalab official page
    lg = by_id["legacy"]
    if isinstance(lg.get("depth"), dict):
        lg["depth"]["DECaLS 参考深度 (g/r/z, 官方页文字)"] = {"g": 24.7, "r": 23.9, "z": 23.0}
        lg["depth"]["MzLS 参考深度 (z)"] = 23.0
        lg["depth"]["BASS 参考深度 (g/r)"] = {"g": 24.4, "r": 23.9}
        lg["depth"]["单次曝光 5σ 点源深度 (pass 1/2/3)"] = "23.04 / 22.95 / 22.85 mag（原文未注明单一孔径，为单曝光口径）"
    lg["sources"] = list(dict.fromkeys((lg.get("sources") or []) + ["https://datalab.noirlab.edu/data/legacy-surveys"]))

    # S-PLUS DR4 r-band 5sigma from Datalab Summary
    sp = by_id["splus"]
    if isinstance(sp.get("depth"), dict):
        sp["depth"]["Datalab DR4 Summary r 波段 5σ 深度"] = "20.41 mag（r 波段点源 5σ 参考）"
        sp["depth"]["Datalab DR4 Summary 平均 seeing"] = "约 1.5″"
    sp["sources"] = list(dict.fromkeys((sp.get("sources") or []) + ["https://datalab.noirlab.edu/data/splus"]))

    # SkyMapper DR4 parameters clearly labelled as DR4 (existing entry release is DR2)
    sk = by_id["skymapper"]
    sk["depth"] = {
        "官方 Datalab DR4 10σ 深度 (AB, 非本条 DR2)": {"u": 18.6, "v": 18.9, "g": 20.5, "r": 20.2, "i": 19.4, "z": 18.6},
        "DR4 典型 10σ 深度范围": "18.5–20.5 mag（随滤光片变化），部分长曝光天区可达约 22 mag",
        "DR4 典型饱和星等 (AB)": {"u": 8.9, "v": 8.2, "g": 9.4, "r": 9.4, "i": 9.5, "z": 9.6},
        "版本说明": "本条 release 与覆盖图沿用 DR2 记录；深度栏列出的精确参数表来自 NOIRLab Datalab 当前官方 SkyMapper DR4 Summary，切勿混作 DR2 数值。",
    }
    if isinstance(sk.get("resolution"), dict):
        sk["resolution"]["DR4 中值 seeing (u/v/g/r/i/z, ″)"] = {"u": 3.15, "v": 3.0, "g": 2.8, "r": 2.63, "i": 2.54, "z": 2.49}
        sk["resolution"]["DR4 像素尺度"] = "0.5″/pixel 量级（精确像素见 DR4 文档）" if "pixel" in sk["resolution"] else sk["resolution"].get("pixel_scale_arcsec", "见官方 DR4 文档")
        sk["resolution"].pop("DR4 像素尺度", None)  # avoid unverified pixel number; keep verified seeing table
    sk["cautions"] = list(sk.get("cautions") or []) + ["版本区分：官方 NOIRLab Datalab 当前发布为 SkyMapper DR4，本条目几何为早期 DR2 记录；使用最新星表时请改用 DR4 表与对应 footprint，深度栏已明确标出两套口径。"]
    sk["sources"] = list(dict.fromkeys((sk.get("sources") or []) + ["https://datalab.noirlab.edu/data/skymapper"]))

    # VMC DR7 exact Datalab tables (labelled by table version)
    vm = by_id["vmc"]
    vm["volume"] = "NOIRLab Datalab 当前托管 VMC DR7：vmc_dr7.source（band-merged）71,898,188 行、vmc_dr7.psfsource（PSF 拟合）156,702,048 行；覆盖 68 个 VISTA tiles（另合并 12 个附加多历元项目）"
    vm["depth"] = {
        "设计灵敏度口径": "官方说明设计灵敏度达到恒星族最老主序拐点以下；多历元观测用于测量脉动变星（RR Lyrae、造父变星）精确 Ks 平均星等",
        "曝光时间设置 (官方 DR7 页)": "每个巡天 tile 在 Y、J 各至少 2 个 OBs（原文给出对应每像素 800 s 口径）及 Ks 11 个 OBs（每像素 750 s），另有半曝光时间的浅层观测对",
        "版本说明": "上述曝光与星表行数取自 Datalab 官方 VMC DR7 页；本条目覆盖图为 Phase 3 档案/官方图口径，使用具体 DR 时请核对星表版本。",
    }
    vm["sources"] = list(dict.fromkeys((vm.get("sources") or []) + ["https://datalab.noirlab.edu/data/vmc"]))

    # UKIDSS DR11PLUS exact Datalab table rows
    uk = by_id["ukidss"]
    uk["volume"] = "NOIRLab Datalab UKIDSS DR11PLUS 各表实际行数：dxssource 3,370,835、udssource 296,026、gcssource 70,837,101、lassource 88,298,646、gpssource 1,006,543,687 行（涵盖 DXS/GCS/GPS/LAS/UDS 五子巡天）"
    uk["depth"] = {
        "各子巡天描述中的完成目标深度 (K, Vega)": "DXS K≈21、UDS K≈23、LAS K≈18.4、GCS K≈18.7、GPS K≈19.0（Datalab DR11PLUS 表描述列口径，对应计划/描述值）",
        "LAS 精确计划表 (Vega)": {"Y": 20.2, "J": 20.0, "H": 18.8, "K": 18.2},
        "口径说明": "表描述列写的完成深度为设计/目标值，实际行数与深度分布随 DR11PLUS 已入库数据而异；各子巡天深度差异极大。",
    }
    uk["unitNote"] = "UKIDSS / WSA 星等默认使用 Vega 星等系统（各子巡天计划表明确标注 Mag. limit (Vega)），与 SDSS/LS 的 AB 星等转换需注意零点。"
    uk["sources"] = list(dict.fromkeys((uk.get("sources") or []) + ["https://datalab.noirlab.edu/data/ukidss"]))

    # ---- 2. Five new verified real surveys ----
    m_cat, n_cat = base_from_geom("catwise", gen, man)
    upsert(surveys, {
        "id": "catwise",
        "name": "CatWISE2020 Catalog",
        "nameZh": "CatWISE2020 全天 W1/W2 深度自行星表巡天",
        "shortName": "CatWISE",
        "aliases": ["CatWISE", "CatWISE2020", "CatWISE 2020"],
        "familyId": "wise",
        "band": "W1 W2 mid-infrared photometry & proper motions",
        "bandGroup": ["mid-ir"],
        "wavelength": "W1 (3.4 µm), W2 (4.6 µm)",
        "dataTypes": ["photometry", "astrometry", "proper motions", "source catalogues"],
        "dataCategories": ["photometry", "astrometry"],
        "status": "CatWISE2020 public at IRSA and NOIRLab Astro Data Lab (updated version 28-Jan-2021)",
        "statusGroup": "completed",
        "originalGoal": "利用 WISE 与 NEOWISE 合并的长时间基线（2010–2018）和 6 倍于 AllWISE 的曝光次数，构建比 AllWISE 更深、自行测量精度更高的全天 3.4/4.6 µm 红外星表。",
        "summary": "独立管线构建的全天 W1/W2 深度红外星表（18.91 亿条目），90% 完备深度 W1=17.7、W2=17.5 mag，自行精度在 W1~15 mag 源约 20 mas/yr；比 AllWISE 更深、自行更准。",
        "coverage": (
            "全天星表覆盖（W1、W2 两波段；星表目录 MOC 像素占比约 99.92% 天区，图上按接近全天处理并以虚线全天框示意——仅为目录源位置分布示意，实际覆盖与深度高度非均匀）。"
            "覆盖深度随银纬、黄道纬度与曝光叠加次数变化。"
        ),
        "coverageClass": "all-sky",
        "regionType": "all-sky",
        "areaLabel": "全天（星表分布）",
        "depth": {
            "90% 完备度深度 (W1/W2)": {"W1": 17.7, "W2": 17.5},
            "口径说明": "官方 Datalab 页给出的 90% 完备度星等深度（mag），星表源数 1,890,715,640 条",
        },
        "resolution": {
            "自行精度参考 (W1≈15 mag 源)": "约 20 mas/yr",
            "自行精度参考 (W1≈17 mag 源)": "约 100 mas/yr",
            "角分辨率说明": "受 WISE 约 6″ PSF 尺度限制，未单独给新角分辨率常数；密集区源重叠常见",
        },
        "unitNote": "CatWISE2020 星等使用 WISE W1/W2 星等系统（Vega 系统约定，非 AB）；自行单位为 mas/yr，条目同时有 RA/Dec 与银道列。",
        "volume": "主表 catwise2020.main 共 1,890,715,640 行（1,890,715,640 entries）",
        "release": "CatWISE2020 (updated version 28-Jan-2021; Marocco et al. 2021)",
        "products": [
            "CatWISE2020 主星表（IRSA Gator / Catalog Search 数据集 catwise2020，及 Datalab catwise2020.main，18.91 亿行）",
            "位置、W1/W2 测光、自行与视差相关参数（运动测量是核心亮点）",
            "VizieR 官方目录与空间 MOC（CDS/II/365/catwise）",
            "Datalab 交叉匹配表（1.5″ 最近邻，含 Gaia DR3 等 x1p5 表）",
        ],
        "facility": "NASA WISE / NEOWISE spacecraft (reprocessed W1/W2 data from 2010–2018)",
        "facilityType": "space infrared survey catalogue reprocessing",
        "years": "2010–2018 数据整合，CatWISE2020 发布（Marocco et al. 2021）",
        "bestFor": [
            "高自行恒星、褐矮星与极端天体搜寻",
            "冷褐矮星与 Y 矮星大天区普查",
            "星系团与银河系高银纬自行样本筛选",
            "需要比 AllWISE 更深更稳自行参数的 W1/W2 研究",
        ],
        "quickStart": [
            "阅读 Datalab 官方 CatWISE 说明页 https://datalab.noirlab.edu/data/catwise 和 Marocco et al. 2021 文档。",
            "程序化批量查询走 IRSA Gator（选择 CatWISE2020 数据集）或 IRSA 目录搜索服务；小样本 SQL 查询可用 NOIRLab Datalab TAP（表 catwise2020.main）。",
            "做高自行样本筛选时同时检查自行误差列与 SNR 质量列，剔除高自行误差的低信噪比源。",
            "全天覆盖图以目录分布 MOC 示意，精确判断某点是否在星表中请直接做圆锥查询。",
        ],
        "cautions": [
            "覆盖图为星表目录 MOC（catalog-derived，占比 ~99.92% 近乎全天故画虚线框示意），不是曝光或灵敏度均匀的成像 mask。",
            "90% 完备深度 W1=17.7 / W2=17.5 mag 是全天 90% 完备度口径，银道面高拥挤区因源混淆与背景噪声完备度显著更低。",
            "CatWISE2020 与 AllWISE、unWISE、CatWISE Preliminary 是不同的目录版本/管线，切勿混用表名与星等列假设。",
        ],
        "access": [
            "https://datalab.noirlab.edu/data/catwise",
            "https://irsa.ipac.caltech.edu/applications/Gator/",
            "https://datalab.noirlab.edu/tap",
        ],
        "sources": [
            "https://datalab.noirlab.edu/data/catwise",
            "https://alasky.cds.unistra.fr/MocServer/query?get=record&ID=CDS/II/365/catwise",
        ],
        "mapSource": [
            "https://alasky.cds.unistra.fr/MocServer/query?get=record&ID=CDS/II/365/catwise",
            "https://datalab.noirlab.edu/data/catwise",
        ],
        "mapPrecision": m_cat,
        "mapMethod": "mocserver-catwise2020-official-catalog-moc",
        "mapNote": n_cat,
        "keywords": ["mid-ir", "photometry", "astrometry", "proper-motion", "wise", "brown-dwarfs"],
        "publicationState": "published",
    })

    m_vhs, n_vhs = base_from_geom("vhs_dr5", gen, man)
    upsert(surveys, {
        "id": "vhs_dr5",
        "name": "VISTA Hemisphere Survey",
        "nameZh": "VISTA 南天半球巡天",
        "shortName": "VHS",
        "aliases": ["VHS", "VISTA Hemisphere Survey", "VHS DR5"],
        "familyId": "vista",
        "band": "Y J H Ks near-infrared photometry",
        "bandGroup": ["near-ir"],
        "wavelength": "Y, J, H, Ks (VISTA VIRCAM)",
        "dataTypes": ["photometry", "imaging", "point source catalogs"],
        "dataCategories": ["imaging", "photometry"],
        "status": "VHS DR5 public via ESO archive and NOIRLab Astro Data Lab (vhs_dr5.vhs_cat_v3)",
        "statusGroup": "completed",
        "originalGoal": "对南天除 VIKING 与 VVV 已覆盖区以外的大片南半球天区进行 YJHKs 近红外深度成像，深度比 2MASS/DENIS 深约 4 个星等（约 40 倍），服务低质量恒星、银河系并合遗迹、宇宙学大尺度结构与 高红移类星体研究。",
        "summary": "VISTA 四大公共巡天之一（与已收录的 VIKING、VMC、VVV 并列的姊妹巡天）；DR5 星表在 Datalab 有 13.74 亿源、覆盖近 17,000 deg² 南天。",
        "coverage": (
            "南半球大天区覆盖，总面积近 17,000 deg²（官方 Datalab DR5 说明口径），排除了已由 VIKING 与 VVV 覆盖的区域；"
            "星表目录 MOC（CDS/II/367/vhs_dr5）像素覆盖面积约 16,757 deg²（占全天 40.62%），与官方近 17,000 deg² 口径吻合。本图为星表源位置分布轮廓，非无缝曝光或深度均匀 mask。"
        ),
        "coverageClass": "southern hemisphere wide field",
        "regionType": "wide-field",
        "areaLabel": "DR5 ~16,757 deg²（星表 MOC）",
        "depth": {
            "相对 2MASS/DENIS 深度增益": "比早期 2MASS 和 DENIS 巡天深约 4 个星等（流量深约 40 倍，官方 Datalab VHS 页原文）",
            "波段": "Y、J、H、Ks 四个近红外宽波段孔径测光（vhs_cat_v3）",
            "星等极限说明": "VHS 各天区 5σ 极限星等随纬度与曝光变化，精确逐源误差见星表 *_err 列，无单一常数",
        },
        "resolution": {
            "像素与仪器": "VISTA 4 m 望远镜 VIRCAM 相机（近红外大视场）",
            "角分辨率说明": "地面 seeing 限制（典型亚角秒至 1″ 量级，具体逐帧 FWHM 见星表图像元数据），本页不编造固定 seeing 常数",
        },
        "unitNote": "VISTA/VHS 测光遵循 VISTA 标准星等系统（通常以 Vega 或特定 VISTA 零点标定，使用星等前请核对 WSA/VISTA 零点说明与 extinction 处理；本星表为孔径测光）。",
        "volume": "NOIRLab Datalab vhs_dr5.vhs_cat_v3 共 1,374,207,485 行（近 13.74 亿探测；Datalab 已移除全空列并增加 htm9/nest4096 等索引列）",
        "release": "VHS DR5 (version 3 of DR5 catalogue, vhs_dr5.vhs_cat_v3 at Datalab; McMahon et al. 2020)",
        "products": [
            "多波段 YJHKs 孔径测光星表 vhs_dr5.vhs_cat_v3（Datalab 13.74 亿行，2012–2021 数据）",
            "官方 ESO QI 目录服务（ESO archive collection 290）与 Datalab TAP / Table Browser",
            "Datalab 交叉匹配表（与 Gaia DR3 等 1.5″ 最近邻 x1p5 表）",
            "VizieR 官方目录 MOC（CDS/II/367/vhs_dr5，对应 DR5）",
        ],
        "facility": "ESO Paranal VISTA 4 m telescope + VIRCAM infrared camera",
        "facilityType": "ground near-infrared wide-field imager",
        "years": "观测覆盖多年（Datalab DR5 表下载自 ESO 2021-05 数据）",
        "bestFor": [
            "南天大天区近红外深场星系/类星体选源（如高红移类星体搜寻）",
            "银河系低质量恒星与褐矮星样本",
            "银河晕并合遗迹与大尺度结构研究",
            "与光学巡天（DES、SkyMapper、LS）交叉匹配的星系颜色选样",
        ],
        "quickStart": [
            "阅读官方说明页 https://datalab.noirlab.edu/data/vhs 与 ESO 官方数据页 https://www.eso.org/qi/catalog/show/290 。",
            "在 NOIRLab Datalab TAP（https://datalab.noirlab.edu/tap）查询 vhs_dr5.vhs_cat_v3（1.37 亿×10 级大表，务必加空间与星等限制条件），或通过 Table Browser 检索。",
            "用 ESO 档案或 VSA/WSA 获取图像产品；空间星表覆盖初筛可使用 VizieR 官方 DR5 MOC（CDS/II/367/vhs_dr5）。",
            "与 VIKING/VVV 联合做全南天近红外样本时，注意 VHS 刻意避开了 VIKING 和 VVV 区域，三者边界互补。",
        ],
        "cautions": [
            "本图是 DR5 星表目录 MOC 轮廓（catalog-derived），反映有源被探测到的位置分布，不是逐像素 5σ 深度或曝光 mask；精确深度请查各天区深度图。",
            "VHS 覆盖刻意排除了 VIKING 和 VVV 区域，把 VHS 单独当作完整南天均匀天区会导致在 VIKING/VVV 区域出现空窗。",
            "Datalab 版本为 DR5（下载自 ESO 2021 年的数据并加了辅助索引列），而 VSA/ESO 后续可能有更高 DR 版本，跨平台比对时需核对版本号。",
        ],
        "access": [
            "https://datalab.noirlab.edu/data/vhs",
            "https://datalab.noirlab.edu/tap",
            "https://www.eso.org/qi/catalog/show/290",
        ],
        "sources": [
            "https://datalab.noirlab.edu/data/vhs",
            "https://www.eso.org/qi/catalog/show/290",
            "https://alasky.cds.unistra.fr/MocServer/query?get=record&ID=CDS/II/367/vhs_dr5",
        ],
        "mapSource": [
            "https://alasky.cds.unistra.fr/MocServer/query?get=record&ID=CDS/II/367/vhs_dr5",
            "https://datalab.noirlab.edu/data/vhs",
        ],
        "mapPrecision": m_vhs,
        "mapMethod": "mocserver-vhs-dr5-official-catalog-moc",
        "mapNote": n_vhs,
        "keywords": ["near-ir", "photometry", "vista", "southern-hemisphere", "yhks", "quasars"],
        "publicationState": "published",
    })

    m_ks, n_ks = base_from_geom("ks4", gen, man)
    upsert(surveys, {
        "id": "ks4",
        "name": "KMTNet Synoptic Survey of the Southern Sky",
        "nameZh": "KMTNet 南天概览巡天",
        "shortName": "KS4",
        "aliases": ["KS4", "KMTNet Synoptic Survey of Southern Sky", "KS4 DR1"],
        "familyId": "ks4",
        "band": "B V R I optical deep imaging",
        "bandGroup": ["optical"],
        "wavelength": "B, V, R, I (KMTNet 1.6 m cameras)",
        "dataTypes": ["photometry", "coadded imaging", "reference images", "source catalogs"],
        "dataCategories": ["imaging", "photometry"],
        "status": "KS4 DR1 public on NOIRLab Astro Data Lab, CDS HiPS and VizieR",
        "statusGroup": "ongoing",
        "originalGoal": (
            "利用 KMTNet 三台 1.6 m 望远镜在南半球（CTIO、SAAO、SSO）获取深四波段 B,V,R,I 参考图像，为引力波事件光学对应体搜寻和时域暂现源研究提供深度参考底图。"
        ),
        "summary": "KMTNet 南天深四波段成像巡天（与微透镜巡天目标不同的独立巡天项目）：DR1 覆盖约 4,000 deg²（设计目标 ~7,000 deg²），BVRI 中值 5σ 深度约 22.1–22.8 AB mag，主表超 2.28 亿源。",
        "coverage": (
            "KS4 目标区域为南天 −85° < Dec < −28.8°，整体设计目标覆盖约 7,000 deg²；DR1 实际发布约 4,000 deg² 科学就绪数据（979 个场、17,626 次曝光）。"
            "本图使用 VizieR 官方 DR1 星表目录 MOC（CDS/II/391/ks4dr1，像素精确面积约 4,039 deg²，与官方 4,000 deg² 高度一致），反映星表源位置分布而非精确无缝曝光 mask。"
        ),
        "coverageClass": "southern multi-tile deep survey",
        "regionType": "wide-field",
        "areaLabel": "DR1 ~4,000 deg²（目标 ~7,000）",
        "depth": {
            "中值 5σ 深度 (AB, B/V/R/I)": {"B": 22.72, "V": 22.56, "R": 22.75, "I": 22.07},
            "口径说明": "官方 Datalab KS4 DR1 Summary 给出的各波段中值 5σ 星等深度（AB 星等）",
        },
        "resolution": {
            "中值 seeing FWHM (B/V/R/I)": {"B": 2.1, "V": 2.03, "R": 1.94, "I": 1.93},
            "天体测量精度": "约 0.125″（相对 Gaia DR3 模态偏移，未做自行改正）",
            "测光均匀性": "点源中值零点偏移在 ±0.03 mag 以内（对 Gaia XP <19 AB mag 口径）",
        },
        "unitNote": "星等为 AB 星等制（定标初始零点 BVR 用 APASS DR9、I 用 SkyMapper DR3，最终用 Gaia XP 合成测光做二维空间改正）。",
        "volume": "DR1：979 个场、17,626 次曝光；idual_master 228,119,100 行（I 波段检测 forced photometry 主表），single_master 279,909,360 行（各波段独立检测合并表）；高置信源 B 1.16 亿 / V 1.41 亿 / R 1.95 亿 / I 2.02 亿",
        "release": "KS4 DR1 (ks4 schema at NOIRLab Datalab; Jeong et al. 2026)",
        "products": [
            "参考叠加图像与叠加源星表 idual_master（I 检测 forced photometry，2.28 亿行）",
            "单波段独立检测合并星表 single_master（2.80 亿行）",
            "CDS 官方 HiPS 图像服务 https://alasky.cds.unistra.fr/KS4/DR1/ 与 Aladin 浏览",
            "VizieR 官方 DR1 星表目录与空间 MOC（CDS/II/391/ks4dr1）",
        ],
        "facility": "KMTNet 3 × 1.6 m telescopes (CTIO, SAAO, SSO)",
        "facilityType": "ground optical wide-field imaging network",
        "years": "2019-11 起观测；KS4 DR1 发布（方法论文 Jeong et al. 2026）",
        "bestFor": [
            "引力波事件与暂现源光学对应体的深场参考减影底图",
            "南天深 B,V,R,I 四波段星系/恒星测光星表",
            "大视场变源与多历元差异成像研究",
            "与 DES、SkyMapper 南天数据的交叉验证与互补",
        ],
        "quickStart": [
            "阅读 Datalab 官方 KS4 页 https://datalab.noirlab.edu/data/ks4 与处理管线说明（Jeong et al. 2026）。",
            "通过 Datalab TAP（https://datalab.noirlab.edu/tap）查询 ks4.idual_master（若只需单波段深度星等则用 single_master；查询 2 亿+行表务必加空间/星等条件）。",
            "图像浏览与获取可用官方 CDS HiPS（https://alasky.cds.unistra.fr/KS4/DR1/，支持 Aladin）或在 Datalab 页面查看 HiPS 访问说明。",
            "快速检查目标天区是否在 DR1 内可先加载 VizieR MOC（CDS/II/391/ks4dr1）或在本站覆盖图谱做坐标反查。",
        ],
        "cautions": [
            "KS4 与 KMTNet 微透镜巡天共用望远镜但目标、覆盖与数据产品不同（KS4 是独立南天 BVRI 深场巡天），不要与 kmtnet 微透镜事件目录混淆。",
            "DR1 只覆盖设计 ~7,000 deg² 目标中的约 4,000 deg²；本图是星表目录 MOC 源分布轮廓而非精确曝光 mask，部分天区只有单波段或较浅覆盖。",
            "天体测量给出的是相对 Gaia DR3 的模态偏移（0.125″）且未做自行改正；测光均匀性 ±0.03 mag 是相对亮源 Gaia XP 合成星等的统计口径。",
            "星表做了双模式选择：idual_master 只包含有 I 波段探测的源，single_master 做独立波段检测合并以提升完备度，两者行数与完备度不同不可混用。",
        ],
        "access": [
            "https://datalab.noirlab.edu/data/ks4",
            "https://alasky.cds.unistra.fr/KS4/DR1/",
            "https://datalab.noirlab.edu/tap",
        ],
        "sources": [
            "https://datalab.noirlab.edu/data/ks4",
            "https://alasky.cds.unistra.fr/MocServer/query?get=record&ID=CDS/II/391/ks4dr1",
            "https://alasky.cds.unistra.fr/KS4/DR1/",
        ],
        "mapSource": [
            "https://alasky.cds.unistra.fr/MocServer/query?get=record&ID=CDS/II/391/ks4dr1",
            "https://datalab.noirlab.edu/data/ks4",
        ],
        "mapPrecision": m_ks,
        "mapMethod": "mocserver-ks4-dr1-official-catalog-moc",
        "mapNote": n_ks,
        "keywords": ["optical", "imaging", "photometry", "bvrI", "gravitational-waves", "transients", "kmtnet"],
        "publicationState": "published",
    })

    # PHAST (manual hull geometry)
    ph_m = man["phast"]["method"]
    ph_n = man["phast"]["note"]
    upsert(surveys, {
        "id": "phast",
        "name": "Panchromatic Hubble Andromeda Southern Treasury",
        "nameZh": "全色哈勃仙女座南天宝库巡天",
        "shortName": "PHAST",
        "aliases": ["PHAST", "Panchromatic Hubble Andromeda Southern Treasury"],
        "familyId": "phat",
        "band": "HST UV-optical resolved stellar photometry",
        "bandGroup": ["uv", "optical"],
        "wavelength": "F275W (250–300 nm), F336W (310–360 nm), F475W (400–550 nm), F814W (700–950 nm)",
        "dataTypes": ["resolved stellar photometry", "imaging", "star formation histories"],
        "dataCategories": ["imaging", "photometry"],
        "status": "PHAST DR1 public on NOIRLab Astro Data Lab (adds single-exposure measurements); MAST HLSP v1.0 public",
        "statusGroup": "completed",
        "originalGoal": (
            "把 PHAT（M31 北半盘，砖 1–23）向南延伸覆盖 M31 南半球星形成盘（M32 投影区、巨大南流与并合遗迹），研究 M31 并合历史与恒星形成史的空间不对称性。"
        ),
        "summary": "独立的 HST GO-16778 项目（PI B. Williams，195 轨道）：M31 南半盘 13 块砖（B24–B36），UVIS+ACS 四波段约 9,090 万颗星；Datalab 版额外提供 141 亿次单次曝光测量。",
        "coverage": (
            "PHAST DR1 官方 Catalog Stats 精确面积为 1410.6 arcmin² = 0.3918 deg²（Overview 文字常写约 0.45 deg²；73.6 kpc²，沿 M31 南主轴延伸约 13 kpc），共 13 块砖（编号 B24–B36，紧接 PHAT 的 B1–B23），每块约 12.5′×7.5′。"
            f"本图由 MAST 官方 13 个砖星表抽样凸包重建外框包络（绘制面积约见几何说明，略小于精确面积，为抽样包络边界而非逐像素 mask）。"
        ),
        "coverageClass": "M31 southern disk bricks",
        "regionType": "fields",
        "areaLabel": "精确 0.3918 deg²（13 砖）",
        "depth": {
            "观测深度口径": "195 个单轨道访问（UVIS 与 ACS 每轨道并行成像）、13 砖共 1,560 次曝光（每砖曝光表记录 120 次曝光条目）",
            "极限星等说明": "PHAST 为单轨道高效拼接成像，紫外与光学极限星等随波段和恒星拥挤度变化；具体各源深度与误差直接见星表测光误差列，不使用无官方原文的编造 5σ 星等",
        },
        "resolution": {
            "基础覆盖单元": "WFC3/UVIS 视场为巡天基本覆盖单元；两种相差 180° 取向最大化覆盖",
            "砖尺寸": "每块矩形砖约 12.5′ × 7.5′（5×3 个 UVIS 视场阵列）",
            "仪器组合": "ACS/WFC（F475W、F814W）与 WFC3/UVIS（F275W、F336W）并行成像（本次发布不含近红外波段）",
        },
        "unitNote": "PHAST 星表测光口径与 PHAT/DOLPHOT 体系一致（星等标定见 MAST HLSP 星表列说明与 PHAST 方法文档），注意本项目不含 PHAT 的近红外 F110W/F160W。",
        "volume": "object 主星表 90,885,399 行（约 9,090 万颗星；F814W 探测率 99.7%、F475W 98.8%、F336W 43.6%、F275W 31.0%）；meas 单次曝光测量表 14,103,739,822 行（约 141 亿行）；exposure 表 1,560 行",
        "release": "PHAST DR1 (NOIRLab Datalab schema 含单次曝光测量；MAST HLSP v1.0)",
        "products": [
            "四波段联合测光主表 object（90,885,399 颗星，含全波段合并质量标记，与 MAST Full-stack 星表对应）",
            "单次曝光测光测量表 meas（14,103,739,822 行，MAST 基础版没有，可用于测光一致性与变星检查）",
            "曝光头信息表 exposure（1,560 行，含起止时间供时域分析）",
            "MAST HLSP 拼接图像、砖级星表及官方readme（DOI 10.17909/aa43-mt38）",
        ],
        "facility": "NASA/ESA Hubble Space Telescope (ACS/WFC + WFC3/UVIS parallel imaging)",
        "facilityType": "space resolved stellar population imager",
        "years": "2021-12-08 至 2024-01-13（MJD 59556.1–60322.4，历时约 2.10 年）",
        "bestFor": [
            "M31 南半盘恒星形成历史与并合遗迹（与 PHAT 北半盘对比）",
            "M32 投影区与巨大南流（Giant Southern Stream）星族研究",
            "变星测光一致性检验（利用 Datalab 独有的单次曝光 meas 表）",
            "PHAT+PHAST 联合构建 M31 约三分之二星形成盘解析星族图",
        ],
        "quickStart": [
            "打开 Datalab 官方 PHAST 页 https://datalab.noirlab.edu/data/phast 查看表结构与 Catalog Stats。",
            "星表查询用 Datalab TAP（https://datalab.noirlab.edu/tap）查询 phast.object；日常选星优先过滤官方推荐质量标记（如 GST 质量位）——注意官方统计通过全部 4 个 GST 严格旗标的源仅 252,254 颗（0.3%），多数正常应用应选对应波段的宽松旗标而非一刀切 4 旗全过。",
            "图像和基础星表文件在 MAST HLSP 下载（https://archive.stsci.edu/hlsp/phast）。",
            "查变星时把 meas 与 exposure 按曝光 ID 关联获取观测时间（MJD）做时间序列。",
        ],
        "cautions": [
            "覆盖图由官方星表抽样点凸包重建 13 砖包络，略小于 0.3918 deg² 精确面积且非逐像素曝光 mask；精确覆盖判断请用官方星表或 MAST footprint。",
            "质量旗标选择极重要：官方统计‘通过全部 4 个 GST flags’仅 0.3%（25.2 万颗）——不同科学目标需按官方文档选取合适的单波段质量阈值，不能盲目全过滤。",
            "PHAST 只含紫外（F275W/F336W）和光学（F475W/F814W）四个波段，没有 PHAT 的近红外波段；做光学+红外联合 SED 需与 PHAT 或地面红外巡天交叉匹配。",
            "meas 表高达 141 亿行，直接全表扫描代价极高，查询必须带明确对象 ID 或局部天区限制。",
        ],
        "access": [
            "https://datalab.noirlab.edu/data/phast",
            "https://archive.stsci.edu/hlsp/phast",
            "https://datalab.noirlab.edu/tap",
        ],
        "sources": [
            "https://datalab.noirlab.edu/data/phast",
            "https://archive.stsci.edu/hlsp/phast",
            "https://doi.org/10.17909/aa43-mt38",
        ],
        "mapSource": [
            "https://archive.stsci.edu/hlsps/phast/",
            "https://datalab.noirlab.edu/data/phast",
        ],
        "mapPrecision": ph_m,
        "mapMethod": "mast-official-phast-13-brick-hulls",
        "mapNote": ph_n,
        "keywords": ["uv", "optical", "photometry", "resolved-stars", "m31", "hst", "merger-history"],
        "publicationState": "published",
    })

    # PHATTER (manual official-image geometry)
    pt_m = man["phatter"]["method"]
    pt_n = man["phatter"]["note"]
    upsert(surveys, {
        "id": "phatter",
        "name": "Panchromatic Hubble Andromeda Treasury: Triangulum Extended Region",
        "nameZh": "仙女座宝库三角座扩展巡天",
        "shortName": "PHATTER",
        "aliases": ["PHATTER", "PHATTER survey", "Panchromatic Hubble Andromeda Treasury: Triangulum Extended Region"],
        "familyId": "phat",
        "band": "HST UV optical NIR six-band photometry",
        "bandGroup": ["uv", "optical", "near-ir"],
        "wavelength": "F275W, F336W (WFC3/UVIS), F475W, F814W (ACS/WFC), F110W, F160W (WFC3/IR)",
        "dataTypes": ["resolved stellar photometry", "imaging", "star formation histories"],
        "dataCategories": ["imaging", "photometry"],
        "status": "PHATTER public on NOIRLab Astro Data Lab and MAST HLSP (CC BY 4.0 license)",
        "statusGroup": "completed",
        "originalGoal": "把 PHAT 的六波段解析恒星测光技术扩展到三角座星系 M33，获得中心区域约 2,200 万颗恒星的多波段星等星表，研究 M33 的空间分辨恒星形成历史、星团与银河系外盘结构。",
        "summary": "针对三角座星系 M33 的 HST 6 波段解析星族巡天；核心区约 0.1 deg²（18 个测光子区块），phatter.phot_mod 共 21,980,690 颗星，紫外到近红外六波段齐备。",
        "coverage": (
            "覆盖 M33 中心区域约 0.1 deg²（官方 Datalab 概述口径），按 18 个测光子区块（subsections，分属 B01–B03 三大砖区）组织测光表；"
            f"本图从官方覆盖图标定精确提取 18 个子区块外框多边形（外框球面面积约 {0.066:.3f} deg²，见几何说明）。"
        ),
        "coverageClass": "M33 central subsections",
        "regionType": "fields",
        "areaLabel": "核心 ~0.1 deg²（18 子块）",
        "depth": {
            "UVIS F275W/F336W 极限星等": "约 25 mag（MAST/PHATTER 官方说明）",
            "非拥挤外盘点源最大深度 (ACS/NIR)": {"F475W": 28.0, "F814W": 27.0, "F110W": 26.5, "F160W": 25.5},
            "拥挤度说明": "官方明确强调光学与近红外深度受恒星拥挤度限制、强烈随星系半径变化，内盘/核球区深度远浅于外盘点源标称值",
        },
        "resolution": {
            "波段与仪器": "F275W/F336W (WFC3/UVIS)、F475W/F814W (ACS/WFC)、F110W/F160W (WFC3/IR)，与 PHAT 相同六滤光片组合",
            "像素与分辨率": "HST 空间紫外/光学/近红外分辨率，详见官方星表与图像 PSF 说明",
        },
        "unitNote": "PHATTER 星表与 PHAT 一样为 HST 六波段星等系统（具体 Vega/AB 零点按 Williams et al. 2021 及星表头约定）；HLSP 数据按 CC BY 4.0 许可发布。",
        "volume": "phatter.phot_mod（full-stack 6 波段测光表）21,980,690 行（约 2,198 万颗星）；Datalab 另提供与 Gaia DR3 等默认星表 1.5″ 最近邻交叉匹配表",
        "release": "PHATTER v1.0 (Williams et al. 2021, ApJS 253, 53; Datalab phatter schema)",
        "products": [
            "六波段联合测光星表 phatter.phot_mod（21,980,690 行，按测光子区块组织）",
            "MAST HLSP 图像与星表文件（DOI 10.17909/t9-ksyp-na40）",
            "Datalab 交叉匹配表（phatter.x1p5__phot_mod__gaia_dr3__gaia_source 等）",
            "PHATTER 方法系列论文（Williams et al. 2021；后续星团目录 Johnson et al. 2022）",
        ],
        "facility": "NASA/ESA Hubble Space Telescope (WFC3/UVIS, ACS/WFC, WFC3/IR)",
        "facilityType": "space resolved stellar population imager",
        "years": "HST 观测（方法星表论文 Williams et al. 2021 发表）",
        "bestFor": [
            "三角座星系 M33 中心区域空间分辨恒星形成历史",
            "M33 星团目录与星团年龄/质量函数研究（PHATTER 星团文献）",
            "近邻旋涡星系盘结构与恒星族群梯度",
            "与 M31（PHAT/PHAST）对比的不同质量星系恒星形成比较",
        ],
        "quickStart": [
            "阅读 Datalab 官方 PHATTER 页 https://datalab.noirlab.edu/data/phatter 与 Williams et al. 2021（ApJS 253, 53）。",
            "在 Datalab TAP 查询 phatter.phot_mod（按测光质量参数筛选，如信号噪声比与拟合质量标记），或用 MAST HLSP 下载原始星表文件。",
            "注意本项目按 subsection 分区组织测光，跨区天体请按官方主键或位置去重（若有重叠）。",
            "做 CMD 与恒星形成率拟合务必考虑星系半径依赖的完备度（内盘拥挤区与外盘差别很大）。",
        ],
        "cautions": [
            "图中所示为 18 个测光子区块的外框边界（official-image），不是逐像素深度均匀 mask，也不等于 M33 全星系覆盖。",
            "光学和近红外深度受拥挤度强烈限制：官方标称外盘点源深度（如 F475W ~28 mag）绝不能直接套用到星系中心拥挤区。",
            "PHATTER 目标是 M33 而非 M31（尽管名称带 Andromeda Treasury 字样）；坐标反查时位于银经 l≈133.6°、银纬 b≈−31.3° 的三角座星系方向。",
        ],
        "access": [
            "https://datalab.noirlab.edu/data/phatter",
            "https://archive.stsci.edu/hlsp/phatter",
            "https://datalab.noirlab.edu/tap",
        ],
        "sources": [
            "https://datalab.noirlab.edu/data/phatter",
            "https://archive.stsci.edu/hlsp/phatter",
            "https://ui.adsabs.harvard.edu/abs/2021ApJS..253...53W/abstract",
            "https://doi.org/10.17909/t9-ksyp-na40",
        ],
        "mapSource": [
            "https://content.datalab.noirlab.edu/uploads/phatter_footprints_3b05f3d2ff.png",
            "https://datalab.noirlab.edu/data/phatter",
        ],
        "mapPrecision": pt_m,
        "mapMethod": "official-phatter-subsection-figure-calibrated",
        "mapNote": pt_n,
        "keywords": ["uv", "optical", "near-ir", "photometry", "resolved-stars", "m33", "hst"],
        "publicationState": "published",
    })

    # Recompute clean headlines for all published records (without touching depth/resolution content)
    for r in surveys:
        if r.get("publicationState") != "draft":
            r["headlineSpec"] = make_headline(r)
            if not r.get("regionType"):
                r["regionType"] = "wide-field"
            if not r.get("areaLabel"):
                r["areaLabel"] = "见覆盖说明"

    payload["meta"]["updated"] = "2026-12-22"
    surveys_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    pub_n = sum(1 for r in surveys if r.get("publicationState") == "published")
    drf_n = sum(1 for r in surveys if r.get("publicationState") == "draft")
    print(f"surveys.json after round2: total={len(surveys)}, published={pub_n}, draft={drf_n}")


if __name__ == "__main__":
    main()
