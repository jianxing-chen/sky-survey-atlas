# 巡天数据图谱 (Sky Survey Atlas)

一个面向天文科研数据检索的静态、自包含巡天数据图谱网站。它把“某个巡天有什么数据、覆盖哪里、原始目的是什么、现在适合做什么、如何第一次上手”放在同一个页面里，用统一的**银道 Mollweide 投影（银心 `l = 0°` 居中）**展示每个巡天的覆盖几何，并支持输入坐标反查天区覆盖巡天。

- **成品是一个完全自包含的 HTML 文件**：[`index.html`](index.html)。所有数据、CSS、JavaScript 和覆盖几何全部内联，**运行时 0 外部请求、无后端、无框架依赖**，既可以托管在 GitHub Pages 上，也可以直接双击用浏览器本地打开（`file://`）。
- 收录状态公开透明：目前共 **212 个巡天条目**，其中 **167 个已发布巡天/巡天型档案**（全部具备独立覆盖图和可核查官方来源）以及 **45 个待核/待补草稿**（每条都在“来源与收录标准”页公开显示未闭环的具体原因，不拿近似图冒充精确覆盖）。
- 截至最近一次审核（2026-12-23）：167/167 已发布条目具备逐项核实的 `depth`/`resolution`（零通用套话占位壳）与专属 `unitNote` 单位说明，**83 个已发布条目**附有在真实 TAP 服务上执行并返回行的 ADQL 快速查询示例（支持一键复制）。

![网站首页](docs/screenshots/home.png)

---

## 在线访问与本地使用

- **直接本地打开（无需安装任何东西）**：下载或用浏览器打开仓库根目录的 `index.html` 即可完整使用（包括覆盖图、搜索、坐标反查、筛选、对比、SVG/GeoJSON 导出）。
- **本地起一个静态服务器预览**：
  ```bash
  python3 -m http.server 8000
  # 浏览器访问 http://127.0.0.1:8000/
  ```
