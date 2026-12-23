# 巡天数据图谱：完整开发与审计记录（第一至第六轮）

> 本文档完整保留了项目从初始构建到 2026-12-23 第六轮审核的全部详细记录（收录决策、几何来源、参数核对过程、网络限制与历史命令），供科研溯源查阅。日常项目说明、构建与部署方式请看仓库根目录的 [README.md](../README.md)。
> 记录中的 `源数据/`、`工具/`、`原型/` 与 `缓存/` 是开发期工作区的目录名；在本公开仓库中分别对应 `data/`、`scripts/`、`index.html`（根目录）与已忽略的本地 `cache/`（及 `data/evidence/`）。

---

一个面向天文科研数据检索的静态、自包含网站。目标是把“这个巡天有什么数据、覆盖哪里、原始目的是什么、现在适合做什么、如何第一次上手”放在同一页内，并用统一银道 Mollweide 投影展示每个项目的覆盖几何。全天图以 **l = 0°、b = 0° 的银心为中央经线**，跨经线 footprint 在投影时自动展开，避免在银心处被切开。

当前数据文件包含 **212 个条目**：**167 个已发布公开巡天/巡天型档案**，以及 **45 个待补/待核草稿**；解析后共 **168 个覆盖图几何**（167 个已发布条目全部具备独立覆盖图）。2026-12 覆盖图完整审计后补入 DECam 独立巡天 DELVE（DR3）与 SMASH（DR2），并在第四轮缺口审计中新增发布 7 项独立巡天、将 4 项草稿升级发布、把 Euclid 更新到 DR1-Foundation。随后第五轮**科研人员视角参数与结构逻辑审核**又新增发布 **5 个独立巡天/独立版本星表**（CatWISE2020、VHS DR5、KASI KS4 DR1、PHAST DR1、PHATTER），把已发布条目从 162 增至 **167**。仍在 `draft` 队列的代表项目包括 Rubin/LSST（DP1/DP2 尚在专有保护期）、J-PLUS（DR3 已公开但 DR3 几何未整合）、VVDS（Final 已公开，现有 VizieR MOC 属早期 DEEP 不冒充 Final）、MOSDEF（原团队官网失效、最终合并星表官方存活入口待核）与 DeMCELS DR1（官方 SIA/Archive 图像已公开但 20 个 tile 精确多边形未整合）等。这里的“完备”指明确的收录标准、可核验来源、公开可见的待核队列和可持续扩充的数据模型，不声称已经穷尽所有天文档案。

## 2026-12 缺口审计

针对“有公开数据但被遗漏”的项目做了系统性复核，并新增发布：Euclid Q1、SkyMapper DR2、Hipparcos-2、ATLASGAL、CHIPASS、SUMSS、CHIME/FRB Catalog 1、xGASS、EUVE、Uhuru/4U、EXOSAT、Insight-HXMT DR15、DREAMS DR1、Roman 首批图像/计划 GBTDS，以及 MGCLS DR1、KMTNet 公共日志与派生目录、GECAM 公共暴发目录、CRAFTS 宽带预发布。2026-12 的第二轮波段审计又补入 SPHEREx、HI4PI、WENSS、PMN/GB6、CGPS、MWISP、GRS、Hi-GAL、HerS、SEDIGISM、VLA-COSMOS、HAWC、LHAASO、IPHAS、VPHAS+、CFHTLS、DENIS、SuperWASP、CHILES、ASPECS、A³COSMOS/A³GOODS-S、GLIMPSE、MIPSGAL、RXTE、Suzaku、IXPE、XRISM、Fermi/GBM、BATSE、BeppoSAX/1SAX/HELLAS/WFC、HFF、CANDELS/3D-HST、CLASH 和 LEGUS。每个新增发布条目都有独立覆盖几何、官方来源、上手步骤与限制说明；Roman 使用 `planned` 状态和 `planned-footprint` 方法，明确区分计划覆盖与已完成观测。DREAMS 的图形使用 DR1 全量源表重建的经验 footprint，Roman 使用 2026.4.3 spring/autumn detector-level 布局，而不是等效圆或外包矩形。

版本或 footprint 尚未闭环的项目进入 `draft` 队列，并在“来源与收录标准”页公开显示原因；校验器也会把“只有 MOC 却没有巡天记录”的情况列为缺口警告。

### 2026-12-22 第四轮系统缺口审计（“还有没有可能遗漏的巡天项目”）

本轮不只凭印象列名字，而是用四个独立目录源交叉比对：NOIRLab Astro Data Lab 官方 `/data` 支持的 32 项数据集页、IRSA `irsa_directory` 官方 MOC 目录与 IRSA TAP 表清单、IRSA Euclid DR1 官方版本页、CDS MocServer 官方记录（逐个 `ID` 或单条件 `ID="*kw*"` 查询 `get=record` 并核对 `obs_title`/`dataproduct_type`，再在 Python 内过滤）。审计发现并处理了四类问题：

- **版本过时（已更新）**：`euclid` 从 Q1（63.1 deg²）升级到 **Euclid DR1-Foundation**（2026-11-12 公开，完整 DR1 预计 2027 年中；约 1.8 PB）。面积按官方原文严格分三层：Wide Survey 高级处理验证 ~1,900 deg²、Wide Survey DR1 总覆盖 2,100 deg²（Tereno et al. `arXiv:2611.17040`）、IRSA 当前已入库 MER Wide+Deep mosaic 共 10,990 个去重官方多边形并集 ~2,381 deg²（含 Deep 与部分非 Wide 拼接块，用 `official-footprint` 绘制，IoU≈0.986）。另含地面 ugriz 测光（ESA Explanatory Supplement 执行摘要）。
- **完全未收录的独立巡天（新发布 7 项）**：
  - **DECaPS DR2**：官方精确文字边界 `|b| ≤ 10°`、`−124° < l < 6°` 矩形包络（`official-boundary`，包络球面面积 ~2,587 deg² 对应官方 2,700 deg² 概述口径）；grizY 5σ 23.5/22.6/22.1/21.6/20.8 mag，`decaps_dr2.object` 3,319,085,597 行，VAC `stellar_inference` 709,129,917 行。
  - **PGIR DR1**：官方 30,470 deg² 与精确球帽 `Dec ≥ −28.505°` 球面面积精确吻合（`official-boundary`），并经官方 epochs 图验证 99.7% 以上彩色覆盖像素在该边界以北；J 波段、30 cm + H2RG、FOV 25 deg²、像素 8.7″/4.35″、银道面外 5σ 15.7 AB mag（与论文 14.9 Vega mag 口径换算一致）、内部天体测量 ~27 mas、银道面 ~1 天/河外 ~4–5 天 cadence；并列说明概述 286M 源与 `pgir_dr1.sources` 1.488 亿行、`photometry` 475.9 亿行口径差异。
  - **GPIPS**：IRSA 官方空间 MOC（`gpips.moc.fits`）精细提取连续长条轮廓（`official-moc`，MOC 面积 ~74.6 deg² 对官方页 76 deg²，IoU≈0.981），对应 Perkins 1.8 m + Mimir、H 波段 1.6 μm 偏振、3,237 个 10′ 视场（DOI `10.26131/IRSA665`）。
  - **NSC DR2**：从官方发布的 DR2 目标密度图（银道 Mollweide）提取非灰覆盖区（`official-image`），以 LMC `(l=280.47°, b=-32.89°)` 与 SMC `(l=302.81°, b=-44.33°)` 精确位置双重锚点验证左右经度方向，提取球面面积 ~35,232 deg² 对官方精确 35,273 deg²（IoU≈0.999）；正文提示精确逐像元覆盖比例查 `nsc_dr2.coverage` 表（nside=4096）。
  - **PHAT**：从官方带 RA/Dec 网格刻度的 23 砖覆盖图分割绿砖反投影提取（`official-image`），图像顶部标签 `12.2…10.4` 为 RA 度数；用 MAST 官方 `phot.fits` 真实星点中位坐标交叉验证标定（`b01-west` 中位 `(10.68456°, 41.26737°)` 与 M31 中心精确重合）；`phat_v3.phot_mod` 137,852,215 行，全部文件在 MAST（`hlsp/phat`）。
  - **HETDEX PDR1**：下载官方 MPE SciServer 公开镜像主索引 `ifu-index.fits`（431,713 行，全部 IFU），用其中 `flag==1`（官方定义“完全可用”标记，极性与立方体 `MASK` HDU 相反）的 129,382 个 IFU 中心画位置标记圆（`catalog-derived`）；明确非连续有效 IFU 覆盖官方精确为 **86.67 deg²**、光纤填充因子仅 ~22%、数据立方体局部天空扣除不适合绝对面亮度测量、tracker 角定向非北向上须用 WCS、HPSC2 总条目 1,085,129 与分类计数重叠口径。
  - **DEIMOS 10K**：经 IRSA 官方 README（`Hasinger et al. (2018), ApJ 858, 77`）确认 IRSA `cosmos.cosmos_deimos_redshift`（10,770 行）就是官方托管的 DEIMOS 10K 星表；按官方源坐标画离散 slit 位置标记圆（`catalog-derived`），明确非连续成像面积与多输入星表选择函数。
- **公开数据已发布但仍在草稿队列（本轮用官方目录 MOC 升级 4 项为 published）**：`splus`（DR4，`CDS/II/380/splusdr4`，`catalog-derived` 星表源轮廓）、`vipers`（PDR-2，`vipersw1`+`vipersw4` 子 MOC 经 `parentId` 合并到母项，`catalog-derived` 两组轮廓）、`wigglez`（Final DR，`CDS/J/MNRAS/474/4151/wigglez`，`catalog-derived` 位置标记圆；并修正草稿误写的 `J/MNRAS/475/425` 与 VIPERS 误写的 `III/283` `mapSource`）、`deep2`（DR4，`CDS/III/268/deep2all` 精细长条轮廓，`catalog-derived`）。
- **保留草稿但更新到 2026-12 最新核实状态，或新入公开草稿队列**：
  - `rubin_lsst`：按 Rubin 官方 2026-12-17 更新的数据发布政策页更新——DP2（2026-12-15 发布，coadd ~3,000 deg²、单曝光 ~15,000 deg²）与 DP1 均属 **proprietary（2 年保护期）**；公开警报流自 2026-02-24 全球开放、MPC 太阳系数据公开、PPDB（2026-11-30）公开 TAP 可查；因尚无不受专有权限制的公共图像/共叠加星表 DR，保留 `draft`。
  - `jplus`：更新至 DR3 public（`3,192 deg²`、47.4M 源口径见 `arXiv:2404.16567`；1,642 个 2 deg² 视场见光度定标论文 `arXiv:2301.12395`，解释 ~3,284 deg² 包络口径）；不拿 VizieR DR1 MOC 冒充 DR3，保留 `draft`。
  - `vvds`：更新 Final 官方数字（35,016 星系和 I 型 AGN，面积 0.142–8.7 deg²，Wide/Deep/Ultra-Deep 积分 0.75/4.5/18 h，`i_AB` 至 24.75，`arXiv:1307.0545`）；说明 `CDS/III/250/vvds_dp` 属 2005 早期 VVDS-DEEP 而非 Final，保留 `draft`。
