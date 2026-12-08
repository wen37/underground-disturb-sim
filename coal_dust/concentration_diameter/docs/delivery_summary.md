# 交付状态（2026-11-26）

实现、配置、48工况表、中文图表与独立环境均已完成。四个单元测试通过，含官方Mie数值、SI单位解析值及零值极限、无吸收和介质匹配、48工况组合。最新合成参数运行完成48行、A/B精确提取、五张图及16组拟合演示，详见delivery_checks.json。

正式煤尘实验未运行：波长、颗粒密度、颗粒复折射率n/k仍为null。正式入口已实际验证退出码2且不产生正式结果。源论文已可读并检索，未从文本中确认可直接用于本次Mie模型的整套材料参数；这不等于断言所有图片和附件中均不存在。

最新测试目录：../tests/output/20261126T073930Z_96fe3c40/。测试参数600nm、1000kg/m³、1.5−0.1i均为合成假设，禁止解释为煤样实验结论。旧首轮字体警告已修复，新轮输出保留独立目录。

运行命令（在coal_dust/concentration_diameter目录）：
```bash
.venv/bin/python main.py --design-only
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python main.py --test-mode
# material.yaml的四项值及来源确认后运行正式实验
.venv/bin/python main.py
```

本次没有启动Gazebo，没有修改旧ROS、场景、粉尘包及历史实验，没有执行GitHub操作。环境使用Python3.10.12、miepython3.3.0；完整依赖见requirements.lock。
