# E2阶段检查记录

本轮新增experiment_e2.py、configs/e2.json，并在main.py接入E2。

执行命令（在本目录）：

```bash
../.venv/bin/python main.py --experiment E2
../.venv/bin/python -m unittest discover -s tests -v
```

运行目录：runs/20261201T105636Z_afc97568。

- 48个工况完整且唯一；历史CSV的波长、密度、颗粒复折射率及光程与指定比较设置一致。
- 保存历史结果与配置副本及SHA256，未改写原结果。
- 按当前可辨认图读散点支持区间，21个工况暂时落在区间内；27个在区间外，经验模型预测及差值留空。
- 图读区间尚未完成逐点复核，21个工况均标为PROVISIONAL_IN_RANGE，不能作为正式结论。
- 区间下界是首个可辨认散点，不等于论文模型物理下界；原点重叠未作为独立测量点补入。
- 已有4项公式测试通过，覆盖手算光学厚度、异常不裁剪、多项式与符号、式3.30求和分母。
- E2图表、图读核查、E4、总报告及完整验收仍待完成。

主要表格：E2_comparison.csv保留48行；E2_coefficients.csv记录8组截距、斜率与当前图读支持区间。