- **前端坐标反查矩阵常数笔误修复（本轮实测抓到）**：`template.html` 的 `equatToGalactic` 第三行第三列手抄成了 `0.4568448259`（正确值 `0.4559838…`），导致赤道坐标反查的银纬 `b` 产生约 `0.04°–0.05°` 的系统偏差（`l` 不受影响）。现已将前端 `equatToGalactic` 的 3×3 矩阵替换为与 `prepare_footprints.py` 中 `gal_to_icrs_matrix()` 完全一致的精确转置矩阵，并新增回归测试锁定前后端矩阵逐元素一致。
  - 新入草稿 `mosdef`（原团队官网域名已失效跳转，MAST/VizieR 无独立星表入口，原始 MOSFIRE 在 KOA 公共档案）与 `demcels`（官方 DR1 LMC 54 deg²、20 场图像已在 SIA/Astro Archive 公开，但 tile 精确多边形未整合，官方观测图无坐标刻度不盲猜反投影），均写明 `draftReason` 并在来源页公开可见。

### 2026-12-22 第五轮科研人员视角参数与结构审核

针对“深度和分辨率很多没补充、UI 与结构逻辑还需优化”的审核请求，本轮把重点从几何覆盖转到了**物理参数真实性、口径区分和真实可用性**：

- **审核发现的深层数据问题**：167 个已发布条目里原有 **107 个 `depth` 只是通用套话壳**（甚至把 GALEX 紫外巡天、HIPASS 之外的 X 射线任务统一写成“事件/暂现源触发阈值”，把 TESS/Kepler/K2/SuperWASP 光变巡天和射电巡天统一写成“积分曝光次数与 seeing/波束条件变化”模板），**58 个 `resolution` 只有 `分辨率说明` 套话**，另有数十条裸字符串或失配常数（如 ATLASGAL 原写 `≈10″`，核官方 SkyView 参数应为 `19.2″`）；大量条目的 `volume` 是 `"规模见上方数据产品列表与官方星表行数说明"` 自我指代占位句；`quickStart` 把 Datalab 表名写成不存在的 `ks4.idual_master`、`phast.object`（真实 TAP schema 为 `ks4_dr1` 和 `phast_dr1`）。
- **引用与版本错配修正**：
  - `atlasgal`：旧 `sources` 的 VizieR 目录 `J/A+A/558/A94` 与 `arXiv:1211.0741` 并非同一篇论文（后者是 Contreras et al. 2013 **A&A 549, A45**，DOI `10.1051/0004-6361/201220155`），已换成正确 DOI；
  - `bolocam_gps`：旧 DOI `10.1088/0067-0049/181/2/321` 实际指向 Spitzer c2d 论文，已替换为 BGPS 正式文献与 IRSA 数据集 DOI `10.26131/IRSA482`；
  - `herschel_hrs`：样本数由误写的“约 460”更正为 HRS 原始论文的 **323 个体积限完备、K 波段选、距离 15–25 Mpc 星系**（DOI `10.1086/651535`）；
  - `a3cosmos_goodss`：错误 `arXiv:2405.12365` 替换为正式目录论文 DOI `10.1051/0004-6361/202348407`（`arXiv:2403.03125`）；
  - `help`：名称原先 `HELP / Herschel PEP DR1` 混淆了 HELP 与 PEP 两个不同巡天，已正名为 `HELP (Herschel Extragalactic Legacy Project)` 并在限制说明中解释。
- **死链与入口更新**：移除或替换 DNS 失效域（`www2.mpa-garching.mpg.de`、`chiles-survey.org`、`6dfgs.org`、`6dfgs.net`）、退役域（`archive.nrao.edu` 替换为实测 200 的 `https://data.nrao.edu/`）、真实 404 页（`bicepkeck.org/data_products.html`）、返回 402 的旧门户（`hedam.lam.fr`）、超时页面（`pole.uchicago.edu`）以及裸 TAP 根地址中浏览器 GET 返回 404 的 `xamin/vo/tap`（换成可达的 `https://heasarc.gsfc.nasa.gov/xamin/` 人机界面）。ATLASGAL/SEDIGISM 原项目库现改为密码保护访问、SAMI 原官网 `sami-survey.org` 显示 Macquarie 维护页（换为实测 200 的 DataCentral 官方 SAMI 文档与门户），均在条目限制说明中如实写明。6dFGS 换用实测活跃的 WFAU 官方 DR3 数据库 `http://www-wfau.roe.ac.uk/6dFGS/` 并通过其在线 SQL 实测核验 K 选主样本目标数与选源上限 `K < 12.75`。`access` 中的 arXiv 论文摘要链接全部移到 `sources` 作引用，`access` 只留数据入口。
- **参数量化与单位口径成果**：
  - **`depth`**：116 条写入本轮重新核对的一手定量深度/灵敏度/选源规则，其余 51 条保留已有核实定量值（共 **167/167 无占位壳**）；无法给单一 5σ 阈值的档案型或时域任务，给出官方曝光/S/N/星等分布、官方定义的选择函数阈值或 TAP 星表 `limitmag`/误差分位数，并明确标注“非 5σ 完备极限”；
  - **`resolution`**：122 条替换为精确 PSF/波束 FWHM（或 HEW 口径注记）、像素尺度、光谱分辨率 R、色散通道与波长覆盖，其余保留已核实值，套话壳为 **0**；
  - **`unitNote`**：**167/167** 已发布条目全部配有定标系统与单位提醒（AB/Vega/b_J/Hp/Kp/Tmag 区分、Jy/mJy/μJy 与 mJy/beam、ph cm⁻² s⁻¹ 与 erg cm⁻² s⁻¹、mCrab 依赖能段、B1950 参考系、MWISP `±` 字符串列、CHIME `-9999` 哨兵、CANDELS 未做银河消光与 `1σ arcsec⁻²` 口径等）；
  - **新增 `tap` 字段**：**83 个已发布条目**挂载了在本机于 **2026-12-22 线上实际执行并返回真实行**的 ADQL 示例（服务分布：HEASARC Xamin 36、NOIRLab Datalab 22、IRSA 17、MAST 子库 4、NASA Exoplanet Archive 2、Gaia Archive 1、LAMOST 1）。全部清理了 IRSA 自动添加的内部空间辅助列 `z`（改为真实物理流量/星等列后重新线上验证）。其余 84 个已发布条目主要是 CMB 天图、亚毫米/射电数据立方体或未在公共 TAP 托管源表的项目，不为凑数伪造未实测查询。
- **UI、结构与交互优化**：
  - 卡片和 CSV 导出实时调用 `headlineSpecText`（不再使用 Python 预存的粗糙 `headlineSpec` 字段），自动把平铺波段表显示为带色点的波段网格或 `g=… · r=…` 内联摘要，把口径备注沉底弱显示；对比页只展示优先前 3 项并附“完整参数 →”链接，同时修复了单位重复拼接（`nm nm`）；
  - 覆盖图谱的波段按钮现在**直接过滤地图图层**并写入 URL `band`，新增“高亮当前波段结果”（上限 24 层）与“清空筛选与图层”；裸路由 `#/atlas` 会清空上次图层状态；坐标反查支持十进制、`hh:mm:ss`、`05h35m17s`、空格六段与逗号分隔格式，计划中条目统一排在已发布数据之后并标 `（计划中）`；
  - 详情页新增 **`ADQL / TAP 快速查询（已线上实测）`** 独立小节与目录跳转按钮（仅在有 `tap` 时出现），展示版本标签、服务根地址、表名、实测返回行数与锚点，支持一键复制 ADQL 或复制 TAP 服务根地址；相近巡天改为按同家族、波段 Jaccard、数据类型 Jaccard 与主波段加权打分（如 PHAST 相关首位为 PHAT、PHATTER）；来源页 45 条待核草稿改为带固定最大高度的逐条滚动列表；
  - 上手指南改为**标准 ADQL 几何查询与 Datalab `q3c_radial_query` 双栏实测模板**，并补充 MAST 0.25° 半径上限与子库地址、IRSA 裸表名与无 `OFFSET`、Xamin 不支持 CSV、NEA 表名大小写和 B1950 参考系转换等实操差异。
- **本轮真实浏览器实测抓出并修复的交互 bug**：
  - 全局 `document` click 代理开头用 `if (!target) return`（`target` 只匹配 `button/a/input/select/summary`）提前拦截了写在末尾的 SVG 地图点击分支，导致“点击地图设置坐标”完全失效——已将地图点击移到守卫之前并用 `getScreenCTM()` 精确换算 viewBox（附静态回归测试）；
  - IAB WebView 中 `behavior: "smooth"` 不推进动画且原代码未尊重 `prefers-reduced-motion`——TOC 跳转现支持减少动态偏好并带 400ms 未到位 `auto` 兜底；
  - 移动端 Guide 卡片内长 URL 溢出（390/360px）、详情网格移动端 `1fr` 被表格最小内容撑宽（360px LAMOST）、320px 目录排序下拉框撑宽工具栏——全部改为 `minmax(0, 1fr)`/`min-width: 0` 并加 URL 换行规则。
- **验证结果**：`validate.py` **Errors: 0**（新增占位壳、错配模板句、`unitNote`、`regionType` 和 `tap` 方言校验规则，并含能识别坏数据正反例的单测）；`test_geometry.py` **27 项全过**（含 Node 驱动的 5 种坐标格式等价解析与全部 212 条 `headlineSpecText` 无 `undefined/NaN` 检查）；IAB 真实浏览器下 **167/167** 个详情页渲染断言全过、390/360/320 三档视口共 48 组复杂路由横向溢出为 **0**、运行时 **JS 错误为 0、外部域名资源请求为 0**；新增来源/入口链接抽检 175 个，173 个直接通过，2 个异常中 1 个 Xamin 裸根 404 已修正、1 个为 Datalab 临时 TCP 超时；关键页面截图保存在 `缓存/screenshots/`。
- **外部服务网络状态说明（2026-12-22 本机出口实测，如实告知）**：NOIRLab Datalab（`datalab.noirlab.edu` 与 `astroarchive.noirlab.edu`）在会话前中段可访问（已完成 schema 抓取与 22 条 ADQL 实测返回行），但在会话后段从本机出现 TCP `ConnectTimeout`（不是 HTTP 404）；若稍后访问 Datalab 链接或 TAP 超时，请稍后重试。IOP（`iopscience.iop.org`）对本机机器人请求限流 429（本轮已下载并核读本地 PDF 原文，不再向 IOP 发请求；条目引用写规范 DOI/文章页 URL）；CDS VizieR/cdsarc 处于官方临时维护离线状态（目录引用链接保留作正式出处）；arXiv/CrossRef 接口对本机共享 IP 返回 429，未强行请求。由于存在这类环境网络限制，上表链接抽检区分了“真实 404/域名解析失败”与“临时维护/限流/TCP 超时”。**（2026-12-23 更新：arXiv 主站/API 与 Crossref 的临时 429 已解除，实测均返回 200，已据此完成第六轮预印本补参和全库 DOI 核查，见下节。）**

