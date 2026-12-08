"""保存路线监测说明到当前工程和成果目录。"""
from pathlib import Path
import sys

# 文档与配置随当前工程维护，不修改归档。
root = Path(__file__).resolve().parents[1]
text = Path(sys.argv[1]).read_text()
(root/'ROUTE_MONITOR.md').write_text(text)
Path(sys.argv[2]).write_text(text)
readme = root/'README.md'
existing = readme.read_text()
if 'ROUTE_MONITOR.md' not in existing:
    readme.write_text(existing+'\n\n## 路线偏差监测\n\n已接入仅订阅全站仪估计的直线路线监测。测试阈值±50毫米，遮挡时输出UNKNOWN。适用条件、配置和复现方式见 [ROUTE_MONITOR.md](ROUTE_MONITOR.md)。\n')
