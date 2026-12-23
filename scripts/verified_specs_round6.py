#!/usr/bin/env python3
"""Round 6 primary-source parameter supplements and DOI integrity fixes (2026-12-23).

All constants in this module were read directly from original PDF full texts downloaded from
arXiv (explicit version IDs verified against <arxiv:doi> via export.arxiv.org API and publisher
bibliographic metadata via doi.org CSL content negotiation), or from ESO's official VHS DR5
release description PDF (releaseDescriptions/144). Official survey archive pages were also
fetched (HTTP 200) to confirm archive URLs and catalog-specific warnings.

Applied by apply_verified_specs.py at the end of main() (idempotent).
"""
from __future__ import annotations

from typing import Any, Callable


def _merge_urls(existing: list | None, remove_substrs: tuple[str, ...] = (), add: list[str] | None = None) -> list[str]:
    out: list[str] = []
    for u in existing or []:
        if not isinstance(u, str):
            continue
        low = u.lower()
        if any(b.lower() in low for b in remove_substrs):
            continue
        if u not in out:
            out.append(u)
    for u in add or []:
        if u and u not in out:
            out.append(u)
    return out


def _prov(text: str) -> dict[str, str]:
    return {"文献与版本说明": text}


# Explicit per-survey unitNotes for entries that previously inherited the optical-spectroscopy
# (Angstrom / optical star-magnitude) template via default_unit_note (radio/X-ray/mm surveys).
UNITNOTE_FIX: dict[str, str] = {
    "nustar": (
        "NuSTAR 能段单位为 keV（工作能段 3–79 keV，具体产品常用子能段以文件/表说明为准），点源灵敏度与积分流量单位 erg cm⁻² s⁻¹（能量流量），"
        "微分流量密度为 erg cm⁻² s⁻¹ keV⁻¹；光子流量 ph cm⁻² s⁻¹ 或 ph cm⁻² s⁻¹ keV⁻¹ 依赖幂律谱指数假设，不可与能量流量混用。"
        "计数率 counts s⁻¹ 受有效面积、遮光活时（livetime）与背景扣除影响；3σ 点源灵敏度（如 1 Ms 2×10⁻¹⁵ erg cm⁻² s⁻¹ @ 6–10 keV）不是 5σ 口径。"
    ),
    "vlass": (
        "VLASS 连续谱图与源表流量密度单位为 Jy/beam、mJy/beam 或 μJy/beam（1 mJy = 10³ μJy = 10⁻³ Jy），峰值流量密度与积分总流量（mJy）不可混用；"
        "Stokes I、Q、U 与偏振流量 P 单位一致，而偏振度 Π 常以百分比（%）表示、偏振角单位为度。70 μJy/beam 是叠加图 1σ 设计目标 rms（非单源 5σ 检出阈值），"
        "实际检出下限还受局部 rms 与星表选择阈值限制；2–4 GHz S 波段边缘主波束衰减会使不同频率处有效流量极限不同。"
    ),
    "alfalfa": (
        "ALFALFA 为 Arecibo 21 cm H I 谱线巡天：谱线流量密度单位 mJy（或 mJy/beam，单波束点源近似），单通道 rms 必须注明对应信道宽度（如 1.6 mJy/channel 参考口径）；"
        "积分 H I 流量单位为 Jy km s⁻¹，H I 质量单位为 M⊙，线宽 W50/W20 单位 km s⁻¹（区分仪器致宽修正前后），H I 柱密度单位 cm⁻²。"
        "亮温度（K）与流量密度（Jy）之间换算依赖波束立体角/系统标定，不可跨望远镜当作固定常数。"
    ),
    "hipass": (
        "HIPASS 网格立方体以亮温度（K）标度为主（具体 T_A* / T_mb 口径以立方体 FITS 头为准），源星表（如 HICAT）给出峰值流量密度（mJy/beam 或 Jy/beam）与积分流量（Jy km s⁻¹）；"
        "单通道 rms（如重网格图约 13.3 mJy 口径）随平滑信道宽度变化，跨文献比较时必须对齐信道宽度与网格化波束。"
        "K 与 Jy/beam 的换算依赖波束立体角与标定常数，不是全频段通用常数；H I 柱密度单位 cm⁻²。"
    ),
    "wallaby": (
        "WALLABY H I 21 cm 谱线立方体单通道噪声单位为 mJy/beam（0.7 mJy 对应 0.1 MHz 带宽口径），柱密度灵敏度单位 cm⁻²（1.7×10¹⁹ cm⁻² 对应 0.1 MHz 带宽）；"
        "频率信道间隔（kHz/MHz）与速度信道宽度（km/s）一一对应但随参考频率变化（如 18.5 kHz ↔ z=0 约 3.9 km/s），平滑或改变信道宽度后 rms 随之变化（白噪声下近似 ∝ Δv^(-1/2)）。"
        "积分 H I 流量为 Jy km s⁻¹，H I 质量为 M⊙；合成波束 FWHM（角秒）与流量/beam 不可分割。"
    ),
    "askap_flash_pilot": (
        "ASKAP FLASH 为 H I 21 cm 吸收与发射谱线巡天：谱线流量密度单位 mJy/beam，连续谱参考流量为 mJy 或 mJy/beam（核对是否已按波束归一）；"
        "吸收线光深 τ 无量纲，速度积分光深 ∫τ dv 单位 km s⁻¹，积分线强单位 mJy/beam·km s⁻¹ 或 Jy km s⁻¹。H I 柱密度 N_HI（cm⁻²）换算依赖自旋温度 T_s 与源覆盖因子 C_f 假设，"
        "不同假设的柱密度上限不可直接混比；单通道 rms 数值必须同时注明 Δv（km s⁻¹）信道宽度与合成波束大小。"
    ),
    "xgass": (
        "xGASS 为 Arecibo 单天线 H I 21 cm 观测：积分 H I 流量及流量误差单位 Jy km s⁻¹（1 Jy = 10³ mJy），单通道平滑谱 rms 列单位为 mJy（论文 Table A1 第 10 列，在无信号与 RFI 区测量）；"
        "H I 质量与上限 log M_HI 以太阳质量 M⊙ 计，气体占比为无量纲比值 M_HI/M⋆。非探测上限按 200 km s⁻¹ 线宽平滑至半宽（100 km s⁻¹）的 5σ 定义，"
        "宽线星系或改用其他线宽积分时 5σ 上限不可直接套用同一数值。"
    ),
    "insight_hxmt": (
        "Insight-HXMT（慧眼）LE/ME/HE 三载荷能段单位均为 keV（LE 1–12、ME 5–30、HE 20–350 keV，总标称 1–350 keV）；能量流量单位 erg cm⁻² s⁻¹，"
        "微分谱流量密度为 erg cm⁻² s⁻¹ keV⁻¹（或光子流量 ph cm⁻² s⁻¹ keV⁻¹，与谱模型相关）；计数率单位 counts s⁻¹（部分时变分析用 Crab 相对刻度，非绝对能量流量）。"
        "给定能段、准直器视场（FOV）与积分时间共同决定检出灵敏度，某一能段/指向的极限不可当作全 1–350 keV 统一阈值。"
    ),
    "cgps": (
        "CGPS 不同子巡天单位体系不同：H I 21 cm 面亮度图以亮温度 K 计（噪声以 K rms 表示），连续谱图可用 K 或 Jy/beam（依赖波束温度标定口径），偏振星表流量密度用 Jy/beam 或 mJy/beam；"
        "偏振强度与偏振度（%）单位不同，旋转量 RM 单位 rad m⁻²。H I 速度分辨率（km s⁻¹）与频率信道间隔（kHz/MHz）成正比；"
        "H I（GHz 波段）与 408 MHz 连续谱角分辨率不同，跨波段比较或做温度/流量比值前须匹配空间波束与单位。"
    ),
    "1sax": (
        "1SAX（BeppoSAX/MECS 2–10 keV）极限灵敏度与星表流量单位均为能量流量 erg cm⁻² s⁻¹（在指定 2–10 keV 能段积分），不是光子流量 ph cm⁻² s⁻¹，也不是流量密度 erg cm⁻² s⁻¹ keV⁻¹；"
        "计数率（counts s⁻¹）换算为能量流量依赖有效面积与能谱模型。星表中各源极限随所在视场曝光时间变化（如深曝光区约 5×10⁻¹⁴ erg cm⁻² s⁻¹ 属深场子样本口径），"
        "不要把子样本极限当作全星表统一阈值。"
    ),
    "hellas": (
        "HELLAS 为 BeppoSAX/MECS 硬 X 射线巡天：积分能段（4.5–10 keV，摘要记 5–10 keV）能量流量单位 erg cm⁻² s⁻¹（如极限 4–5×10⁻¹⁴ erg cm⁻² s⁻¹），"
        "与光子流量 ph cm⁻² s⁻¹ 或微分流量密度 erg cm⁻² s⁻¹ keV⁻¹ 不同；星表硬度比（hardness ratio）为不同子能段计数值之比（无量纲），计算光子指数/吸收柱密度须用仪器响应。"
        "曝光时间（典型 30–100 ks）与离轴角改变有效面积和背景，单点流量极限随天区变化。"
    ),
    "chiles": (
        "CHILES H I 谱线立方体以流量密度单位 mJy/beam（或 μJy/beam，1 mJy = 10³ μJy）每信道给出，单通道 rms 必须同时给出信道宽度（kHz 或 km s⁻¹）；"
        "干涉阵流量/beam 换算为亮温度 K 需要合成波束立体角，积分 H I 流量为 Jy km s⁻¹，H I 柱密度 N_HI 单位 cm⁻²（如 Pilot 典型 1σ 约 (5–7.5)×10¹⁹ cm⁻²），质量单位 M⊙。"
        "CHILES VERDES 是连续谱/变源子项目，其连续谱 μJy 深度与 H I 谱线每信道 mJy rms 属于不同观测量，不可混用。"
    ),
    "aspecs": (
        "ASPECS 连续谱图灵敏度单位 μJy beam⁻¹（如 Band 3 3.8、Band 6 12.7 μJy beam⁻¹），谱线数据立方体单信道噪声为流量密度/beam（常按 mJy/beam 或 μJy/beam 标度，须核对平滑后信道宽度 MHz 或 km s⁻¹）；"
        "积分线通量 SΔv 单位 Jy km s⁻¹，与积分线亮度温度 K km s⁻¹ 不同；点源峰值（Jy/beam）与延展源积分流量（Jy）不可混用。"
        "不同 ALMA 波段比较灵敏度时应统一到参考频率并按谱指数换算（毫米/亚毫米波不可直接用光学星等表示）。"
    ),
    # Upgrade existing generic or approximate unitNotes on enriched VISTA / X-ray / optical entries:
    "vhs_dr5": (
        "VHS DR5 VIRCAM 星表原生星等（如 AperMag3）为 Vega 系统，而官方 DR5 5σ 点源深度表（Table 3）给出的极限为 AB 星等；"
        "换算 m_AB = m_Vega + C，CASU v1.5 管线 C(Y,J,H,Ks) = (0.600, 0.916, 1.366, 1.827)，v1.3 为 (0.618, 0.937, 1.384, 1.839)（DR5 发布说明 §4.3.3）。"
        "数值读自 ESO 官方 DR5 发布说明 PDF（2020-03-17，https://www.eso.org/rm/api/v1/public/releaseDescriptions/144）与 ESO 目录页 qi/290。"
    ),
    "vmc": (
        "VMC（VISTA）星表星等为 Vega 自然星等系统（Y、J、K_s 滤波器）；DR7 PSF 星表星等已对齐 VDFS 定标但未做消光改正，且 PSF 星表的 IAUNAME 可能不唯一（DR7 论文 §4）。"
        "文中 S/N=10 设计极限（Y=21.9/J=21.4/Ks=20.3 Vega）与人工星 80%/50% 完备度星等均为特定口径，不可当作统一 5σ 极限混用。星表行数引用时请写明 vmc_dr7.source 或 psfsource。"
    ),
    "vvv": (
        "VVV 星表星等为 VISTA/VIRCAM 自然（Vega 标定）星等系统，未做红化/消光改正（银心方向消光可达数星等，A_Ks 与 A_V 不可混用）；"
        "孔径星表（CASU VDFS aperMag）与 PSF 拟合星表（DoPHOT/专用管线）在拥挤区深度与完备度差异显著，上文数值均已标明来自 DR1 或 PSF 星表论文，非 VVV DR4 统一 5σ 常数。"
    ),
    "iphas": (
        "IPHAS DR2 星表星等均为 Vega 系统（不是 AB），平均 5σ 探测极限为 r = 21.2、i = 20.0、Hα = 20.3 mag；单历星表曝光时间 r/i/Hα 分别为 30/10/120 s。"
        "数值读自 arXiv 预印本 1406.4862v2（正式发表 Barentsen et al. 2014, MNRAS 444, 3230–3257, DOI 10.1093/mnras/stu1651），"
        "网站 overview 的约整深度（约 21/20/20 mag）与中值 seeing 1.2″ 为巡天目标概括值，DR2 星表实测见 depth/resolution 表。"
    ),
    "grs": (
        "GRS ¹³CO(1–0) 数据立方体亮度温度注意区分天线温度 T_A* 与主波束温度 T_mb：论文给出 T_mb = T_A* / η_mb，主波束效率 η_mb = 0.48（由行星观测定标，§2.5），"
        "摘要典型 1σ rms σ(T_A*) ≈ 0.13 K 是天线温度口径（对应 T_mb 约 0.27 K）。积分强度单位 K km s⁻¹；比较噪声时必须注明速度信道宽度（0.21 km s⁻¹ 平滑分辨率口径）。"
    ),
}


