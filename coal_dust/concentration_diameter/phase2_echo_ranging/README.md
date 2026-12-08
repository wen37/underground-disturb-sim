# 阶段2：回波强度与相位测距自适应加权

本目录属于`coal_dust/concentration_diameter`，独立管理阶段2，不改动阶段1成果。所有数据均为**合成参数模型计算数据**；本轮评估随机不确定度与重复观测加权，不代表真实仪器性能，也不是单次系统偏差改正。

在本目录执行：
```bash
../.venv/bin/python main.py --design-only
../.venv/bin/python -m unittest discover -s tests -v
../.venv/bin/python main.py --small
../.venv/bin/python main.py
# 替换为实际运行目录：只制表绘图，每次新建报告，不重复生成观测
../.venv/bin/python main.py --report runs/实际运行目录
```

完整运行每配置1000批×30次；小规模保留全部配置，但每配置20批、bootstrap 100次，不作正式统计结论。每次运行独立UUID目录。复用上层独立Python环境，阶段2未修改其依赖；新环境可按上层requirements.lock重建。

详见[实验设计与公式](docs/experiment_design.md)、[来源与模型边界](docs/parameter_sources.md)。设计长表为docs/design_2A.csv、design_2B.csv、design_2C.csv。

运行结果：`summary.csv`为逐配置统计；`improvement.csv`为80个逐配置配对改善率；`batch_results.csv`为独立来源的批次输出；`raw/*.csv.gz`为原始观测；`design_2*.csv`通过source_id关联复用数据。`reports/*/主要结果.md`包含完整比较表，图表均从已保存CSV生成。

无尘共享观测的diameter_um留空，表示粒径不适用，不等于0；通过设计表引用到各粒径配置。无效值不替换为0、不设置失锁门限。没有拟合模块。

## 已完成结果

见[完整实验结果入口](docs/results.md)、[交付检查](docs/delivery_checks.json)。
