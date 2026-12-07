# v11 独立审阅附件

本目录仅保存2026-12-07审阅产物，不改原科学代码或稿件。

- 总报告：上级目录 `paper1_v11_independent_review_and_revision_plan_20261207.md`。
- PDF：项目 `output/pdf/paper1_v11_independent_review_and_revision_plan_20261207.pdf`。
- `information_review.md`、`control_review.md`、`physics_review.md`：三个定向审阅的完整证据和定位；与总报告不同的初步措辞以总报告为准。
- `information_clock_fixture.py`、`physics_review_fixtures.py`：调用/提取生产函数的有限人工夹具；没有真实交通、城市原始图或服务器访问。
- `review_header.tex`、`review_filter.lua`、`render_review.py`：复用既有审阅版式，生成和逐页渲染本报告；渲染回执另存 `report_render_receipt.json`。

## 已实际执行

归档后的两个夹具在项目目录以 `D:/miniconda3/python.exe` 运行，均退出0。信息夹具确认alpha方向、仅singleton1触发、小类超界秩夹断、局部接触及HT的条件目标；物理夹具返回非法有向链仍计1条200m、冗余几何点使WCC诊断0变1、车长截取使post-tail156变148。人工值不是论文实测数值。

原始主文15页/SI11页全部渲染检查，六图另放大；未重新运行全文科学门禁、Lean、全部pytest、真实统计或交通。完整引用台账已读，未声称55篇全文全部重新审读。

## 构建

从项目根目录执行：

```powershell
pandoc docs/audits/paper1_v11_independent_review_and_revision_plan_20261207.md -o output/pdf/paper1_v11_independent_review_and_revision_plan_20261207.pdf --pdf-engine=xelatex --pdf-engine-opt=--disable-installer --lua-filter=docs/audits/paper1_v11_review_assets_20261207/review_filter.lua -H docs/audits/paper1_v11_review_assets_20261207/review_header.tex -V documentclass=article -V CJKmainfont=SimSun -V 'mainfont=Times New Roman' -V geometry:margin=19mm -V fontsize=10pt -V colorlinks=true
D:/miniconda3/python.exe docs/audits/paper1_v11_review_assets_20261207/render_review.py
```

当前环境使用已有MiKTeX和字体，禁止自动安装。首次构建退出0，但MiKTeX写用户日志受限、LaTeX要求版本比现有版本新，产生非致命警告；没有把它记为零警告。最终交付以生成文件及逐页渲染为准。
