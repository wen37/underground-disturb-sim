"""从各次Gazebo实测记录生成统计、曲线、报告与工作簿输入。"""
import argparse
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from evaluate import evaluate, load, pose, save_csv


def plot(root, graphs):
    """输入输出目录和全部轨迹，绘制C5三个控制过程和七组对照；无返回值。"""
    directory = root / "图表"
    directory.mkdir(exist_ok=True)
    plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False})
    on, off = graphs["C5_on"], graphs["C5_off"]

    def trajectory(ax, a, b):
        """输入轴和两条轨迹，绘制路线、容差及真实轨迹；无返回值。"""
        ax.axhspan(-20, 20, color="#d0e6de", label="Tolerance ±20 mm")
        ax.axhline(0, color="#52615c", lw=.9, ls=":", label="Centreline")
        ax.plot(b["y"]-85, b["x"]*1000, "--", color="#a25124", label="Control off")
        ax.plot(a["y"]-85, a["x"]*1000, color="#006884", label="Control on")

    def finish(fig, name):
        """输入图形和名称，写出高分辨率PNG；无返回值。"""
        fig.savefig(directory / (name+".png"), dpi=200, bbox_inches="tight")
        plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(10, 4), constrained_layout=True)
    for ax in axes:
        trajectory(ax, on, off)
        ax.set_xlabel("Longitudinal advance (m)")
    axes[0].set(title="C5 · Full trajectory", ylabel="Lateral position (mm)")
    axes[0].legend(fontsize=8)
    axes[1].set(title="C5 · Near the centreline", xlim=(4, 10), ylim=(-25, 55))
    finish(fig, "C5实际行走轨迹")
    fig, ax = plt.subplots(figsize=(7, 3.7), constrained_layout=True)
    ax.axhspan(-.5, .5, color="#d0e6de", label="Tolerance ±0.5°")
    ax.axhline(0, color="0.3", ls=":", label="Design heading")
    ax.plot(on["s"], on["desired"], "--", color="#a25124", label="Desired heading")
    ax.plot(on["s"], on["yaw"], color="#006884", label="True heading")
    ax.set(title="C5 · Heading with control on", xlabel="Travelled distance (m)", ylabel="Heading (°)")
    ax.legend(fontsize=8)
    finish(fig, "C5航向回正")
    fig, ax = plt.subplots(figsize=(7, 3.7), constrained_layout=True)
    ax.step(on["applied_t"], on["omega"], where="post", color="#006884", label="Applied, control on")
    ax.plot(off["applied_t"], off["omega"], "--", color="#a25124", label="Applied, control off")
    ax.axhline(3, ls=":", color="0.35", label="Limits ±3°/s")
    ax.axhline(-3, ls=":", color="0.35")
    for key, label, style in [("entry_t", "Tolerance entry", "--"), ("confirm_t", "1 m confirmed", ":")]:
        if on[key] is not None:
            ax.axvline(on[key], color="#6d4784", ls=style, label=label)
    ax.set(title="C5 · Steering response", xlabel="Simulation time (s)", ylabel="Applied yaw rate (°/s)")
    ax.legend(ncol=2, fontsize=8)
    finish(fig, "C5控制响应")
    fig, axes = plt.subplots(4, 2, sharex=True, sharey=True, figsize=(9, 10), constrained_layout=True)
    for i, ax in enumerate(axes.flat):
        if i == 7:
            ax.axis("off")
            ax.legend(*axes.flat[0].get_legend_handles_labels(), loc="center")
            continue
        trajectory(ax, graphs[f"C{i}_on"], graphs[f"C{i}_off"])
        ax.set_title(f"C{i}", loc="left")
    fig.supxlabel("Longitudinal advance (m)")
    fig.supylabel("Lateral position (mm)")
    finish(fig, "七工况开关对照")