### 2026-12-23 第六轮 arXiv 预印本参数补入与 DOI 完整性审计

本轮直接针对科研用户提出的问题“**A&A（`aanda.org` 的 JS 挑战）和 OUP（MNRAS 在 `academic.oup.com` 的 Cloudflare）看不到原文的论文，arXiv 里是不是应该有？**”做了实证——答案是**基本都有**：A&A、MNRAS（OUP）乃至 IOP（ApJ/ApJS/PASP）的绝大多数巡天主论文都公开存放在 arXiv。当天实测 `arxiv.org`、`export.arxiv.org`（官方 API）与 `api.crossref.org` 的临时 429 限流均已解除（均 HTTP 200）。全程没有硬绕出版商反爬或付费墙，而是走 **arXiv 公开预印本 + 官方发布说明 + 出版商 DOI 元数据**三条开放通道完成交叉核验。

#### 1. 合规下载与安全读取流程（可复现）

- **arXiv 礼貌下载**（`工具/fetch_arxiv_round6.py`）：严格**单线程、每次请求间隔 ≥4.5 秒**（高于 arXiv 官方建议的 3 秒间隔），先经 `export.arxiv.org/api/query` 核对每篇的精确 `<arxiv:doi>`（有 `<arxiv:journal_ref>` 时也核对）与版本号（优先 v2 等修改版，若仅 v1 则如实记录读的是 v1），按显式版本 URL 下载；一旦遇到 HTTP 429/503 或非 `%PDF-` 响应立即终止整批（本次 20 篇下载零 429）。下载前若目标已有完整 PDF 则跳过重下。
- **不可信文件隔离规则**：每篇 PDF 放在独立新建空目录 `缓存/untrusted_pdfs_round6/<key>/paper.pdf`；脚本一律放在 `工具/`（不在下载目录内），读取一律用 `python3 -I 工具/extract_pdf_text.py <pdf路径> <txt路径>` 并把所有路径作为参数传入（不执行 PDF 内任何内容）。提取脚本同时输出左右分栏正文与整页原文附录（宽表查数用）；关键表格（如 COMPTEL Table 1）另渲染整页 PNG 人工目检。文本缓存在 `缓存/untrusted_pdfs_text_round6/`。本轮共下载并精读 **20 篇 arXiv 预印本 PDF + 1 份 ESO 官方 VHS DR5 发布说明 PDF**（21 份 PDF）。
- **正式出版信息核验**：除 arXiv `<arxiv:doi>` 外，对每个正式 DOI 用 `doi.org` 的 **CSL 内容协商**（请求头 `Accept: application/vnd.citationstyles.csl+json`，由 Crossref/DataCite 直接返回出版商登记的 JSON 书目元数据，不请求 `academic.oup.com`/`iopscience` 正文页）核对标题、期刊、卷、期、页码与发表年份。优先级原则：参数值必须来自读过的 PDF 原文表格/段落；预印本版本号与正式版对应关系写进每条 `depth["文献与版本说明"]`（前端自动淡显沉底），`sources` 同时保留正式 `https://doi.org/...` 与 `https://arxiv.org/abs/...` 双链接。仅有个别情况：ACT DR6 Maps（`2503.14451`）arXiv 摘要页注明 “Part of DR6 suite of papers submitted to JCAP”，作者未在 arXiv 登记正式期刊 DOI，故**只挂 arXiv 与 NASA LAMBDA 官方链接，不编造期刊 DOI**。

#### 2. 本轮从原文核实并写入的硬常数（16 个条目）

| 条目 | 本轮新写入的一手核心数值（完整口径见各详情页 `depth` / `resolution`） | 原文来源（预印本 ↔ 经 CSL 核实的正式发表） |
| --- | --- | --- |
| **SEDIGISM** `sedigism` | 典型 1σ rms **0.8–1.0 K（主波束温度 T_mb）** @ 0.25 km s⁻¹ 平滑信道（原生 0.1 km s⁻¹）；角分辨率 **30″**（原始 ~28″ 平滑至 30″）、像素 **9.5″**、η_mb = **0.75**；频段 **217–221 GHz**、带宽 4 GHz，¹³CO 220.3987 / C¹⁸O 219.5604 GHz；78 + 78 个立方体 | DR1: `arXiv:2012.01527`（2012.01527v1）↔ Schuller et al. 2020, **MNRAS 500, 3064–3082**, DOI `10.1093/mnras/staa2369`（OUP）；Paper I: `1701.04712` ↔ **A&A 601, A124**, DOI `10.1051/0004-6361/201628933` |
| **VHS DR5** `vhs_dr5` | 全区中位 **5σ 点源 AB 深度 Y=21.13, J=20.82, H=20.52, Ks=19.99 mag**（Table 3 `All` 行两位小数精确值；ATLAS / DES / GPS 成分值全部单列）；Vega→AB 偏移 v1.5 `(0.600, 0.916, 1.366, 1.827)`、v1.3 `(0.618, 0.937, 1.384, 1.839)`；像素 **0.339″** | ESO 官方 DR5 发布说明 PDF（`releaseDescriptions/144`，2020-03-17，Table 3 / §4.3.3）+ ESO 目录页 `qi/290`（DOI `10.18727/archive/57`；引用 McMahon et al. 2013, The Messenger 154, 35） |
| **VMC** `vmc` | DR7 PSF 星表**人工星 80% 完备** `Y=21.34±1.21, J=21.07±1.17, Ks=20.31±1.05` 与 **50% 完备** `Y=22.24, J=21.86, Ks=20.87`（mag）；设计 **S/N=10** 极限 `Y=21.9, J=21.4, Ks=20.3`（Vega，非 5σ）与单历元 `21.3/20.8/18.9`、饱和 `12.9/12.7/11.4`；实测 FWHM `Y=1.04±0.09″, J=0.97±0.07″, Ks=0.92±0.07″`；面积 171.5 deg² / 110 tiles | DR7: `arXiv:2504.20694` ↔ Cioni et al. 2025, **A&A 699, A300**, DOI `10.1051/0004-6361/202554254`；策略 I: `arXiv:1012.5193` ↔ **A&A 527, A116**, DOI `10.1051/0004-6361/201016137` |
| **VVV** `vvv` | 孔径星表 `Ks ∼ 18.0`（多数场）、内区 `|b|≤1°` `Ks ∼ 16.5`；DR1 人工星 **50% 检出效率** `Ks 17.8–18.1`（场 b204）与 `16.4–16.9`（银心旁拥挤场 b314）；像质 seeing `0.9–1.0″`、PSF 星表最频 `~0.75″`；`Ks=15–18` 天体测量 rms `35–175 mas` | DR1: `arXiv:1111.5511` ↔ Saito et al. 2012, **A&A 537, A107**, DOI `10.1051/0004-6361/201118407`；PSF 星表: `arXiv:1808.06139` ↔ Alonso-García et al. 2018, **A&A 619, A4**, DOI `10.1051/0004-6361/201833432`（并移除误挂在 VVV 上的 VVVX 预印本链接 `2406.16646`） |
| **xGASS** `xgass` | 全部为 Arecibo H I（波束 FWHM **~3.5′**，正文未用 GBT 新观测）+ IRAM 30 m CO（**22″**）；气体占比选源下限 `0.02–0.1`（`log M⋆>9.7` 时 `M_HI/M⋆>0.02`，更低质量 `M_HI=10⁸ M⊙`）；非探测 **5σ 上限**按 **200 km s⁻¹ 线宽平滑至半宽（100 km s⁻¹）**；积分 1–95 分钟；1,179 星系 / 477 CO 星系 | `arXiv:1802.02373` ↔ Catinella et al. 2018, **MNRAS 476(1), 875–895**, DOI `10.1093/mnras/sty089`（OUP） |
| **HELP DR1** `help` | XID+ 建模 SPIRE 高斯 PSF FWHM **18.15 / 25.15 / 36.3″**（250/350/500 μm，与 SPIRE 标称仪器波束 17.9/24.2/35.4″ 分开列出）；覆盖 **1,270 deg²**、最大单图 **385 deg²**、盲源约 190 万；讲清 Table 3（如 CDFS-SWIRE `4, 4, 6 mJy`）是“均匀先验开始被似然主导的截断”而非 5σ；修正“XID+ 前先统一 PSF 匹配”的错误说法 | `arXiv:2105.05659` ↔ Shirley et al. 2021, **MNRAS 507(1), 129–155**, DOI `10.1093/mnras/stab1526`（OUP） |
| **HRS** `herschel_hrs` | SPIRE 标准图（2 次交叉扫描）1σ 噪声 **12 / 8 / 12 mJy beam⁻¹**；螺旋星系 3 对扫描 **6.9 / 4.6 / 6.9**、椭圆/S0 8 对扫描 **4.2 / 2.8 / 4.2**、HeViCS 区 **4.5 / 6.2 / 5.3 mJy beam⁻¹**（250/350/500 μm）；Table 2 角分辨率 **18.1 / 25.2 / 36.9″**；样本 323 个星系 | `arXiv:1001.5136` ↔ Boselli et al. 2010, **PASP 122(889), 261–287**, DOI `10.1086/651535`（**PASP** 属 IOP，CSL 核实前常被误认为 A&A/ApJ） |
| **BICEP/Keck** `bicep_keck` | BK18 Q/U 深度 **2.8 / 2.8 / 8.8 μK_CMB·arcmin**（95/150/220 GHz），有效面积 **≈600 / ≈400 deg²**；图仪器波束滤波 FWHM **24′ / 30′ / 20′**（图 8–10 图注交叉核实） | `arXiv:2110.00483` ↔ BICEP/Keck XIII, Ade et al. 2021, **PRL 127, 151301**, DOI `10.1103/PhysRevLett.127.151301` |
| **ACT DR6** `act` | 曝光区中位深度（day+night / night-only）`f090/f150/f220/ftot` = **14/14/64/9.6** 与 **15/16/74/11 μK·arcmin**；**19,400 deg²（47% 天球）深于 20 μK·arcmin**；Q/U 白噪声为 I 的 **√2 倍**；`map_srcfree` 点源 5σ 扣除中位极限 **6.5 / 8.4 / 29 mJy**；Depth-1 各阵列/波段中位深度与分位数 | `arXiv:2503.14451`（Næss et al. 2025, *The Atacama Cosmology Telescope: DR6 Maps*，对应 DR6.02 产品；作者标注投 JCAP，无登记期刊 DOI，仅挂 arXiv + LAMBDA） |
| **COMPTEL** `comptel` | Table 1 **3σ 点源光子流量极限（10⁻⁵ ph cm⁻² s⁻¹）**：0.75–1 MeV `20.1/7.4/3.7`、1–3 MeV `16.8/5.5/3.8`、3–10 MeV `7.3/2.8/1.7`、10–30 MeV `2.8/1.0/0.8`、1.157 MeV 线 `6.2/2.0/1.6`、1.809 MeV 线 `6.6/2.2/1.6`（三列分别为 Phase 1 两周 / Phase 1+2+3 / Phase 1+2+3+4 Cycle-5）；明确星表检出阈值 99.7%≈3σ，而 Tables 10–12 上限为 **2σ** | `arXiv:astro-ph/0002366` ↔ Schönfelder et al. 2000, **A&AS 143(2), 145–179**, DOI `10.1051/aas:2000101` |
| **CHILES** `chiles` | 分层给出 **Epoch 1（178 h，MNRAS 论文）**：`1260–1282 MHz` 平均 **0.087 mJy/beam per 62.5 kHz**、`1200–1222 MHz` **0.11 mJy/beam**，像分辨率 `6.9″×5.2″` 与 `7.0″×5.4″`，像素 2″，源搜索 `3σ` 阈值与 RFI 频段列表；以及 **Pilot（50 h 源上）**：典型 rms `0.2 mJy/beam/chan`、1σ N_HI `(5–7.5)×10¹⁹ cm⁻²`、Hanning 后速度分辨率 `6.6–7.9 km s⁻¹`、合成波束 `5.42×5.32″` 至 `6.48×6.09″` | Epoch 1: `arXiv:1811.12405` ↔ Hess et al. 2019, **MNRAS 484(2), 2234–2256**, DOI `10.1093/mnras/sty3421`（OUP）；Pilot: `arXiv:1303.2659v2` ↔ Fernández et al. 2013, **ApJ 770, L29**, DOI `10.1088/2041-8205/770/2/L29` |
| **A³COSMOS / A³GOODSS** `a3cosmos_goodss` | v20220606 版：盲源阈值 **`S/N_peak > 5.4`**（2,695 条检出）、先验阈值 **`> 4.35`**（3,108 条）、唯一源 **2,050**、Robust Galaxy Catalogue **1,462**；各波段面积覆盖（Table 1）、RMS 频率归一化 `σ_ν,ref = σ_ν(ν_ref/ν)^{3.8}`（β=1.8）、10 层合成波束区间（`0.1–0.4″` 至 `>5″`） | `arXiv:2403.03125v2` ↔ Adscheid et al. 2024, **A&A 685, A1**, DOI `10.1051/0004-6361/202348407`（CDS `J/A+A/685/A1`） |
| **S2CLS** `s2cls` | 原有摘要数值（平均 1σ 1.2 mJy/beam、混淆 0.8、≥3.5σ 近 3,000 源）经 arXiv 复核全部吻合；新增 **Table 1 各天区 1σ 深度**（0.9–1.6 mJy/beam）与 **Table 2 各天区 50% / 80% 完备限**（3.0/3.8 至 4.9/6.2 mJy，deboosted 本征流量）、3.5σ 假检出率约 20% 与 COSMOS 只完成约 50% 的版本警告 | `arXiv:1607.03904` ↔ Geach et al. 2017, **MNRAS 465(2), 1789–1806**（CSL 核实卷号 465，非凭印象的 462）, DOI `10.1093/mnras/stw2721` |
| **GRS** `grs` | 修正原错值（原写波束“约 45″”、速度分辨率“约 0.1 km/s”）：真值 **46″ FWHM、22″ 角采样、0.21 km s⁻¹ 速度分辨率下典型 σ(T_A*) ≈ 0.13 K**、η_mb = **0.48**（`T_mb = T_A*/0.48`）、覆盖 l = 18°–55.7° 共 **75.4 deg²**、速度覆盖与总计 **1,993,522 条谱**、关位置 15 km s⁻¹ 负伪影警告 | `arXiv:astro-ph/0602160` ↔ Jackson et al. 2006, **ApJS 163, 145–159**, DOI `10.1086/500091`（IOP，官网 BU 页亦指明该论文） |
| **HELLAS** `hellas` | 修正 `facility` 与能段描述：仪器为 **BeppoSAX/MECS**（旧写 PDS 不严谨），检出能段 4.5–10 keV（摘要写 5–10 keV）；流量极限 **4–5×10⁻¹⁴ erg cm⁻² s⁻¹**，极限处源面密度 **16.9±6.4 deg⁻²**，>99.94% 非泊松概率阈值（正文 175 检出 vs 星表收录 147 源分别标注）；PSF 半功率半径 **~1.2′（离轴 7′）至 ~2.2′（24.5′）**、95% 位置误差半径 ~1′ | `arXiv:astro-ph/0105524` ↔ Fiore et al. 2001, **MNRAS 327, 771–780**, DOI `10.1046/j.1365-8711.2001.04736.x`（OUP；HEASARC 星表页书目码 `2001MNRAS.327..771F`） |
| **IPHAS DR2** `iphas` | 把官网约整 `21/20/20` 升级为 DR2 论文精确 **平均 5σ `r=21.2, i=20.0, Hα=20.3 mag`（Vega）**，曝光 `30/10/120 s`，饱和限 `13/12/12.5`（Vega），PSF FWHM 中位 **`1.1″ / 1.0″ / 1.1″`**，面积 `~1860 deg²`、覆盖 92% footprint、范围 `-5°<b<+5°, 29°<l<215°` | `arXiv:1406.4862v2` ↔ Barentsen et al. 2014, **MNRAS 444, 3230–3257**, DOI `10.1093/mnras/stu1651`（OUP）；另附 Drew et al. 2005 总述 `10.1111/j.1365-2966.2005.09330.x` |

