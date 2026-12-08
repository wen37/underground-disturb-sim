# 李犇博士论文第三章复现

本目录接续已有实现，完成E1—E4中具备原文证据的计算与图表复核。未进行新的实测实验，不包含第五章或3.3的CFD/克里金应用。

## 运行

在本目录执行，复用上一级独立Python环境，不启动ROS或Gazebo：

```bash
../.venv/bin/python main.py --experiment audit
../.venv/bin/python main.py --experiment all
../.venv/bin/python -m unittest discover -s tests -v
```

单独运行将`all`替换为`E1`、`E2`、`E3`或`E4`。每次生成唯一运行目录，不覆盖既有运行。重制表图：

```bash
../.venv/bin/python main.py --report runs/指定运行目录
```

重制图校验所选运行manifest内的SHA256，仅使用其配置快照和CSV；新报告存入该运行的独立`reports/`子目录。旧运行若缺少完整manifest，入口拒绝生成，不自动补造来源。`docs/final_validation.json`记录本轮最终运行及验证结果。

## 实验与证据

|实验|已经实现和运行的内容|结论边界|
|---|---|---|
|E1|表3.3消光、1 m比较光程透射比、阈值0.062截止长度、零浓度异常|1 m不是论文明确实验光程|
|E2|阶段1全部48行与经验式映射；范围内计算差值，范围外保留原因|合成材料参数；不判断哪种模型更符合真实煤样|
|E3|表3.4与3.5两版本、两种相对折射率解释、每米实测距离改正|真实实验距离缺失；未完成绝对改正复现|
|E4|图3.10核查散点拟合及残差；图3.18观测/理论点配对；式3.30与表3.6对照|图读及拟合内评价，不是新的独立实测或泛化验证|

`configs/analysis.json`控制比较光程、截止阈值、网格和拟合设置；`configs/e2.json`定位阶段1真实运行。`paper_data/tables/coefficients.json`保留论文原系数，真实光程和距离仍为null。

- [逐参数与公式来源](docs/source_inventory.csv)
- [证据与符号说明](docs/evidence_review.md)
- [逐点核查记录](paper_data/digitized/point_review.csv)
- [图3.10最终叠加](paper_data/digitized/figure3_10_reviewed_overlay.png)
- [图3.18最终叠加](paper_data/digitized/figure3_18_reviewed_overlay.png)
- [任务核查清单](docs/task_checklist.md)

历史图读与参数在`paper_data/history/20261202T053140Z/`保留，旧运行快照没有修改。阶段性`evidence_progress.md`和`e2_progress.md`保留当时状态，以本轮核查记录区分版本。

## 输出

每个运行包含配置、参数、图读、源码、原文证据和文档快照，依赖版本、SHA256、审计结果以及各实验CSV。E4保留全部多初值尝试和失败状态；同一公式的自洽检查不视为真实测距精度证明。

PNG、PDF、SVG及`第三章复现报告.md`位于运行的`reports/`子目录。图表读取已保存结果，不生成新观测。图读区间只表示可辨认散点覆盖，不是论文完整实验范围或经验证模型适用域。蓝色批注、黄色标注不作为论文原始论证。

## 本轮结果入口

- [最终第三章复现报告](runs/20261202T061100Z_f9ce0f7e/reports/20261202T061456Z_88823b/第三章复现报告.md)
- [E4图内测距指标表](runs/20261202T061100Z_f9ce0f7e/E4_correction_metrics.csv)
- [E2完整48工况对照](runs/20261202T061100Z_f9ce0f7e/E2_comparison.csv)
- [最终验证记录](docs/final_validation.json)

本轮输出20幅图，各含PNG/PDF/SVG。报告重制使用更新后的绘图器，源码和SHA256保存在报告目录，不改变运行CSV。
