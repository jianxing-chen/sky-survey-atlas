# `archive/` — 历史轮次一次性脚本存档（仅供溯源参考）

本目录保留了项目第一至第六轮审计、补缺与参数整理过程中编写的**过程性、一次性脚本**（如早期的 `patch_template_*.py`、`enrich_*.py`、`fetch_*_evidence*.py` 和各轮针对特定巡天的 `update_*_footprint.py`），以及当时用于 MOC 候选查找的 `moc_candidates.json`。

**请阅读以下说明：**

1. **日常构建、参数合并、校验与测试不需要也不应该运行本目录的脚本。** 正式的维护管线在：
   - `scripts/build.py`（离线合并几何并生成根目录 `index.html`）
   - `scripts/apply_verified_specs.py`（重放第五、六轮已人工核实的参数/单位/TAP/引用表）
   - `scripts/validate.py`（元数据与几何校验）
   - `tests/test_geometry.py`（单元与不变量测试）
2. 本目录脚本是**针对当时开发工作区目录结构**（`工具/`、`源数据/`、`原型/`、`缓存/`）编写的快照：
   - 它们内部的 `ROOT = Path(__file__).resolve().parents[1]` 恰好仍指向本仓库根目录（因为本目录同样位于仓库下一层）；
   - 但其中硬编码的 `"工具"`、`"源数据"`、`"原型"` 等旧相对路径在本仓库中已改名为 `scripts/`、`data/`、`index.html`，**因此这些存档脚本原样运行可能会报错或找不到文件**。保留它们是为了完整记录每一项修正当初是如何计算和核验的（例如某个覆盖多边形从哪个官方 MOC/图像/目录抽样导出、某轮 ADQL 如何实测），便于审计回溯与按需移植。
3. 部分脚本依赖本机当时缓存的文件（例如某些下载的官方 HTML/JSON 证据文件）或特定环境变量（如 `update_roman_footprint.py` 需要您自己设置 `ROMAN_LAYOUT_DIR` 指向本地 Roman 布局文件目录）。公开仓库不包含这些下载缓存（见根目录 `NOTICE.md` 与 `.gitignore`）。