#### 3. DOI 张冠李戴专项审计（用 `doi.org` CSL 全量核验）

SEDIGISM 的错误 DOI 促使我们对**全部 167 个已发布条目 `sources` 中的 62 个正式 DOI** 做了 `doi.org` CSL 书目核查（61 个解析成功、1 个 404），并对草稿 `doi.org` 链接、正文夹带 DOI 与 `access` 里的 DOI 一并检查（返回的真实论文标题与巡天名称/缩写核对，再逐条人工甄别“缩写未出现在标题”的误报，如 RACS、LoTSS、S2CLS 均为正确引用）。结果查出**一批凭印象拼接 DOI 造成的严重错配**，现已全部替换为经 CSL + arXiv 双重验证的真实 DOI 与 arXiv 链接（`sources`/`access` 中的错链清零）：

- **已发布条目的 8 个错 DOI + 1 个未注册 404 数据 DOI（共 9 条已发布记录）**：
  - `sedigism`：原 `10.1051/0004-6361/202038879`（实为白矮星 C/O 相图 *Toward precision cosmochronology*, A&A 640）→ 换 SEDIGISM DR1 真 DOI `10.1093/mnras/staa2369` 等；
  - `hellas`：原 `10.1051/0004-6361:20041514`（实为 GRB 同步-曲率谱论文）→ 换 Fiore et al. 2001 `10.1046/j.1365-8711.2001.04736.x` + `astro-ph/0105524`；
  - `grs`：原 `10.1086/511270`（实为 B 型星 NLTE 大气模型网格）→ 换 Jackson et al. GRS 论文 `10.1086/500091` + `astro-ph/0602160`；
  - `clash`：原 `10.1088/0004-637X/746/2/188`（实为 **GCLASS** 巡天论文，另一项目）→ 换 Postman et al. CLASH Overview `10.1088/0067-0049/199/2/25` + `1106.3328`；
  - `mipsgal`：原 `10.1088/0004-637X/754/1/71`（实为猎户座星团辐射流体模拟）→ 换 Carey et al. 2009 巡天论文 `10.1086/596581`（PASP 121, 76）+ Gutermuth & Heyer 2015 星表论文 `10.1088/0004-6256/149/2/64` + IRSA 数据集 DOI `10.26131/IRSA435`；
  - `hers`（`hers` 是 **Herschel Stripe 82 Survey / HerS**，不是 HerMES）：原 `10.1088/0004-637X/772/1/77`（HerMES 各向异性论文，附带的 IOP 链接也一并移除）→ 换 HerS 论文 Viero et al. `10.1088/0067-0049/210/2/22`（条目本就引用的 `arXiv:1308.4399` 的正式 DOI）；
  - `glimpse`：原 `10.1088/0004-637X/784/2/104`（实为多行星轨道动力学）→ 换 GLIMPSE I 巡天论文 Benjamin et al. `10.1086/376696`（PASP 115, 953）+ `astro-ph/0306274` 与 IRSA 数据集 DOI `10.26131/IRSA405`；
  - `iphas`：原 `10.1093/mnras/staa2567`（实为弱磁化 GRB 喷流结构）→ 换 IPHAS DR2 正式 DOI `10.1093/mnras/stu1651` 与 Drew 2005 `10.1111/j.1365-2966.2005.09330.x`；
  - `supermightee_dr1`：原 `10.71621/n9hd-sj09`（唯一写在 `access` 里的死链）——核查发现该串是 **IDIA 官方数据页自己印的数据 DOI**，但它在 `doi.org` 未注册返回 404；IDIA 页面本身（`gateway.idia.ac.za/pages/supermigthee-dr1/`）实测 **200** 且提供全部 FITS 与星表直链。故 `access` 改为直达可用的 IDIA 数据页，`sources` 补上项目正式论文 **Lal et al. 2025, ApJ 991, 9, DOI `10.3847/1538-4357/adf6dc`**（与 `arXiv:2509.09293` 对应），并在 `cautions` 里向用户解释该页面自印数据 DOI 暂不可解析。
