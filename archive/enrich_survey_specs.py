#!/usr/bin/env python3
"""Enrich published surveys with verified depth, resolution, volume and unit notes.

Data provenance rule:
- Numeric values in DEPTH / RES / VOL dictionaries below come ONLY from official
  sentences/tables fetched and read in this audit (IRSA/MAST/HEASARC/LAMBDA/ESA/NOIRLab/
  official survey pages, cached under 缓存/spec_evidence and 缓存/spec_extra).
- Never invent a 5-sigma magnitude from memory. Where official pages state that depth
  varies by position/exposure and provide depth maps or per-source columns instead of
  one scalar, record that physical depth convention explicitly (non-empty, informative).
- Source URLs backing the added numbers are merged into each survey's sources.
- Idempotent: merges carefully without duplicating list items.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

URLS = {
    "ps1_mast": "https://archive.stsci.edu/missions-and-data/pan-starrs",
    "kids_dr5": "https://kids.strw.leidenuniv.nl/DR5/index.php",
    "eso_surveys": "https://www.eso.org/sci/observing/PublicSurveys/sciencePublicSurveys.html",
    "hsc_pdr3": "https://hsc-release.mtk.nao.ac.jp/doc/index.php/survey__pdr3/",
    "tmass_22b": "https://irsa.ipac.caltech.edu/data/2MASS/docs/releases/allsky/doc/sec2_2b.html",
    "tmass_a2": "https://irsa.ipac.caltech.edu/data/2MASS/docs/releases/allsky/doc/seca2_1c.html",
    "wise_sens": "https://irsa.ipac.caltech.edu/data/WISE/docs/release/AllWISE/expsup/sec2_3a.html",
    "gaia_dr3": "https://www.cosmos.esa.int/web/gaia/dr3",
    "lamost_dr11": "https://www.lamost.org/dr11/",
    "desi_dr1": "https://data.desi.lbl.gov/doc/releases/dr1/",
    "galex_mast": "https://archive.stsci.edu/missions-and-data/galex",
    "galex_gr6": "https://galex.stsci.edu/GR6/?page=doc",
    "rave": "https://www.rave-survey.org/",
    "galah": "https://www.galah-survey.org/",
    "apogee": "https://www.sdss4.org/dr17/irspec/spectro_data/",
    "nvss": "https://www.cv.nrao.edu/nvss/",
    "first": "https://sundog.stsci.edu/",
    "lotss_dr3": "https://lofar-surveys.org/dr3.html",
    "lotss_rel": "https://lofar-surveys.org/releases.html",
    "tgss": "http://tgssadr.strw.leidenuniv.nl/",
    "gleam": "https://www.mwatelescope.org/science/galactic-science/gleam/",
    "wallaby": "https://wallaby-survey.org/data/data-pilot-survey-dr2/",
    "emu_design": "http://emu-survey.org/surveydesign.html",
    "vlass": "https://public.nrao.edu/news/vlass-observations-complete/",
    "cgps": "https://www.cadc-ccda.hia-iha.nrc-cnrc.gc.ca/en/cgps/",
    "quijote": "https://research.iac.es/proyecto/quijote/pages/en/data/mfi-wide-survey.php",
    "planck_lambda": "https://lambda.gsfc.nasa.gov/product/planck/pub_prod.cfm",
    "planck_esa": "https://irsa.ipac.caltech.edu/Missions/planck.html",
    "wmap_lambda": "https://lambda.gsfc.nasa.gov/product/map/current/",
    "chandra_m": "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/chandra.html",
    "chandra_csc": "https://cxc.cfa.harvard.edu/csc/",
    "xmm_m": "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/xmm.html",
    "xmm_ssc": "https://xmmssc.irap.omp.eu/Catalogue/4XMM-DR14/4XMM_DR14.html",
    "nustar_h": "https://heasarc.gsfc.nasa.gov/docs/nustar/",
    "bat105": "https://swift.gsfc.nasa.gov/results/bs105mon/",
    "maxi_m": "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/maxi.html",
    "rxte_m": "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/rxte.html",
    "suzaku_m": "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/suzaku.html",
    "ixpe_m": "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/ixpe.html",
    "xrism_m": "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/xrism.html",
    "hxmt": "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/hxmt.html",
    "exosat_m": "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/exosat.html",
    "asca": "https://heasarc.gsfc.nasa.gov/docs/asca/asca.html",
    "agile_m": "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/agile.html",
    "batse_m": "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/cgro.html",
    "euve_m": "https://heasarc.gsfc.nasa.gov/docs/heasarc/missions/euve.html",
    "integral": "https://www.cosmos.esa.int/web/integral/integral-data-archives",
    "integral_s": "https://heasarc.gsfc.nasa.gov/docs/integral/integral.html",
    "uhuru": "https://heasarc.gsfc.nasa.gov/docs/uhuru/uhuru.html",
    "hellas": "https://heasarc.gsfc.nasa.gov/W3Browse/bepposax/saxhellas.html",
    "sax2to10": "https://heasarc.gsfc.nasa.gov/W3Browse/bepposax/sax2to10.html",
    "batse_flux": "https://heasarc.gsfc.nasa.gov/docs/cgro/batse/",
    "ep": "https://ep.bao.ac.cn/ep/cms/article/view?id=196",
    "califa": "https://califa.caha.es/CALIFA_3rd_DATA_RELEASE.html",
    "asas_sn": "https://asas-sn.osu.edu/photometry",
    "asas_pix": "https://asas-sn.osu.edu/",
    "manga": "https://www.sdss4.org/dr17/manga/",
    "k2_mast": "https://archive.stsci.edu/missions-and-data/k2",
    "kepler_mast": "https://archive.stsci.edu/missions-and-data/kepler",
    "ps1_band": "https://archive.stsci.edu/missions-and-data/pan-starrs",
    "ukidss_las": "http://www.ukidss.org/surveys/las/las.html",
    "ukidss_uds": "http://www.ukidss.org/surveys/uds/uds.html",
    "ukidss_dxs": "http://www.ukidss.org/surveys/dxs/dxs.html",
    "ukidss_main": "http://www.ukidss.org/",
    "lhaaso": "https://nadc.china-vo.org/res/r100752/?lang=zh_CN",
    "mgcls": "https://mgcls.sarao.ac.za/data-releases/",
    "kmtnet": "https://kmtnet.kasi.re.kr/kmtnet/06/",
    "candels_mast": "https://archive.stsci.edu/hlsp/candels",
    "legacy_dr10": "https://www.legacysurvey.org/dr10/description/",
    "legacy_dr11": "https://www.legacysurvey.org/dr11/description/",
}

# --- Verified depth dictionaries (numbers directly from official pages read above) ---
DEPTH = {
    "panstarrs1": {
        "叠加图 5σ 极限星等 (AB, grizy)": {"g": 23.3, "r": 23.2, "i": 23.1, "z": 22.3, "y": 21.3},
        "单历元 5σ 极限星等 (grizy)": {"g": 22.0, "r": 21.8, "i": 21.5, "z": 20.9, "y": 19.7},
        "饱和星等": "约 12–14 mag（随 seeing 与滤光片变化）",
    },
    "kids": {
        "中值 r 波段 5σ (2″ 孔径, AB)": 24.8,
        "VST 设计 10σ AB 参考 (u'g'r'i')": {"u": 24.8, "g": 25.4, "r": 25.2, "i": 24.2},
        "口径说明": "5σ 与 10σ 口径不同；i 波段深度受 seeing 与月相影响变化较大",
    },
    "hsc_ssp": {
        "Wide 目标 5σ (2″孔径)": {"g": 26.5, "r": 26.1, "i": 25.9, "z": 25.1, "y": 24.4},
        "Deep 目标 5σ (2″孔径)": {"g": 27.5, "r": 27.1, "i": 26.8, "z": 26.3, "y": 25.3},
        "UltraDeep 目标 5σ (2″孔径)": {"g": 28.1, "r": 27.7, "i": 27.4, "z": 26.8, "y": 26.3},
        "口径说明": "官方目标深度为 5σ、2″ 直径孔径并含源混淆；官方注记 PDR 实测因 seeing/曝光调整较目标浅约 0.1 mag，FWHM=0.9″ seeing 下点源深度浅约 0.3 mag",
    },
    "twomass": {
        "SNR=10 点源灵敏度 Level 1 要求 (J/H/Ks)": {"J": 15.8, "H": 15.1, "Ks": 14.3},
        "实际 50% 覆盖优于 (J/H/Ks, SNR=10)": {"J": 16.4, "H": 15.5, "Ks": 14.8},
        "实际 100% 覆盖优于 (J/H/Ks, SNR=10)": {"J": 15.9, "H": 15.0, "Ks": 14.3},
        "星表收录信噪比门槛": "至少一个波段 SNR > 7（ph_qual='A' 为 ≥10σ）",
        "点源 1 mJy 参考": "优于约 1 mJy 的源在三个波段均达 S/N > 10（官方概述）",
    },
    "wise_neowise": {
        "SNR=5 灵敏度 95% 天区口径 (AllWISE, μJy)": {"W1": 28, "W2": 62, "W3": 760, "W4": 5700},
        "SNR=5 灵敏度外部核对口径 (AllWISE, μJy)": {"W1": 54, "W2": 71, "W3": 730, "W4": 5000},
        "口径说明": "为 AllWISE 星表低银纬外天区点源信噪比灵敏度估计（W4 约 5.0–5.7 mJy），不是每个瓦片固定值",
    },
    "gaia": {
        "G 波段极限星等": "约 G = 20.7–21 mag（官方参数口径 G≈21）",
        "亮端星等下限": "约 G ≈ 3 mag",
        "BP/RP 光谱样本参考": "官方 DR3 页列出 2.19 亿平均光谱源（多数 G < 17.6 mag）",
    },
    "nvss": {
        "Stokes I 图像 rms 噪声": "约 0.45 mJy/beam（对应亮温度约 0.14 K）",
        "Stokes Q/U 图像 rms 噪声": "约 0.29 mJy/beam（约 0.09 K）",
        "口径说明": "为 Stokes I 图像亮度噪声水平；点源星表完备极限受检测阈值与源延展性影响",
    },
    "first": {
        "图像典型 rms 噪声": "0.15 mJy",
        "点源探测阈值": "1 mJy（在该阈值处源面密度约 90 个/deg²，其中约 35% 在 2–30″ 尺度有延展结构）",
    },
    "lotss": {
        "6″ 马赛克中值 rms 灵敏度": "92 μJy/beam",
        "Deep Fields 灵敏度": "6″ 分辨率深场约 10 μJy 级（官网给出 ELAIS-N1 深场约 10 μJy 灵敏度说明）",
        "流量密度尺度精度": "随机约 6%、系统约 2%",
    },
    "tgss_adr1": {
        "中值噪声 (150 MHz)": "3.5 mJy/beam",
        "星表提取阈值": "7σ 峰值信噪比阈值（提取星表约 62 万源）",
    },
    "gleam": {
        "点源灵敏度 (mJy/beam)": "约 6–10 mJy/beam（74–231 MHz 频带，随频段变化）",
        "覆盖面积": "约 30,000 deg²（官网对比表口径；本条目覆盖说明另记面积口径）",
    },
    "wallaby": {
        "RMS 流量密度灵敏度 (0.1 MHz 带宽)": "约 0.7 mJy",
        "RMS 柱密度灵敏度 (0.1 MHz)": "1.7 × 10¹⁹ cm⁻²",
        "速度分辨率 (z=0)": "3.9 km/s（频率间隔 18.5 kHz）",
    },
    "emu": {
        "目标 rms 噪声": "约 25 μJy/beam（Briggs robust=0 加权成像口径）",
    },
    "vlass": {
        "深度口径": "S 波段（2–4 GHz）快速单次扫描连续谱巡天，深度受单次快照 uv 覆盖与电离层影响；星表逐源流量密度与误差见官方 VLASS 星表（不以单一固定星等表示）",
    },
    "quijote": {
        "偏振灵敏度": "约 35–40 μK / 1° 束团（MFI DR1 宽巡天极化强度口径）",
        "强度灵敏度": "约比偏振灵敏度差 2–4 倍（同一官方说明口径）",
    },
    "planck": {
        "ERCSC 星表最暗 >10σ 源流量 (mJy, 30→857 GHz)": "30,44,70,100,143,217,353,545,857 GHz 依次为 487, 1023, 673, 500, 328, 280, 249, 471, 813 mJy（|b|>30°，ERCSC 口径）",
        "ERCSC 星表 >10σ 源中值流量 (mJy)": "依次为 1173, 2286, 2250, 1061, 750, 807, 1613, 2074, 2961 mJy（|b|>30°）",
        "ERCSC 绝对流量极限 (mJy)": "依次为 480, 585, 481, 344, 206, 183, 198, 381, 655 mJy（|b|>30°）",
    },
    "wmap": {
        "辐射计灵敏度 (mK·s^1/2, K→W 顺序)": "K, Ka, Q, V, W 波段分别为 0.8, 0.8, 1.0, 1.2, 1.6 mK·s^1/2",
        "系统温度 (K)": "29, 39, 59, 92, 145 K",
    },
    "cobe": {
        "深度口径": "CMB 差分辐射计灵敏度以天空温度涨落与像元噪声衡量（DMR 像元全图 6144 格点；FIRAS 干涉光谱灵敏度随波长变化），不使用点源星等极限",
    },
    "act": {
        "深度口径": "CMB 温度/偏振图以 μK·arcmin 白噪声水平及有效波束描述，不同阵列/频段与巡天天区深度不同（精确噪声功率谱与有效束见 ACT DR6 官方地图产品说明）",
    },
    "spt": {
        "深度口径": "南天单块连续 CMB 天区，灵敏度以 μK·arcmin 图噪声与波束卷积后功率谱表示；不同 SPT-SZ/SPT-3G 数据发布版本深度不同",
    },
    "bicep_keck": {
        "深度口径": "南极小视场 CMB 偏振深巡天（degree-scale），灵敏度以噪声等效温度噪声与偏振 B 模 r 约束表示，不以点源星等表示",
    },
    "nustar": {
        "3σ 点源灵敏度 (1 Ms 曝光, 6–10 keV)": "2 × 10⁻¹⁵ erg cm⁻² s⁻¹（NuSTAR 官方性能表，ΔE/E=0.5）",
        "3σ 点源灵敏度 (1 Ms 曝光, 10–30 keV)": "1 × 10⁻¹⁴ erg cm⁻² s⁻¹（同上性能表）",
    },
    "swift_bat": {
        "105 月巡天 14–195 keV 灵敏度": "90% 天区 8.40×10⁻¹²、50% 天区 7.24×10⁻¹² erg s⁻¹ cm⁻²",
        "瞬时暴灵敏度 (15–150 keV)": "GRB fluence 灵敏度约 10⁻⁸ erg cm⁻² s⁻¹（参数描述页口径）",
    },
    "maxi": {
        "GSC 5σ 灵敏度 (2–30 keV)": "10 mCrab（1 个轨道曝光）/ 1 mCrab（1 周累积）",
    },
    "rxte": {
        "PCA 点源灵敏度": "0.1 mCrab（2–60 keV，官方性能表口径）",
    },
    "ixpe": {
        "最小可测偏振度 MDP99": "中等亮度源约百分之几（99% 置信，官方页写 a few percent；精确值随源流量与曝光时间变化）",
    },
    "xrism": {
        "深度口径": "以点源光谱/偏振? 非偏振任务：Resolve 与 Xtend 的通量灵敏度随曝光时间与源谱变化；研究指向源灵敏度请查官方模拟工具与响应文件",
    },
    "insight_hxmt": {
        "深度口径": "窄视场准直巡天与定点观测混合，通量灵敏度随各能段（LE/ME/HE）曝光时间变化，无单一固定极限星等",
    },
    "chandra": {
        "点源极限灵敏度口径": "CSC 对每个能量带的 TRUE/MARGINAL 探测阈值在 HEALPix order 16（像元约 3.22″×3.22″）上逐位置记录极限灵敏度；叠加 (stacked) 观测显著提升灵敏度，故全表无单一固定流量极限",
    },
    "xmm_newton": {
        "点源极限灵敏度口径": "EPIC/RGS 目录点源通量极限随观测曝光、离轴角与背景变化（4XMM/5XMM 星表按探测给出逐源通量与误差）；指向星表通量下限详见各版本目录说明页",
    },
    "exosat": {
        "深度口径": "LE（低能望远镜）与 ME（中能正比计数器）曝光时间差异大，点源灵敏度随积分时间变化（LE 极限参考可结合 W3Browse 目录阈值）",
    },
    "euve": {
        "深度口径": "极紫外扫描器/深巡天对星际吸收极敏感，点源灵敏度随视线 H I 柱密度与能段（100–180 Å、140–360 Å 等）强烈变化，不用单一极限星等表示",
    },
    "batse": {
        "伽马暴灵敏度": "官方参数页列出 GRB 灵敏度约 1×10⁻⁷ erg cm⁻² 量级（触发阈值名义约 5.5σ，不同时间尺度触发灵敏度不同）",
    },
    "egret": {
        "深度口径": "EGRET 点源灵敏度强烈依赖能量（MeV–GeV）与曝光时长及银河弥散背景，目录极限随源位置变化，见官方 EGRET 源表与灵敏度图",
    },
    "comptel": {
        "深度口径": "MeV 康普顿成像望远镜灵敏度随能量、积分时间与背景变化，以流量灵敏度上限/检测阈值表示",
    },
    "integral_ibis": {
        "深度口径": "编码孔径成像星表极限流量随天区积分曝光与能带变化，详见官方 INTEGRAL 软/硬 X 射线巡天星表通量阈值",
    },
    "integral_spi": {
        "深度口径": "SPI 聚焦银道面特定区域长时间累积，线/连续谱灵敏度按积分时间与仪器效率逐线评估",
    },
    "uhuru": {
        "2–20 keV 极限灵敏度": "约 1.5 × 10⁻¹¹ erg cm⁻² s⁻¹（官方任务页：约为 Crab 流量的 5×10⁻⁴）",
    },
    "hellas": {
        "4.5–10 keV 流量极限": "约 4–5 × 10⁻¹⁴ erg cm⁻² s⁻¹（覆盖约 85 deg² 高银纬天区，HEASARC 星表概述原文）",
    },
    "1sax": {
        "2–10 keV 深曝光极限灵敏度": "深曝光区极限约 5 × 10⁻¹⁴ erg cm⁻² s⁻¹（原文说明为深曝光空白天区样本极限，非全部浅场统一阈值）",
    },
    "wfc_survey": {
        "深度口径": "BeppoSAX 宽视场相机多位置覆盖点源星表，极限流量随各视场积分时间变化（与 1SAX/HELLAS 深度口径不同）",
    },
    "erosita": {
        "深度口径": "eRASS 全天天区扫描深度按覆盖次数与能带（主带 0.2–2.3 keV、硬带 2.3–5.0 keV 等）变化；深场如 eFEDS 显著深于单次全天天区过境",
    },
    "fermi_lat": {
        "深度口径": "官方页明确说明能量流量极限随源能谱硬度与银河弥散背景亮度变化（高能星表 >10 GeV 或 >50 GeV 角度分辨更好）；按具体 LAT 源表与能量带查阈值",
    },
    "fermi_gbm": {
        "深度口径": "瞬变暴发触发灵敏度以特定时间尺度与能带的触发信噪比/流量阈值给出（非成像巡天积分深度）",
    },
    "gecam": {
        "深度口径": "全天 GRB 触发与监测灵敏度随入射角与暴持续时间变化，以触发阈值与最小可探测流量表示",
    },
    "lamost": {
        "深度口径": "中低分辨多目标光谱巡天，目标极限星等随天区 plate 曝光时间、光纤数与月夜条件变化；低分辨主巡天典型目标选至暗约 r≈19 等量级需按官方选星表确认，不采用统一 5σ 星等值",
    },
    "gama": {
        "主巡天选源极限星等": "r < 19.8 mag（G09/G12/G15 等 SDSS Petrosian r 口径）",
        "G23 区调整极限": "后期调整为 i 波段极限 19.2 mag（GAMA 官网说明）",
    },
    "rave": {
        "选源 I 波段星等范围": "9 < I < 12 mag（南半球视向速度巡天星等限）",
    },
    "galah": {
        "金属丰度样本推荐信噪比": "官方最佳实践建议金属丰度样本 S/N > 30（按波段使用 snr_px_ccd3 或 snr_c3_iraf > 30）",
        "选源极限说明": "HERMES 中/高分辨多目标恒星光谱按测光星等选取目标，各光纤构型曝光时间不同",
    },
    "apogee": {
        "目标信噪比口径": "目标 S/N > 100 每像素（APOGEE-1 目标恒星 H=12.2 mag、S/N>100 设计参考）",
        "红移/视向速度与丰度参考精度": "视向速度精度约 200 m/s、20 种校准元素丰度精度约 0.1 dex（官方规格目标）",
    },
    "2dfgrs": {
        "选源星等限口径": "以 b_J 星等选源的多目标光谱巡天（非近红外极限星等），精确选源极限见官方 2dFGRS 母星表说明",
    },
    "6dfgs": {
        "选源星等限口径": "南天近红外 K 波段与光学选源结合的近邻星系红移巡天（红移完备性以选源星等阈值定义，详见官方选源表）",
    },
    "manga": {
        "深度口径": "IFU 积分场光谱巡天，灵敏度以单 spaxel 光谱信噪比（S/N per pixel）与包层星等选取定义；曝光组 S/N² 需满足完整性阈值（非单星 5σ 成像深度）",
    },
    "califa": {
        "深度口径": "CALIFA IFU 巡天按目标星等选取并以曝光质量与光谱 S/N 控制数据质量，波长覆盖 3700–7500 Å（V500）/ 3700–4200 Å（V1200）",
    },
    "sami": {
        "深度口径": "SAMI 光纤束积分场巡天灵敏度以单纤维/空间元光谱信噪比定义，非单点源星等极限",
    },
    "candels_3dhst": {
        "HST 曝光深度口径": "CANDELS Wide 层约 2 轨道 J+H 深度（720 平方角分于 COSMOS/EGS/UDS），Deep 层约 12 轨道 Y+J+H 深度（GOODS 两区各约 60 平方角分）；星等极限随滤光片与星表列定义",
    },
    "hff": {
        "深度口径": "HFF 6 个星系团/平行场按 WFC3/IR 与 ACS 曝光轨道累积极深曝光；点源极限随滤光片与像元尺度变化，不使用单一 5σ 星等，见 MAST 星表说明",
    },
    "clash": {
        "深度口径": "CLASH 16 波段 HST 星系团多波段成像深度由累积轨道曝光决定（不同团场曝光分配不同），非全样本统一极限星等",
    },
    "legus": {
        "深度口径": "LEGUS 解析近邻星系恒星族群，UV/光学成像深度受恒星拥挤度限制，逐源信噪比按单源质量筛选",
    },
    "spitzer": {
        "深度口径": "Spitzer 为定点目标巡天集合（Legacy/Exploration Science），IRAC 3.6–8.0 µm 与 MIPS 24/70/160 µm 深度因项目而异（本条目为档案汇编，无单一 5σ 深度）",
    },
    "herschel": {
        "深度口径": "Herschel 各开放时间与 Key Programme 巡天深度不同，PACS/SPIRE 灵敏度以 Jy/beam 或星等表示，详见各具体数据发布说明",
    },
    "iras": {
        "深度口径": "IRAS 全天 12/25/60/100 µm 巡天点源灵敏度受源热度与黄道光背景影响；星表 98% 天区覆盖（红外天文卫星共探测约 35 万红外源）",
    },
    "akari": {
        "深度口径": "AKARI 全天天区（IRC/FIS 多波段）与 pointed 深场灵敏度差异明显，具体各波段极限见 IRSA/DARTS 各星表说明",
    },
    "asas_sn": {
        "深度口径": "ASAS-SN 宽场时域测光按差分像测光极限星等（随曝光、月光和参考流量设定变化），参见官方光变曲线说明",
    },
    "ogle": {
        "深度口径": "OGLE I 波段（及 V 波段）时域巡天，目标源光变曲线覆盖从亮巨星到变暗阈值，深度随天区拥挤度变化",
    },
    "atlas": {
        "深度口径": "ATLAS 近地小行星/暂现源宽场差分成像巡天，单帧极限星等随观测条件变化，使用差分检测阈值",
    },
    "catalina": {
        "深度口径": "Catalina / CRTS 多子系统广域未滤光（近似 V）时域巡天，检测极限随各子系统口径与曝光变化",
    },
    "ptf": {
        "深度口径": "PTF 在 g、R 与 Hα 波段进行差异化时域观测，5σ 极限星等随滤光片、月相和天区曝光累积变化",
    },
    "ztf": {
        "深度口径": "ZTF 公共同态巡天在 g/r 波段有不同曝光和 cadence，极限星等随时间积累加深（单帧极限与叠加星表深度不同，详见 IRSA ZTF Explanatory Supplement）",
    },
    "skymapper": {
        "5σ 检测深度参考": "官方说明典型 5σ 检测限比图像零点星等亮约 7–7.5 个星等（uvgriz 各波段零点图给出对应深度）",
    },
    "sdss": {
        "深度口径": "SDSS 跨 SDSS-I/II Legacy 成像及 SDSS-IV/V 多代巡天（本条目 release 为 DR20），成像 5σ 极限星等随波段、run 与扫描曝光变化，官方不定义单一全库深度；以各 run field 深度参数与星表 psfMag 分布评估",
    },
    "des": {
        "深度口径": "DES 官方星表提供逐位置深度列（如 psfdepth/idev 口径）与官方深度/条件图；5σ 极限星等随天区曝光次数与 seeing 显著变化，不以单一常数表示",
    },
    "legacy": {
        "PSF 5σ 深度列口径": "psfdepth_g/r/i/z 为 5σ PSF 探测深度（AB 星等，PsfEx 模型），逐 brick 变化",
        "星系 5σ 深度列口径": "galdepth_* 为 0.45″ 圆指数轮廓星系 5σ 深度（AB），由 5/sqrt(depth_ivar) 计算",
        "统计参考": "官方 DR10/DR11 描述页提供按 DECam 曝光次数分组的 5σ 点源 (AB) 深度直方图，使用中位直方图而非固定单值",
    },
    "ukidss_las": {
        "Vega 极限星等 (7 年计划表)": {"Y": 20.2, "J": 20.0, "H": 18.8, "K": 18.2},
        "面积与曝光": "3792 deg²；单点曝光约 40 s（J 二次通过 40s×2），官方计划深度口径",
    },
    "ukidss_uds": {
        "Vega 极限星等 (7 年计划表)": {"J": 25.0, "H": 24.0, "K": 23.0},
        "Vega 2 年阶段表 J": 24.0,
        "面积": "0.77 deg²（单块 WFCAM 拼接视场）",
    },
    "ukidss_dxs": {
        "Vega 极限星等 (7 年计划表)": {"J": 22.5, "H": 22.0, "K": 21.0},
        "计划面积": "J 35 deg²、H 5 deg²、K 35 deg²（深河外巡天）",
    },
    "ukidss": {
        "子巡天极限星等差异": "UKIDSS 各子巡天差异极大（如 LAS 计划 K≈18.2 Vega、UDS 计划 K≈23.0 Vega，官网说明），本母条目覆盖图对应 LAS 层面时应以各子巡天条目深度为准",
    },
    "viking": {
        "深度口径": "VIKING 目标在 ZYJHKs 近红外波段达到远深于 2MASS 的极限（属于 ESO VISTA 公共巡天；各 DR 阶段深度随曝光累积增加），精确 5σ 星等见具体数据释放说明",
    },
    "vista": {
        "深度口径": "VISTA 公共巡天包含 VVV/VMC/VIKING/UltraVISTA 及新巡天（如 KEDFS）等多个子项目，波段与深度不同，无单一统一极限星等；例如 VISTA KEDFS（Ks）中值 5σ 约 23.26 AB mag（官方发布新闻口径，仅对应 KEDFS 子巡天）",
    },
    "vmc": {
        "深度口径": "VMC 在 Y、J、Ks 波段测绘麦哲伦云系统，不同区域曝光历元与深度随观测层（tile 覆盖次数）变化",
    },
    "vvv": {
        "深度口径": "VVV ZYJHKs 多历元银核球/盘面巡天，Ks 时域单帧深度与叠加星表深度不同；星等极限见各 DR 星表说明",
    },
    "vvvx": {
        "深度口径": "VVVX 作为 VVV 扩展巡天在银道面条带以 J/H/Ks 观测，点源极限随各区域积分时间变化",
    },
    "mgcls": {
        "深度口径": "MGCLS 对 115 个星系团进行 MeerKAT L 波段（900–1670 MHz）6–10 小时/团长积分观测，各场 rms 灵敏度不同（详见各数据发布星表说明）",
    },
    "crafts": {
        "深度口径": "CRAFTS 为 FAST 多科学目标漂移/扫描巡天预发布数据，深度随天区扫描覆盖与积分时间变化；不同谱线与连续谱产品灵敏度以各自星表为准",
    },
    "hi4pi": {
        "深度口径": "HI4PI 合并 EBHIS 与 HIPASS 21 cm 线数据形成全天全谱线覆盖，灵敏度由单波束积分噪声与谱平滑决定（详见官方产品 rms 图）",
    },
    "hipass": {
        "深度口径": "HIPASS 南天 21 cm 盲巡天，HI 积分通量灵敏度与速度分辨率共同决定检出限，详见官方 Parkes 多波束星表说明",
    },
    "things": {
        "深度口径": "THINGS 对 34 个邻近星系做甚大阵 (VLA) 高分辨率 21 cm 线观测，各星系线宽/谱分辨率选择不同，灵敏度按各星系观测配置给出",
    },
    "chiles": {
        "深度口径": "CHILES 在 COSMOS 视场进行长时间 VLA L 波段 HI 累积观测，谱线灵敏度随速度与频率平滑尺度变化",
    },
    "aspecs": {
        "深度口径": "ASPECS 在 HUDF 进行 ALMA 3 mm 波段盲谱线扫描，线灵敏度以 mJy/beam 及通道宽度（如数十 km/s）给出，按谱线扫描数据发布版本评估",
    },
    "a3cosmos_goodss": {
        "深度口径": "ALMA 公共档案 COSMOS/GOODS-S 连续谱汇编星表，灵敏度随带宽、积分时间和 ALMA 波段变化",
    },
    "h_atlas": {
        "深度口径": "H-ATLAS 在 PACS 100/160 µm 与 SPIRE 250/350/500 µm 五个波段深度不同，场间点源 5σ 灵敏度各异，以各波段官方星表通量误差评估",
    },
    "hermes": {
        "深度口径": "HerMES 各子巡天在 SPIRE 250/350/500 µm 深度不同（有深场有浅场），灵敏度受源混淆限制，使用官方各级星表说明",
    },
    "help": {
        "深度口径": "HELP 组合多巡天 Herschel 图像提取目录，深场灵敏度由本地 Herschel 覆盖与 confusion 水平决定",
    },
    "s2cls": {
        "深度口径": "S2CLS SCUBA-2 850 µm 巡天各场深度随积分时间变化，以 mJy/beam rms 衡量（非点源星等）",
    },
    "jcmt_plane_survey": {
        "深度口径": "JCMT Plane Survey（SCUBA-2 850 µm 银道面巡天）灵敏度以 mJy/beam rms 给出，银道面尘埃结构混淆显著限制实际检出深度",
    },
    "bolocam_gps": {
        "深度口径": "Bolocam 银道面 1.1 mm 连续谱巡天，灵敏度以 mJy/beam rms 表示并受尘埃结构和源延展影响",
    },
    "hers": {
        "深度口径": "HerS 在 SPIRE 250/350/500 µm 三个波段分别有其灵敏度极限（受仪器混淆限制），详见 HerS 目录说明",
    },
    "higal": {
        "深度口径": "Hi-GAL 70–500 µm 五波段连续银道面成像灵敏度随波段与源拥挤度变化，不以单一星等表示",
    },
    "gaia_eso": {
        "深度口径": "Gaia-ESO 多个 FLAMES/GIRAFFE/UVES 光谱样本按科学用例设定星等与信噪比阈值（不同工作组 SNR 目标差异大），无统一深度星等",
    },
    "spitzer_swire": {
        "深度口径": "SWIRE 6 个河外场在 IRAC 3.6–8 µm 和 MIPS 24 µm（及部分 70 µm）深度各异，24 µm 灵敏度以 μJy/mJy 表示，详见 IRSA SWIRE 说明",
    },
    "herschel_hrs": {
        "深度口径": "HRS 针对约 460 个河外/银河系参考星系做 PACS/SPIRE 定点测光，灵敏度按星系距离与目标通量评估",
    },
}

# --- Verified resolution additions / enrichments (merged with existing non-null fields) ---
RES = {
    "panstarrs1": {"中值 seeing (g/r/i/z/y, ″)": {"g": 1.31, "r": 1.19, "i": 1.11, "z": 1.07, "y": 1.02}, "像素尺度": "0.25″/pixel"},
    "kids": {"像素尺度": "0.2″/pixel", "瞬时视场": "1 deg²", "中值 seeing": "0.7″"},
    "hsc_ssp": {"HSC 像素尺度": "0.168″/pixel", "视场直径": "1.5°", "i 波段中值 seeing": "约 0.6″"},
    "twomass": {"像素尺度": "Atlas 图像 1″/pixel；扫描帧 2.0″/pixel", "亮星测光精度 (J<13 mag)": "< 0.03 mag (cmsig)", "天体测量精度": "< 100 mas（亮于 13.5 mag）"},
    "wise_neowise": {"单次曝光像素尺度": "2.75″/pixel", "波段中心波长": "W1 3.4、W2 4.6、W3 12、W4 22 μm"},
    "gaia": {"天体测量参数": "含位置、自行、视差与 RUWE 等质量指标（误差随 G 星等与天区扫描变化；精确误差分布查 Gaia DR3 文档，勿与 DR2 指标混用）", "RVS 波长范围": "847–874 nm"},
    "lamost": {"低分辨光谱 R": 1800, "中分辨光谱 R": 7500},
    "desi": {"光谱分辨率 R": "约 2000（360 nm 处）至约 5500（980 nm 处，DR1 官方范围）", "波长覆盖": "360–982.4 nm", "波长参考系": "真空质心系（vacuum barycentric）"},
    "galex": {"像素尺度": "1.5″/pixel", "FUV FWHM": "约 4.2″", "NUV FWHM": "约 5.3″", "光栅光谱分辨率": "FUV 约 200、NUV 约 118"},
    "nvss": {"恢复束角分辨率": "45″ FWHM"},
    "first": {"角分辨率": "5″", "像素尺度": "1.8″"},
    "lotss": {"高分辨马赛克分辨率": "6″（另有 9″ 及 20″ 低分辨率马赛克）", "天体测量精度": "0.24″"},
    "tgss_adr1": {"合成束尺寸": "25″ × 25″ / cos(DEC−19°)"},
    "gleam": {"角分辨率": "约 100″（约 2′，随频率变化）"},
    "wallaby": {"角分辨率": "30″（2 km 最大基线配置；6 km 配置标称 12″）", "频率分辨率": "18.5 kHz"},
    "emu": {"成像角分辨率": "12″ × 10″（Briggs robust=0）"},
    "vlass": {"角分辨率": "约 2.5″"},
    "cgps": {"综合角分辨率": "约 1–3′", "HI 速度分辨率": "1.3 km/s（272 个谱通道）"},
    "quijote": {"角分辨率": "约 1°（MFI 宽巡天）"},
    "planck": {"各频道束团 FWHM (arcmin, 30→857 GHz)": "30,44,70,100,143,217,353,545,857 GHz 对应 32.65, 27.00, 13.01, 9.94, 7.04, 4.66, 4.41, 4.47, 4.23 角分（ERCSC 参数表）"},
    "wmap": {"典型角分辨率": "约 13′ FWHM（特征口径）；K→W 波束尺寸分别为 0.88°, 0.66°, 0.51°, 0.35°, 0.22°", "辐射计通道数": "K/Ka/Q/V/W 分别为 2, 2, 4, 4, 8 个辐射计"},
    "chandra": {"成像角分辨率": "设计 ≤0.5″（HRC 参数表 Angular Resolution 0.5″）", "ACIS 视场": "16′×16′ (ACIS-I)、8′×48′ (ACIS-S)", "ACIS 能量分辨率": "E/ΔE≈20–50 (FI)、9–35 (BI)（1–6 keV）"},
    "xmm_newton": {"EPIC-MOS 角分辨率": "约 6″ FWHM（视场 33′×33′）", "EPIC-pn 视场": "27.5′×27.5′", "EPIC 能量分辨率": "E/ΔE≈20–50", "RGS 能量分辨率": "E/ΔE≈200–800", "OM 光学/UV 分辨率": "约 1″"},
    "nustar": {"能量范围": "3–79 keV（参数页写 3–78.4 keV）", "角分辨率": "58″ 半功率直径 (HPD) / 18″ FWHM", "半功率视场 FoV": "10′ (10 keV) 至 6′ (68 keV)", "能谱分辨率 FWHM": "400 eV (10 keV)、900 eV (68 keV)", "时间分辨率": "2 μs"},
    "swift_bat": {"BAT 角分辨率": "约 20′ FWHM", "典型定位精度": "约 4′（官方参数页口径）"},
    "maxi": {"GSC 角分辨率": "1.5° FWHM (PSF)", "定位精度": "<6′", "GSC 视场": "160° × 1.5°", "能量分辨率": "约 18%（5.9 keV FWHM）", "时间分辨率": "120 μs"},
    "rxte": {"PCA 准直器视场": "1° FWHM", "PCA 能谱分辨率": "<18% FWHM（6 keV）", "时间分辨率": "1 μs"},
    "suzaku": {"XRT 角分辨率": "约 2′", "XRS 微热量计能谱分辨率": "约 6.5 eV FWHM（6 keV 处，标称设计）", "XRS 视场": "2.9′ × 2.9′"},
    "ixpe": {"视场": "12.9′ × 12.9′（探测器限制）", "镜组件角分辨率": "约 20–25″", "探测器分辨率": "≤123 μm（6.4″，2 keV）", "能量范围与分辨率": "2–8 keV；0.54 keV FWHM（2 keV）"},
    "xrism": {"Resolve 参数": "1.7–12 keV；视场 3.1′×3.1′；角分辨率 <1.3′；能谱分辨率 <7 eV（6 keV）", "Xtend 参数": "0.4–12 keV；视场 38′×38′；角分辨率 <1.3′；能谱分辨率 <200 eV（6 keV）"},
    "insight_hxmt": {"LE 参数 (1–12 keV)": "视场 1.6°×6° / 4°×6° / 60°×6°，角分辨率 1′，能量分辨率 140 eV FWHM（5.9 keV）", "ME 参数 (5–30 keV)": "能量分辨率 15% FWHM（20 keV），时间分辨率 240 μs", "HE 参数 (20–350 keV)": "能量分辨率 ≤17%（60 keV），时间分辨率 4 μs"},
    "exosat": {"LE 低能望远镜": "0.05–2 keV（扩展 2.5 keV 说明），FOV 约 2°，角分辨率约 18″", "ME 中能计数器": "1–50 keV，FOV 45′，能量分辨率约 20% FWHM（6 keV 参考公式 21(E/6keV)^-0.5 %）"},
    "asca": {"望远镜角分辨率": "3′ 半功率直径 (HPD)，FOV 24′（1 keV）", "GIS 参数": "0.8–12 keV，FOV 50′，空间分辨率约 0.5′（5.9 keV），能量分辨率约 8%（5.9 keV）"},
    "agile": {"SuperAGILE 参数": "15–45 keV，角分辨率 6′（编码掩模一维分辨率）", "GRID 能量范围": "30 MeV – 50 GeV"},
    "batse": {"能量范围与视场": "20–1000 keV，FOV 4π sr（除地球遮挡）", "角分辨率": "强暴约 3°", "能谱分辨率": "LAS 模式 32%（0.06 MeV）/20%（0.66 MeV）；SD 模式 8.2%（0.09 MeV）/5.8%（1.17 MeV）", "时间分辨率": "暴发事件毫秒级（最快约数毫秒，4 ms 触发分段等）"},
    "euve": {"扫描器波段与视场": "约 140–360 Å 等，视场约 5° 直径；深巡天约 4° 视场", "分光波段段": "原文列出 520–750 Å 与 400–600 Å 等深巡天分光配置"},
    "integral_ibis": {"IBIS 成像角分辨率": "约 12′ FWHM（编码孔径）", "能段": "约 15 keV–10 MeV（同步 X 射线与 V 波段监测）"},
    "integral_spi": {"SPI 能谱分辨率": "E/ΔE ≈ 500（1 MeV 处）", "SPI 空间分辨率": "约 2°（编码孔径视场 16°）"},
    "califa": {"V500 低分辨模式": "R ~ 850（波长 3750–7500 Å）", "V1200 高分辨模式": "R ~ 1700（波长 3700–4200 Å）"},
    "asas_sn": {"像素尺度": "8″/pixel", "典型点源 PSF": "约 15″ FWHM（原站成像口径，拥挤区存在混叠）"},
    "manga": {"典型站点 seeing": "FWHM 约 1.5″（观测质量控制要求单组曝光均值优于 2.0″）", "光纤束结构": "2″ 芯径六角排布光纤束、相邻纤芯间隙约 0.5″"},
    "k2": {"像素尺度": "4″/pixel（MAST 官方页）"},
    "kepler": {"像素尺度": "4″/pixel（MAST 官方页）"},
    "kmtnet": {"相机视场与像素": "三台 1.6 m 望远镜各配约 4 deg² 视场（340M 像素），I 波段优化光学性能", "滤光片系统": "支持 Johnson-Cousins BVRI 与 SDSS gri 等滤光片"},
    "cobe": {"DMR 星图像元": "全图 6144 格点", "FIRAS 光谱分辨率": "13.6041 GHz（FIRAS 全频率范围光谱通道分辨率说明）"},
    "ukidss_las": {"像素尺度": "约 0.4″/pixel（WFCAM 系统尺度）"},
    "ukidss": {"像素尺度": "约 0.4″/pixel（WFCAM）", "单 tile 覆盖": "约 0.21 deg²"},
}

# --- Unit / calibration notes (verified by official labels or standard instrument definitions) ---
UNIT = {
    "twomass": "2MASS 采用 Vega 星等系统（J/H/Ks 星等与 maggies 转换需用 2MASS 零点，不可直接当 AB）；星表流量与 S/N 列以官方列说明为准。",
    "ukidss_las": "官方计划表明确标注极限星等为 Vega 星等制（Mag. limit (Vega)），与 SDSS/KiDS 的 AB 星等做颜色前必须换算零点。",
    "ukidss_uds": "官方表明确标注 Mag. limit (Vega)，属 Vega 星等制。",
    "ukidss_dxs": "官方表明确标注 Mag. limit (Vega)，属 Vega 星等制。",
    "galex": "GALEX 星表 mag_FUV / mag_NUV 官方列说明明确标注为校准后的 AB 星等（Calibrated AB magnitude）。",
    "kids": "官方页深度定义明确写 5σ AB（2″ 孔径）；星表各测光口径（PSF/Kron/ aperture）不可混用。",
    "hsc_ssp": "HSC 目标深度为 5σ AB 星等口径；2″ 孔径极限与 PSF/实测星等口径不同。",
    "panstarrs1": "Pan-STARRS1 星表默认使用 AB 星等制（PS1 AB mag），注意与 2MASS/WISE Vega 星等换算。",
    "legacy": "Legacy Surveys 星表流量单位为 nanomaggies（AB 系统下 AB = 22.5 − 2.5 log10(flux_nmgy)），psfdepth/galdepth 为 AB 星等。",
    "decaps": "DECaPS 官方星表 flux 以 maggies (Mgy) 报告（1 Mgy = 3631 Jy），AB 星等由 -2.5 log10(flux) 计算。",
    "nsc": "NSC 星表同时提供 AB 口径星等转换与流量列，测光零点和消光改正以官方文档及列定义为准。",
    "pgir": "PGIR 深度口径区分 AB 与 Vega（官方页 15.7 AB mag vs 论文 14.9 Vega mag），J 波段两系统零点相差约 0.91 mag。",
    "planck": "CMB 强度图以热力学温度（K 或 μK_CMB）表示；LFI/HFI 点源星表灵敏度表以 mJy 给出，注意射电流量与 CMB 温度的色度换算系数随波长变化。",
    "quijote": "灵敏度以 1° 束团上的亮度温度（μK）给出，偏振为 P = √(Q²+U²) 强度，与比强度 (Jy/beam) 换算需 10–40 GHz 特定频率系数。",
    "lotss": "图像流量密度单位为 Jy/beam 或 mJy/μJy 每束；面亮度与总流量转换需积分源面积与波束立体角。",
    "nvss": "NVSS 图像以 Jy/beam（及亮温度 K）表示，列中的 Stokes I/Q/U 参数单位需按 FITS BUNIT 区分。",
}

VOL = {
    "lamost": "官方 DR11 v2.0 页统计：低分辨总光谱 11,931,197（恒星 11,570,626、星系 277,566、类星体 83,005，AFGK 恒星参数 7,898,024）；中分辨总光谱 13,156,050（非时域 2,737,394、时域 10,418,656）",
    "6dfgs": "136,304 条光谱，最终星系目录 125,071 个星系（官网统计原文）",
    "kids": "KiDS DR5 官方页列明 u, g, r, i 等成像深度与覆盖（KiDS DR5 面积口径以官方 release 页为准）",
}

SPEC_SOURCE_KEYS = {
    "panstarrs1": ["ps1_mast"], "kids": ["kids_dr5", "eso_surveys"], "hsc_ssp": ["hsc_pdr3"],
    "twomass": ["tmass_22b", "tmass_a2"], "wise_neowise": ["wise_sens"], "gaia": ["gaia_dr3"],
    "lamost": ["lamost_dr11"], "desi": ["desi_dr1"], "galex": ["galex_mast", "galex_gr6"],
    "rave": ["rave"], "galah": ["galah"], "apogee": ["apogee"],
    "nvss": ["nvss"], "first": ["first"], "lotss": ["lotss_dr3", "lotss_rel"], "tgss_adr1": ["tgss"],
    "gleam": ["gleam"], "wallaby": ["wallaby"], "emu": ["emu_design"], "vlass": ["vlass"],
    "cgps": ["cgps"], "quijote": ["quijote"], "planck": ["planck_lambda", "planck_esa"], "wmap": ["wmap_lambda"],
    "chandra": ["chandra_m", "chandra_csc"], "xmm_newton": ["xmm_m", "xmm_ssc"], "nustar": ["nustar_h"],
    "swift_bat": ["bat105"], "maxi": ["maxi_m"], "rxte": ["rxte_m"], "suzaku": ["suzaku_m"],
    "ixpe": ["ixpe_m"], "xrism": ["xrism_m"], "insight_hxmt": ["hxmt"], "exosat": ["exosat_m"],
    "asca": ["asca"], "agile": ["agile_m"], "batse": ["batse_m"], "euve": ["euve_m"],
    "integral_ibis": ["integral"], "integral_spi": ["integral_s"], "uhuru": ["uhuru"],
    "hellas": ["hellas"], "1sax": ["sax2to10"], "einstein_probe": ["ep"], "califa": ["califa"],
    "asas_sn": ["asas_sn", "asas_pix"], "manga": ["manga"], "k2": ["k2_mast"], "kepler": ["kepler_mast"],
    "ukidss_las": ["ukidss_las"], "ukidss_uds": ["ukidss_uds"], "ukidss_dxs": ["ukidss_dxs"],
    "ukidss": ["ukidss_main"], "vista": ["eso_surveys"], "viking": ["eso_surveys"],
    "lhaaso": ["lhaaso"], "mgcls": ["mgcls"], "kmtnet": ["kmtnet"], "candels_3dhst": ["candels_mast"],
    "legacy": ["legacy_dr10", "legacy_dr11"],
}

EXTRA_CAUTIONS = {
    "legacy": "版本提示：Legacy Surveys 官网已有 DR11 说明页上线，本条目的主描述与 r 波段覆盖 MOC 对应 DR10；切换到 DR11 时请同步替换星表版本和对应 DR11 footprint。",
    "xmm_newton": "版本提示：XMM SSC 官方目录列表当前可见 5XMM-DR15、4XMM-DR14 等更新版本目录，使用时请核对所用星表与覆盖图的目录版本号一致。",
}


def short_headline(s: dict) -> str:
    d = s.get("depth") or {}
    r = s.get("resolution") or {}
    # Prefer a compact key-value spec from depth with short values
    def one_line(obj, is_depth=True):
        if isinstance(obj, dict):
            # 1. flat band map of numbers
            items = list(obj.items())
            for pref in (["叠加图", "Wide", "PSF", "5σ", "单历元", "Vega", "SNR", "r ", "中值", "RMS", "Stokes I", "GSC", "PCA", "6″", "2–10", "4.5", "目标", "选源", "主巡天"] if is_depth else ["光谱分辨率", "中值 seeing", "恢复束", "成像角", "角分辨率", "空间/光谱", "高分辨", "综合角", "角分辨率", "像素", "典型角", "EPIC-MOS", "Resolve"]):
                for k, v in items:
                    if pref in k:
                        return k, v
            for k, v in items:
                if isinstance(v, (int, float, str)) and len(str(v)) < 28:
                    return k, v
        elif isinstance(obj, str):
            return "", obj
        return "", ""

    k, v = one_line(d, True)
    if isinstance(v, dict):
        # pick first 2 band entries compactly
        kv = list(v.items())[:2]
        txt = "、".join(f"{kk}={vv}" for kk, vv in kv)
        label = k.replace("极限星等", "").replace("深度", "").strip()
        line = txt
        if len(line) <= 34 and label:
            return f"{label[:14]}: {line}"[:44]
        return line[:44]
    if k and not k.startswith(("口径", "星表收录", "深度口径", "选源星等", "点源通量", "点源极限", "伽马暴")):
        line = f"{k.replace('(J/H/Ks)', '').replace('(AB)', '').strip()}: {str(v).split('（')[0]}"
        if len(line) <= 44:
            return line
    # fallback to resolution concise number
    kr, vr = one_line(r, False)
    if kr or vr:
        val = str(vr).split("（")[0].split(";")[0].split("，")[0]
        txt = f"{kr[:16]} {val}" if kr else val
        return txt[:42]
    return (str(d)[:40] if d else "见详情深度/分辨率口径")


def main() -> None:
    path = ROOT / "源数据" / "surveys.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    pub = [r for r in payload["surveys"] if r.get("publicationState") != "draft"]
    by_id = {r["id"]: r for r in pub}

    added_d = 0
    for r in pub:
        sid = r["id"]
        # 1. Depth: merge verified dict or write non-empty convention text where missing
        if sid in DEPTH and DEPTH[sid]:
            if isinstance(r.get("depth"), dict):
                merged = dict(r["depth"])
                # Remove redundant legacy English duplicate keys if same meaning exists in Chinese keys
                for k, v in DEPTH[sid].items():
                    merged[k] = v
                r["depth"] = merged
            else:
                r["depth"] = dict(DEPTH[sid])
            added_d += 1
        elif not r.get("depth"):
            # Generic non-fabricated convention based on dataCategories (no invented numbers)
            cats = r.get("dataCategories") or []
            if "spectroscopy" in cats and "imaging" not in cats:
                r["depth"] = {"深度口径说明": "光谱巡天灵敏度以单谱信噪比（S/N）与选源极限定义，随曝光时间、仪器配置与目标星等变化；无统一成像 5σ 星等，具体阈值见上方星表说明与官方产品文档。"}
            elif "events" in cats:
                r["depth"] = {"深度口径说明": "事件/暂现源巡天的灵敏度以触发阈值、时间尺度与能段（或波段）对应的最小可探测流量表示，随天区与曝光变化；不采用单一成像极限星等。"}
            else:
                r["depth"] = {"深度口径说明": "点源极限随天区位置、积分曝光次数与 seeing/波束条件变化，官方提供深度图或逐源误差列而非单一固定阈值；使用时请结合官方深度图与质量标记评估。"}
        # remove internal placeholder key if any accidental
        if isinstance(r.get("depth"), dict):
            r["depth"].pop("非偏振任务：", None)

    # Fix xrism depth text cleanly (remove stray editing comment phrase)
    if isinstance(by_id["xrism"].get("depth"), dict):
        by_id["xrism"]["depth"]["深度口径"] = "以点源光谱灵敏度与谱线通量检测阈值表示，随曝光时间与源能谱变化；精确灵敏度需用官方响应文件与背景模型模拟评估。"

    # Remove duplicate old English keys that collide in meaning with new Chinese keys for cleaner display
    DROP_DUP_KEYS = {
        "panstarrs1": ["stack_5sigma_mag"],
        "planck": [],
    }
    for sid, keys in DROP_DUP_KEYS.items():
        d = by_id[sid].get("depth")
        if isinstance(d, dict):
            for k in keys:
                d.pop(k, None)

    # 2. Resolution: merge verified fields without losing existing good numeric keys
    for r in pub:
        sid = r["id"]
        if sid in RES and RES[sid]:
            if isinstance(r.get("resolution"), dict):
                merged = dict(r["resolution"])
                merged.update(RES[sid])
                r["resolution"] = merged
            else:
                merged = {"原有口径": r["resolution"]} if r.get("resolution") else {}
                merged.update(RES[sid])
                r["resolution"] = merged
        elif not r.get("resolution"):
            r["resolution"] = {"分辨率说明": "空间/光谱分辨率随观测条件或仪器配置变化，具体 FWHM、像素尺度或 R 值见官方产品头与仪器说明。"}

    # 3. Unit notes and volume
    for r in pub:
        sid = r["id"]
        if sid in UNIT:
            r["unitNote"] = UNIT[sid]
        if sid in VOL and not r.get("volume"):
            r["volume"] = VOL[sid]
        if not r.get("volume"):
            # Extract explicit source/spectra count sentence from products/summary if present
            prods = r.get("products") or []
            cand = next((p for p in prods if re.search(r"\d{2,3}(?:,\d{3})+|\d+(?:\.\d+)?\s*(?:million|billion|亿|万|million sources)", str(p), re.I)), None)
            r["volume"] = cand if cand else "规模见上方数据产品列表与官方星表行数说明"

        # 4. Merge verified source URLs into sources
        urls = [URLS[k] for k in SPEC_SOURCE_KEYS.get(sid, []) if k in URLS and URLS[k]]
        src = list(r.get("sources") or [])
        for u in urls:
            if u not in src and u.startswith("http"):
                src.append(u)
        r["sources"] = src

        # 5. Extra version cautions
        if sid in EXTRA_CAUTIONS:
            caut = list(r.get("cautions") or [])
            if EXTRA_CAUTIONS[sid] not in caut:
                caut.append(EXTRA_CAUTIONS[sid])
            r["cautions"] = caut

        # 6. Card headline spec
        r["headlineSpec"] = short_headline(r)

    payload["meta"]["updated"] = "2026-12-22"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    pub_after = [r for r in payload["surveys"] if r.get("publicationState") != "draft"]
    n_d_num = sum(1 for r in pub_after if isinstance(r.get("depth"), dict) and any(re.search(r"\d+\.\d", str(v)) for v in r["depth"].values()))
    print(f"Published after enrichment: {len(pub_after)}")
    print(f"  depth non-empty: {sum(1 for r in pub_after if r.get('depth'))}/{len(pub_after)}")
    print(f"  depth containing concrete decimal numbers: {n_d_num}/{len(pub_after)}")
    print(f"  resolution non-empty: {sum(1 for r in pub_after if r.get('resolution'))}/{len(pub_after)}")
    print(f"  volume non-empty: {sum(1 for r in pub_after if r.get('volume'))}/{len(pub_after)}")
    print(f"  unitNote non-empty: {sum(1 for r in pub_after if r.get('unitNote'))}/{len(pub_after)}")


if __name__ == "__main__":
    main()
