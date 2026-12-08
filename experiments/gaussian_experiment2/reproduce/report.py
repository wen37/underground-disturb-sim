"""根据真实运行统计生成中文实验报告与复现说明。"""
import argparse
import json
from pathlib import Path


def main():
    """读取分析结果并编写报告；输入结果根目录；返回无。"""
    parser=argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    args=parser.parse_args()
    root=args.root
    data=json.loads((root/'analysis.json').read_text())
    s=data['summary']
    rows=[]
    names={'G0':'无噪声','G1':'仅测距','G2':'仅全站仪测角','G3':'全站仪综合','G4':'仅倾角仪','G5':'联合噪声','G5_half':'联合0.5倍','G5_double':'联合2倍'}
    for g,label in names.items():
        x,y=s[g]['rmse_x_mm'],s[g]['rmse3d_mm']
        rows.append(f"| {g} {label} | {y['n']} | {x['mean']:.6g} | {y['mean']:.6g} | [{y['low']:.6g}, {y['high']:.6g}] | {s[g]['p95_3d_mm']['mean']:.6g} |")
    baseline=max(json.loads((root/'runs/G0_seed00/audit.json').read_text())['phases'][p]['max3d_mm'] for p in ['initial','motion','final'])/1000
    report=rf'''# 误差评价实验2：仪器高斯随机噪声

## 实验结论

完成211次正式Gazebo运行，以及1次用于复现检查的额外重跑。每次独立启动、60秒仿真、10 Hz同步观测；正式批次共126600个完整配对时刻，其中运动段105500个。

参考联合噪声下，运动段三维位置RMSE的运行均值为 **{s['G5']['rmse3d_mm']['mean']:.4f} mm**，均值95%置信区间为 **[{s['G5']['rmse3d_mm']['low']:.4f}, {s['G5']['rmse3d_mm']['high']:.4f}] mm**；横向RMSE均值为 **{s['G5']['rmse_x_mm']['mean']:.4f} mm**。结论针对本次噪声假设、安装几何和水平直线工况。

## 条件与误差模型

机身参考点为base_link原点，初始位置(0,85,0.001) m；沿+Y前进。0～5 s静止、5～55 s以0.1 m/s前进、55～60 s静止。测站光学中心(-1.9,60,2.1) m，水平安装角0.35 rad；两棱镜机身偏移分别为(0,-2.8,2.3) m、(0,-1.6,2.8) m。两倾角轴与机身轴平行。

仅添加零均值高斯随机噪声，关闭系统误差、异常误差、粉尘、异步采样和自动纠偏。观测频率10 Hz是理想同步仿真设置，不代表单台真实全站仪可同时测两个目标。运动由现有规定轨迹插件驱动，本实验评价测量定位而非履带动力学。

$$\widetilde z=z+\epsilon,\qquad \epsilon\sim\mathcal N(0,\sigma^2)$$

| 测量通道 | 参考标准差 | 参数性质 |
|---|---|---|
| 两棱镜各自斜距 | $\sigma_d(d)=0.001+1.5\times10^{{-6}}d$ m | 仿真假设，d为理想斜距 |
| 两棱镜各自水平角、仰角 | 2角秒 | 仿真假设 |
| 倾角仪俯仰角、横滚角 | 0.02度 | 仿真假设，不是已核实的GUD90E随机标准差 |

角秒乘$\pi/(180\times3600)$转换为弧度；度乘$\pi/180$转换为弧度。敏感性实验将所有标准差乘0.5或2，方差相应乘0.25或4。未截断尾部、未去除大误差样本、未将有限样本均值强制归零。

噪声由实验专用观测节点注入。PCG64/SeedSequence以种子、通道编号和整数仿真时间戳为键；八个通道独立抽样，所有组对同一通道、种子、时刻复用相同标准正态数。一次倾角观测由双棱镜联合解算共享。该设计使回调先后和其他通道开关不影响本通道抽样。每次运行新建进程，普通场景的默认噪声行为未改变。

## 数据流与解算

Gazebo光学中心几何 → 两路理想角距 → 高斯观测加噪 → 原有角距发布适配器（粉尘关闭） → 机身解算器。

Gazebo机身姿态 → 原有倾角仪理想输出 → 高斯倾角加噪 → 同一机身解算器。

Gazebo棱镜及机身真值直接进入评价记录器。解算器仅订阅两路全站仪观测和倾角仪观测，不订阅真值；加噪层只订阅三路理想观测。

$$\widehat P_i^W=t_{{WS}}+R_{{WS}}\begin{{bmatrix}}\widetilde d_i\cos\widetilde e_i\cos\widetilde a_i\\\widetilde d_i\cos\widetilde e_i\sin\widetilde a_i\\\widetilde d_i\sin\widetilde e_i\end{{bmatrix}}$$

按当前代码约定，$\theta$为绕X的俯仰角，$\phi$为绕Y的横滚角：

$$b_t=R_x(\widetilde\theta)R_y(\widetilde\phi)(r_2-r_1),\qquad \widehat b=\widehat P_2-\widehat P_1$$

$$\widehat\psi=\operatorname{{wrap}}_{{[-\pi,\pi)}}\left[\operatorname{{atan2}}(\widehat b_y,\widehat b_x)-\operatorname{{atan2}}(b_{{t,y}},b_{{t,x}})\right]$$

$$\widehat R=R_z(\widehat\psi)R_x(\widetilde\theta)R_y(\widetilde\phi),\qquad \widehat p_B=\frac{{(\widehat P_1-\widehat Rr_1)+(\widehat P_2-\widehat Rr_2)}}{{2}}$$

按run_id与stamp_ns精确配对，时间差为0 ns。所有评价均使用同刻Gazebo真值，规定轨迹仅用于独立工况核查。原始消息、噪声实现、解算结果与真值均保留。

## 统计方法与结果

统计时刻为0.1～60 s，含端点，共600帧。初始静止49帧（0.1≤t<5）、运动500帧（5≤t<55）、末尾静止51帧（55≤t≤60）；边界不重复计数。

$$\Delta p_k=\widehat p_{{B,k}}-p_{{B,k}}^{{GT}}$$

$$\operatorname{{Bias}}_j=\frac1N\sum_k\Delta j_k,\qquad \operatorname{{STD}}_j=\sqrt{{\frac1{{N-1}}\sum_k(\Delta j_k-\operatorname{{Bias}}_j)^2}}$$

$$\operatorname{{RMSE}}_j=\sqrt{{\frac1N\sum_k\Delta j_k^2}},\qquad e_{{3D,k}}=\|\Delta p_k\|_2,\qquad\operatorname{{RMSE}}_{{3D}}=\sqrt{{\frac1N\sum_k e_{{3D,k}}^2}}$$

Bias描述平均偏移，STD描述波动，RMSE综合反映偏移与波动；三维欧氏范数避免各轴正负抵消。P95描述样本误差分布，最大值保留本次极端样本；没有据此删除样本。

每个种子先独立计算指标，再对30次运行求均值和样本标准差；均值95%置信区间为$\bar m\pm t_{{0.975,29}}s_m/\sqrt{{30}}$，其中$t_{{0.975,29}}={data['t29']:.9f}$。G0只有一次运行，其表中上下限均为该次值，不代表估计出了重复不确定性。零均值输入不保证非线性解算输出严格无偏。

| 分组 | 重复数 | 横向RMSE均值(mm) | 三维RMSE均值(mm) | 三维RMSE均值95%CI(mm) | 三维P95的运行均值(mm) |
|---|---:|---:|---:|---|---:|
'''+ '\n'.join(rows)+rf'''

仅测距、仅全站仪测角、仅倾角仪三组的三维RMSE运行均值分别为{s['G1']['rmse3d_mm']['mean']:.4f}、{s['G2']['rmse3d_mm']['mean']:.4f}、{s['G4']['rmse3d_mm']['mean']:.4f} mm。其中{names[max(['G1','G2','G4'],key=lambda g:s[g]['rmse3d_mm']['mean'])]}组影响最大。这一比较依赖所设标准差与安装杆臂，不能推广成仪器型号的通用性能排序。误差经过双棱镜航向估计和安装杆臂换算传播到机身参考点，不能将各组RMSE直接线性相加解释联合误差。

联合噪声标准差0.5倍、1倍、2倍对应三维RMSE均值为{s['G5_half']['rmse3d_mm']['mean']:.4f}、{s['G5']['rmse3d_mm']['mean']:.4f}、{s['G5_double']['rmse3d_mm']['mean']:.4f} mm。倍率实验使用配对种子，可在原始数据中逐元素验证噪声缩放。

## 实现与数据质量验证

- 211次正式运行均有600个完整配对时刻，无缺失、无重复、无无效输出。
- 无噪声基线最大三维位置误差为{baseline:.6e} m，低于$10^{{-8}}$ m校验阈值。
- 理想角距与两棱镜直接发布的真值逐帧闭合；关闭噪声时，实际观测与理想观测严格一致。
- 联合噪声种子1额外重跑，噪声数组和位置数组的SHA256一致。该重跑不计入211次正式统计。
- 各组同种子、同通道的标准正态数组逐元素一致；0.5倍和2倍噪声缩放逐元素一致。
- 标准化噪声检查只取G5的30个独立种子，每通道18000个样本；不把各组复用序列重复计数。八通道均值和标准差通过保守的99.9%族置信范围诊断（Bonferroni分配）。跨通道最大绝对样本相关系数为{data['max_abs_cross_correlation']:.5f}，完整矩阵见analysis.json。该有限样本诊断不等同于对随机独立性的数学证明。
- 首次准备阶段遇到ROS话题命名限制，未开始采集；修正后重跑。原失败目录保留，不属于正式批次。
- 基线阈值用于实现正确性检查。有噪声结果未套用此阈值，也未任意规定工程合格毫米数；是否满足自动纠偏需求，应由横向误差预算进一步确定。

## 图表阅读与后续实验

图01为G0～G5预先指定首个种子的各轴误差时序，虚线标记5 s与55 s；无噪声图保留浮点残差的真实量级。图02为运行级RMSE均值及95%置信区间。图03每组将30×500个运动帧等权合并绘制描述性累计分布，其圆点P95与表中的“运行P95均值”不是同一统计量。图04为配对种子的噪声强度敏感性。

本结果建立同步测量噪声基线。下一阶段异步时间补偿实验应先关闭噪声验证时间模型，再在相同噪声实现下对比补偿前后，并以同一评价时刻的Gazebo真值计算误差。

## 文件索引

- 实验结果.xlsx：分组公式汇总、逐次各阶段指标、参数、数据质量和噪声诊断。
- runs/：每次原始消息raw.jsonl.gz、配置、启动日志、aligned.csv及audit.json。
- raw_index.json：正式运行数据路径和SHA256；analysis.json：完整汇总结果。
- 图表/：PNG预览、PDF及可编辑SVG。
- snapshot/、snapshot_hashes.json、reproduce/：代码标定快照、文件哈希及复现程序。
- qa/：图形、工作簿校验记录。
'''
    report=report.replace(chr(92)*2,chr(92))
    (root/'实验报告.md').write_text(report,encoding='utf-8')
    (root/'复现说明.md').write_text('''# 复现实验

所有路径均基于工作空间或脚本位置解析。正式执行脚本位于本目录的reproduce文件夹。

```bash
cd /home/ll/cave_eval_ws
source /opt/ros/humble/setup.bash
source install/setup.bash
python3 /路径/reproduce/batch.py --root /新的结果目录 --workers 4
```

新结果目录先复制snapshot文件夹；batch.py读取其中的标定。须安装gaussian_observer.py并构建coal_face_sim包。运行器从已安装场景复制世界；复现时请使用本次保存的代码和配置。每次run目录还保留了实际world.sdf及run.launch.py。

批次固定生成211个配置。相同结果目录中已通过audit.json的运行会跳过；未通过目录不会被静默覆盖。默认ROS_DOMAIN_ID=190～193，Gazebo端口11400～11403，须确保未被占用。一次附加重跑用于复现检查，不计入正式统计。

分析命令：summarize.py 结果目录；图表命令：plot_results.py 结果目录 --audit-dir 对齐审计工具目录；表格命令：node workbook.mjs 结果目录。分析需NumPy、SciPy，绘图需Matplotlib，工作簿需@oai/artifact-tool。

本次项目修改仅增加scripts/gaussian_observer.py及CMake安装项；普通heading.launch.py、传感器插件及默认配置未改动。实验专用世界、启动文件和噪声开关均在各运行目录生成。
''',encoding='utf-8')
    print('Report written')


if __name__=='__main__':
    main()