- **草稿队列的 7 个 DOI 也有 6 个错（已修正 5 个错论文 DOI 和 1 个 404）**：`s4g` 原错挂离焦测光论文 → 改 `10.1086/657638`（PASP 122, 1397，Sheth et al.）+ `1010.1592`；`taipan` 原错挂 PAH-并合论文 → 改 `10.1017/pasa.2017.41`（PASA 34:47）+ `1706.01246`；`vvds` 原 `10.1051/0004-6361/201345483` 在 doi.org **404**（`access` 里也是它）→ 改 VVDS Final 正式 DOI `10.1051/0004-6361/201322179`（A&A 559, A14，对应 `1307.0545`）；`mals` 原错挂 TRAPPIST-1e 生物特征模拟 → 改 MALS DR2 正式论文 `10.1051/0004-6361/202450291`（A&A 690, A163, 2024）+ `2408.16619` 与 DR1 `10.3847/1538-4365/acf7b9`（ApJS 270, 33），且原 `mals-dr2.irap.omp.eu` DNS 解析失败，`access` 改为实测 200 的 IRAP 主站并更新 `draftReason`；`dame_co` 原错挂《Isis》科学史期刊中世纪占星手稿书评 `10.1086/384444` → 改 Dame et al. CO 巡天 `10.1086/318388`（ApJ 547, 792）+ `astro-ph/0009217`；`sgps` 原错挂 SDSS 低银纬论文 → 改 SGPS H I 论文 `10.1086/430114`（ApJS 158, 178）与偏振连续谱论文 `10.1086/508467`（ApJS 167, 230）及对应 arXiv 链接（`c_bass` 的 SPIE DOI 经核对正确，保留）。
- 全部上述错误 DOI 与错误名称已写入 `validate.py` 的 `KNOWN_WRONG_OR_UNREGISTERED_DOIS` 与 `BANNED_WRONG_NAMES` 黑名单，在 `sources`/`access`/`name`/`aliases` 里一旦再次出现直接报错。

#### 4. SEDIGISM 条目其余基础事实一并更正

- **英文全名与中文名**：旧 `name` 为完全不存在的 `"Southern External Galaxy Infrared Milky Way Survey"`，改为官方全称 `Structure, Excitation and Dynamics of the Inner Galactic InterStellar Medium`（这正是 S-E-D-I-G-I-S-M 缩写的由来：`InterStellar` 大写 S 提供第二个 S），中文名改为“内银河星际介质结构、激发与动力学巡天（SEDIGISM）”，同步清理 `aliases`。
- **档案入口错配**：旧 `access`/`mapSource` 指向 ESO Science Archive（`archive.eso.org`），`quickStart` 让用户去 ESO 搜索——实际 SEDIGISM 是 MPIfR/APEX 毫米波单天线巡天。改为 MPIfR 服务器 `https://sedigism.mpifr-bonn.mpg.de`（实测 HTTP 200），并如实记录它当前跳转 `auth-info.html` 密码保护页（凭据联系页面给出的项目组邮箱 `sedigism.pmt`）。
- **真实 DR1 覆盖与覆盖图**：旧覆盖写成 `-50°<l<+40°`（覆盖了错误区间且漏掉 W43）。据 DR1 论文 Table 2 与 §2.1，真实 DR1 为 **主带 `-60°<l<18°`（`|b|<0.5°`，78 deg²）+ W43 `29°<l<31°`（2 deg²）+ 银心 CMZ `358°≤l≤1.5°` 纬度扩至 `|b|≤1°` + Nessie/RCW 120 局部纬度扩展，总面积约 84 deg²，18°–29° 是空缺**。已在 `源数据/manual_footprints.json` 用 6 个互不重叠多边形重绘（多边形面积和 83.75 deg²，对应 ~84 deg²），`mapNote` 与来源同步更新。浏览器实测 **8 组银道坐标反查**：主带/CMZ/W43/Nessie 内 5 点全部命中，18°–29° 缺口、l=35° 旧误边界内部、b=2° 纬度外 3 点全部不命中。

#### 5. 单位模板与窄屏 UI 通病修复

- **13 个非光学条目误套光学光谱 `unitNote`**：排查发现 `default_unit_note` 中 `"spectroscopy"` 分支排在射电分支前且无条件返回含 `Å`、`选源星等不等于单谱` 的光学模板，导致 **NuSTAR、VLASS、ALFALFA、HIPASS、WALLABY、ASKAP FLASH、xGASS、Insight-HXMT、CGPS、1SAX、HELLAS、CHILES、ASPECS** 共 13 个 X 射线/射电/毫米波巡天挂着讲波长 Å 的单位说明。已：① 修正 `default_unit_note` 的分支顺序与 X/γ、射电、CMB 专属模板；② 为这 13 条分别写入各自专属 `unitNote`；③ 在 `validate.py` 加入规则——`bandGroup` 不含光学/紫外/红外波段的条目，`unitNote` 禁止出现光学专属片段。
- **320px 窄屏全站性横向溢出（新抓到的通用 UI bug）**：在 IAB 对全部 212 个详情路由扫 320px 宽度时，发现 **20 个条目横向溢出**（`euclid`、`deimos10k`、`vhs_dr5` 等）。根因：`.step-list` 网格轨道按 min-content 伸缩 + `.step-item p` 内纯文本长 URL 不换行（左内边距 54px 进一步压缩宽度）；少数条目另有 `.detail-title-row h1` 最小 40px 字号把 `INTEGRAL/IBIS` 撑宽，或 `.callout li` 内纯文本 URL 溢出。已给 `.step-item` / `.callout` / `.article-section` 段落与列表项统一加 `overflow-wrap: anywhere`（同时收缩网格 min-content）、`.step-list` 用 `minmax(0, 1fr)`，并在 `<560px` 媒体查询将 h1 下限放宽到 `clamp(26px, 9vw, 40px)`（桌面字号不变）。

#### 6. 第六轮验证结果（全部本机实测）

- `python3 工具/apply_verified_specs.py` → `python3 工具/build.py` → `python3 工具/validate.py`：**Errors: 0，Validation passed**（212 条、167 发布、168 覆盖几何）。
- `python3 工具/test_geometry.py`：**29 项全部 OK**（新增错 DOI/错名/非光学单位模板正反例测试与 320px CSS 规则静态防回归测试）。
- IAB 真实浏览器（每次带新 `?v=` 完整 `goto` 破缓存加载）：
  - **212 个详情路由 × 3 档窄屏宽度（390、360、320）= 636 组组合，横向溢出全部为 0**（修复前 320px 有 20 个溢出）；
  - **167/167 已发布详情页 DOM 级断言全部通过**（h1、银道覆盖图 SVG 无 `NaN/undefined`、`unitNote` 逐字渲染在 `p.spec-text`、页面无 `undefined/NaN`）；
  - 本轮补参/修链/修单位的 31 个详情页逐一核对目标数值字符串在页面可见且无任何错 DOI `<a href>` 链接；运行期 **JS 错误为 0、外部域名资源请求为 0**；目录搜索实测 `VHS`、`SEDIGISM` 命中正确卡片；
  - 截图目检并落盘 `缓存/screenshots/round6_sedigism_top.png`、`round6_sedigism_map.png`、`round6_vhs_dr5_depth.png`，确认 SEDIGISM 地图上的主带—缺口—W43 孤岛几何与原文一致、VHS DR5 5σ 表排版清晰。本地预览入口（已在后台运行）：`http://127.0.0.1:8765/巡天数据图谱.html`。

## 直接使用

用现代浏览器打开：

- [原型/巡天数据图谱.html](原型/巡天数据图谱.html)

页面不依赖框架、构建服务器或外部字体，也不会在运行时请求外部数据服务；只有用户主动点击的外链会离开本站。也可以在本目录启动静态服务：

```bash
python3 -m http.server 8765 --directory 原型
```

然后访问 `http://127.0.0.1:8765/巡天数据图谱.html`。

## 网站功能

- **首页**：全巡天银道覆盖叠图、实时统计、按波段和科研问题进入。
- **覆盖图谱**：全部已发布图层与波段按钮（直接过滤地图图层并同步 URL `band`）、高亮当前波段结果（上限 24 层）、一键清空图层；支持多格式 RA/Dec 或银道 `l,b` 反查与坐标系切换自动换算；可直接点击 SVG 地图放置坐标标记；计划中条目排在末尾并标 `（计划中）`；导出当前地图 SVG 或 GeoJSON（保留内环孔洞）。
- **数据目录**：常用缩写作为主名称；中英文全文搜索，按波段、数据类型、状态和天区类型组合多选筛选，支持条件 pill 移除与逗号多值 URL 恢复；按常用名称、波段、状态或覆盖类型排序并切换升/降序；卡片/列表视图；卡片直接显示实时生成的核心指标摘要；导出筛选结果 CSV（带 UTF-8 BOM）或 JSON。
- **巡天矩阵**：波段 × 数据类型矩阵，点击格点直接跳转带 `band` 与 `type` 筛选的目录页。
- **项目详情**：分组数据身份证（含深度、分辨率、规模、`unitNote` 定标与单位说明）、有实测数据的条目显示 **ADQL / TAP 快速查询区块**（一键复制 ADQL / 复制 TAP 根地址）、独立覆盖图、按家族/波段/数据类型加权的相近巡天推荐与匹配理由、上手步骤、关键限制和官方来源。
- **并排对比**：最多 4 个项目，覆盖叠图与紧凑结构化数据表对比（附完整参数链接与单位说明行，支持一键复制带参数对比链接）。
- **科研问题指南**：9 组科研任务组合推荐数据（含新增解析恒星星族组合 PHAT/PHAST/PHATTER 等，链接 ID 全部经测试有效且为已发布条目）。
- **上手指南**：标准 ADQL 与 Datalab `q3c_radial_query` 双方言实测模板，MAST/Xamin/IRSA/NEA 特殊规则，B1950 参考系提醒，四种“深度”口径区分、FITS/WCS、测光定标和可复现记录。
- **来源与收录标准**：全部官方入口、引用、覆盖图方法统计、缺口审计规则与待补/待核队列。

路由使用 hash，可直接分享，例如：

```text
#/survey/gaia
#/catalog?band=radio&type=hi
#/catalog?band=radio,uv
#/catalog?sort=name&dir=desc
#/atlas?band=radio&layers=nvss,first
#/compare?ids=alfalfa,hipass
```

## 数据与生成文件

```text
源数据/
  surveys.json                  巡天事实、产品、用途、限制和官方来源
  footprint_manifest.json       人工审核的 MOC 下载清单
  footprints.json                从 MOC 生成的统一几何与下载错误
  manual_footprints.json        无可用 MOC 时的边界、场位置或名义全天几何
  footprints.resolved.json      构建时合并后的最终几何
工具/
  template.html                 自包含 SPA 模板与地图引擎
  prepare_footprints.py         MOC 下载、解析、采样和简化
  apply_verified_specs.py       参数/单位/TAP/引用幂等合并脚本（第五轮表 + 调用第六轮 verified_specs_round6）
  verified_specs_round6.py      第六轮 arXiv 原文核实硬常数、DOI 修正与 13 条专属 unitNote 幂等合并表
  fetch_arxiv_round6.py         arXiv 礼貌 PDF 下载器（单线程 ≥4.5s 间隔、遇 429 即停、隔离空目录）
  extract_pdf_text.py           隔离模式（python3 -I）读取 PDF 分栏正文 + 整页附录提取脚本
  build.py                      合并几何、同步精度元数据、生成 HTML
  validate.py                   元数据、URL、几何、占位深度、错 DOI/错名/单位模板防回归和 ADQL 方言校验
  test_geometry.py              MOC、坐标转换、前端坐标解析/摘要与构建不变量测试（29 项）
原型/
  巡天数据图谱.html             最终单文件网站
缓存/footprints/<id>/           原始 MOC 下载，仅作为构建缓存
```

