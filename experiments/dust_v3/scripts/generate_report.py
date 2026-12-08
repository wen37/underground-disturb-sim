"""从通过验收的正式结果生成综合报告及分实验报告。"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import numpy as np
import pandas as pd


def markdown(frame, columns):
    """生成不依赖tabulate的表格；输入数据表与列名；返回Markdown。"""
    lines = ['|'+'|'.join(columns)+'|', '|'+'|'.join(['---']*len(columns))+'|']
    for _, row in frame.iterrows():
        values = [f'{row[k]:.6g}' if isinstance(row[k], (float, np.floating)) else str(row[k]) for k in columns]
        lines.append('|'+'|'.join(values)+'|')
    return '\n'.join(lines)


def main():
    """生成最终报告；输入交付根目录；无返回值。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = args.output
    gate = json.loads((out / 'reports/formal_gate.json').read_text())
    assert gate['passed'], '正式统计未通过，禁止生成完成报告'
    tables = out / 'results/formal_summary'
    ranges = pd.read_csv(tables / 'range_metrics_per_run.csv')
    positions = pd.read_csv(tables / 'position_metrics_per_run.csv')
    quality = pd.read_csv(tables / 'data_quality_summary.csv')
    transitions = pd.read_csv(tables / 'concentration_transition_checks.csv')
    segments = pd.read_csv(tables / 'dynamic_segment_metrics.csv')
    distances = pd.read_csv(out / 'results/experiment_c/distance_sensitivity.csv')
    bpos = positions[positions.run_id.str.startswith('B_')]
    dpos = positions[positions.run_id.str.startswith('D_')]
    assert len(bpos) == 77 and len(dpos) == 11
    summary = bpos.groupby(['noise', 'concentration']).agg(runs=('run_id', 'count'),
              mean_rmse_mm=('rmse_3d_mm', 'mean'), sd_rmse_mm=('rmse_3d_mm', 'std')).reset_index()
    noisefree = bpos[~bpos.noise]
    a = json.loads((out / 'results/experiment_a/gate.json').read_text())
    max_a = max(c['max_residual_m'] for c in a['checks'])
    max_injection = max(g['max_residual_m'] for g in gate['runs'])
    transfer = json.loads((out / 'reports/position_transfer_check.json').read_text())
    assert transfer['passed']
    baseline = bpos[(bpos.noise) & (bpos.concentration == 0)].rmse_3d_mm.mean()
    maximum = bpos[(bpos.noise) & (bpos.concentration == 1500)].rmse_3d_mm.mean()
    # 运行级统计保留单次与多次口径，单次标准差留空。
    b_text = '# 实验B：浓度扫描\n\n完成7组无噪声和70组有噪声真实Gazebo运行，共77组。每组120秒、10 Hz、两路各1200样本；有噪声种子0–9，跨浓度配对。\n\n'
    b_text += markdown(summary, ['noise', 'concentration', 'runs', 'mean_rmse_mm', 'sd_rmse_mm'])
    b_text += f'\n\n有噪声无尘基线的平均三维RMSE为{baseline:.6g} mm，1500 mg/m³为{maximum:.6g} mm。该比较是运行级RMSE差异，不是独立粉尘误差分量。两路测距均值、RMSE、绝对误差95分位数及注入偏差均值见range_metrics_per_run.csv；各轴位置RMSE见position_metrics_per_run.csv。完整逐帧与同种子基线差值保留。\n'
    b_text += '\n误差棒采用10个运行级指标的样本标准差（ddof=1）。不将1200帧当成1200次独立实验；未实施显著性检验。\n'
    (out / 'reports/experiment_b_report.md').write_text(b_text)
    restored = segments[(segments.segment == 5) & (segments.kind == 'position')]
    d_text = '# 实验D：时变粉尘\n\n完成无噪声1组、有噪声种子0–9共10组，共11组。全部使用同一轨迹和0/300/800/1500/500/0 mg/m³六个20秒阶段。相对时间=stamp_ns/1e9−2。\n\n'
    d_text += f'逐帧浓度正确：{bool(transitions.concentrations_correct.all())}；最后20秒注入偏差严格为零：{bool(transitions.zero_restored.all())}；定位恢复至同种子基线：{bool(transitions.position_restored_to_baseline.all())}，最大位置差{transitions.max_recovery_difference_m.max():.6g} m。模型无状态，定位器无滤波，未引入累计偏差或恢复滞后。\n\n'
    d_text += '最后20秒的机身三维误差统计如下；有噪声时归零的是粉尘注入量，仪器噪声仍在。\n\n'
    d_text += markdown(restored, ['run_id', 'samples', 'rmse_mm'])
    d_text += '\n\n动态baseline采用同种子的B无尘运行；逐帧原始噪声与轨迹完全配对。分段统计是同一次运行的描述，不视为独立重复。该阶跃输入不代表真实尘团输运。\n'
    (out / 'reports/experiment_d_report.md').write_text(d_text)
    report = f'''# 粉尘扰动v3接入验收与双棱镜定位影响实验

## 1. 目的与范围

在现有煤矿掘进Gazebo场景中验证v3扰动真实ROS接入，并量化浓度对双棱镜测距、机身定位及动态响应的影响。完成A验收、77组B、11组D和8组C模型输入检查。未开展补偿、校正、纠偏或回波强度反演。

## 2. 环境与工程

Ubuntu22、ROS2 Humble、Gazebo Classic，CPU无界面运行。功能包coal_face_sim。既有几何、安装外参、0.002秒物理步长、默认5米轨迹与定位器保持不变。版本信息及关键源码见runtime_versions.txt和source_snapshot。

批次中仅调整过目标墙钟执行吞吐率，实际值保存在每组world.sdf；这不改变物理步长或仿真采样时间。所有跨浓度配对，以及跨种子的理想角距与机身真值一致性均通过最终检查，详见simulation_throughput.md和formal_gate.json。

## 3. v3原理与边界

固定Rosin–Rammler质量谱将总浓度分档；由图读浓度—投尘质量表插值反求质量；小粒径幂律、其余已拟合档阈值线性修正量相加；预测偏差为修正量的负值，并按D/8.149缩放。低于首点用过原点比例延拓，高于任一标定上界报告DUST_OUT_OF_DOMAIN。180–212 μm档按原包规定零贡献。原公式、参数、CSV和fixed.json未修改。

## 4. 实际数据流

Gazebo传感器 → 内部理想角距 → 既有GaussianObserver → raw_observation → 独立v3适配器 → observation → BodyPositionSolver。两路共享浓度、按各自真实光路长度注入。倾角由独立传感器生成，再经相同实验噪声层。评价器单独记录棱镜PointStamped和机身P3D Odometry；定位器只订阅两路公开角距和倾角。实际发布订阅图见topic_registry.md及每组manifest.json。

## 5. 控制变量与统计

计分窗口为仿真[2,122)秒，每路10 Hz、1200个预期样本。默认轨迹在5秒开始、55秒完成5米前进。路线纵向+Y、横向+X、垂向+Z，按路线向量投影。机身评价统一world/base_link，严格同纳秒匹配，最大允许误差0 ns，不插值。缺失、无效与重复均显式计数，禁止静默删失。

仪器噪声参数：测距σ=0.001+1.5×10⁻⁶D米，测角σ=2角秒，倾角σ=0.02度，均为实验设定；PCG64以种子、独立通道和整数采样时间控制。无噪声时三类噪声均关闭。有噪声每浓度10个独立种子，先计算每次运行指标，再统计均值与样本标准差。配对基线检查原始角距、倾角、轨迹内容完全一致。

## 6. A接入验收

同一批真实原始观测经真实ROS节点回放至关闭、零浓度和500 mg/m³配置，每组双路204条（含受控遮挡和时间回退）。关闭和零浓度的角距字段均与原始输入完全一致；最大独立复算残差{max_a:.6g} m，低于1e-10 m阈值。保持角度、时间戳、目标编号及既有噪声；无效遮挡不能恢复为有效值；公开观测无理想距离；实际场景每路公开观测唯一发布者。遮挡保护采用受控消息测试，未冒充实体挡板实测。

## 7. B浓度扫描

{markdown(summary, ['noise', 'concentration', 'runs', 'mean_rmse_mm', 'sd_rmse_mm'])}

单位：浓度mg/m³，机身三维RMSE毫米。NaN标准差对应单次无噪声实验，不表示缺失运行。两路测距的方向与幅度见图1，定位传播见图2；同种子RMSE增量见图2b。

## 8. D时变浓度

11组均通过逐采样浓度验证，最后20秒注入偏差均严格为零。无噪声定位恢复情况及各噪声种子的末段指标见experiment_d_report.md。模型和定位器均没有滤波累计状态；有噪声末段仍保留测距、测角及倾角噪声。图3展示预先指定种子0和无噪声轨迹，全部种子的分段指标另存CSV。

## 9. C距离敏感性

{markdown(distances, ['concentration_mg_m3', 'case', 'distance_m', 'bias_m', 'observed_ratio'])}

8.149 m用独立模型输入测试；近、中、远斜距从Gazebo实际已实现的轨迹距离选择，未改变场景。该结果检验既定线性缩放的敏感性，不验证真实设备的距离误差规律。

## 10. 测距误差向定位的传递

同一浓度下v3偏差与光路长度成比例，因此两路棱镜受到相同相对径向缩放。对无噪声固定姿态情形，两点的基线方向保持，定位误差主要由棱镜中点相对测站的径向缩放传递至机身。测站在机身后方，当前几何下纵向分量较显著；应以三轴CSV的实际结果衡量，不能推广为任意安装几何。不同噪声种子改变基线及倾角观测，故应采用同种子基线差异分析，不能把两个RMSE相减称作可独立相加的粉尘分量。

独立几何核查覆盖7组无噪声共{transfer['samples']}个同刻样本：以独立棱镜中点真值和测站坐标预测径向位置偏差，与实际定位节点输出相比，最大三维残差为{transfer['max_residual_m']:.6g} m。该核查仅用于事后解释，不向定位器输入真值。逐帧证据见results/transfer_check。

## 11. 数据质量与越界

正式88组每次两路各1200个角距样本及1200个机身定位，全部通过完整性和同刻匹配门槛。最大实际注入残差{max_injection:.6g} m。数据质量表保留分母、有效率、越界率和无效原因；没有删去不利帧来改善指标。模型越界按算法状态记录，不解释为物理失锁。

## 12. 适用限制

这是经验模型驱动的仿真证据，不是煤矿现场测量。8.149 m以外线性缩放、分档相加、低浓度延拓和跨设备迁移均为原模型假设；固定粒径谱并不保证代表所有巷道。未模拟三维粉尘输运、回波强度、物理失锁、棱镜污染或真实设备跟踪环路。噪声参数是仿真实验设置。原包内部拟合精度未在本任务重新训练验证。

## 13. 结论

v3在双棱镜真实ROS链路中通过接入验收，偏差只注入一次，保留原始噪声且不泄漏真值。完整配对实验量化了当前模型与场景下的浓度影响；有噪声三维RMSE运行均值从无尘{baseline:.6g} mm变化至1500 mg/m³的{maximum:.6g} mm。动态浓度按观测时间生效，浓度归零后注入量归零。距离敏感性结果应作为既定模型假设的分析使用。

## 交付索引

- 原始记录与配置：results下各工况目录、configs。
- 核心统计：results/formal_summary。
- C：results/experiment_c。
- 图像：figures/formal，PNG 300 DPI、PDF、SVG及审计文件。
- 操作和复现：README.md；新增脚本：scripts；工程修改：reports/modifications.md。
'''
    (out / 'reports/dust_v3_experiment_report.md').write_text(report)
    # 最后同步可复现脚本与独立配置，使用复制而非软链接。
    root = Path(__file__).resolve().parent
    for p in root.glob('*.py'):
        shutil.copy2(p, out / 'scripts' / p.name)
    integrity = {}
    ws = root.parents[2]
    original = json.loads((out / 'reports/source_sha256.json').read_text())
    for name, digest in original.items():
        integrity[name] = hashlib.sha256((ws / name).read_bytes()).hexdigest() == digest
    (out / 'reports/original_files_unchanged.json').write_text(json.dumps(integrity, indent=2))
    assert all(integrity.values()), '原始工程或模型存在未说明变化'
    (out / 'reports/known_issues.md').write_text('# 已知边界\n\n实验数据属于经验模型仿真，适用限制见综合报告第12节。停止节点时部分旧节点可记录KeyboardInterrupt退出栈；运行完成性以时间窗口、样本计数和清理检查共同判断，不能只看日志是否含ERROR。历史试运行、失败归档与正式统计分离。最终交付验收检查尚须核对全部文件和图像。\n')
    print('Reports generated')


if __name__ == '__main__':
    main()