- **GitHub Pages 在线地址**：[https://jianxing-chen.github.io/sky-survey-atlas/](https://jianxing-chen.github.io/sky-survey-atlas/)（由仓库根目录的 `index.html` 部署）。

---

## 网站功能与路由

网站使用 hash 路由，无刷新跳转、可直接分享链接（`index.html` 后可接 `#/...`）：

- **首页 `#/`**：全巡天覆盖叠图、实时统计、按波段/数据类型/科研问题进入。
- **覆盖图谱 `#/atlas`**：多图层叠加、波段按钮直接过滤地图图层、输入 RA/Dec 或银道 `l, b` 反查覆盖巡天（反查结果标注覆盖几何精度、计划中巡天自动排后并标 `（计划中）`）、点击地图选点、导出当前视图 SVG 或 GeoJSON。
- **数据目录 `#/catalog`**：常用缩写为主名称，中英文全文搜索，波段/数据类型/状态/天区类型多维筛选，卡片/列表视图切换，实时显示核心指标摘要，导出筛选结果 JSON/CSV。
  - 示例：`#/catalog?band=radio&type=hi`（射电 + H I 巡天）
- **巡天详情 `#/survey/<id>`**：分组数据身份证（深度、分辨率、规模、`unitNote`）、已实测 ADQL 的条目显示 **ADQL / TAP 快速查询区块**（一键复制 ADQL 或服务根地址）、独立银道覆盖图、按家族/波段/数据类型加权的相近巡天推荐、上手步骤、关键限制与官方来源链接。
  - 示例：`#/survey/sdss`、`#/survey/vhs_dr5`、`#/survey/sedigism`
- **并排对比 `#/compare`**：最多 4 个项目叠图与紧凑参数表对比。
- **巡天矩阵 `#/matrix`**：波段 × 数据类型矩阵，点击格点跳转带筛选条件的目录。
- **科研问题指南 `#/questions`**：按银河系考古、星系形态、中性氢、暂现源等科研任务推荐数据组合。
- **上手指南与来源标准 `#/guide` / `#/about`**：标准 ADQL 与 Datalab `q3c_radial_query` 两套语法实测模板、MAST/Xamin/IRSA/NEA 特殊规则、四种深度口径区分、全部来源与待核草稿队列。

![数据目录](docs/screenshots/catalog.png)
![巡天详情与覆盖图示例](docs/screenshots/detail-sedigism.png)

---

## 科研数据口径与收录铁律

本项目以科研人员核实数据的标准整理元数据，整理时遵守以下原则（详细审计过程见 [`docs/AUDIT_LOG.md`](docs/AUDIT_LOG.md)）：

1. **不混用 DR 版本**：条目 `release` 是哪个数据发布，数值就应来自哪个数据发布；如果引用其他版本论文的参数作为参考，必须在字段中明确标注对应版本（例如“VMC DR7 口径”或“VVV DR1 论文口径，非本条 DR4 统一常数”）。
2. **四种“深度”严格分开标注**，不把非 5σ 数值冒充 5σ 极限：

   | 口径类型 | 典型例子 | 使用提醒 |
   | --- | --- | --- |
   | **极限检出深度（如 5σ、3σ 点源极限）** | VHS DR5 中位 5σ AB 星等、COMPTEL 3σ 点源光子流量极限 | 必须同时注明信噪比 σ 倍数、能段/波段、测光/孔径口径与单位 |
   | **图/信道噪声 rms（1σ）** | SEDIGISM `0.8–1.0 K`（每 0.25 km s⁻¹）、ACT `14 μK·arcmin`、CHILES `0.087 mJy/beam` | rms 必须带信道宽度（速度或频率间隔）或波束尺度；换算成极限深度须乘信噪比倍数 |
   | **完备度 / 选源流量阈值** | VMC 人工星 80% 完备星等、S2CLS 50%/80% 完备限（deboosted）、A³COSMOS `S/N_peak > 5.4` | 完备度是源恢复率，阈值是选源规则，均不等于检出极限 |
   | **设计灵敏度 / 单源上限（不同 S/N 或线宽假设）** | VMC `S/N=10` 设计灵敏度、xGASS 按 200 km s⁻¹ 线宽平滑至半宽计算的 5σ 上限 | 必须随数值给出 S/N 倍数、线宽或积分时间假设 |

3. **覆盖图几何来源分级标明**：`mapPrecision` / `mapMethod` 标签区分 `official-moc`（官方 MOC）、`official-footprint`、`official-boundary`（官方数值边界重绘）、`catalog-derived`（公开目录源坐标反推）、`official-image`（官方覆盖图提取）等。没有闭环几何的巡天宁可留在公开草稿队列，也不拿一个大概矩形冒充精确曝光 mask。
4. **官方来源与 DOI 可核查**：每个已发布条目 `sources` 中保留正式文献 DOI 与官方档案/目录链接；引用预印本核对过参数时同时保留 `https://doi.org/...` 和 `https://arxiv.org/abs/...`，并写明所读预印本版本。

---

## 目录结构

```text
sky-survey-atlas/
├── index.html                     # 最终自包含网站（由 scripts/build.py 生成）
├── requirements.txt               # Python 构建/几何处理依赖
├── README.md                      # 本文件（使用、构建与部署说明）
├── LICENSE                        # 代码许可证（MIT）
├── NOTICE.md                      # 原始巡天数据许可、致谢与使用边界说明
├── .gitignore                     # 忽略本地下载缓存、临时文件等
├── .nojekyll                      # 告诉 GitHub Pages 直接按静态文件服务（跳过 Jekyll）
├── .github/workflows/pages.yml    # 可选 GitHub Actions：自动构建、跑校验测试并发布 Pages
├── data/
│   ├── surveys.json               # 巡天事实、深度/分辨率/单位、TAP、产品、用途、限制与来源
│   ├── footprints.json            # 从官方 MOC 生成的统一几何（银道/天球）
│   ├── manual_footprints.json     # 官方 MOC 不可用时的官方边界/星表分布/名义几何
│   ├── footprints.resolved.json   # build.py 合并后的最终覆盖几何
│   ├── footprint_manifest.json    # 人工审核过的 MOC 下载清单（prepare_footprints.py 输入）
│   └── evidence/                  # 重放 apply_verified_specs.py 所需的自产实测证据 JSON（不含版权 PDF）
├── scripts/
│   ├── template.html              # 自包含 SPA 模板与银道地图引擎
│   ├── build.py                   # 离线合并几何并生成根目录 index.html
│   ├── validate.py                # 元数据、URL、几何、深度占位、错 DOI/错名与 ADQL 服务语法校验
│   ├── apply_verified_specs.py    # 幂等重放人工核实参数/单位/TAP/引用（调用 verified_specs_round6.py）
│   ├── verified_specs_round6.py   # 第六轮 arXiv 原文核实参数与 DOI 修正合并表
│   ├── prepare_footprints.py      # 从官方 MOCServer/档案下载并解析 MOC 生成 footprints.json
│   ├── fetch_arxiv_round6.py      # arXiv 预印本 PDF 礼貌下载器（参数传路径）
│   ├── extract_pdf_text.py        # 隔离模式提取 PDF 分栏正文/整页文本（配合 python3 -I 使用）
│   └── tap_query.py               # TAP 查询与 VOTable 解析辅助函数
├── tests/
│   └── test_geometry.py           # 几何、MOC 编码、前端 JS 函数、元数据规则测试（30 项）
├── docs/
│   ├── AUDIT_LOG.md               # 第一至第六轮完整开发、审计与网络核查历史
│   └── screenshots/               # README 预览截图
├── archive/                       # 历史一次性过程脚本存档（仅供溯源参考，见其中 README）
└── cache/                         # 本地运行 prepare_footprints / 下载工具时生成，已被 .gitignore 忽略
```

---

## 本地构建、合并与测试

### 环境依赖

- Python 3.10+（推荐 3.11）以及依赖包：
  ```bash
  python3 -m pip install -r requirements.txt
  ```
- 运行 `tests/test_geometry.py` 还需要本机安装了 **Node.js**（测试会调用 Node 执行模板中的真实前端 JavaScript 函数做交叉验证）。

### 日常修改后重新构建（最常用）

如果你只修改了 `data/surveys.json` 的事实字段（文案、链接、深度等）或 `scripts/template.html`（页面与交互），不需要重新下载任何 MOC 数据，直接在仓库根目录按顺序运行：

```bash
# 可选：仅在需要重放已人工核实的参数/单位/TAP/引用表时运行（幂等；会从 data/evidence/ 读自产证据 JSON）
python3 scripts/apply_verified_specs.py

python3 scripts/build.py          # 生成 data/footprints.resolved.json 并同步 mapNote 到 surveys.json，输出 index.html
python3 scripts/validate.py       # 元数据与几何质量校验（须 Errors: 0）
python3 tests/test_geometry.py    # 30 项几何、前端函数与元数据防回归测试
```

> 注意：`apply_verified_specs.py` 直接通过普通 `python3` 运行即可（它依赖同目录导入 `verified_specs_round6`）；而 `scripts/extract_pdf_text.py` 读取下载的外部 PDF 时应按安全规范使用 `python3 -I scripts/extract_pdf_text.py <pdf路径> <输出txt路径>` 并传入绝对/相对路径参数（不要 `cd` 到下载目录里运行解释器）。

### 更新官方 MOC 几何（需要联网访问各数据中心）

当某个巡天发布新版本 MOC 或 `data/footprint_manifest.json` 有调整时：

```bash
python3 scripts/prepare_footprints.py              # 从 MocServer 等官方源下载/更新 MOC 到本地 cache/footprints，生成 data/footprints.json
# 若已有本地下载缓存，只想离线重新解析生成 data/footprints.json：
python3 scripts/prepare_footprints.py --use-cache
python3 scripts/build.py
python3 scripts/validate.py
python3 tests/test_geometry.py
```

---

## 部署到 GitHub Pages

仓库根目录已经放好了构建好的 `index.html` 和 `.nojekyll` 文件。**以下两种方式任选其一即可**（不要同时混用，以仓库 **Settings → Pages** 里的 Source 选择为准）：

> 注意：免费版 GitHub 账号的 Pages 需要仓库为 **Public（公开）**；私有仓库开启 Pages 需要 GitHub Pro/Team 付费套餐。

### 方式 A：直接从分支发布（零配置、最快，适合新手）

1. 将仓库推送到 GitHub 的 `main` 分支（本地提交与推送命令见下）。
2. 打开 GitHub 仓库网页 → **Settings → Pages**。
3. 在 **Build and deployment → Source** 选择 **`Deploy from a branch`**。
4. **Branch** 选择 **`main`**，右侧目录选择 **`/ (root)`**，点击 **Save**。
5. 等待 1–2 分钟部署完成，在 Settings → Pages 顶部即可看到正式网址（形如 `https://jianxing-chen.github.io/sky-survey-atlas/`）。
6. 以后每次在本地修改数据并运行 `build.py` 生成新的 `index.html`，提交并 `git push` 后，GitHub Pages 会自动更新。

### 方式 B：用 GitHub Actions 自动构建、测试并发布（适合多人协作）

仓库已内置 [`.github/workflows/pages.yml`](.github/workflows/pages.yml)：

1. 打开 GitHub 仓库 → **Settings → Pages** → **Source** 选择 **`GitHub Actions`**。
2. 推送到 `main` 分支（或手动在 Actions 页面点 *Run workflow*）。
3. 工作流会自动安装依赖、依次运行 `build.py → validate.py → test_geometry.py`（任何测试失败都会中止发布），测试全过后把 `index.html` 部署到 Pages。
4. 好处是源码仓库里可以不提交 7 MB 的构建产物 HTML（如果选择方式 B 且不想在 git 里跟踪 `index.html`，可自行把 `index.html` 加进 `.gitignore` 并在首次本地构建后用 CI 生成）。

### 首次推送示例（在你本地尚未初始化 git 时）

远程仓库地址：`https://github.com/jianxing-chen/sky-survey-atlas.git`（首次在新机器克隆后或本地未初始化 git 时，推送步骤如下）：

```bash
cd sky-survey-atlas
git init
git branch -M main
git add .
git status          # 检查确认没有意外加入 cache/ 或任何个人文件
git commit -m "Initial release: Sky Survey Atlas"
# 在 GitHub 上先创建一个名为 sky-survey-atlas 的空公开仓库（不要勾选自动生成 README），然后：
git remote add origin https://github.com/jianxing-chen/sky-survey-atlas.git
git push -u origin main
```

---

## 许可证、数据使用与引用

- **代码许可证**：`scripts/`、`tests/` 代码与本项目原创整理文本采用 [MIT License](LICENSE)（见 `LICENSE` 与 `NOTICE.md`）。署名行中的 `Sky Survey Atlas contributors` 可在正式公开发布前替换为您或您团队的名字。
- **数据许可与致谢**：原始巡天数据、MOC 与星表归各巡天和数据提供方所有（例如 NOIRLab CC BY 4.0、ESO 指定致谢文本与数据 DOI、IRSA 数据集 DOI、各 HLSP 专属引用要求等），**不随代码 MIT 许可改变**。在科研中使用本项目整理的信息或覆盖几何时，请务必：
  1. 引用对应巡天的**原始发表论文 DOI**（各条目 `sources` 中已给出）与**数据集 DOI**（如有）；
  2. 按对应数据中心页面要求附上致谢文字（详见 [`NOTICE.md`](NOTICE.md)）。
- **完整审计历史**：关于每一轮收录决策、覆盖图方法选择、参数一手来源核对、错 DOI 核查以及网络可达性限制，请阅读 [`docs/AUDIT_LOG.md`](docs/AUDIT_LOG.md)（开发全过程记录）和每个巡天详情页的“官方来源”与“关键限制”。