### `surveys.json` 字段

每条记录的主要字段：

| 字段 | 含义 |
|---|---|
| `id` | 稳定、唯一的 URL 安全 ID |
| `name` / `nameZh` | 英文全名 / 中文名 |
| `shortName` | 列表主名称；优先使用常用缩写，如 SDSS、OGLE、LAMOST |
| `aliases` | 常用别名，用于搜索 |
| `familyId` | 母任务或相关任务 ID |
| `band` / `bandGroup` / `wavelength` | 波段说明、规范化波段标签、近似波长 |
| `dataTypes` | 面向用户的数据产品文字描述（用于全文搜索关键词） |
| `dataCategories` | 规范化数据类型标签（驱动目录筛选与波段×类型矩阵，取值见下方枚举） |
| `status` / `statusGroup` | 状态说明与筛选标签 |
| `originalGoal` | 原始科学目的 |
| `summary` | 一句话摘要 |
| `coverage` / `coverageClass` | 覆盖说明与旧式天区分类（仅作后备参考） |
| `regionType` | 显式天区形态：`all-sky` / `wide-field` / `fields` / `pointed`（目录与卡片筛选直接读取，不扫中文自由文本） |
| `areaLabel` | 面积口径短标签（区分官方文字面积、几何并集面积或样本场数） |
| `depth` / `resolution` / `volume` | 深度/灵敏度与分辨率结构化参数（以字典为主，口径备注放说明键沉底）、数据规模 |
| `unitNote` | 定标系统与单位使用说明（发布条目必填非空） |
| `tap` | 已在线上执行验证的 TAP/ADQL 示例对象（无实测示例的项目省略该字段） |
| `release` / `products` | 当前公开版本与主要产品 |
| `facility` / `facilityType` / `years` | 设备、设施类型和观测年份 |
| `bestFor` | 当前适合的科研用途 |
| `quickStart` | 第一次获取和使用数据的步骤 |
| `cautions` | 关键限制与易错点 |
| `access` / `sources` | 官方访问入口与参考来源 |
| `mapSource` / `mapPrecision` / `mapNote` | 覆盖图来源、精度类别和限制 |
| `publicationState` | `published` 或 `draft` |
| `draftReason` | 草稿条目暂不发布的原因；发布目录页会显示待补队列 |

规范化波段：

```text
optical, near-ir, mid-ir, far-ir, uv, x-ray, gamma-ray, radio, mm-submm, cmb
```

规范化数据类型：

```text
imaging, photometry, spectroscopy, astrometry, time-domain, events, hi, polarization, ifu
```

### 深度与分辨率的结构约定（严禁把套话当参数）

`depth` 和 `resolution` 推荐写成**扁平或一层波段字典**：

- 前端按优先级自动排序：平铺波段星等/流量字典（键为 `g/r/i/z` 等）排最前并显示色块（对比页内联为 `g=24.7 · r=24.4`）；其次为含 `5σ`、`极限星等`、`灵敏度`、`rms` 等关键词的项；键名含 `说明`、`口径`、`note`、`版本说明` 等元数据特征的项被识别为备注，统一放到最后并用弱颜色文字显示。
- 数字尽量存数值或带明确单位的字符串；波段字典内为数字时，`headlineSpecText` 会自动加 `mag` 等单位（若值字符串已含 `nm`、`mJy` 等单位则不再重复拼接）。
- 前端**实时计算**卡片核心指标摘要，不读取也不依赖预存的 `headlineSpec` 字段。

必须严格区分四种“深度”口径并在键名或说明中写清，严禁互相冒充：

| 口径 | 典型表述 | 常见陷阱 |
|---|---|---|
| **5σ 极限星等/流量** | `5σ PSF 极限星等`、`5σ、1 小时灵敏度` | 孔径大小、曝光时间、波段、AB/Vega 零点不同；与 1σ 差 5 倍流量（约 1.75 mag） |
| **完备度星等/流量** | `95% 完备度`（如 SDSS DR17 Scope `r=22.2`）、`50% 完备度`（如 PHAST `F475W~27.7`）、`90% 完备度`（如 CatWISE） | 完备度越高星等越浅；不可当作 5σ 星等使用 |
| **选源阈值 / 收录阈值** | `b_J < 19.45`（2dFGRS）、`K < 12.75`（6dFGS 主 K 样本）、`r < 19.5`（DESI BGS_BRIGHT）、`likelihood ≥ 6`（eRASS1）、`S/N ≥ 4.5`（VLA-COSMOS LP） | 受母星表、颜色截断、似然统计定义影响，不等于像素噪声的 5σ 极限 |
| **星表误差 / 曝光 / 源分布分位数** | 星表 1σ 流量误差中位数、`limitmag` 分位数、曝光时间中位数、检出源流量中位数 | 只是已收录数据的分布统计，必然比完备极限浅，必须标注样本量 N、抽样 SQL 与“非完备极限”标签 |

对于多点源巡天或定点档案（如 Suzaku、Chandra、XMM、Herschel、Spitzer），**不设统一 5σ 阈值本身是正常的**，但必须给出具体能段、仪器配置、曝光或误差分布定量依据，不能退回“随曝光和 seeing 变化”的空话模板。历史错误模板句（如把光变巡天写成 seeing/波束模板）已被列入 `validate.py` 的禁用词硬校验。

### `tap` 字段与多方言 ADQL 对照

`tap` 对象结构：

| 子字段 | 含义 |
|---|---|
| `service` / `label` | 服务内部标识与显示名称（`gaia`、`irsa`、`datalab`、`xamin`、`mast_custom`、`lamost_custom`、`nea_custom`） |
| `endpoint` / `sync` | TAP 服务根地址（粘贴进 TOPCAT 用）与 `/sync` 同步查询端点 |
| `table` / `tableLabel` | 目标表全名与带版本/口径说明的标签（如“WAM 事件表非 XIS”“RACS-mid DR2 非 RACS-low”） |
| `adql` / `columns` | 已实际运行并返回行的完整 ADQL 与返回列名 |
| `anchorRa` / `anchorDec` / `radiusDeg` | 示例锚点坐标（度）与半径/区间尺度参考（度） |
| `verifiedRows` / `verifiedOn` | 示例查询线上实测返回行数与验证日期（`2026-12-22`） |
| `totalRowsCount` | 若实测过 `COUNT(*)` 则记录整表行数（可选） |
| `dialectNote` | 该服务的方言注意事项 |

**切勿在网页上把 `endpoint` 直接当浏览器网页链接而不测试**：IVOA TAP 服务根地址是给 TOPCAT/客户端填写的，不是给人浏览的 HTML 页。实测 Xamin `/xamin/vo/tap` 与 Exoplanet Archive `/TAP` 裸根在浏览器 GET 下返回 **404**，因此前端用 `tapBrowserUrl()` 处理徽标与“浏览器打开”链接，同时提供“复制服务根地址”按钮供 TOPCAT 粘贴。

各服务 ADQL 方言差异（全部线上实测验证）：

| TAP 服务 | 空间查询语法 | 表名与列名规则 | 已踩过的坑 / 特殊限制 |
|---|---|---|---|
| **Gaia Archive** | `CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', ra0, dec0, r)) = 1` | `gaiadr4.gaia_source`（DR4）或 `gaiadr3.gaia_source`（DR3），与条目版本一致 | 默认 `BINARY2` 中 `long`（`source_id`）后存在字节对齐偏移导致后续 `double` 错位，脚本下载建议加 `FORMAT='csv'` 或 JSON |
| **NOIRLab Datalab** | **`q3c_radial_query(ra, dec, ra0, dec0, r) = 't'`**（`r` 单位为度，必须带 `= 't'`） | 带 schema 如 `sdss_dr17.specobj`、`phast_dr1.object`、`ks4_dr1.idual_master`；`tap_schema.columns` 查询用 `table_name LIKE 'schema.%'`（该库 `columns` 表无 `schema_name` 列） | **不支持 `POINT`/`CIRCLE`**（报 `PSQLException: function point(...) does not exist`）；不带 `= 't'` 报 JSQLParser 错；坐标列不总叫 `ra`（Hipparcos 是 `radeg/dedeg`） |
| **IRSA TAP** | 标准 `CONTAINS(POINT('ICRS', ra, dec), CIRCLE(...)) = 1` | **裸表名**（如 `fp_psc`、`hppsc2_bs`），不要加 `schema.` 前缀；`tap_schema.tables` 返回裸 `table_name` | 加前缀报 `ORA-00942`；**不支持 `OFFSET`**（返回 VOTable 错误）；`SELECT` 列表里的 `x, y, z, spt_ind, htm20` 是内部空间索引辅助列，`z` 不是星等；不用空间索引的 `ra BETWEEN` 大范围查询可能被服务端超时截断成部分 CSV（大表抽样用 `CONTAINS` 并核对行数） |
| **HEASARC Xamin TAP** | 标准 `CONTAINS(POINT('ICRS', ra, dec), CIRCLE(...)) = 1` | 部分表名须带双引号，如 `"first"`；星表选源表，避免把观测日志表（如 `suzamaster`）当源星表 | **不支持 `FORMAT=csv`**（报 `Unsupported format: csv`），用默认 VOTable（TOPCAT 可直接打开）或下载后解析；裸服务根浏览器 GET 404 |
| **MAST TAP** | 标准 `CONTAINS(...)`（部分表/视图支持 `ra BETWEEN` 范围过滤） | **按子库分 TAP 地址**：`https://mast.stsci.edu/vo-tap/api/v0.1/<子库>/sync`（如 `tic`、`hsc`、`caom`、`candels`），表名常带 `dbo.` 前缀 | 锥形半径**硬上限 0.25°**（建议用 `0.2°`，超了报错）；HSC 汇总星表坐标列为 `matchra/matchdec` 而非 `ra`；`mast_catalogs` 子库 `tap_schema.columns` 查询可能 500 |
| **LAMOST TAP** | 标准 `CONTAINS(POINT('ICRS', ra, dec), CIRCLE(...)) = 1` | `"public".catalogue`（`"public"` 须带双引号）；列如 `snrr, z, mag_ps_r` | `mag_ps_*` 为 PS1 关联星等；`/capabilities` 200 可访问 |
| **NASA Exoplanet Archive TAP** | 坐标范围 `ra BETWEEN ... AND dec BETWEEN ...`（本站实测）或标准几何 | **表名区分大小写**：如 `superwasptimeseries`、`KEPLERSTELLAR`、`K2TARGETS`（大写）；K2 目标星等列是 `k2_kepmag` | 裸 `https://exoplanetarchive.ipac.caltech.edu/TAP` 浏览器 GET 404，用 `/TAP/sync` 查询或 `/TAP/capabilities`；旧版 `k2pandc` 复合星表列已改为 `sy_*` 行星系统字段 |



