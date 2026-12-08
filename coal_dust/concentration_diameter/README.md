# 煤尘粒径—质量浓度双变量数值实验

本目录独立于ROS。数据是模型计算数据，不是实测或论文原始数据；不包含失锁、回波接收、定位或校正。

在本目录执行（支持从其他目录以脚本路径调用）：
```bash
.venv/bin/python main.py --design-only
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python main.py --test-mode
.venv/bin/python main.py
```
最后一条为正式入口：material.yaml四项为空时退出码2，不生成正式结果。请填写有来源的波长、颗粒密度、n、k后运行。测试输出只进入tests/output；正式输出进入runs，每次新建UUID目录，不覆盖旧运行。

设计表见[实验矩阵](docs/experiment_matrix.md)与docs/experiment_matrix.png。长表位于configs/experiment_matrix.csv。A是C3列，B是D1行，均从C的results.csv提取。五张图均使用已保存CSV。热图明确为分类坐标；曲线使用实际数值横轴。

独立环境使用Python3.10，固定版本见requirements.lock。系统缺少ensurepip，本次使用独立venv解释器与下载的pip wheel完成安装，未修改系统ROS环境。可通过environment.yml重建Conda环境，或创建venv后安装requirements.lock。环境路径仅限本目录。

详见[实验设计](docs/experiment_design.md)、[参数来源](docs/parameter_sources.md)与[验证说明](docs/validation.md)。

## 目录与主要结果

本实验独立位于`coal_dust/concentration_diameter/`；在此目录执行上述命令。

主要结果见[透射功率百分比表](results/transmittance_percent.md)，其CSV版本为`results/transmittance_percent.csv`。表中数据来自保留的合成参数测试，非正式煤尘结果。历史运行的快照、命令和哈希保留原始内容。

拟合仅为可选演示：需要时显式添加`--fit`；默认联合实验不拟合。

## 阶段2

[回波强度与相位测距自适应加权](phase2_echo_ranging/README.md)：代码和结果独立保存，阶段1文件保持原样。
