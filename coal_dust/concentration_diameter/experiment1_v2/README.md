# 实验1 V2.0

本目录是截断Rosin–Rammler质量分布实验，与项目根目录的V1.0代码、配置和历史运行独立。实验2—8和ROS/Gazebo不参与运行。

从项目根目录运行：

```bash
.venv/bin/python -u experiment1_v2/run.py > experiment1_v2/run.log 2>&1
.venv/bin/python experiment1_v2/plot_results.py
.venv/bin/python -u experiment1_v2/independent_check.py > experiment1_v2/independent_check.log 2>&1
```

主程序每次新建时间戳运行目录，不覆盖CSV结果。latest_run.txt记录当前运行。复用父目录models/physics.py，所需数值依赖沿用父目录requirements.lock。报告构建另需python-docx，通过配置的文档运行时执行build_report.py，生成目录内实验1.docx。绘图输出PNG/PDF/SVG。

参数来源和截断定义见parameter_sources.md。主结果为8192区间对数网格复合Simpson积分；交叉验证使用分段24点Gauss–Legendre积分，覆盖所有45组积分范围与尺度组合。

验证阈值：质量归一化绝对误差≤1e-9；质量守恒绝对误差≤1e-12 kg/m³；4096与8192区间κ相对变化≤1e-6；浓度比例相对误差≤1e-12；单分散窄窗极限误差≤1e-8；独立积分相对差异<1e-6。零浓度与零光程要求精确满足T=1。

config.json保存物理参数；C.csv为完整30工况，A.csv和B.csv为其子集。distributions.csv保存每个节点的质量密度与Mie效率；bands.csv保存分段质量及消光贡献；convergence.csv、sensitivity.csv、monodisperse_limit.csv、validation.csv与independent_check.csv保存验证证据。源文件与数据哈希将统一归档供追溯。

渲染记录：配套render_docx.py已尝试运行，但当前文档运行时未附带soffice.exe；使用Microsoft Word只读打开并导出PDF，再以PyMuPDF逐页渲染检查。未使用系统LibreOffice。