## 覆盖图精度

覆盖图首先用于判断“这个项目是否可能覆盖目标天区”，不能直接用于估计灵敏度、曝光均匀性、检测概率或样本完备度。每个项目页都会显示方法标签：

| 标签 | 含义 |
|---|---|
| `official-moc` | 官方 MOC 或官方产品 MOC |
| `official-footprint` | 官方 footprint 或场mask |
| `official-boundary` | 根据官方文字/图形重绘的边界 |
| `catalog-derived` | 由公开目录位置反推，只代表检测到或列入目录的天区 |
| `official-image` | 官方覆盖图或图像描述 |
| `nominal-allsky` | 名义全天示意，不代表无 Mask 的有效数据 |
| `archive-geometry` | 档案级几何，精度需回到具体产品确认 |
| `planned-footprint` | 官方计划/参考 footprint，尚未成为已完成观测覆盖 |

交互几何会为显示速度做简化。正式样本筛选、完备度校正和曝光统计应使用项目页链接的官方 MOC、mask、brick 表或原始产品。

### MOC 与覆盖图处理约定

IVOA MOC 的 FITS `NUNIQ` 编码为：

```text
UNIQ = 4 × 4^order + ipix
```

2026-12 修复了旧版 MOC 管线的多处严重问题（旧版把 MocServer 的私有紧凑 ASCII 格式漏解析裸像素、把 SFMOC 的频率 `'f'` 块误当成空间像素、在 4 个 90° 切片上独立提取轮廓丢掉跨片形状，并将精细像素膨胀到粗网格导致面积严重失真）。当前约定为：

- **MocServer 下载**：统一用 `get=anymoc&fmt=json` 拉取标准 JSON。纯空间 MOC 返回 `{"order": [...]}`；SFMOC/STMOC 返回列表，只取空间 `"s"` 块做并集，绝不把频率/时间数值当作 HEALPix 像素。请求原生 MOC（不强制 `order` 参数降阶，避免小目标向上取整膨胀面积）。原始 JSON 缓存在 `缓存/footprints/<id>/coverage_native.json`。
- **直链 FITS MOC**：只接受 `ORDERING='NUNIQ'` 的表，直接按原始 `>i8`/`>i4` 字节读取 `UNIQ` 或 `NPIX` 列（兼容缺少 `TTYPE1` 或名为 `NPIX` 的合法 NUNIQ 表）。
- **面积计算**：用 NESTED 像素区间并集精确计算真实 `skyFraction`，已逐个核对与 MocServer 官方 `moc_sky_fraction` 元数据一致。显示掩码建立在 `nside=2048`（NESTED）上，用一维差分数组构建。
- **多边形与孔洞**：所有 MOC、手工赤道多边形和手工银道多边形都在 **`l ∈ [-180°, +180°]` 闭区间网格**（最右列 `l=+180°` 等于最左列 `l=-180°`）上用 `contourpy` `OuterCode` 提取，再经闭环道格拉斯–普克简化。结果存为 `polygonGroups: [{"outer": 环, "holes": [孔环...]}]`（图框外环覆盖全天时记为 `{"allsky": true, "holes": [...]}`）。每个环都是 `l ∈ [-180, 180]` 内的简单平面多边形，天然不带跨缝跳点。
- **`parentId` 合并**：组件 MOC（如 `swire`、`vhs`、H-ATLAS 南北场等）在提取多边形前先把空间单元合并进母条目，保证母子巡天覆盖叠加且不产生孤儿 footprint。
- **前端投影**：Mollweide 中央经线为 **`l = 0°`**，银心 `(0,0)` 位于图心 `(500, 250)`，`l = +90°` 在右、`l = 270°` 在左，边界为 `l = ±180°`。前端不再做多边形经度展开，`projectMollweide` 内部通过 `mapLongitude` 归一经度，只对 `[-180, 180]` 内的环做线性细分后直接投影。`footprint.singlePath === true` 的轮廓组来自同一水平集的互不重迭等高线（含孔中岛屿时同样成立），合并成**单条 `fill-rule="evenodd"` 的 `<path>`** 渲染，数学上与 `footprintContains` 的“任一组外环内且不在孔内即真”严格等价；Roman 的 216 个独立探测器矩形保留逐组绘制。坐标反查使用精确球面角距（圆）或带 0.6px 边界容差的包含判定（多边形，避免射线法压线奇异），与绘制几何一致。小于 20px 的极小巡天在全天图上额外画虚线位置指示环（仅为定位，非实际边界）；占比小于 0.1% 的巡天占比文本保留三位小数，避免显示成 `0.0%`。
- **DELVE / SMASH（独立 DECam 巡天补录）**：DELVE 与 DES 共用 CTIO Blanco 4m+DECam，但有独立提案（2019A-0305）、PI/合作组、科学目标与数据发布（DR1/DR2/DR3 独立表名前缀 `delve_dr*` 和 SIA 服务 `sia/delve_dr3`），作为独立巡天收录（`familyId: "delve"`），正文说明其与 DES 的数据合并关系。DELVE 覆盖图取自 Astro Data Lab 官方 DR3 footprint 图的中央 griz 面板（`official-image`，赤道网格虚线标定 `θ=arcsin(ny)`、`RA=mod(-deg(lam),360)`，像素往返 IoU=1.0，小闭运算去除原图 DES 黑参考线细缝），绘制面积约 20,947 deg²（官方文字 ~20,000 deg² 四波段同时覆盖），正文明确区分 DR3 与 DES 更深覆盖合并的性质及 WIDE/MC/DEEP 各子巡天参数。SMASH 覆盖图取官方 `smash_dr2.field` 表（TAP 拉取并缓存 197 个场精确坐标）画面积校准圆盘（半径 0.9032°，并集 479.96 deg² 校准到官方 480 deg²，标明为场包络非精确六边形边界），实际 480 deg² 成像散布在约 2,400 deg² 区域。
- **HEALPix 参考系铁律（2026-12 完整审计修复的重大底层 bug）**：healpy 的 `lonlat=True` **只是把角度单位设为 degrees，默认像素参考系仍然是 ICRS 赤道**！旧版 `sample_grid` 把银道 `(l, b)` 直接传给 `hp.ang2pix(..., lonlat=True)`，导致全部 59 个清单 MOC 以及 K2、CRAFTS 的覆盖形状被当成赤道坐标错位（这也是此前条带歪斜、CRAFTS 出现旋涡的根因）。现在 `sample_grid` 先用精确 3×3 Galactic→ICRS 旋转矩阵（由 astropy 基矢构造，误差 ~1e-13 deg）把银道网格转到赤道再调 `hp.ang2pix`，适用于 `COORDSYS='C'` 的 MOC 掩码；对 `COORDSYS='G'` 的官方 Galactic HEALPix mask（如 QUIJOTE LAMBDA mask），则直接用银道 `(l, b)` 调 `hp.ang2pix` 并先做 `ORDERING='RING'` → NESTED 转换、展平 `TFORM1='1024E'` 多值行。
- **MOC 轮廓提取与自检**：旧版固定 `apply_closing=True`（闭运算半径 4 格 ≈0.5°，桥接相邻条带并外扩边缘）、`min_hole_area=3 deg²`（填平大量真实小孔）和 `MAX_POLYGONS_PER_SURVEY=160` 硬截断（静默丢掉多碎块巡天的大量面积），以及“bbox 触四边即判全天外框”（把 C 形外环转成全天实心）都会严重扭曲面积。现改为：不做闭运算；`OuterCode` 环按原 `outer + holes` 保留，仅按 `eps` 细节阶梯（0.08/0.15/0.25/0.4°）控制总顶点预算（≤45,000）；`is_chart_frame` 要求外环平面面积 ≥ 图框面积 `64800 deg²` 的 98.5%。每个候选结果都用 `groups_containment_metrics`（按球面立体角加权抽样 30,000 点 + 原生 `Path.contains_points`）核对 **IoU ≥ 0.88** 与**球面面积比（多边形/精确 MOC 区间面积）在 0.85–1.18**，并写明精确 MOC 面积、简化面积与 IoU；离散源/碎块型点源 MOC（多边形化会失真）自动改用 **0.3° 位置标记圆**（标记 `catalog-derived`，明确标注圆半径仅为显示符号，不代表视场、束团或曝光大小），前端对密集标记圆使用更高描边不透明度以便在卡片缩略图中看清分布。
- **官方边界与专用重建脚本（2026-12 按一手文献/官方数据逐项核实）**：
  - **K2**：MAST 官方 `k2-footprint-c00.moc`…`c19.moc` 全部 20 个 Campaign NUNIQ 像素并集，精确面积 **1758.8 deg²**（旧版只画了 C9 约 103 deg²）；多边形与精确并集 IoU≈0.95。
  - **CRAFTS**：从 HIverse 官方 Fig. 1 拟合 Mollweide 外椭圆（`ax/ay≈2`），改正 Mollweide 反演 `θ = arcsin(ny)`（旧版多乘了 `√2` 把像元压向极区），并直接在银道网格上做正投影采样（避免图像像元面积是 `nside=2048` 像素 35 倍造成的点采样空洞）；提取蓝色“This release”条带约 **3,654 deg²**（官方文字约 3,500 deg²），IoU≈0.97。
  - **ZTF**：IRSA 官方 DR25 r 波段曝光覆盖图（≥1 次曝光，≈31,392 deg²），逐点一致率约 99.7%。SDSS、DESI Legacy、Pan-STARRS1 使用官方/星表 MOC；HSC-SSP 用 DR2 wide i 波段 HiPS MOC（正文注明版本差异）；GALEX 用 GR6/7 NUV HiPS MOC；WALLABY 用官方 Pilot DR2 H I MOC；UKIDSS LAS 用 WFAU 官方 H 波段成像 MOC；ACT 改用纯 ACT DR5 f150 MOC（`skyFraction≈0.4857`，约 20,036 deg²），并明确注明本条目 release 为 DR6、版本口径不同，不再用 ACT-PLANCK 联合全天产品 MOC。
  - **DESI**：官方未发布 NUNIQ MOC；使用官方 DR1 LSS `tiles-DARK.fits`（2,744 块）与 `tiles-BRIGHT.fits`（2,275 块）的真实 Tile 中心，按 DESI 2016 设计文（arXiv:1611.00036）正式定义的 **1.605°** footprint 半径计算圆盘并集（半径经官方 Dark 9,528 / Bright 9,739 sq. deg. 校准到 ~1.3%，Dark∪Bright 包络并集 ≈12,121 deg²）；正文明确区分视场包络并集、DR1 论文“>9,000 deg²”实测红移口径与五年设计 14,000 deg²，并注明非官方直接发布的 MOC。
  - **QUIJOTE**：使用 NASA LAMBDA 官方 DR1 默认掩膜 `mask_quijote_satband_ncp86_nside512.fits`（`f_sky=0.5926`，约 **24,445 deg²**），并在正文分开列出仪器裸巡天（Teide 仰角>30°，>29,000 deg²）与 CMB 附加分析掩膜（`ncp_lowdec_satband`，约 17,226 deg²）；弃用全天被背景填充的 CDS HiPS MOC。
  - **SUMSS**：主巡天边界 `δ ≤ −30° 且 |b| > 10°`（几何面积约 8,114 deg²，对应官方 v2.0/v2.1 的 ~8,100 deg² / VizieR ~8,000 deg²），排除属于 MGPS 的银道面；明确区分 2003 年 v1.0 星表的 3,500 deg²（43%）与 CDS HiPS MOC 的 10,369 deg² 马赛克包络。
  - **6dFGS**：南天 `δ < 0° 且 |b| > 10°`（DR3 星表实测最大 Dec = −0.0004°），几何面积约 17,033 deg²，对应文献 **17,046 deg²**（旧版误画成南北两顶帽 3.41 万 deg²）。
  - **EMU Pilot**：Norris et al. 2021 Table 3 的 10 个精确指向中心（中心约 RA 21h、Dec −55°，DES 区内），用拟合矩形包络复现官方 **270 deg²** 并集（旧版误画整条 δ<−30° 的 1.03 万 deg²）。
  - **HerS / Hi-GAL / VVV / VVVX**：HerS 按原文 RA 13°–37°、Dec −2° 至 +2° 画包络（包络 ~96 deg²，注明实际成像 79 deg²）；Hi-GAL DR1 按原文 `−70° < l < +68°`、`|b| < 1°`（包络 ~276 deg²，修正旧版 ±0.5° 半宽）；VVV 用 Saito et al. 2024 §3 精确分区边界（几何并集 ~562 deg²，修正旧版 ~520 deg²）；VVVX 按同文各扩展分区精确边界合并（包络 ~1,667–1,700 deg²，标明是 VVV+VVVX 合计而非纯 VVVX 新增）。
  - **Roman GBTDS**：直接用 2026.4.3 本地布局文件的 216 个精确 WFI 探测器矩形（春季 108 + 秋季 108，逐探测器平移，与参考脚本 `roman_season` 一致），保留精确顶点；春季并集 ~1.68 deg²、秋季 ~1.68 deg²、两季合并唯一面积 **~1.88 deg²**（旧版混入碎条且文字写 2.2 deg²）。
  - **赤道多边形转换**：`equatorial_polygons_to_groups` 修复了把每个多边形经度减去自身最小 RA（`u - min_u`）的平移 bug（该 bug 曾把 ALFALFA 的春季/秋季条带和 MGCLS 的 117 个星系团场都平移挤压到 RA≈0° 附近）；现在在 0.1° 赤道网格上仅在包围盒内做点包含并保留绝对 RA 模 360°（跨 360° 分两段填充）。
