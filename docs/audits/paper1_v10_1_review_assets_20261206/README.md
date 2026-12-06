# v10.1 独立审阅附件

对象：本地 HEAD a6dd1eb，2026-12-06。原稿、代码、结果均未修改；无服务器登录或实验派发。附件仅支持本次报告。

- 总报告：`../paper1_v10_1_independent_review_and_revision_plan_20261206.md`
- PDF：`../../../output/pdf/paper1_v10_1_independent_review_and_revision_plan_20261206.pdf`
- `physics_review.md`：已关闭项、8项物理/几何/形式化发现。
- `information_review.md`：I9逐项状态、8项新信息制度问题、实际人工检查记录。
- `control_review.md`：C01–C09状态、11项控制/统计/合并问题。
- `literature_neighbors_review.md`：6篇最近邻的主源、真实阅读范围、定位修订。
- `physics_artificial_fixtures.py`、`information_artificial_fixture.py`：人工夹具。归档时只调整项目根路径，不改变检查逻辑。它们不运行真实交通或读取原始交通数据。
- `review_header.tex`、`review_filter.lua`：报告编译样式。
- `render_review.py`、`report_render_receipt.json`：本报告页面渲染与边界检查。

附件保留分线审阅过程；最终裁定以总报告为准。尤其连续班次的当前q0/issue q0在固定事件间距下未影响本批结果；不把逻辑上可能的空集误动作说成已发生。

从项目根目录重建报告：

```powershell
pandoc docs/audits/paper1_v10_1_independent_review_and_revision_plan_20261206.md -o output/pdf/paper1_v10_1_independent_review_and_revision_plan_20261206.pdf --pdf-engine=xelatex --pdf-engine-opt=--disable-installer --lua-filter=docs/audits/paper1_v10_1_review_assets_20261206/review_filter.lua -H docs/audits/paper1_v10_1_review_assets_20261206/review_header.tex -V documentclass=article -V CJKmainfont=SimSun -V 'mainfont=Times New Roman' -V geometry:margin=19mm -V fontsize=10pt -V colorlinks=true
python docs/audits/paper1_v10_1_review_assets_20261206/render_review.py
```

本次未重新运行Lean或整个科学门禁；人工3项测试、物理和信息夹具的实际结果见对应分线报告。所附源文件支持可复核，不等于所有原始实证/仿真已经重新计算。第一次PDF编译因字体名称不可用退出1，改用已有Times New Roman后完成；没有安装软件。
