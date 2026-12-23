# 数据来源、许可与致谢说明（Data Attribution & Licensing Notice）

本文件说明 `sky-survey-atlas` 代码与天文数据之间的许可边界。**在使用本项目成果撰写论文或再发布数据时，请务必阅读并遵守原始巡天与数据中心的最新政策。**

## 1. 代码与整理文本 vs. 原始天文数据

- 仓库中的脚本（`scripts/`、`tests/`）与项目自己撰写的说明性文字采用根目录 `LICENSE`（MIT License）发布。
- **原始天文观测数据、官方星表、官方 MOC / footprint 几何以及由它们派生的覆盖边界不属于 MIT 许可范围**：它们的权利归各自巡天团队、观测设施、出版方与数据中心所有，受各自许可协议、数据发布政策和致谢条款约束。
- `data/footprints.json`、`data/manual_footprints.json`、`data/footprints.resolved.json` 中包含大量从官方 MOC（Multi-Order Coverage map）或官方边界/星表分布导出的几何。使用这些几何（例如做天区交叉匹配、选择函数估计）时，应当把它视为对应巡天的派生数据产品并遵守上游条款。

## 2. 本仓库不重新分发的内容

为尊重版权并控制仓库体积，以下内容**故意不纳入版本库**（见 `.gitignore`）：

- 从出版商网站或预印本平台下载的论文 PDF（包括 arXiv 预印本 PDF，其版权归作者及原许可条款所有）；
- 从 MocServer / 各数据中心在线下载的原始 FITS / MOC / HiPS 缓存文件。

本项目仅嵌入经整理的巡天元数据、文献引用、来源链接与简化/导出的覆盖几何。您本地运行抓取脚本下载到 `cache/` 的文件仍归原提供方条款约束。

## 3. 各主要数据提供方与使用要点

| 提供方 | 在本项目中的用途 | 使用与致谢要点 |
| --- | --- | --- |
| **各巡天团队与原始论文作者** | 巡天设计目标、深度、角分辨率、面积、源数等一手参数 | 详情页 `sources` 均给出正式发表 DOI。在论文中描述或引用某巡天的深度/分辨率数值时，请引用该原始巡天论文，不要只引用本图谱。 |
| **NOIRLab Astro Data Lab**（`datalab.noirlab.edu`） | 官方 MOC、数据集页面参数、TAP / SIA 服务与目录表 | 数据页明确标注的开放许可（例如 VHS 页注明 **CC BY 4.0**）及官方要求的 program acknowledgment 适用；使用时同时遵守页面上的致谢文本。 |
| **ESO Science Archive Facility / Phase 3**（`archive.eso.org`、`qi`、`rm`） | VHS、VMC、VVV 等 VISTA 公共巡天及 ESO 数据的覆盖与参数 | ESO 数据产品有官方归档 DOI（形如 `10.18727/...`）以及页面指定的 Acknowledgment Policy。例如 VHS DR5 官方发布说明 §7 指定致谢原文为：*"Based on data products created from observations collected at the European Organisation for Astronomical Research in the Southern Hemisphere under ESO programme 179.A-2010 and made use of data from the VISTA Hemisphere survey (McMahon et al., 2013) with data pipeline processing with the VISTA Data Flow System (Irwin et al., 2004, Lewis et al., 2010, Cross et al., 2012)"*。具体巡天请使用该巡天对应官方页给出的原文与 programme 编号。 |
| **CDS（MocServer `alasky.cds.unistra.fr`、VizieR、HiPS、Aladin）** | 官方 MOC 检索、星表目录（`J/...`、`II/...` 等）、HiPS 图层 | 引用 VizieR 目录时请同时引用原始发表论文与 CDS 星表服务；注意 MOC 目录 ID 对应的**数据发布版本**是否与您使用的版本一致（本项目审计中曾发现早期版本 MOC 与 Final 版本不一致的情况）。 |
| **IRSA（NASA/IPAC Infrared Science Archive）** | 红外/亚毫米巡天（Spitzer、WISE、Herschel、2MASS 等）的 MOC、数据集 DOI 与参数 | IRSA 各数据集页面明确给出数据集 DOI（形如 `10.26131/IRSA...`）和指定引用文献（例如 MIPSGAL 页指定 Carey et al. 2009 与 Gutermuth & Heyer 2015），请按页面要求一并引用。 |
| **MAST / STScI**（含 HLSP 高级数据产品） | HST 巡天（CLASH、PHAT 等）、Herschel/Euclid 等档案产品 | 每个 HLSP 产品的 `README` / 数据页给出专属致谢与引用要求（有的要求引用多个后续分析论文），使用前请阅读对应 `hlsp_*_readme.txt`。 |
| **NASA HEASARC / LAMBDA / CGRO / BeppoSAX / XMM 等高能档案** | X 射线与伽马射线巡天的星表、图与参数 | 遵守 NASA 数据使用政策与相应任务致谢规范；引用星表时注明所用版本（如 CSC、4XMM 等具体 DR）。 |
| **Gaia / ESA Gaia DPAC、LAMBDA（ACT、BICEP/Keck、Planck、WMAP 等）** | 天体测量与 CMB 巡天图、波束、协方差产品 | 使用 Gaia 数据须按 Gaia 数据发布政策致谢（含 Gaia Consortium 经费/设施致谢）；CMB 实验数据（如 ACT DR6、BK18）请引用对应数据发布与似然论文。 |

## 4. 参数口径与免责声明

本项目是一个**导航与比较工具**，而不是原始数据权威发布方：

- 页面中的深度可能属于不同口径（例如 5σ 点源极限、1σ 图 rms、50%/80% 人工星完备流量、S/N=10 或 S/N 阈值选源限、巡天阶段 rms 等），详情页已尽量逐项标明口径与版本；**不同口径之间不可直接横向相减或排序比较**。
- 预印本（arXiv）参数在整理时均核对了对应的 `<arxiv:doi>` 或 `doi.org` CSL 出版元数据，并注明所读预印本版本；正式引用请以期刊正式出版版本为准。
- 如果您发现某巡天存在遗漏、版本过时、数值或链接有误，欢迎通过 Issue 提供一手官方链接或原始论文 DOI。