- **细条/小面积 MOC 自检噪声与球面极区面积注意（第四轮审计新增）**：`build_parent_geometry` 的 `area_ratio` 用全天立体角蒙特卡洛抽样估计，对总面积只有几平方度的细窄长条（如 DEEP2 ~3 deg²）在 30,000 个全天抽样点里只命中几个点，抽样方差会误判面积比超界从而回退成大圆标记。对此类已验证 MOC，改由 `manual_footprints.json` 提供基于精细掩码的真实简化轮廓（并把对应 id 从 manifest 移除以免 `generated` 优先覆盖 `manual`），见 `update_gap_audit_surveys.py` 中 GPIPS（MOC 74.6 deg² 长条轮廓 IoU≈0.981）与 DEEP2（5 组轮廓）的处理。另外 `polygonGroups` 中 `{"allsky": true, "holes": [...]}` 表示“全天外框减孔”（如 PGIR 球帽 `IoU≈0.9998`），不能对单环套 Chamberlain–Duquette 公式再相减（含极点闭合环存在补集歧义会算出负值）；这类区域的面积直接采用精确球帽/球带公式面积或球面立体角栅格积分面积，并单独报告 IoU。离散位置标记圆（`catalog-derived`）若不表示面积，设 `skyFraction: null`（前端自动不显示百分比，避免误导）。

原始下载分别放在独立缓存目录；读取下载内容时使用 `python3 -I`，不执行其中的任何代码。

## 构建与校验

### 日常参数与文案更新（最常用）

如果只修改了 `surveys.json` 的事实字段（深度、分辨率、单位说明、`tap`、文案、链接、分类）或 `template.html`（前端页面），不需要重跑 MOC 下载管线，直接按顺序执行：

```bash
# 仅在需要重放本轮人工核实参数表时运行（幂等，不改动覆盖图几何）：
python3 工具/apply_verified_specs.py
python3 工具/build.py
python3 工具/validate.py
python3 工具/test_geometry.py
```

### 完整覆盖图与几何重建

本机建议使用已有 Astropy 环境的 `python3`。依赖：

```text
astropy, healpy, numpy, scipy, scikit-image, contourpy, matplotlib, requests
```

按顺序运行：

```bash
python3 -I 工具/update_verified_boundaries.py
python3 -I 工具/update_quijote_footprint.py
python3 -I 工具/prepare_footprints.py
python3 -I 工具/update_ztf_footprint.py
python3 -I 工具/update_k2_footprint.py
python3 -I 工具/update_crafts_footprint.py
python3 -I 工具/update_desi_footprint.py
python3 -I 工具/update_delve_footprint.py
python3 -I 工具/update_smash_footprint.py
python3 -I 工具/update_roman_footprint.py
python3 -I 工具/update_euclid_dr1_footprint.py
python3 -I 工具/update_gap_audit_surveys.py
python3 -I 工具/build.py
python3 -I 工具/validate.py
python3 -I 工具/test_geometry.py
```

- `update_euclid_dr1_footprint.py` 读取已缓存的官方 IRSA DR1 MER Wide+Deep mosaic 多边形（`缓存/euclid_dr1_polys.csv`）更新 `euclid` 至 DR1-Foundation；`update_gap_audit_surveys.py` 幂等更新本轮新增/升级/保留草稿的正文与几何，并确保 `gpips` 与 `deep2` 不在 `footprint_manifest.json` 中（改走 `manual_footprints.json` 的精细轮廓），因此它放在 `prepare_footprints.py` 之后、`build.py` 之前运行即可保证顺序一致。

- 以上顺序中 `update_verified_boundaries.py` 与 `update_quijote_footprint.py` 会先把无官方空间 MOC 或原 MOC 失配的条目（QUIJOTE、K2、SUMSS）移出/清理 `footprint_manifest.json`，保证随后运行的 `prepare_footprints.py` 不会用旧的 MOC 覆盖更新后的手工/官方掩膜几何；它们都是幂等的，可重复执行。已有完整缓存时，`prepare_footprints.py` 可用 `--use-cache` 离线重建。
- `update_roman_footprint.py` 默认读取本地参考布局目录 `<本地 Roman GBTDS 布局目录（通过 ROMAN_LAYOUT_DIR 环境变量指定）>`（可用环境变量 `ROMAN_LAYOUT_DIR` 覆盖）；在没有该本地目录的机器上可跳过此步，保留 `manual_footprints.json` 中已生成的 Roman 几何。
- `prepare_footprints.py` 只处理人工审核过的 `footprint_manifest.json`。合并到母条目的组件 MOC 使用 `parentId` 标记；没有巡天记录也没有 `parentId` 的条目会被校验器标为缺口。MOCServer 返回 413、URL 失效或格式不支持时，会记录错误并允许手工几何兜底。
- `build.py` 优先使用生成的 MOC 几何，缺失时使用 `manual_footprints.json`；最终精度标签与覆盖图说明以合并后的几何为准，并同步回 `surveys.json`。
- `validate.py` 检查唯一 ID、必填字段、枚举（含 `regionType`）、URL、来源数量、几何范围（含 `polygonGroups` 外环与孔环须在 `[-180, 360]`、`[-90, 90]` 内）、每个发布条目是否有覆盖图，以及精度说明是否与最终几何一致；额外包含**参数防套话回归规则**：发布条目 `unitNote` 必须非空、`depth`/`resolution` 不能只是占位键壳或含历史错配套话禁用句、`tap` 字段须完整且 Datalab 示例必须使用 `q3c_radial_query` 而非 `POINT/CIRCLE`；`sources`/`access` 不得含已知错配或未注册 DOI，`name`/`aliases` 不得含已知错误英文全名，`unitNote` 在非光学波段不得出现光学 Å 模板句；覆盖清单中没有巡天记录、也没有 `parentId` 的条目会被明确标为缺口。
- `test_geometry.py`（当前 **29 项**全过）除 MOC 编码、`anymoc` 空间块、面积区间并集、HEALPix 参考系、C 形外环、绝对 RA 多边形、闭环范围与几何矩阵一致性外，还包含：① 元数据规则在全量真实数据上零报错、对合成坏数据（套话壳、缺 `unitNote`、Datalab 错用 `POINT`、已知错 DOI、错误英文全名、非光学波段出现光学 Å 单位句）能正确报错；② 用 Node 执行模板真实 JS 函数验证 5 种坐标格式（十进制、冒号、`hms/dms`、空格六段、逗号）解析结果一致，以及全部 212 条目的 `headlineSpecText` 不含 `undefined`/`NaN`；③ 静态断言地图点击处理在按钮早退守卫之前、320px 窄屏断词与网格防溢出 CSS 规则存在。

## 新增一个巡天

1. 在 `surveys.json` 增加一条记录，先设 `publicationState: "draft"`。
2. 填写数据产品、波段、状态、原始目的、覆盖、当前用途、限制和至少两个官方来源。
3. 优先在 IVOA Registry/CDS MOCServer 找到官方 MOC，人工核对记录身份后加入 `footprint_manifest.json`。
4. 没有机器可读 footprint 时，在 `manual_footprints.json` 增加边界、离散场或名义全天几何，并选择诚实的精度标签。
5. 重新生成、构建并运行校验；确认详情页覆盖图、来源和限制都正确后，再改为 `published`。

## 维护原则

- 版本号优先于“最新”；持续观测项目应链接官方 release 页面。
- 目录分布、观测覆盖、图像覆盖和有效 Mask 必须分开描述。
- 不把覆盖图形状当作灵敏度或完备度。
- 不收录私人/未公开、没有公开产品也没有明确计划 footprint 的纯概念、单目标拼接或没有稳定数据入口的产品。
- 计划天区可以收录，但必须使用 `planned` 状态与 `planned-footprint` 方法，明确区分计划覆盖和已完成观测。
- 新增或修改事实时保留官方来源；无法确认的内容标为“待核”，不要猜测。
