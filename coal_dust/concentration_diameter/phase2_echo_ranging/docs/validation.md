# 验证记录

实际执行（均在本实验目录）：
```bash
../.venv/bin/python setup_stage.py
../.venv/bin/python main.py --design-only
../.venv/bin/python -m unittest discover -s tests -v
../.venv/bin/python main.py --small
../.venv/bin/python main.py
../.venv/bin/python main.py --report runs/20261126T090421Z_7fb114c4
../.venv/bin/python finalize_delivery.py
```

setup_stage.py为首次部署快照工具，已有inputs时会拒绝覆盖；不要重复执行。finalize_delivery.py为本次固定运行核查工具，常规复现只需main.py。

7项测试通过；完整运行及源观测复用检查见delivery_checks.json和运行checks.json。阶段1历史34文件哈希未变。README和docs中的相对链接已检查。原始失败日志保留，浮点容差修正过程见results.md。

图表22张，最终PDF字号和碰撞44项检查全部通过；逐图检查中文、单位、分类坐标、负改善率和区间正常。图形为单数据面板，颜色条为辅助轴，不存在多面板对齐比较。源码预检无失败；两个非阻断提示为未输出TIFF、PNG为300而非默认600 dpi，本次交付采用300 dpi PNG及PDF/SVG，不声称完成特定期刊投稿格式验收。

图表核查依赖PyMuPDF 1.28.2隔离安装在qa_dependencies，未改变上层.venv依赖。工具位置通过qa_figures.py的--tools参数传入，不是运行实验的依赖。理论来源见parameter_sources.md。

原始观测和完整运行数据不因重新制图而改变；最终report.py哈希在delivery_checks.json，初次运行清单保留当时源码哈希。