def export(root):
    """输入桌面实验根目录，校验原始记录并写出统计和验收报告；无返回值。"""
    rows, quality, graphs = [], [], {}
    for i in range(7):
        for mode in ["off", "on"]:
            name = f"C{i}_{mode}"
            row, q, graph = evaluate(root / "runs" / name)
            rows.append(row)
            quality.append(q)
            graphs[name] = graph
    save_csv(root / "逐次统计.csv", rows)
    save_csv(root / "定位与控制质量.csv", quality)
    plot(root, graphs)
    mirror = []
    for i, j in [(1, 2), (3, 4)]:
        for mode in ["off", "on"]:
            a, b = (graphs[f"C{k}_{mode}"] for k in (i, j))
            mirror.append(dict(pair=f"C{i}/C{j}", mode=mode,
                               max_mirror_x_mm=1000*np.max(abs(a["x"]+b["x"])),
                               max_mirror_yaw_deg=np.max(abs(a["yaw"]+b["yaw"]))))
    save_csv(root / "镜像响应.csv", mirror)
    # 方向与静态预检独立从真值和定位原始消息取证。
    pre = []
    for mode in ["sign", "static"]:
        topics = load(root / "prechecks" / mode)
        first = pose(topics["/ground_truth"][0][1])
        last = pose(topics["/ground_truth"][-1][1])
        est = [m for _, m in topics["/body/estimate"] if m["valid"]][-1]
        pre.append(dict(mode=mode, first=first, last=last, estimate=est["position"], yaw_est_deg=math.degrees(est["yaw_rad"])))
    assert pre[0]["last"][0] < 0 and pre[0]["last"][2] > 0
    assert abs(pre[1]["last"][0]-.2)<1e-8 and abs(pre[1]["last"][2]+5)<1e-8
    # 分开核验数据链路和实际控制表现。
    gates = []
    for row,q in zip(rows,quality):
        name = row["run"]
        m = json.loads((root/"runs"/name/"manifest.json").read_text())
        subs = {s[0] for s in m["subscriptions"]}
        gates.append(dict(run=name, control_inputs=subs=={"/body/estimate", "/clock"},
                          command_match=q["unmatched_applied"]==0, no_timeout=q["watchdog"]==0,
                          within_limit=row["peak_deg_s"]<=3+1e-10,
                          motion_inputs_complete=q["missing_input"]==q["missing_estimate"]==q["invalid_motion"]==0,
                          exact_truth=q["missing_truth"]==q["duplicates"]==0,
                          localization=q["max_dx_mm"]<1e-5 and q["max_dyaw_deg"]<1e-8,
                          analytic=(name.endswith("on") or max(row["analytic_x_m"],row["analytic_y_m"],row["analytic_yaw_deg"])<1e-8)))
    save_csv(root / "程序验收.csv", gates)
    payload=dict(rows=rows, quality=quality, mirror=mirror, prechecks=pre, gates=gates)
    (root/"结果数据.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=lambda v:v.item()),encoding="utf8")
    table=["| 工况 | 关闭收敛 | 开启收敛 | 开启进入/确认(m) | 末段横向 关/开(mm) | 开启末段航向(°) |",
           "|---|---|---|---:|---:|---:|"]
    for i in range(7):
        off,on=rows[2*i:2*i+2]
        d="—" if not on["converged"] else f"{on['entry_m']:.3f} / {on['confirm_m']:.3f}"
        table.append(f"| C{i} | {'是' if off['converged'] else '否'} | {'是' if on['converged'] else '否'} | {d} | {off['tail_x_mm']:.3f} / {on['tail_x_mm']:.3f} | {on['tail_yaw_deg']:.4f} |")
    failed=[g["run"]+":"+k for g in gates for k,v in g.items() if k!="run" and not v]
    hardest=max((r for r in rows if r["run"].endswith("on") and r["converged"]),key=lambda r:r["entry_m"])
    report=f"""# 实验5　同步定位下的掘进机自动纠偏

7种初始状态各自独立运行开启与关闭纠偏两次，共14次正式Gazebo采集。另有正转向和非零姿态静止两次预检。全部开启组中有{sum(r['converged'] for r in rows if r['run'].endswith('on'))}组达到双重容差并持续前进1 m。已收敛组中，{hardest['run']}所需距离最长，为{hardest['entry_m']:.3f} m。确认后的再次越界情况见逐次统计。

{chr(10).join(table)}

## 闭环与计量

机身参考点为base_link，巷道中线X=0，世界+Y向前、+X向右。机身前向为局部+Y；零姿态时前向与设计线重合，绕世界+Z的正转使机头向左，因此估计的yaw_rad与里程计四元数绕+Z的角均可直接作为路线相对航向。初始Y=85 m、Z=0.001 m。标定见复现目录的heading_reference.json。

两路全站仪分别发布 /total_station/observation 和 /total_station/prism2/observation（std_msgs/String，JSON，斜距m、水平角和仰角rad），倾角仪发布 /inclinometer/observation（同类型，rad）。机身解算器用严格相等的整数纳秒配对，按测站外参反算双棱镜位置，用实测基线和俯仰、横滚角解航向，再扣除两个刚性安装偏移并取平均。其 /body/estimate 输出位置与航向。控制器只订阅该估计和 /clock。独立评价器读取 /ground_truth（nav_msgs/Odometry）。全部试验关闭观测噪声、倾角固定偏差、粉尘和异常注入。

前5 s静止。每个有效新定位触发一次控制更新，ψd=atan2(X估计,2)，ω=clip(0.5·wrap(ψd−ψ估计),±π/60) rad/s，v=0.1 m/s。关闭组设ω=0。插件接收 /correction/command，在下一个仿真更新锁存，通过 /correction/applied 回报实际时间和速度。积分采用恒曲率平面运动学 dX/dt=−v sinψ、dY/dt=v cosψ、dψ/dt=ω，积分使用相邻Gazebo步的实际时差。超过0.3 s无新鲜指令则停车。无效或重复估计不产生控制更新。

## 验收与控制评价

正转向预检终点X={pre[0]['last'][0]:.6f} m，航向={pre[0]['last'][2]:.4f}°。非零静止预检终点X={pre[1]['last'][0]:.6f} m，航向={pre[1]['last'][2]:.4f}°。C0开启时最大实际转向指令为{rows[1]['peak_deg_s']:.3g}°/s。关闭组用X=X₀−s sinψ₀、Y=85+s cosψ₀、ψ=ψ₀逐点验收，米及度的数值一致性容差均设为1e−8。直线恒速积分和按弧长线性插值对该解析轨迹精确到舍入误差量级。C3/C4关闭组在5 m处的X分别为{rows[6]['x5_mm']:.4f}与{rows[8]['x5_mm']:.4f} mm。各组最大残差和镜像差异分别见逐次统计和镜像响应表。

距离从插件首条生效的前进指令起算，由50 Hz真值平面相邻位移累计。采集越过10 m以便插值，评价截取精确的0～10 m。以1 mm等距网格线性插值计算RMSE和收敛，收敛距离的报告分辨率为1 mm。5 m为检查点。横向绝对值≤20 mm且航向绝对值≤0.5°，连续保持至少1 m，计为收敛。末段取9～10 m内各自最大绝对值。全程RMSE为等距网格上误差平方均值的平方根。越线超调以越过初始一侧后到达另一侧的最大距离计；初始居中者留空。限幅占比以运动区间内实际采用的指令条数为分母。

程序验收发现的未通过项：{failed or '无'}。定位逐帧表按完全相同采样时间比较估计和真值。质量表中invalid覆盖整个日志，包括初始化，invalid_motion和missing_input限定在正式运动的10 m。末段最大偏差、超调和未收敛状态均以Gazebo真值判定。本实验反映平面运动学、水平直巷和无噪声同步定位下的闭环表现。

## 数据与复现

各次runs/C编号_模式下包含独立世界、启动文件、原始消息、终端日志、manifest、指令核对和定位逐帧残差。根目录另有程序验收、镜像响应、逐次统计和质量CSV。图表目录包含C5实测轨迹、航向、转向指令与7对工况的共尺度比较。

在WSL的复现材料目录执行以下命令，指定新目录以保留已有记录。安装脚本先备份涉及的两个源文件，再构建实际包。评价脚本要求指定目录含runs和prechecks两级目录。

~~~bash
ws="$HOME/cave_eval_ws"
out="$PWD/reproduction-$(date +%Y%m%d_%H%M%S)"
bash install.sh "$ws"
bash trial.sh "$ws" "$out/single/C5_on" 5 on
bash trial.sh "$ws" "$out/prechecks/sign" 0 sign
bash trial.sh "$ws" "$out/prechecks/static" 5 static
bash batch.sh "$ws" "$out/runs"
python3 export.py "$out"
~~~
"""
    # 补充重点工况的证据、镜像误差、实现变动及实际采集边界。
    additional=f"""
## C5向外偏航与C6向内偏航

C5开启时的最大向外增量为{rows[11]['growth_mm']:.3f} mm，随后回线；C6的最大向外增量为{rows[13]['growth_mm']:.3f} mm。C1、C2、C5、C6开启时的最大越线超调为{max(rows[i]['overshoot_mm'] for i in (3,5,11,13)):.3f} mm。C3、C4从中线上起步，开启时最大横移分别为{rows[7]['max_x_mm']:.3f}、{rows[9]['max_x_mm']:.3f} mm，初始居中工况单列横移量。C6关闭时机头保持朝左，越过中线后到达另一侧{rows[12]['overshoot_mm']:.3f} mm。已收敛运行中确认后又越界的次数为{sum(r['next_exit_m'] is not None for r in rows)}。

C1/C2开启时镜像横向最大差{mirror[1]['max_mirror_x_mm']:.5f} mm，航向最大差{mirror[1]['max_mirror_yaw_deg']:.6f}°；C3/C4相应为{mirror[3]['max_mirror_x_mm']:.5f} mm、{mirror[3]['max_mirror_yaw_deg']:.6f}°。各次仿真独立接收ROS指令，实际生效时刻可在不同仿真步。所有14次运行在正式运动窗内共缺失{sum(q['missing_input'] for q in quality)}条有效传感器输入、{sum(q['missing_estimate'] for q in quality)}条有效定位。整个日志包含{sum(q['invalid'] for q in quality)}条无效定位，控制器均按有效标记筛选。有效定位与同戳真值的最大横向残差为{max(q['max_dx_mm'] for q in quality):.3g} mm，最大航向残差为{max(q['max_dyaw_deg'] for q in quality):.3g}°。这些残差用于检验无噪声几何一致性。

## 标定、变更与归档

按桌面场景文档核对设备与初始参考点。实际运行配置为测站世界光心(−1.9,60,2.1) m、测站航向0.35 rad，两个GRZ122机身系偏移为(0,−2.8,2.3)和(0,−1.6,2.8) m，倾角仪偏移(0,−2.2,2.12) m。1.2 m纵向基线及0.5 m高差随刚体转动。运动插件的Gazebo积分步长为0.002 s，各次控制请求与实际生效间隔见指令核对。采集超出10 m的余量、采集点数与插值终点时间见逐次统计。输出距离网格的终点与规定10 m距离差为0 m，原始采集弧长超过终点的部分不计入性能评价。

修改 src/coal_heading/src/heading_experiment.cpp 增加closed_loop分支；修改 src/coal_heading/CMakeLists.txt 链接ROS指令接口。未启用closed_loop时运行原轨迹分支。控制器、独立采集、批量运行、评价、制图和工作簿脚本存于 experiments/route_correction5 并在复现材料中留存副本。备份子目录按时间排列，首次构建遇到旧快照同名包，随后将colcon构建范围限定为实际包目录。原文件、构建日志和差异文件均保留。指令时间使用源定位的整数纳秒，决策另存发令节点当时所见仿真时间，回执时间为插件采用的时刻。

工作簿导出命令为 `node workbook.mjs 结果目录`，需已安装的 @oai/artifact-tool。图表与统计使用Python、NumPy及Matplotlib。原始记录与代码.sha256供复核归档完整性。
"""
    (root/"实验报告.md").write_text(report+additional,encoding="utf8")
    print("\n".join(table), "程序验收", failed, flush=True)


if __name__ == "__main__":
    # 从用户给定的结果根目录重建统计。
    parser=argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    export(parser.parse_args().root)