def apply_round6(surveys: list[dict[str, Any]], by_id: dict[str, dict[str, Any]], uniq: Callable) -> None:
    for sid, un in UNITNOTE_FIX.items():
        if sid in by_id and un:
            by_id[sid]["unitNote"] = un

    # ------------------------------------------------------------------
    # 1. SEDIGISM: fix wrong English full name, wrong DOI, wrong ESO archive,
    #    wrong longitude coverage (-50..+40 -> real DR1 -60..+18 & 29..31),
    #    and fill exact DR1 constants from MNRAS DR1 paper & A&A Paper I.
    # ------------------------------------------------------------------
    if "sedigism" in by_id:
        s = by_id["sedigism"]
        s["name"] = "Structure, Excitation and Dynamics of the Inner Galactic InterStellar Medium"
        s["nameZh"] = "内银河星际介质结构、激发与动力学巡天（SEDIGISM）"
        s["aliases"] = uniq([
            "SEDIGISM",
            "Structure, Excitation and Dynamics of the Inner Galactic InterStellar Medium",
            "Structure, excitation, and dynamics of the inner Galactic interstellar medium",
        ])
        s["wavelength"] = "¹³CO(2–1) 220.3987 GHz 与 C¹⁸O(2–1) 219.5604 GHz（SHeFI 总频段 217–221 GHz）"
        s["originalGoal"] = (
            "Map molecular gas in the inner Galactic plane with APEX (¹³CO and C¹⁸O J=2–1 and other lines in 217–221 GHz) "
            "to study the structure, excitation and dynamics of the inner Galactic ISM."
        )
        s["summary"] = (
            "SEDIGISM DR1 provides APEX ¹³CO(2–1) and C¹⁸O(2–1) spectral-line cubes (78 + 78 cubes) "
            "covering ~84 deg² of the inner Galactic plane at 30″ angular resolution."
        )
        s["coverage"] = (
            "DR1: main band −60° ≤ l ≤ 18° (300°–360° and 0°–18°), |b| ≤ 0.5° (78 deg²), plus W43 (+29° to +31°, 2 deg²), "
            "CMZ latitude extension (358° ≤ l ≤ 1.5°, |b| ≤ 1°) and local Nessie/RCW 120 latitude extensions (~84 deg² total). "
            "18° < l < 29° is NOT in DR1."
        )
        s["release"] = "DR1 (Schuller et al. 2020, MNRAS 500, 3064); survey ongoing"
        s["areaLabel"] = "DR1 约 84 deg²"
        s["access"] = ["https://sedigism.mpifr-bonn.mpg.de"]
        s["sources"] = _merge_urls(
            s.get("sources"),
            remove_substrs=("202038879", "archive.eso.org"),
            add=[
                "https://doi.org/10.1093/mnras/staa2369",
                "https://arxiv.org/abs/2012.01527",
                "https://doi.org/10.1051/0004-6361/201628933",
                "https://arxiv.org/abs/1701.04712",
                "https://sedigism.mpifr-bonn.mpg.de",
            ],
        )
        s["mapSource"] = ["https://doi.org/10.1093/mnras/staa2369"]
        s["quickStart"] = [
            "访问 MPIfR SEDIGISM 服务器 https://sedigism.mpifr-bonn.mpg.de（2026-12-23 实测 HTTP 200，跳转到密码保护说明页 auth-info.html，按页面提示向项目组 sedigism.pmt 邮箱申请凭据）；不要去 ESO Science Archive 查找。",
            "下载 DR1 的 ¹³CO(2–1) 与 C¹⁸O(2–1) 分块立方体（每块约 2°×1°、相邻块间隔 1° 有重叠；注意 18°–29° 不在 DR1 内，W43 在 +29°–31°）。",
            "读取 FITS BUNIT 与 CDELT3 核对亮度温度单位（T_mb，K）与 0.25 km s⁻¹ 平滑信道宽度；拼接重叠天区时按各块 rms（典型 0.8–1.0 K T_mb）加权并避开已知基线波纹/吸收伪影场。",
        ]
        s["depth"] = {
            "典型 1σ 噪声 rms (T_mb)": "0.8–1.0 K T_mb（DR1 Table 2 标称每 0.25 km s⁻¹ 平滑信道的主波束温度 1σ 噪声，摘要同口径）",
            "速度分辨率与速度覆盖": "原生速度分辨率 0.1 km s⁻¹，标称平滑后速度分辨率 0.25 km s⁻¹；CO 同位素立方体速度范围 −200 至 +200 km s⁻¹（其他非 CO 谱线按 Paper I 重采样至 0.5 km s⁻¹ 信道、范围约 ±300 km s⁻¹）",
            "巡天面积与 DR1 经度结构": "DR1 总面积约 84 deg²：主体 −60° < l < 18°、|b| < 0.5°（正文 §2.1 给出主带 78 deg²）与 29° < l < 31°（W43，2 deg²）两段（Table 2）；另含银心 CMZ 358° ≤ l ≤ 1.5° 扩至 |b| ≤ 1°、Nessie 338°–339° 下延至 b=−0.75°、RCW 120（l≈348°）上延至 b=+0.75°；18°–29° 未纳入 DR1",
            "观测频率与立方体数量": "SHeFI (APEX-1) 接收机 217–221 GHz（瞬时带宽 4 GHz）；DR1 公开发布 78 个 ¹³CO(2–1) 立方体与 78 个 C¹⁸O(2–1) 立方体（中心 l 间隔 1°，相邻块重叠 1°），谱线静止频率 220.3987 GHz 与 219.5604 GHz",
            "主波束效率与亮度温度标度": "主波束效率 η_mb = 0.75（Table 2）；灵敏度与 rms 均基于主波束温度 T_mb（T_mb = T_A* / η_mb）",
            **_prov("全部数值读自 arXiv 预印本 2012.01527v1（https://arxiv.org/abs/2012.01527，DR1 论文 MNRAS 排版预印本，内文标注 https://doi.org/10.1093/mnras/staa2369，正式发表 Schuller et al. 2020, MNRAS 500, 3064–3082）与 1701.04712v1（Paper I，A&A 601, A124, DOI 10.1051/0004-6361/201628933，rest 频率读自其谱线表）；正式 DOI 与 arXiv ID 均经 arXiv API 和 doi.org CSL 核对。"),
        }
        s["resolution"] = {
            "角分辨率 (FWHM)": "30″（DR1 数据立方体的最终角分辨率 FWHM；Paper I 说明观测波束约 28″、最终立方体平滑至 30″）",
            "空间像素尺度": "9.5″/pixel（DR1 发布立方体像素尺寸，DR1 论文 §2.1 原文）",
            "谱线速度信道分辨率": "原生 0.1 km s⁻¹；公开发布标称平滑信道 0.25 km s⁻¹（典型 rms 对应此信道宽度）",
            "频率覆盖与瞬时带宽": "217–221 GHz，4 GHz 瞬时带宽",
        }
        caut = list(s.get("cautions") or [])
        for c in [
            "重要更正（2026-12-23 审核）：旧条目误写英文全名 Southern External Galaxy Infrared Milky Way Survey，误挂 ESO 档案（archive.eso.org）与白矮星论文 DOI 10.1051/0004-6361/202038879；实际 SEDIGISM 为 APEX 毫米波分子线巡天，DR1 正式 DOI 为 10.1093/mnras/staa2369（MNRAS）。",
            "MPIfR 下载站当前非匿名直接下载：https://sedigism.mpifr-bonn.mpg.de 实测跳转 auth-info.html（2026-12-23 HTTP 200），页面注明需联系 sedigism.pmt 邮箱获取用户名与密码。",
            "覆盖边界非简单矩形：DR1 在 l = 18°–29° 有空缺，且银心 CMZ、Nessie、RCW 120 有局部纬度扩展；覆盖图为依据论文 Table 2 与 §2.1 数值区间重绘的示意边界（非逐 tile MOC）。",
        ]:
            if c not in caut:
                caut.append(c)
        s["cautions"] = uniq(caut)

    # ------------------------------------------------------------------
    # 2. VHS DR5: official ESO DR5 release description PDF (Table 3 etc.)
    # ------------------------------------------------------------------
    if "vhs_dr5" in by_id:
        s = by_id["vhs_dr5"]
        s["sources"] = _merge_urls(s.get("sources"), add=[
            "https://www.eso.org/rm/api/v1/public/releaseDescriptions/144",
            "https://doi.org/10.18727/archive/57",
        ])
        s["depth"] = {
            "总体中位 5σ 点源深度 (AB)": "Y=21.13, J=20.82, H=20.52, Ks=19.99 mag（ESO DR5 发布说明 Table 3 All 行精确值；摘要约写为 21.1/20.8/20.5/20.0）",
            "ATLAS 天区中位 5σ (AB)": "Y = 21.13, J = 20.80, H = 20.31, Ks = 19.98 mag（Table 3 ATLAS 列 All 行）",
            "DES / 南银冠深场中位 5σ (AB)": "J = 21.41, H = 20.73, Ks = 20.33 mag（Table 3 DES 列 All 行；对应南银冠约 4,500 deg² 深场、120–240 s J 曝光口径）",
            "GPS 银面成分中位 5σ (AB)": "J = 20.65, Ks = 19.87 mag（Table 3 GPS 列 All 行；银面 GPS 区比高银纬浅）",
            "Vega 与 AB 换算系数": "星表原生星等为 Vega；m_AB = m_Vega + C。CASU v1.5 管线 C(Y,J,H,Ks) = (0.600, 0.916, 1.366, 1.827)，CASU v1.3 为 (0.618, 0.937, 1.384, 1.839)（发布说明 §4.3.3）",
            "相对 2MASS/DENIS 深度增益": "在 J 与 Ks 波段深约 4 个星等（Datalab VHS 页口径：流量深约 40 倍；ESO DR5 发布说明摘要表述为约 30 倍），各天区中位 5σ 值按上方分区/成分口径使用",
            **_prov("全部 5σ 与换算常数读自 ESO 官方 VHS DR5 发布说明 PDF（Version 0.6, 2020-03-17, Data Providers: Estelle Pons, Richard McMahon 等，https://www.eso.org/rm/api/v1/public/releaseDescriptions/144，本机下载 200 并提取全文）及 ESO 官方目录页 https://www.eso.org/qi/catalog/show/290（200，含 ESO 数据 DOI 10.18727/archive/57 与 Messenger 引用 2013Msngr.154...35M）；巡天引用综述为 McMahon et al. 2013, The Messenger 154, 35。"),
        }
        s["resolution"] = {
            "像素尺度": "0.339″/pixel（VIRCAM 探测器平均天球像素尺度，DR5 发布说明仪器描述原文 mean celestial scale of 0.339” per pixel；tile 由 6 个 pawprint 无缝拼接）",
            "地面像质 / seeing": "地面 seeing 限制，逐 tile 变化；ESO DR5 发布说明 §6.2 用 Figure 9 给出全体及 ATLAS/DES/GPS 各成分 tile seeing 累积分布（正文未给出单一中位 seeing 常数，定量模拟请查图像/星表 FWHM 相关元数据）",
            "位置参考架与系统偏差": "与 ICRS VLBI 射电参考架比对（DR5 Table 1：5,034 个参考源，平均偏差极小、统计不确定度约 0.1″ 量级，详见原表）；老 tile 的 ZPN→TAN 系统误差见 cautions",
        }
        s["volume"] = (
            "DR5 含 11,370 个 tile 级多波段星表，基于 3,226 个 Y、11,332 个 J、1,961 个 H、11,326 个 Ks 波段 tile（观测自 2009-11-04 起跨约 8 年）；"
            "Ks 波段覆盖 16,684 deg²（发布说明 Fig. 5），ESO qi/290 列出星表天区立体角 16,729.1 deg²、记录数 1,374,207,485 行（Datalab vhs_dr5.vhs_cat_v3 同为 1,374,207,485 行、Y/J/H/Ks 四波段孔径测光）。"
        )
        caut = list(s.get("cautions") or [])
        for c in [
            "老 tile WCS 系统误差（ESO DR5 说明 §6.3）：2012-08-01（ESO P89 起）之前观测的 tile 产品受内部 ZPN→TAN 定义缺陷影响，存在约 100 mas 量级系统偏差；此后观测已修正，pawprint 产品不受影响。",
            "单波段检出污染警告（§6.4）：亮星衍射环/滤光片鬼影、卫星/飞机轨迹及 Detector#16 等局部坏区会产生单波段伪源，官方明确强调未经图像目检不要把单波段检出当真源；≥2 波段匹配检出更可靠。",
            "重叠区重复条目：星表按 PRIORSEC 标志区分唯一/主源（0）与重叠区重复/次源（非 0，ESO qi/290 第 11 列说明），做源计数或统计密度时应按主源去重。",
        ]:
            if c not in caut:
                caut.append(c)
        s["cautions"] = uniq(caut)

    # ------------------------------------------------------------------
    # 3. VMC: DR7 completeness & FWHM (Cioni+2025 A&A 699 A300) + Strategy I
    # ------------------------------------------------------------------
    if "vmc" in by_id:
        s = by_id["vmc"]
        s["sources"] = _merge_urls(s.get("sources"), add=[
            "https://doi.org/10.1051/0004-6361/202554254",
            "https://arxiv.org/abs/2504.20694",
            "https://doi.org/10.1051/0004-6361/201016137",
            "https://arxiv.org/abs/1012.5193",
        ])
        s["depth"] = {
            "PSF 80% 完备星等": "Y=21.34, J=21.07, Ks=20.31 mag（Table 5 人工星 80% 恢复率均值，标准差 ±1.21/±1.17/±1.05 mag；仅 VMC 本征 tiles，不含附加项目）",
            "PSF 星表人工星 50% 完备星等": "Y = 22.24 ± 0.97, J = 21.86 ± 1.03, Ks = 20.87 ± 0.91 mag（DR7 论文 Table 5，同一人工星完备度口径）",
            "设计灵敏度极限 (S/N=10, Vega)": "Y = 21.9, J = 21.4, Ks = 20.3 mag（VMC Survey I Table 1 设计总灵敏度，明确标注总 S/N = 10，不是 5σ；中央波长 1.02 / 1.25 / 2.15 μm）",
            "单历元灵敏度与饱和限": "单历元预测极限 Y = 21.3, J = 20.8, Ks = 18.9 mag（对应 S/N 5.7 / 5.9 / 2.9）；饱和极限 Y = 12.9, J = 12.7, Ks = 11.4 mag（Vega 系统，Survey I Table 1）",
            "曝光配置": "DR7 每 tile 在 Y、J 各至少 2 个 OB（对应每像素 800 s 口径）、Ks 至少 11 个 OB（750 s/像素），另有半曝光的 YJ/JKs/YKs 浅层观测对（Datalab DR7 页）；Survey I 设计总曝光为 Y=2400 s、J=2400 s、Ks=9000 s（3/3/12 历元，Table 1）",
            "PSF 星表相对孔径星表深度": "PSF 拟合测光星表比 VDFS 孔径星表平均深数等（DR7 正文示例 tile 约深 2 mag，密集区尤明显，具体随拥挤度与波段变化）",
            **_prov("80%/50% 完备度、像质 FWHM、面积与星表口径读自 arXiv:2504.20694v1（https://arxiv.org/abs/2504.20694，正式发表 Cioni et al. 2025, A&A 699, A300, DOI 10.1051/0004-6361/202554254，与 Datalab vmc_dr7 同版本）；S/N=10 设计灵敏度与饱和限读自 arXiv:1012.5193v2（Cioni et al. 2011, A&A 527, A116, DOI 10.1051/0004-6361/201016137）。以上 DR 版本与口径已逐项标注，不与非 DR7 星表混用。"),
        }
        s["resolution"] = {
            "实测像斑 FWHM (均值±离散)": "Y = 1.04 ± 0.09″, J = 0.97 ± 0.07″, Ks = 0.92 ± 0.07″（DR7 论文 Table 1 合并质量参数，统计排除了未完整拼接或 pawprint 间零点差 ≥0.1 mag 的单帧；对应 2,431 个合格 tile 图像的观测统计；巡天设计最佳像质可达 0.6–0.7″）",
            "像素尺度": "0.339″/pixel（Survey I Table 1 标称值；Datalab VMC 页与仪器标称记 0.34″/pixel）",
            "PSF 星表质量说明": "Datalab vmc_dr7.psfsource 为 PSF 拟合星表（156,702,048 行），vmc_dr7.source 为波段合并源表（71,898,188 行）；PSF 星表源数多于 VDFS 孔径源（示例 tile 约多一倍），但其 IAUNAME 不保证唯一（DR7 §4）",
        }
        s["volume"] = (
            "DR7 论文正文给出总覆盖约 171.5 deg²、110 tiles：LMC 104.8 deg²（68 tiles）、SMC 42.1 deg²（27 tiles）、Bridge 21.1 deg²（13 tiles）、Stream 3.5 deg²（2 tiles），观测时间为 2009.10–2023.01（Datalab 页文字把 SMC 写为 28 tiles、总面积约 170 deg²，口径略有差异，两处均如实标注）；"
            "DR7 摘要给出合并去重探测约 6,400 万个（近半恒星、近半星系轮廓），而 Datalab vmc_dr7.source 行数为 71,898,188、psfsource 为 156,702,048（星表筛选/表结构口径不同，按表分别引用）。"
        )

    # ------------------------------------------------------------------
    # 4. VVV: remove VVVX arXiv 2406.16646 from vvv, cite Saito DR1 & Alonso-García PSF
    # ------------------------------------------------------------------
    if "vvv" in by_id:
        s = by_id["vvv"]
        s["sources"] = _merge_urls(
            s.get("sources"),
            remove_substrs=("2406.16646",),
            add=[
                "https://doi.org/10.1051/0004-6361/201118407",
                "https://arxiv.org/abs/1111.5511",
                "https://doi.org/10.1051/0004-6361/201833432",
                "https://arxiv.org/abs/1808.06139",
            ],
        )
        s["depth"] = {
            "孔径星表 Ks 极限星等 (DR1 口径)": "多数天区 Ks ∼ 18.0 mag；银核最内区（|b| ≤ 1°）达 Ks ∼ 16.5 mag（受恒星拥挤限制；VVV DR1 论文 §1 明确区分了 2MASS/DENIS 单历元 Ks∼14.3 拥挤极限与 VVV 自身深度）；JHKs 比 2MASS 深约 4 个星等",
            "Ks 50% 源检出效率星等 (DR1 人工星测试)": "较稀疏核球测试场 b204 为 Ks ≈ 17.8–18.1 mag；银心附近极拥挤场 b314 为 Ks ≈ 16.4–16.9 mag（DR1 §3.2 imcore 人工星实验，检出距离 1 pixel 与星等容差 0.5–0.75 mag 口径，测试区间 12.0–18.2 mag）",
            "PSF 星表深度完备度 (Alonso-García+2018)": "PSF 星表暗端延伸至 Ks ∼ 18 mag 量级（近 10 亿源星表，人工星测试在较稀疏区 5 个星等间隔内完备度 >90%，最拥挤区在 3–4 个星等间隔内为 80–90%；A&A 619, A4）",
            "观测曝光参数 (每像素积分时间)": "DR1 Table 3 中位每像素曝光：核球 Z,Y 40 s（DIT 10s×NDIT 1×4 次覆盖）、J 48 s（6s×2×4）、H/Ks 16 s（4s×1×4，Ks 变源每历元亦 16 s）；盘区 Z,Y 80 s、J/H/Ks 80 s（10s×2×4）、Ks 变源 16 s（Tile6n + Jitter2u 每像素至少 4 次曝光）",
            "观测完成度与图像质量合格比例 (非源完备度)": "DR1 摘要给出的 Z、Y 图像 84%（盘区）与 40%（核球）是巡天观测完成比例（图像完成度，非源测光完备度）；JHKs 图像满足严格像质与测光要求的比例为盘区 100%、核球区 90%",
            "天体测量与内部测光精度": "Ks = 15–18 mag 范围天体测量 rms 约 35–175 mas（DR1 摘要）；WCS 中位 rms 约 70 mas（§2.4）；内部测光精度约 ±2%（§3，JHKs 大部分天区与 2MASS 相当）",
            "版本与口径说明": "本条 release 标为 VVV DR4，但 DR1 论文只给逐 tile 5σ 分布图（Fig. 3–5 色标未在正文给出单一常数）；以上精确值来自 VVV DR1 与 PSF 星表论文并注明版本，DR4 定量极限请查对应 DR4 产品说明。旧 sources 误挂的 arXiv:2406.16646 经核实为 VVVX 扩展巡天论文，已移至 vvvx 对应来源（vvvx 条目本已引用）。",
        }
        s["resolution"] = {
            "典型像质 FWHM / seeing": "多波段单历元巡天数据典型 seeing 约 0.9–1.0″（VVV DR1 摘要与 §4）；PSF 星表所用图像最频 seeing 约 0.75″、椭圆率约 0.07（Alonso-García+2018 §2）",
            "像素尺度": "参考板中心像素尺度 k1 = 0.3413″/pixel（DR1 §2.4 畸变拟合公式参数；叠加 pawprint 与 tile 重采样到公共像素网格，标称 VIRCAM 像素尺度 0.34″）",
            "5σ 空间分辨率分布图": "DR1 各波段 5σ 星等极限空间分布见论文 Fig. 3（Z、Y）、Fig. 4（J、H）、Fig. 5（Ks 及 Ks 变源）",
            **_prov("数值读自 arXiv 预印本 1111.5511（https://arxiv.org/abs/1111.5511；正式发表 Saito et al. 2012, A&A 537, A107, DOI 10.1051/0004-6361/201118407，VVV DR1 论文）与 1808.06139v1（Alonso-García et al. 2018, A&A 619, A4, DOI 10.1051/0004-6361/201833432）。DOI 已经 doi.org CSL 核对。"),
        }
        # Move provenance note in depth as well for depth readers (isMetaSpecKey demotes 版本说明/说明$)
        s["depth"]["文献与版本说明"] = s["resolution"].pop("文献与版本说明")

    # ------------------------------------------------------------------
    # 5. xGASS: H I Arecibo depth/beam (Catinella+2018 MNRAS 476, 875)
    # ------------------------------------------------------------------
    if "xgass" in by_id:
        s = by_id["xgass"]
        s["sources"] = _merge_urls(s.get("sources"), add=["https://arxiv.org/abs/1802.02373"])
        s["depth"] = {
            "H I 选源深度判据 (气体质量占比极限)": "观测积分至 H I 检出或达到目标气体占比下限：log(M⋆/M⊙) > 9.7 的星系要求 M_HI/M⋆ > 0.02，更低质量星系要求 M_HI = 10⁸ M⊙；折算到全样本的气体占比极限区间为 0.02–0.1（论文 §2.1.1 原文）",
            "非探测 5σ 上限口径": "5σ @ 200 km s⁻¹ 线宽（平滑至半宽 100 km s⁻¹，非探测源 log M_HI,lim 第 6 列与气体占比上限第 7 列均按此计算，Table A2）",
            "积分时间与原生谱设置": "达到目标上限所需源上积分时间 T_max 为 1–95 分钟（随目标 M_HI 上限变化）；Arecibo L 波段接收机 + interim correlator 12.5 MHz 带宽、2048 信道，平滑前速度分辨率 1.4 km s⁻¹（1370 MHz 处），经 Hanning 与 boxcar 平滑后测量线参数",
            "样本构成与 CO 子样本": "全样本 1,179 个星系（M⋆ = 10⁹–10¹¹.⁵ M⊙，0.01 < z < 0.05），其中释放 208 个新 Arecibo 观测（GASS-low 扩展，9.0 < log M⋆ < 10.2、0.01 < z < 0.02）；另有 477 个星系具 IRAM 30 m CO(1–0) 观测（用于 H₂ 与总冷气体标度关系）",
            "逐源噪声列口径": "星表第 10 列给出每次观测平滑谱在无信号与无 RFI 段测得的 rms（单位 mJy），第 11 列给出按 ALFALFA 定义（计入速度分辨率与轮廓宽度）的谱线 S/N；各源 rms 因 T_max 不同而不一，不设单一固定 mJy rms 常数",
            **_prov("数值读自 arXiv 预印本 1802.02373（https://arxiv.org/abs/1802.02373；正式发表 Catinella et al. 2018, MNRAS 476(1), 875–895, DOI 10.1093/mnras/sty089，DOI 与 arXiv <arxiv:doi> 一致并经 CSL 核对）。本条所有 H I 观测均为 Arecibo 单天线（旧 xgass facility 文字曾泛写 'Arecibo and Green Bank'，已核实 xGASS 正文未使用 GBT 新观测）。"),
        }
        s["resolution"] = {
            "H I 波束 FWHM (Arecibo)": "约 3.5′（原文 ∼3.5 arcmin，xGASS 论文讨论 H I 与 H₂ 波束差异处明确给出；Arecibo 305 m 单天线点源 21 cm 波束）",
            "CO 波束 FWHM (IRAM 30 m)": "22″（IRAM 30 m 在 CO(1–0) 处波束大小，论文明确写 ∼22 arcsec，H₂ 质量做了孔径改正外推至全星系，而 H I 为 ~3.5′ 单波束内积分）",
            "目标角直径与波束包含": "GASS-low 目标星系角直径多小于 1 arcmin（原文说明低质量红移区间目标角直径 < 1′，单波束基本覆盖目标本体，但相邻星系/HI 晕延展需留意波束污染）",
        }
        # Fix facility string to remove unverified GBT mention
        if s.get("facility") and "Green Bank" in str(s.get("facility")):
            s["facility"] = "Arecibo 305 m telescope (H I) and IRAM 30 m telescope (CO)"

    # ------------------------------------------------------------------
    # 6. HELP DR1: model PSF FWHM, flux-cut meaning, DR1 counts & areas
    # ------------------------------------------------------------------
    if "help" in by_id:
        s = by_id["help"]
        s["sources"] = _merge_urls(s.get("sources"), add=["https://arxiv.org/abs/2105.05659"])
        old_d = dict(s.get("depth") or {})
        s["depth"] = {
            "DR1 覆盖与数据量规模": "DR1 天空边界覆盖 1,270 deg²（由 Herschel SPIRE 河外巡天天区定义，含 HerMES 与 H-ATLAS）；最大单块连续 SPIRE 图为 385 deg²；DR1 释放约 1,800 万次 PACS 与 SPIRE 流量测量（DR1 论文摘要原文），§5.3 给出各场盲源目录合计约 190 万（1.9 million）个盲源",
            "先验反卷积提取机制 (XID+)": old_d.get("先验反卷积提取机制 (XID+)", "HELP 以光学/近红外与 MIPS 24 μm 目录为先验位置，用 XID+ 做概率反卷积强制测光"),
            "先验流量范围与误差输出 (XID+ 方法论文口径)": "XID+ 方法论文（DOI 10.1093/mnras/stw2375，非 HELP DR1 本身）在 HerMES COSMOS SPIRE 图上演示时采用 24 μm 位置先验与 0.01–1000 mJy 均匀流量先验；DR1 采用无信息均匀流量先验（上下界由局部图像合理范围确定，§4.3.1），单源后验流量给中位与 16/84 百分位",
            "5σ XID+ 深度定义": "按 S/N>2 源平均误差构建（非单一星表流量截断，逐位置 5σ XID+ 深度见论文 Fig. 9–12）；DR1 明确说明强制测光深度依赖先验目录选择函数，取信噪比 S/N > 2 源的平均误差构建深度图，有效远红外深度取决于构建先验目录的全部波段深度",
            "Table 3 流量截断的含义 (不是 5σ 极限)": "Table 3 列出的是‘高斯不确定度近似成立的流量截断’——即似然开始主导均匀流量先验、低于该流量时均匀先验主导后验的位置（论文原文经逐场人工检查确定），绝不可当作 5σ 完备探测极限使用；带 (*) 的天区使用 L_dust 光度先验（无 IRAC 区按预测 f_250 > 5 mJy 加入先验星表）",
            "Table 3 典型天区数值实例": "CDFS-SWIRE：MIPS 20 μJy，SPIRE (250/350/500 μm) 4, 4, 6 mJy，PACS (100/160 μm) 30, 30 mJy；Boötes：MIPS 20 μJy，SPIRE 5, 5, 10 mJy，PACS 10, 12.5 mJy；ELAIS-N1：MIPS 20 μJy，SPIRE 4, 4, 4 mJy，PACS 12.5, 17.5 mJy；Herschel-Stripe-82(*)：SPIRE 10, 10, 12 mJy，PACS 未给数值截断（–）；全表 SPIRE 数值截断大致在 4–6 mJy 至 10–12 mJy 间逐场变化",
            **_prov("DR1 面积、星表规模、PSF 模型参数与 Table 3 数值读自 arXiv 预印本 2105.05659v1（https://arxiv.org/abs/2105.05659，MNRAS 排版预印本；正式发表 Shirley et al. 2021, MNRAS 507(1), 129–155, DOI 10.1093/mnras/stab1526，DOI 经 arXiv API 与 CSL 双重核对）。"),
        }
        s["resolution"] = {
            "SPIRE 在 XID+ 中的模型 PSF FWHM": "250 μm: 18.15″，350 μm: 25.15″，500 μm: 36.3″（HELP DR1 论文 §4.3 明确原文：XID+ 对 SPIRE 图像假设高斯 PSF，FWHM 取 18.15/25.15/36.3″（Griffin et al. 2010），并与像素窗口卷积生成像素响应 PRF）",
            "SPIRE 仪器标称波束对照": "SPIRE 标称仪器波束 FWHM 约 17.9″ / 24.2″ / 35.4″（仪器标称值）；注意 HELP DR1 建模所用高斯参数为 18.15/25.15/36.3″，做 XID+ 模型复核或 PSF 相关模拟时应使用论文建模参数",
            "PACS 与 MIPS PSF 构建方式": "MIPS PSF 因跨观测项目差异大逐场计算；PACS PSF 采用与 MIPS 相同的逐场叠加流程构建（DR1 §4.1.1–4.1.2 原文 The PSF for PACS is made using the same procedure as for MIPS），图像按 WISE 源做天体位置对齐并用 Unimap 合成",
            "图像归一化与先验位置精度": "各波段图像统一为相同物理单位与存储格式，并做 nebulisation 去除大尺度 Cirrus 结构（§4.1.3）；XID+ 是在各波段原生 PSF/PRF 上做概率拟合，不是先把所有波段图像卷积到同一 PSF 再做孔径测光；源位置精度取决于先验星表（光学/IRAC/WISE 等）与匹配算法",
        }
        caut = list(s.get("cautions") or [])
        for c in [
            "HELP 官方入口当前可达性（2026-12-23 实测）：论文声明的 HeDaM 下载页 http://hedam.lam.fr/HELP/ 返回 HTTP 402 Bot Check 人机校验页；Sussex VO 服务 https://herschel-vos.phys.sussex.ac.uk 从本机连接超时。批量获取请优先经 IRSA Herschel 档案或核验可用的 HerMES/H-ATLAS 原始公开产品。",
        ]:
            if c not in caut:
                caut.append(c)
        s["cautions"] = uniq(caut)

    # ------------------------------------------------------------------
    # 7. HRS: PASP 122, 261 (Boselli+2010) — SPIRE Table 2 beams & 1σ noise
    # ------------------------------------------------------------------
    if "herschel_hrs" in by_id:
        s = by_id["herschel_hrs"]
        s["sources"] = _merge_urls(s.get("sources"), add=["https://arxiv.org/abs/1001.5136"])
        s["depth"] = {
            "标准图 1σ 仪器噪声 (250/350/500 μm)": "12 / 8 / 12 mJy beam⁻¹（HRS 论文 Table 2 标称标准图灵敏度：1 repeat = 2 次交叉扫描，科学验证阶段星上实测仪器噪声标定）",
            "螺旋星系 3 对交叉扫描 1σ 噪声": "6.9 / 4.6 / 6.9 mJy beam⁻¹（250/350/500 μm，HRS 实际观测策略；原文指出与同期估计的暗源混淆噪声 4 / 5 / 6 mJy beam⁻¹ 相当；正文 §4 亦说明 12 分钟积分（3 个 scan-map）对应 6.9 mJy/beam）",
            "椭圆/S0 星系 8 对交叉扫描 1σ 噪声": "4.2 / 2.8 / 4.2 mJy beam⁻¹（250/350/500 μm，覆盖至 D25 半径；350 与 500 μm 已低于预期混淆噪声）",
            "Virgo 天区 HeViCS 1σ 仪器噪声": "4.5 / 6.2 / 5.3 mJy beam⁻¹（250/350/500 μm，HSpot v4.2.0 估算）：室女团中心 60 deg² 内 83 个 HRS 星系由 HeViCS 以 PACS+SPIRE 并行模式、60″/s 快扫、8 次扫描覆盖，不在 HRS 单独重复观测",
            "SPIRE 仪器参考点源灵敏度 (区分口径)": "5σ 1 小时点源模式约 7 mJy（论文 §4 引用的 SPIRE 仪器参考性能参数；注意是 5σ/1 小时仪器指标，与上方各观测策略的 1σ 图仪器噪声不是一个口径）",
            **_prov("全部 HRS 灵敏度与波束数值读自 arXiv 预印本 1001.5136v1（https://arxiv.org/abs/1001.5136；正式发表经 doi.org CSL 核实为 Boselli et al. 2010, Publications of the Astronomical Society of the Pacific (PASP) 122(889), 261–287, DOI 10.1086/651535——PASP 属 IOP，官网 429/受限时可用该 arXiv 预印本对照，Table 2 与 §4/§5.4 数值一致）。"),
        }
        s["resolution"] = {
            "SPIRE 角分辨率 FWHM (Table 2)": "250 μm: 18.1″，350 μm: 25.2″，500 μm: 36.9″（HRS 论文 Table 2 Ang. Res. 精确值；对应 20 Mpc 处空间尺度 1.7 / 2.4 / 3.6 kpc）",
            "扫描速度与覆盖视场": "室女团外星系采用 scan-map 模式，扫描速度 30″/s；晚型星系图像至少覆盖到 1.5 × D25（B 波段 25 mag arcsec⁻² 等照度直径，近似 H I 盘半径），椭圆/S0 覆盖至 D25；SPIRE 单次小图视场约 4′×8′（§4）",
        }
        s["volume"] = (
            "体积限制样本共 323 个星系（65 个早型 E/S0/S0a、258 个晚型 Sa–Sd/Im/BCD），除室女团按子群归属选取外距离范围 15–25 Mpc，位于高银纬（b > +55°）、低消光且 10h17m < RA(2000) < 14h43m、−6° < Dec < +60° 天区（HRS 论文 §1/§3 原文）；"
            "其中 83 个位于 HeViCS 60 deg² 室内的星系由 HeViCS 数据覆盖。SPIRE 覆盖 250/350/500 μm，室女团 60 deg² 区另有 PACS 图像（原文记 110/160 μm，PACS 标准蓝波段为 100 μm）。"
        )

    # ------------------------------------------------------------------
    # 8. BICEP/Keck XIII: BK18 map depths, areas and beam filtering FWHM
    # ------------------------------------------------------------------
    if "bicep_keck" in by_id:
        s = by_id["bicep_keck"]
        s["sources"] = _merge_urls(s.get("sources"), add=["https://arxiv.org/abs/2110.00483"])
        s["depth"] = {
            "BK18 Q/U 图偏振深度 (95/150/220 GHz)": "2.8 / 2.8 / 8.8 μK_CMB·arcmin（BICEP/Keck XIII 摘要原文：加入 2018 观测季 Keck Array 220 GHz 与 BICEP3 95 GHz 数据后的 Q/U 地图深度）",
            "BK18 有效观测面积": "95 GHz 约 600 deg²；150 与 220 GHz 均约 400 deg²（摘要原文有效面积口径；BICEP3 95 GHz 天区大于 150/220 GHz，BICEP3 天区用其自然逆方差图案切趾）",
            "张标比宇宙学约束 (BK18 联合似然)": "联合 Planck、WMAP 与 BICEP/Keck 数据给出 r_0.05 < 0.036（95% 置信上限），运行最大似然模拟得 σ(r) = 0.009（摘要原文）",
            "代际版本区分说明": "本条为 BICEP/Keck 系列合并条目；以上 2.8/2.8/8.8 μK·arcmin 与面积是 BK18（截至 2018 观测季）口径，早期 BICEP2/BKP/BK14/BK15/BK16 图深度更浅、面积定义不同；做特定版本似然复现须下载对应版本似然文件（LAMBDA 提供官方似然与 r 表）",
            **_prov("数值读自 arXiv 预印本 2110.00483v1（https://arxiv.org/abs/2110.00483；正式发表 Ade et al. (BICEP/Keck Collaboration) 2021, Physical Review Letters 127, 151301, DOI 10.1103/PhysRevLett.127.151301，arXiv <arxiv:doi> 与 <arxiv:journal_ref> 完全一致，并经 doi.org CSL 核对）。"),
        }
        s["resolution"] = {
            "BK18 图仪器波束滤波 FWHM": "95 GHz: 24 arcmin，150 GHz: 30 arcmin，220 GHz: 20 arcmin（论文 Fig. 8/9/10 图注口径：Fig. 8 BK18B95 图滤波仪器波束 24 arcmin FWHM，Fig. 9 BK18_150 与 Fig. 10 BK18_220 图注均写与 95 GHz 图类似但滤波波束分别为 30 与 20 arcmin FWHM；注意这是功率谱分析图滤波后尺度，不是原始单接收机光学波束角）",
            "波段与仪器代际组合": "BK18 合并 95 GHz（BICEP3 2016–2018，14 个接收机年量级产品见正文）、150 GHz（BICEP2 与 Keck Array 2010–2016）与 220 GHz（Keck Array 2015–2018，14 接收机年）深场图，另与 WMAP（23/33 GHz）和 Planck（30/44/143/217/353 GHz）做 11 自谱 + 55 交叉谱似然（正文附录前说明）",
            "像素化与滤波尺度说明": "95 GHz BK18B95 图为 0.2° 像素化输出（图 8 图注原文），信号模拟经各自仪器波束滤波；功率谱似然用 bandpower window functions 与波束窗口函数（beam window functions）完整传递波束与切趾影响",
        }

    # ------------------------------------------------------------------
    # 9. ACT DR6 Maps: Næss et al. 2025 (arXiv:2503.14451, submitted to JCAP)
    # ------------------------------------------------------------------
    if "act" in by_id:
        s = by_id["act"]
        s["sources"] = _merge_urls(s.get("sources"), add=["https://arxiv.org/abs/2503.14451"])
        old_ar = dict(s.get("resolution") or {})
        s["depth"] = {
            "曝光区中位深度 I (day+night)": "f090 / f150 / f220 / ftot = 14 / 14 / 64 / 9.6 μK·arcmin（DR6 Maps 论文 §4 正文：曝光区内部中位深度；ftot 为 f090/f150/f220 三频段共叠加，温度等效白噪声口径）",
            "曝光区中位深度 I (仅夜间 night-only)": "f090 / f150 / f220 / ftot = 15 / 16 / 74 / 11 μK·arcmin（§4 正文同一位置明确给出）",
            "夜间三频段共叠加白噪声范围与比值": "合并 f090/f150/f220 的夜间温度白噪声典型范围 6–12 μK·arcmin，f090/f150/f220 平均分别为它的 1.41 / 1.45 / 6.6 倍（§4 跨页原文）；Q 和 U 偏振白噪声约为温度 I 的 √2 倍；加入日间数据使深度改善约 20%",
            "天区覆盖与深于 20 μK·arcmin 面积": "覆盖约 19,400 deg²（占全天空 47%）深于 20 μK·arcmin，典型合并深度 9.6 μK·arcmin（摘要取整表述为 19,000 square degrees、中位合并深度 10 μK·arcmin；正文称约占全天空 45%–47% 依统计口径）；赤纬大致覆盖 −60°≲Dec≲+20° 主带等天区（§4 Fig. 5 说明）",
            "瞬时与总灵敏度参数 (Sect. 2.8)": "f090/f150/f220 平均瞬时夜间灵敏度为 8.4 / 8.9 / 43 μK√s，合并灵敏度 6.1 μK√s（脚注 10 说明日间数值高约 5%）；总逆方差权重 0.95 nK⁻²（夜间 0.61 nK⁻²、日间 0.34 nK⁻²）",
            "5σ 点源中位流量极限 (map_srcfree)": "6.5 / 8.4 / 29 mJy（f090 / f150 / f220 顺序，Table 10 map_srcfree 说明：全 ACT 合并图中 5σ 检出点源扣除的中位流量极限，随天区位置变化）",
            "Depth-1 单帧图中位 1σ 深度 (Table 7)": "f090 PA5: 280 μK·arcmin（25 mJy）；f090 PA6: 230（22 mJy）；f150 PA4: 410（48 mJy）；f150 PA5: 310（32 mJy）；f150 PA6: 260（29 mJy）；f220 PA4: 780（78 mJy）。各组深度 10%/90% 分位数为各自中位数的 0.7/1.4 倍；单帧积分时长 10%/50%/90% 分位数为 0.28 / 2.5 / 7.1 小时，面积分位数 110 / 1000 / 2900 deg²",
            "像元权重与噪声分裂产品 (DR6.02)": "Stokes I/Q/U 图单位为 μK（线性化 CMB 温度单位，非绝对黑体温度 2.725 K）；提供 4 个独立噪声分裂（set0–3）与多种零检验图，逐像素 ivar 权重单位 μK⁻²（局部 rms ∝ 1/sqrt(ivar)），另有 xlink 交叉连接矩阵（μK⁻²）",
            **_prov("全部噪声/深度/波束数值读自 arXiv 预印本 2503.14451v1（https://arxiv.org/abs/2503.14451，Næss et al., The Atacama Cosmology Telescope: DR6 Maps；arXiv 摘要页 Comments 注明 'Part of DR6 suite of papers submitted to JCAP'，作者未在 arXiv 登记期刊 DOI，故本条只挂真实 arXiv 链接与 LAMBDA 官方 DR6.02 页面，不编造期刊 DOI）。论文 Table 9 所列文件前缀即为 LAMBDA 发布的 act_dr6.02 产品。"),
        }
        s["resolution"] = {
            "有效图平均波束 FWHM (论文 §2.7 原文)": "论文原文写有效图波束 FWHM 为 1.42 / 2.07 / 1.01 arcminutes（对应原文排列顺序 f090 / f150 / f220，PDF 版面坐标已核对无误，同频段各探测器阵列与这些平均值的偏差 < 0.01 arcmin）；原文此处为按频段对含不同阵列组合的平均描述",
            "LAMBDA DR6.02 coadd 与 std 波束约定": "LAMBDA 官方 maps_info 页明确：标准图 act_dr6.02_std_* 保留逐阵列（pa4/pa5/pa6）各自原生观测波束，而 coadd 共叠加图统一卷积到指定参考波束 coadd_{array}_{freq}_night_beam_tform_jitter_cmb.txt（f090 与 f150 coadd 用 pa5 夜间波束、f220 coadd 用 pa4 夜间波束）",
            "谐波波束类型与色修正": old_ar.get("谐波波束处理类型", "官方提供 instant、jitter_cmb（经 CMB 色修正与抖动修正）和 jitter_mono 三类谐波波束曲线；做功率谱或源测光请使用对应产品的官方波束文件，不宜只用单一高斯 FWHM"),
            "频段、中心频率与阵列": "观测频段标签 f090 / f150 / f220（摘要与 Table 10 说明对应实际带中心约 98 / 150 / 220 GHz，点源匹配滤波转换 mJy/sr 时以 98/150/220 GHz 为参考频率）；AdvancedACT 相机阵列 pa4、pa5、pa6（其中 PA4 无 f090，见 Table 5）",
            "像元化与重采样窗口": "地图由双线性指向矩阵构建，发布前重卷积到标准 sinc 像素窗口（nearest-neighbor pixel window，Table 10/11 说明），并提供扁平投影 FITS 图与 HEALPix 版本（map_healpix、map_srcfree_healpix）",
        }

    # ------------------------------------------------------------------
    # 10. COMPTEL: First Source Catalogue Table 1 (3σ sensitivity, PNG-verified)
    # ------------------------------------------------------------------
    if "comptel" in by_id:
        s = by_id["comptel"]
        s["sources"] = _merge_urls(s.get("sources"), add=[
            "https://doi.org/10.1051/aas:2000101",
            "https://arxiv.org/abs/astro-ph/0002366",
        ])
        s["depth"] = {
            "3σ 点源灵敏度 (Table 1)": "1–3 MeV 两周 16.8 ×10⁻⁵ ph cm⁻² s⁻¹（完整数值按 两周Phase1 [t_eff≈3.5×10⁵ s] / Phase1+2+3 [t_eff≈2.5×10⁶ s] / Phase1+2+3+4 Cycle5 [t_eff≈6×10⁶ s] 顺序：0.75–1 MeV = 20.1 / 7.4 / 3.7，1–3 MeV = 16.8 / 5.5 / 3.8，3–10 MeV = 7.3 / 2.8 / 1.7，10–30 MeV = 2.8 / 1.0 / 0.8，单位均为 10⁻⁵ photons cm⁻² s⁻¹）",
            "特征线 3σ 光子流量极限 (10⁻⁵ ph cm⁻² s⁻¹)": "1.157 MeV ⁴⁴Ti 线 = 6.2 / 2.0 / 1.6；1.809 MeV ²⁶Al 线 = 6.6 / 2.2 / 1.6（同一列顺序：两周 Phase 1 / Phase 1+2+3 / Phase 1+2+3+4 Cycle-5；单位 10⁻⁵ photons cm⁻² s⁻¹）",
            "目录检出阈值与上限置信度区分": "正文 §2 明确星表点源检出阈值为偶然概率 99.7%，对应高斯 3σ 显著性；Table 1 为 3σ 点源灵敏度，而星表上限表（Tables 10–12：银河天体、AGN、候选线源）给的是 2σ 置信上限（§3.4 原文 The limits are given at the 2σ confidence level），不可混为一谈",
            "有效观测时间与全天覆盖关系": "银心/银反银心等累积最深方向有效观测时间最高可达约 6×10⁶ s（Table 1 第三列对应此深度）；星表未收录对象可用 Fig. 1 曝光图结合 Table 1 大致估算流量上限；上限使用 COMPASS/最大似然系统结合仪器响应计算，SkyView 展示图仅为可视化",
            **_prov("Table 1 数值经 PDF 文本提取并渲染整页 PNG 人工目检双重核对（第 13 页 Table 1，星图 Table 1 格式干净）；读自 arXiv 预印本 astro-ph/0002366v1（https://arxiv.org/abs/astro-ph/0002366），正式发表经 CSL 核实为 Schönfelder et al. 2000, Astronomy and Astrophysics Supplement Series (A&AS) 143(2), 145–179, DOI 10.1051/aas:2000101。能段范围与有效面积等仪器标称值沿用 HEASARC 官方仪器表（已单独标注）。"),
        }
        s["resolution"] = {
            "成像角分辨与源位置精度": "源位置精度约 1°（星表论文 §2）；HEASARC 官方仪器表给 0.2 Crab 源 90% 置信包含角 0.5°–1.0° 口径（非高斯 FWHM）；同视场内两个点源间距大于约 3–5°（随能量而变）时可分辨（§2 原文）",
            "能量分辨率 (FWHM)": "HEASARC 仪器表特定线值 8.8%（@1.27 MeV）、6.3%（@4.43 MeV）；星表论文 §2 给出全工作能段总体范围 5%–10% FWHM",
            "能量覆盖与视场立体角": "仪器设计能段 0.75–30 MeV（星表论文 §2 与摘要），HEASARC 仪器表记 0.8–30 MeV（标称工作范围口径差异均列出）；康普顿成像视场立体角约 1 steradian",
            "全天标准能段划分与有效面积": "标准连续谱全天图为 1–3、3–10、10–30 MeV 三档（另有部分源细分 0.75–1 MeV 与 1.8 MeV ²⁶Al 线）；有效面积 25.8 cm²（@1.27 MeV）、29.4 cm²（@4.43 MeV）（HEASARC 官方仪器表）",
        }

    # ------------------------------------------------------------------
    # 11. CHILES: Pilot (ApJ 770 L29) + Epoch 1 (MNRAS 484, 2234) exact values
    # ------------------------------------------------------------------
    if "chiles" in by_id:
        s = by_id["chiles"]
        s["sources"] = _merge_urls(s.get("sources"), add=[
            "https://arxiv.org/abs/1303.2659",
            "https://doi.org/10.1093/mnras/sty3421",
            "https://arxiv.org/abs/1811.12405",
        ])
        old_verdes = (s.get("depth") or {}).get("CHILES VERDES 连续谱子项目规模 (正式发表文献口径)", "")
        s["depth"] = {
            "主巡天规模与 Epoch 1 观测时长": "CHILES 为规划总计 1,000 小时 VLA B 配置的 H I 21 cm 深场项目，目标探测至 z = 0.45（Hess et al. 2019 §2.1 原文）；其中 Epoch 1（2013.10–2014.01）实测 178 小时，该阶段立方体红移分量为 0.108 ≤ z ≤ 0.127 与 0.162 ≤ z ≤ 0.183 两段",
            "1σ rms 噪声 (Epoch 1 实测)": "0.087 mJy/beam（1260–1282 MHz 立方体每 62.5 kHz 信道的平均 rms，频率范围约 ±10% 变化；1200–1222 MHz 立方体为 0.11 mJy/beam，RFI 受影响频段最多高约 20%，Hess+2019 §2.1）",
            "Epoch 1 信道与速度宽度口径": "立方体宽 22 MHz、352 × 62.5 kHz 信道（CASA clean 按 4 MHz 块成像后拼接、连续谱减除并截去末端 2 MHz）；原文另记信道分辨率对应观测系速度宽度 16.4 km s⁻¹（z=0.12 立方体）与 18.2 km s⁻¹（z=0.17 立方体），源搜索时再平滑至约 32 / 36 km s⁻¹。注：62.5 kHz 在 ~1.2 GHz 纯换算约 15 km s⁻¹，与原文所记 km s⁻¹ 有效信道分辨率存在平滑/定义口径差异，精确逐像素信道宽度请直接读立方体 FITS CDELT3",
            "Epoch 1 源搜索检出阈值 (3σ)": "Hess et al. 2019 谱线源搜索采用 3σ 低检出阈值（局部搜索体积约 54″×54″ × 1.2 或 5 MHz，对应体素约 27×27×20 或 27×27×80），这是特定研究的检出阈值，不是通用 5σ 完备流量极限",
            "CHILES Pilot 灵敏度与柱密度 (Table 1, Hanning 平滑后)": "Pilot（2011.03–04，VLA B 阵，50 小时源上积分 / 60 小时含定标总时长）典型噪声 0.2 mJy beam⁻¹ chan⁻¹（多数频率达到理论热噪声，1225–1250 MHz GLONASS/GPS RFI 段偏高），典型 1σ H I 柱密度极限 (5–7.5)×10¹⁹ cm⁻²；覆盖频率 1190–1426 MHz，总信道数 16,384，有效频率分辨率 31.2 kHz（原生信道 15.6 kHz，8 秒积分）",
            "Pilot 速度分辨率、波束与检出": "Hanning 平滑后有效速度分辨率 6.6 km s⁻¹（z=0）至 7.9 km s⁻¹（z=0.193），对应红移范围 0 < z < 0.193；合成波束 (5.42″×5.32″) 至 (6.48″×6.09″)（对应空间尺度 0.68–15.9 kpc）；成像视场 34′×34′，共检出 33 个 H I 星系（其中 3 个无此前光学光谱红移）",
            "CHILES VERDES 连续谱子项目规模 (口径区分)": (old_verdes or "CHILES VERDES（DOI 10.3847/1538-4357/ac2239）为 CHILES 数据中的 1–2 GHz 连续谱变源子项目（约 0.44 deg²、2013–2019 年 209 个历元共 960 小时），属连续谱/变源产品，不可将连续谱深度与 H I 单通道谱线 rms 混用") + "（属连续谱产品口径，与上方 H I 谱线立方体分开使用）",
            **_prov("Epoch 1 数值读自 arXiv 预印本 1811.12405v1（https://arxiv.org/abs/1811.12405；正式发表 Hess et al. 2019, MNRAS 484(2), 2234–2256, DOI 10.1093/mnras/sty3421——OUP MNRAS 论文，预印本公开可读）；Pilot 数值读自 arXiv 预印本 1303.2659v2（正式发表 Fernández et al. 2013, ApJ 770(2), L29, DOI 10.1088/2041-8205/770/2/L29）。所有 DOI 均经 CSL 核实。"),
        }
        s["resolution"] = {
            "Epoch 1 合成波束 FWHM": "约 6.9″ × 5.2″（1260–1282 MHz，z∼0.12 立方体）和 7.0″ × 5.4″（1200–1222 MHz，z∼0.17 立方体），Hess+2019 §2.1 最终像分辨率原文",
            "Pilot 合成波束与像素": "Pilot 合成波束 (5.42″×5.32″) 至 (6.48″×6.09″)（B 配置，随波频率升高波束减小，Fig. 1 显示约 5–7″ 量级）；波束主轴与位置角随频率变化，读取各谱窗 BMAJ/BMIN/BPA",
            "像素尺度、成像范围与主波束视场": "Epoch 1 立方体像素尺度 2″、成图范围 2.3×2.3 deg²（包含主波束零功率点外的强连续谱源）；源搜索聚焦内区 34′×34′（在 1282 MHz 约覆盖 VLA 主波束半功率全宽 97%，1200 MHz 约 91%）",
            "CASA 成像参数与频点设置": "CASA clean 采用 robustness = 0.8（Briggs 权重口径，Hess+2019 §2.1）；巡天指向中心 10h01m24s, +02°21′00″（J2000），采用三组相隔 5 MHz 的频率设置拼接 15 个 spectral windows 以填补子带间信道缺口",
        }
        caut = list(s.get("cautions") or [])
        for c in [
            "RFI 频段污染提醒（CHILES 正文实测频率）：1217–1237 MHz 受 GPS L2 影响、1240–1250 MHz 受 GLONASS L2 影响（Pilot 也见 1225–1250 MHz 强 RFI）、1268 MHz 附近出现 2012 年后启用的 COMPASS E6 信号；此外三组频设相隔 5 MHz 在 1200/1235/1270 MHz 附近产生周期性窄带子带缺口伪迹，用高红移谱线前须掩蔽检查。",
        ]:
            if c not in caut:
                caut.append(c)
        s["cautions"] = uniq(caut)

    # ------------------------------------------------------------------
    # 12. A³COSMOS / A³GOODSS: v20220606 catalog thresholds & beam layers
    # ------------------------------------------------------------------
    if "a3cosmos_goodss" in by_id:
        s = by_id["a3cosmos_goodss"]
        s["sources"] = _merge_urls(s.get("sources"), add=[
            "https://cdsarc.cds.unistra.fr/viz-bin/cat/J/A+A/685/A1",
        ])
        if "https://cdsarc.cds.unistra.fr/viz-bin/cat/J/A+A/685/A1" not in s["access"]:
            s["access"] = uniq(list(s.get("access") or []) + ["https://cdsarc.cds.unistra.fr/viz-bin/cat/J/A+A/685/A1"])
        s["depth"] = {
            "盲源与先验星表检出阈值 (S/N_peak)": "盲源星表由 PyBDSF 提取，阈值 S/N_peak > 5.4（正文写 5.40），共收录 2,695 条有效检出（COSMOS 2,204 + GOODS-S 491）；先验星表阈值 S/N_peak > 4.35，共 3,108 条（COSMOS 2,540 + GOODS-S 568）（v20220606 版，Table 1 注释原文）",
            "1σ rms 噪声深度覆盖 (Fig. 2)": "~1 mJy beam⁻¹（此深度各波段覆盖约 200–500 arcmin²，最深干涉子巡天达约 0.01–0.1 mJy；Fig. 2 按主波束衰减 >0.2 计面积，无单一全库流量常数）",
            "各 ALMA 波段面积覆盖 (Table 1)": "按主波束衰减 >0.2 计（括号内为 >0.5 值，单位 arcmin²，COSMOS / GOODS-S）：Band 3 = 427.7 (205.6) / 101.0 (77.4)；Band 4 = 224.8 (205.2) / 44.5 (21.2)；Band 6 = 289.3 (127.9) / 90.7 (86.8)；Band 7 = 183.3 (81.0) / 38.5 (17.8)；合并覆盖（考虑场内部重叠）896.3 (519.6) / 149.6 (115.9) arcmin²；Band 5、8、9 仅约数 arcmin²，未用于数密度约束",
            "RMS 跨波段归一化公式 (式 4)": "为消除观测中心频率不同对谱线/连续谱灵敏度的影响，论文按瑞利-金斯极限尘埃连续谱（β = 1.8）把图像 RMS σ_ν 归一化到各波段中心参考频率 ν_ref：σ_ν,ref = σ_ν × (ν_ref/ν)^{3.8}（式 4 原文，3.8 = 2 + β）",
            "源表规模与 Robust Galaxy Catalogue": "合并盲源与先验结果并做交叉配对（1″ 匹配半径）后得到唯一源 2,050 个（COSMOS 1,756 + GOODS-S 294，其中纯盲源无先验对应 210 个）；Table 1 另给出用于物理参数/数密度研究的 Robust Galaxy Catalogue 最终样本 1,462 个（COSMOS 1,335 + GOODS-S 127，已剔除 SED 离群源与证认不可靠源）",
            **_prov("全部阈值、面积与星表计数读自 arXiv 预印本 2403.03125v2（https://arxiv.org/abs/2403.03125，作者校样版 A&A；正式发表 Adscheid et al. 2024, A&A 685, A1, DOI 10.1051/0004-6361/202348407，对应数据库版本 20220606，数据产品发布于 CDS J/A+A/685/A1，DOI 经 CSL 核对）。注意数值对应 20220606 版，若使用后续 ALMA 档案更新版请以对应版本发布说明为准。"),
        }
        s["resolution"] = {
            "合成波束覆盖范围 (10 个角分辨率分层)": "汇编保留各观测原生合成波束（未统一卷积到同一公共 PSF）；计算有效面积时按角分辨率（合成波束尺寸）分为 10 层：0.1–0.4″、0.4–0.7″、0.7–1.0″、1.0–1.3″、1.3–1.6″、1.6–2.0″、2.0–2.5″、2.5–3.0″、3.0–5.0″ 和 >5″（§3.2.1 原文）——直接给出库内波束跨度",
            "典型子巡天合成波束实例 (§2.4)": "ASPECS-LP：1.5″×1.1″（1.2 mm）与 1.8″×1.5″（3 mm）；GOODS-ALMA：0.7″×0.5″；MORA（2.1 mm）：1.8″×1.4″（这些拼接图 PSF 非理想二维高斯，论文对无 PSF 文件的图按点源近似处理并注明分辨率粗糙程度）",
            "成像与噪声立方体网格参数": "CASA 自动流水线成像采用 Briggs 权重 robust = 2.0、specmode = 'cont'，图像在主波束衰减 0.2 以外截断；数密度计算的有效面积/噪声立方体采用 2″×2″ 像素网格（注意 2″ 是噪声立方体像素而非原生 ALMA 图像像素）",
        }
        s["unitNote"] = (
            "A³COSMOS 星表流量密度单位为 mJy 或 μJy（连续谱星表），峰值流量密度（mJy beam⁻¹）与积分总流量（mJy）不同：论文用 S_total/S_peak 与圆化合成波束 θ_beam 反推本征源尺寸 θ_intr（式 5 与 deconvolution 关系），做延展源处理时勿直接用峰值当总流量；"
            "局部像素 RMS 单位为 Jy/beam 或 μJy/beam（按数据列 unit），跨波段归一化参考 RMS 按 (ν_ref/ν)^3.8 计算。数值读自 arXiv:2403.03125v2（A&A 685, A1，DOI 10.1051/0004-6361/202348407，版本 20220606）。"
        )
        caut = list(s.get("cautions") or [])
        for c in [
            "有效面积与遮蔽口径：计算数密度的有效面积只统计主波束响应 >0.3 的区域（面积覆盖总表用 >0.2），并对‘精确对准目标’（相位中心 1″ 内检出源）的单点指向中心掩蔽半径 1″ 或 4″ 的圆形区域以避开已知指向目标，同波束层重叠时优先保留更低 RMS 值（§3.1.1、§3.2.1、§3.2.2）。",
        ]:
            if c not in caut:
                caut.append(c)
        s["cautions"] = uniq(caut)

    # ------------------------------------------------------------------
    # 13. S2CLS: add Table 1 & Table 2 per-field verified depths/completeness
    #     (keeps existing S2CLS 1.2 mJy etc., verified against abstract too)
    # ------------------------------------------------------------------
    if "s2cls" in by_id:
        s = by_id["s2cls"]
        old_sd = dict(s.get("depth") or {})
        new_sd = {
            "平均 1σ 深度与混淆极限 (Geach et al. 2017, MNRAS)": "850 μm 平均 1σ 深度 1.2 mJy beam⁻¹；测定的 S2CLS 850 μm 混淆极限 σ_c ≈ 0.8 mJy beam⁻¹（本次复核 arXiv:1607.03904 摘要逐项吻合）",
            "各天区 1σ 850 μm 深度 (Table 1)": "UKIDSS-UDS = 0.9，GOODS-N = 1.1，Lockman Hole North = 1.1，Akari-NEP = 1.2，EGS = 1.2，SSA22 = 1.2，COSMOS = 1.6 mJy beam⁻¹（Table 1 定义面积为仪器噪声 rms < 2 mJy 的图区）",
            "50% / 80% 完备流量 (Table 2)": "50% 限 3.0–4.9 mJy、80% 限 3.8–6.2 mJy（deboosted 本征流量；逐天区值 mJy：UKIDSS-UDS 3.0/3.8，Lockman 3.6/4.6，GOODS-N 3.9/4.7，EGS 3.9/5.0，SSA22 3.9/4.9，Akari-NEP 4.1/5.2，COSMOS 4.9/6.2）",
            "星表检出阈值与完备性统计特征": "850 μm 形式检出阈值 3.5σ（在约 5 deg² 范围收录近 3,000 个亚毫米源）；论文指出 3.5σ 阈值对应的假检出率估计约 20%（§2.5 原文），5σ 处观测流量因 flux boosting 典型被高估约 20%，做星表计数须用 deboosted 流量列与完备度改正",
        }
        for k, v in old_sd.items():
            if k not in new_sd and not k.startswith("文献与版本说明") and k not in ("平均 1σ 深度与混淆极限 (Geach et al. 2017, MNRAS)",):
                new_sd[k] = v
        new_sd["文献与版本说明"] = "上述 1σ 深度与 50%/80% 完备流量读自 arXiv 预印本 1607.03904（https://arxiv.org/abs/1607.03904，Table 1、Table 2 原文；正式发表 Geach et al. 2017, MNRAS 465(2), 1789–1806, DOI 10.1093/mnras/stw2721——注意正式卷期经 CSL 核实为 MNRAS 465:1789，预印本为投稿前排版稿，核心表数值已逐项比对一致）。"
        s["depth"] = new_sd
        s["sources"] = _merge_urls(s.get("sources"), add=["https://arxiv.org/abs/1607.03904"])
        caut = list(s.get("cautions") or [])
        for c in [
            "COSMOS 版本完成度警告（S2CLS 论文 Table 1 注释原文）：S2CLS 结束发布时 COSMOS 天区仅完成约 50%（Table 1 面积 2.22 deg² 为该发布口径），后续 S2-COSMOS 巡天补齐同等深度；做 COSMOS 数密度研究务必使用对应深度产品或 S2CLS 官方发布版本说明。",
        ]:
            if c not in caut:
                caut.append(c)
        s["cautions"] = uniq(caut)

    # ------------------------------------------------------------------
    # 14. Broken-DOI published entries: remove verified wrong DOIs and attach
    #     real CSL+arXiv cross-verified papers (and exact PDF constants for
    #     GRS, HELLAS and IPHAS DR2).
    # ------------------------------------------------------------------
    DOI_ONLY_FIXES: dict[str, dict[str, list[str]]] = {
        "clash": {
            "rm": ["10.1088/0004-637X/746/2/188"],
            "add": ["https://doi.org/10.1088/0067-0049/199/2/25", "https://arxiv.org/abs/1106.3328"],
        },
        "mipsgal": {
            "rm": ["10.1088/0004-637X/754/1/71"],
            "add": [
                "https://doi.org/10.1086/596581",
                "https://doi.org/10.1088/0004-6256/149/2/64",
                "https://arxiv.org/abs/1412.4751",
                "https://doi.org/10.26131/IRSA435",
            ],
        },
        "hers": {
            "rm": ["10.1088/0004-637X/772/1/77", "iopscience.iop.org/article/10.1088/0004-637X/772/1/77"],
            "add": ["https://doi.org/10.1088/0067-0049/210/2/22"],
        },
        "glimpse": {
            "rm": ["10.1088/0004-637X/784/2/104"],
            "add": [
                "https://doi.org/10.26131/IRSA405",
                "https://doi.org/10.1086/376696",
                "https://arxiv.org/abs/astro-ph/0306274",
            ],
        },
    }
    for sid, spec in DOI_ONLY_FIXES.items():
        if sid in by_id:
            by_id[sid]["sources"] = _merge_urls(by_id[sid].get("sources"), remove_substrs=tuple(spec["rm"]), add=spec["add"])

    # GRS: FCRAO 14 m Galactic Ring Survey (Jackson et al. 2006 ApJS 163, 145)
    if "grs" in by_id:
        s = by_id["grs"]
        s["sources"] = _merge_urls(s.get("sources"), remove_substrs=("10.1086/511270",), add=[
            "https://doi.org/10.1086/500091",
            "https://arxiv.org/abs/astro-ph/0602160",
            "https://www.bu.edu/galacticring/",
        ])
        s["wavelength"] = "¹³CO J=1–0（静止频率约 110.2 GHz，ν0 = 110.2 GHz）"
        s["coverage"] = "Galactic longitude l = 18°–55.7°, latitude |b| < 1° (total area 75.4 deg², Jackson et al. 2006 abstract)"
        s["depth"] = {
            "典型 1σ rms 灵敏度 (T_A* 尺度)": "σ(T_A*) ∼ 0.13 K（Jackson et al. 2006 摘要原文，在 0.21 km s⁻¹ 速度分辨率下；注意是天线温度 T_A* 标度而非 T_mb）",
            "对应主波束温度 rms 换算": "论文给出主波束效率 η_mb = 0.48（行星观测定标，T_mb = T_A* / η_mb），故 0.13 K (T_A*) 对应 T_mb ≈ 0.27 K（按论文效率系数换算）",
            "信道速度与覆盖范围": "摘要标称速度分辨率 0.21 km s⁻¹；速度覆盖范围 −5 至 +135 km s⁻¹（l ≤ 40°）和 −5 至 +85 km s⁻¹（l > 40°）（摘要原文）；早期相关机 40 MHz/512 信道原生速度采样约 0.21 km s⁻¹，2002 年启用 DCC 相关机后为 50 MHz/1024 信道（原生采样 0.13 km s⁻¹），最终发布网格化产品的平滑信道宽度以 FITS CDELT3 为准",
            **_prov("数值读自 arXiv 预印本 astro-ph/0602160（https://arxiv.org/abs/astro-ph/0602160；正式发表 Jackson et al. 2006, ApJS 163, 145–159, DOI 10.1086/500091——IOP ApJS 论文，经 arXiv API <arxiv:doi> 与 doi.org CSL 双重核对；BU 官网 https://www.bu.edu/galacticring/new_data.html 亦列出 Jackson et al. 该篇为巡天论文）。旧 sources 的 10.1086/511270 经核实为 B 型星大气模型无关论文，已移除。"),
        }
        s["resolution"] = {
            "天线波束 FWHM": "46″（FCRAO 14 m 望远镜在 ¹³CO J=1–0 110.2 GHz 频率处的波束宽度 FWHM，论文摘要与 §2 原文 46 arcsec；旧条目误写约 45″ 已更正）",
            "空间角采样间隔": "22″（平均采样步长 22 arcsec，优于 46″ 波束的一半，满足过采样要求，摘要原文）",
            "谱线速度采样": "最终速度分辨率标称 0.21 km s⁻¹（早期相关机 512 信道原生速度采样 0.21 km s⁻¹；DCC 原生信道采样 0.13 km s⁻¹，引用单通道 rms 时须对应实际立方体信道宽）",
        }
        s["volume"] = "巡天于 1998.12–2005.03 使用 FCRAO 14 m 望远镜 SEQUOIA 多波束接收机（后升级为 32 元双极化）观测，覆盖 l = 18°–55.7°、|b| < 1°，总面积 75.4 deg²，总计 1,993,522 条谱（Jackson et al. 2006 摘要精确值）。"
        caut = list(s.get("cautions") or [])
        for c in [
            "关位置（off-source）谱污染警告（论文实测说明）：所使用关位置中有一处本身存在 V_LSR ≈ 15 km s⁻¹ 的窄 ¹³CO 发射（强度约 0.1 K T_A*），在位置开关模式下造成 l ≈ 32.5°–36° 天区约 15 km s⁻¹ 处负向谱伪影，做该速度段窄线研究需注意核查。",
        ]:
            if c not in caut:
                caut.append(c)
        s["cautions"] = uniq(caut)

    # HELLAS: BeppoSAX/MECS HELLAS II (Fiore et al. 2001 MNRAS 327, 771)
    if "hellas" in by_id:
        s = by_id["hellas"]
        s["sources"] = _merge_urls(s.get("sources"), remove_substrs=("20041514",), add=[
            "https://doi.org/10.1046/j.1365-8711.2001.04736.x",
            "https://arxiv.org/abs/astro-ph/0105524",
        ])
        s["wavelength"] = "4.5–10 keV 主检出能段（仪器总工作含 1.3–10 keV 等子能段，摘要写 5–10 keV）"
        s["depth"] = {
            "巡天点源极限流量": "4–5 × 10⁻¹⁴ erg cm⁻² s⁻¹（Fiore et al. 2001 HELLAS II 摘要原文 down to a flux of 4–5 × 10⁻¹⁴ erg cm⁻² s⁻¹，5–10 keV / 仪器检出能段 4.5–10 keV，与 HEASARC 星表页一致）",
            "检出判据与检出数": "源检出采用 XIMAGE DETECT（小波平滑 + 滑盒检测），保留源在 4.5–10 keV 图像上非背景泊松起伏的概率 >99.94%（对应约 3.5σ 高斯等效置信）；剔除各观测原始目标后正文报告检出 175 个源（HEASARC/CDS J/MNRAS/327/771 公开发布星表收录 147 源，分别标明正文检出数与发布星表收录数两个口径）",
            "极限处源面密度与 XRB 解析度": "在巡天极限流量处源面密度为 16.9 ± 6.4 deg⁻²，对应解析了约 20–30% 的 5–10 keV X 射线背景（XRB，摘要原文）",
            "背景强度参考 (4.5–10 keV)": "MECS 在轴背景（仪器内部 + 70% 宇宙 X 射线背景）约 4.3 × 10⁻³ counts s⁻¹ arcmin⁻²（4.5–10 keV），比 1.3–4.5 keV 波段（约 3.0 × 10⁻³ 同单位）在计入更大背景占比后更利于硬 X 射线源检出（§1 原文数值）",
            **_prov("数值读自 arXiv 预印本 astro-ph/0105524v1（https://arxiv.org/abs/astro-ph/0105524；正式发表 Fiore et al. 2001, MNRAS 327, 771–780, DOI 10.1046/j.1365-8711.2001.04736.x，与 HEASARC saxhellas 页给出的书目码 2001MNRAS.327..771F 及 CDS 来源目录完全一致）。旧 DOI 10.1051/0004-6361:20041514 实为无关 GRB 谱机制论文，已移除。"),
        }
        s["resolution"] = {
            "MECS PSF 半功率半径 (4.5–10 keV，非 FWHM)": "离轴角约 7′ 时约 1.2′；离轴 18.8′ 时增至约 1.65′；离轴 24.5′ 时约 2.2′（HELLAS II 附录原文 PSF half power radius；随离轴角增大且论文说明即使在大离轴角核仍近似轴对称）",
            "点源位置误差半径与可分辨条件": "4.5–10 keV 波段源位置 95% 误差半径约 1′（正文 §1 原文 providing a 95% error radius of 1′，引用 Ricci et al. 1998），比 1.5–4.5 keV 软波段 PSF 尖锐约 2 倍",
            "观测视场规模与曝光": "由 142 个互不重叠的 BeppoSAX MECS 高银纬（|b| > 20°）天区拼成（约 85 deg²）；多数天区净曝光 30–100 ks（其中 20 个天区曝光高于 80 ks），MECS1 失效（1997-05-07）后合并图像由 MECS2+MECS3 组成",
        }
        s["volume"] = "公开 HELLAS 星表（HEASARC 表 saxhellas / CDS J/MNRAS/327/771 table2）收录 147 个高银纬硬 X 射线源（约 85 deg²）；Fiore et al. (2001) 论文正文报告在 4.5–10 keV 图像上按 >99.94% 非泊松背景概率检出 175 个非目标源（HEASARC 页面亦说明其表来自 CDS J/MNRAS/327/771）。"
        s["cautions"] = uniq(list(s.get("cautions") or []) + [
            "能段与仪器口径说明：HELLAS 星表主检出能段为 4.5–10 keV（论文与星表标题常简写为 5–10 keV），观测基于 MECS（ME 气体闪烁正比计数器），不是 PDS 单点准直器巡天（旧 facility 写 BeppoSAX/PDS 不严谨）；同时注意星表来源目录为 CDS J/MNRAS/327/771，非旧错挂的 A&A GRB 论文。",
        ])
        if "BeppoSAX/PDS" in str(s.get("facility")):
            s["facility"] = "BeppoSAX / MECS (Medium Energy Concentrator Spectrometers)"

    # IPHAS DR2 (Barentsen et al. 2014 MNRAS 444, 3230; ID is 'iphas')
    if "iphas" in by_id:
        s = by_id["iphas"]
        s["sources"] = _merge_urls(s.get("sources"), remove_substrs=("10.1093/mnras/staa2567",), add=[
            "https://doi.org/10.1093/mnras/stu1651",
            "https://arxiv.org/abs/1406.4862",
            "https://doi.org/10.1111/j.1365-2966.2005.09330.x",
            "http://www.iphas.org/",
        ])
        s["access"] = _merge_urls(s.get("access"), add=["http://www.iphas.org/"])
        s["summary"] = "IPHAS DR2 发布全球质量控制和定标的 r/i/Hα 单历元测光星表，含 2.19 亿个唯一源（覆盖巡天 footprint 的 92%），平均 5σ 深度 r=21.2、i=20.0、Hα=20.3 mag（Vega）。"
        s["depth"] = {
            "平均 5σ 探测深度 (DR2, Vega)": "r = 21.2 mag，i = 20.0 mag，Hα = 20.3 mag（IPHAS DR2 论文 Table 1 与摘要 Detection limit (5σ, mean)，Vega 星等系统；旧官网约整值约 21/20/20 保留作参考对照）",
            "饱和极限星等 (Vega)": "r = 13 mag，i = 12 mag，Hα = 12.5 mag（DR2 论文 Table 1 Saturation limit，Vega 系统）",
            "曝光时间与星表覆盖比例": "曝光时间 r = 30 s、i = 10 s、Hα = 120 s（Table 1）；星表单历测光覆盖巡天 footprint 的 92%（摘要原文），其余区域或单波段缺失可读取附加观测产品",
            "巡天面积与边界": "Table 1 巡天面积 ∼1860 deg²（摘要简写 1800 deg²），边界 −5° < b < +5°、29° < l < 215°（摘要约写 l = 30° 至 215°）；观测时间 2003.08–2012.11（Table 1）",
            **_prov("全部深度、饱和限、PSF FWHM 与面积数值读自 arXiv 预印本 1406.4862v2（https://arxiv.org/abs/1406.4862；正式发表 Barentsen et al. 2014, MNRAS 444, 3230–3257, DOI 10.1093/mnras/stu1651——OUP MNRAS 论文，已下载 arXiv PDF 核对 Table 1 原值，DOI 经 arXiv API 与 CSL 核实）。巡天设计总述另引 Drew et al. 2005, MNRAS 362, 753–776, DOI 10.1111/j.1365-2966.2005.09330.x（arXiv:astro-ph/0506726）。旧 DOI 10.1093/mnras/staa2567 经 CSL 核实为无关 GRB 喷流论文，已移除。"),
        }
        s["resolution"] = {
            "DR2 星表实测 PSF FWHM 中位数": "1.1″ (r)，1.0″ (i)，1.1″ (Hα)（DR2 论文 Table 1 PSF FWHM (median)；摘要给出总体中值 seeing 1.1″）",
            "网站概括 seeing 对照": "IPHAS 官方 survey 页概括栏写 Median seeing 1.2″（巡天总体宣传口径）；具体做星象轮廓或点源拟合请按波段使用 DR2 Table 1 的 1.1/1.0/1.1″ 或逐帧 FWHM 列",
            "像素尺度与探测器": "0.33″/pixel（INT 2.5 m 望远镜 WFC 宽视场相机，4 片 2048 × 4100 CCD；DR2 Table 1 与正文均核实）",
            "Hα 滤光片参数": "中心波长 6,568 Å，带宽 95 Å（IPHAS 官方 survey 页给出参数；窄带 Hα 星等为 Vega 系统窄带口径，不可直接当宽带 AB 星等使用）",
        }
        s["volume"] = "IPHAS DR2 星表含 2.19 亿（219 million）个唯一源的单历星光度测量（r、i、Hα 三波段全局重定标，覆盖 29°<l<215°、|b|<5° 标称约 1,860 deg² footprint 的 92%，Barentsen et al. 2014 摘要与 Table 1）；VizieR 目录编号 II/328，原始管线图像经 IPHAS 官网入口发布。"

    # ------------------------------------------------------------------
    # 15. superMIGHTEE DR1: unregistered data DOI in access (404) -> 200 IDIA
    #     data page, formal ApJ DOI 10.3847/1538-4357/adf6dc verified via CSL.
    # ------------------------------------------------------------------
    if "supermightee_dr1" in by_id:
        s = by_id["supermightee_dr1"]
        s["sources"] = _merge_urls(
            s.get("sources"),
            remove_substrs=("10.71621/n9hd-sj09", "dx.doi.org/10.71621"),
            add=["https://doi.org/10.3847/1538-4357/adf6dc"],
        )
        s["access"] = _merge_urls(
            s.get("access"),
            remove_substrs=("10.71621/n9hd-sj09", "dx.doi.org/10.71621"),
            add=["https://gateway.idia.ac.za/pages/supermigthee-dr1/"],
        )
        s["cautions"] = uniq(list(s.get("cautions") or []) + [
            "数据 DOI 解析异常提示（2026-12-23 实测）：IDIA 官方 DR1 页（https://gateway.idia.ac.za/pages/supermigthee-dr1/，HTTP 200，提供全部 FITS 图与星表下载）页面上印的数据 DOI 为 10.71621/n9hd-sj09，但该 handle 在 doi.org 解析器返回 404（未注册）；因此本页 access 直接给出可用的 IDIA 数据页 URL，sources 同时给出项目论文正式出版 DOI 10.3847/1538-4357/adf6dc（Lal et al. 2025, ApJ 991, 9，经 CSL 核对）。",
        ])

    # ------------------------------------------------------------------
    # 16. Draft DOI integrity fixes (verified via Crossref/arXiv API + CSL).
    #     Draft publicationState and geometry reasons are preserved (except
    #     appending real broken-link/DOI notes where appropriate).
    # ------------------------------------------------------------------
    DRAFT_DOI_FIX = {
        "s4g": (["10.1111/j.1365-2966.2010.17238.x"], ["https://doi.org/10.1086/657638", "https://arxiv.org/abs/1010.1592"]),
        "taipan": (["10.1093/mnras/stx1902"], ["https://doi.org/10.1017/pasa.2017.41", "https://arxiv.org/abs/1706.01246"]),
        "vvds": (["10.1051/0004-6361/201345483"], ["https://doi.org/10.1051/0004-6361/201322179"]),
        "mals": (["10.1093/mnras/stae1142"], ["https://doi.org/10.1051/0004-6361/202450291", "https://arxiv.org/abs/2408.16619", "https://doi.org/10.3847/1538-4365/acf7b9"]),
        "dame_co": (["10.1086/384444"], ["https://doi.org/10.1086/318388", "https://arxiv.org/abs/astro-ph/0009217"]),
        "sgps": (["10.1086/425050"], ["https://doi.org/10.1086/430114", "https://arxiv.org/abs/astro-ph/0503134", "https://doi.org/10.1086/508467", "https://arxiv.org/abs/astro-ph/0609010"]),
    }
    for sid, (rm, add) in DRAFT_DOI_FIX.items():
        if sid not in by_id:
            continue
        s = by_id[sid]
        s["sources"] = _merge_urls(s.get("sources"), remove_substrs=tuple(rm), add=add)
        s["access"] = _merge_urls(s.get("access"), remove_substrs=tuple(rm))
        # Also remove these exact DOIs from access even if not the only wrong token above
        for u in rm:
            s["access"] = [x for x in s["access"] if u not in x]

    # Draft-specific access/reason adjustments so access links are valid & honest
    if "vvds" in by_id:
        s = by_id["vvds"]
        # access already retains alasky MocServer URL; add verified formal DOI for release-matched reference
        if "https://doi.org/10.1051/0004-6361/201322179" not in s["access"]:
            s["access"].append("https://doi.org/10.1051/0004-6361/201322179")
    if "mals" in by_id:
        s = by_id["mals"]
        # mals-dr2.irap.omp.eu DNS currently fails (NameResolutionError); move it from access to sources note and use 200 IRAP root in access
        s["access"] = [u for u in (s.get("access") or []) if "mals-dr2.irap.omp.eu" not in u]
        if "https://www.irap.omp.eu/" not in s["access"]:
            s["access"].insert(0, "https://www.irap.omp.eu/")
        dr = str(s.get("draftReason") or "")
        if "mals-dr2.irap.omp.eu" not in dr:
            s["draftReason"] = dr.rstrip("。") + "；另核查发现旧 DOI 误挂无关论文已更正为 MALS DR2 正式论文（A&A 690, A163, DOI 10.1051/0004-6361/202450291），原 mals-dr2.irap.omp.eu 域名在 2026-12-23 核查时 DNS 解析失败，暂以 IRAP 主站为可用档案入口。"
