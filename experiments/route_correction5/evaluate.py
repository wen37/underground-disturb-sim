"""按Gazebo参考点轨迹独立评价闭环控制。"""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import json
import math
from pathlib import Path

import numpy as np


def load(path):
    """输入一次运行目录，返回按话题分组的原始时间和消息。"""
    topics = defaultdict(list)
    with gzip.open(path / "raw.jsonl.gz", "rt", encoding="utf8") as raw:
        for line in raw:
            row = json.loads(line)
            topics[row["topic"]].append((row["stamp_ns"], row["message"]))
    return topics


def pose(msg):
    """输入世界系里程计，返回X、Y和路线相对航向角度。"""
    p = msg["pose"]["pose"]
    q = p["orientation"]
    yaw = math.atan2(2 * (q["w"] * q["z"] + q["x"] * q["y"]), 1 - 2 * (q["y"] ** 2 + q["z"] ** 2))
    return [p["position"]["x"], p["position"]["y"], math.degrees(yaw)]


def save_csv(path, rows):
    """输入目标路径及字典行，按首行列顺序写出CSV；无返回值。"""
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def twist(msg):
    """输入插件或控制消息，返回前进速度和转向角速度。"""
    return msg["twist"]["linear"]["x"], msg["twist"]["angular"]["z"]


def evaluate(path):
    """输入已完成运行目录，返回汇总、采样质量及用于绘图的实测轨迹。"""
    meta = json.loads((path / "manifest.json").read_text())
    assert meta["status"] == "captured"
    data = load(path)
    gt = data["/ground_truth"]
    estimate = data["/body/estimate"]
    issued = data["/correction/command"]
    applied = data["/correction/applied"]
    start = next(t for t, m in applied if twist(m)[0] > 0)
    stamps = np.array([t for t, m in gt])
    assert np.all(np.diff(stamps) > 0)
    positions = np.array([pose(m) for t, m in gt])
    # 在首次生效时刻插入静止位置，按实测相邻平面位置累计弧长。
    after = stamps > start
    initial = positions[np.searchsorted(stamps, start, side="right") - 1]
    traj = np.vstack([initial, positions[after]])
    times = np.r_[start, stamps[after]] * 1e-9
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(traj[:, :2], axis=0), axis=1))]
    if arc[-1] < 10:
        raise ValueError(f"{path.name} 有效进尺不足 {arc[-1]:.4f} m")
    # 统一每毫米一个空间样点；边界值按相邻真值线性插入。
    s = np.linspace(0, 10, 10001)
    x, y, yaw = [np.interp(s, arc, axis) for axis in traj.T]
    t = np.interp(s, arc, times)
    ok = (np.abs(x) <= .020) & (np.abs(yaw) <= .5)
    boundaries = np.flatnonzero(np.diff(np.r_[False, ok, False]))
    entry = next((i for i, j in boundaries.reshape(-1, 2) if j - 1 - i >= 1000), None)
    exit_idx = [] if entry is None else np.flatnonzero(~ok[entry + 1000:]) + entry + 1000
    x0, a0 = meta["initial"]
    # 仅按完全相同的采样时间评价定位误差，逐条保留原始估计及真值。
    truth = dict(zip(stamps, positions))
    residuals = []
    invalid = missing = 0
    for ns, m in estimate:
        if not m["valid"]:
            invalid += 1
            continue
        if ns not in truth:
            missing += 1
            continue
        gx, gy, ga = truth[ns]
        hx, hy = m["position"][:2]
        ha = math.degrees(m["yaw_rad"])
        residuals.append(dict(stamp_ns=ns, gt_x_m=gx, gt_y_m=gy, gt_yaw_deg=ga, estimate_x_m=hx,
                              estimate_y_m=hy, estimate_yaw_deg=ha, dx_mm=1000*(hx-gx),
                              dy_mm=1000*(hy-gy), dyaw_deg=math.remainder(ha-ga, 360)))
    save_csv(path / "定位逐帧.csv", residuals)
    # 按时间顺序一一核对实际采用值及其对应的因果请求。
    valid_app = [(ns, m) for ns, m in applied if m["header"]["frame_id"] != "timeout"]
    window = [(ns, m) for ns, m in valid_app if start <= ns <= round(t[-1] * 1e9)]
    omega = np.degrees([twist(m)[1] for ns, m in window])
    command_rows = []
    i = 0
    for ns, m in valid_app:
        while i < len(issued) and issued[i][0] < ns - 300000000:
            i += 1
        match = i < len(issued) and issued[i][0] <= ns and twist(m) == twist(issued[i][1])
        command_rows.append(dict(applied_ns=ns, matched_request_ns=issued[i][0] if match else None,
                                 v_m_s=twist(m)[0], omega_deg_s=math.degrees(twist(m)[1]), matched=int(match)))
        if match:
            i += 1
    save_csv(path / "指令核对.csv", command_rows)
    # 对照解析直线、收敛持续距离、末段误差和控制量。
    off = meta["mode"] == "off"
    counters = Counter(m.get("reason", "") for ns, m in data["/correction/decision"])
    ens = sorted(ns for ns, m in estimate if m["valid"])
    movement_ticks = set(range(((start+99999999)//100000000)*100000000, round(t[-1]*1e9)+1, 100000000))
    expected_topics = ["/total_station/observation", "/total_station/prism2/observation", "/inclinometer/observation"]
    missing_input = sum(len(movement_ticks - {ns for ns, m in data[key] if m["valid"]}) for key in expected_topics)
    row = dict(run=path.name, x0_m=x[0], yaw0_deg=yaw[0], x10_mm=x[-1]*1000, yaw10_deg=yaw[-1],
               converged=entry is not None, entry_m=None if entry is None else s[entry],
               confirm_m=None if entry is None else s[entry+1000], next_exit_m=None if not len(exit_idx) else s[exit_idx[0]],
               tail_x_mm=1000*np.max(np.abs(x[-1001:])), tail_yaw_deg=np.max(np.abs(yaw[-1001:])),
               max_x_mm=1000*np.max(np.abs(x)), growth_mm=1000*(np.max(np.abs(x))-abs(x[0])),
               overshoot_mm=None if x0 == 0 else 1000*max(0, np.max(-np.sign(x0)*x)),
               rms_x_mm=1000*np.sqrt(np.mean(x*x)), rms_yaw_deg=np.sqrt(np.mean(yaw*yaw)),
               peak_deg_s=np.max(abs(omega)), saturated=int(np.sum(abs(omega)>=3-1e-10)), commands=len(omega),
               sat_fraction=np.mean(abs(omega)>=3-1e-10), x5_mm=x[5000]*1000, yaw5_deg=yaw[5000],
               start_s=t[0], end_s=t[-1], captured_arc_m=arc[-1], captured_gt_n=len(stamps),
               analytic_x_m=np.max(abs(x-x0+s*math.sin(math.radians(a0)))) if off else None,
               analytic_y_m=np.max(abs(y-85-s*math.cos(math.radians(a0)))) if off else None,
               analytic_yaw_deg=np.max(abs(yaw-a0)) if off else None)
    quality = dict(run=path.name, matched=len(residuals), missing_truth=missing, invalid=invalid,
                   missing_estimate=len(movement_ticks - set(ens)), missing_input=missing_input,
                   invalid_motion=sum(not m["valid"] for ns,m in estimate if ns in movement_ticks),
                   duplicates=len(ens)-len(set(ens)), max_dt_ns=0, max_dx_mm=max(abs(r["dx_mm"]) for r in residuals),
                   max_dyaw_deg=max(abs(r["dyaw_deg"]) for r in residuals), rejected=sum(counters.values())-counters[""],
                   unmatched_applied=sum(1-r["matched"] for r in command_rows),
                   watchdog=len(applied)-len(valid_app), hz=(len(ens)-1)*1e9/(ens[-1]-ens[0]))
    desired = [(ns*1e-9, math.degrees(m["desired_rad"])) for ns,m in data["/correction/decision"] if "desired_rad" in m]
    graph = dict(s=s, x=x, y=y, yaw=yaw, t=t, desired=np.interp(t,*np.array(desired).T),
                 omega=omega, applied_t=np.array([ns for ns,m in window])*1e-9,
                 entry_t=None if entry is None else t[entry], confirm_t=None if entry is None else t[entry+1000])
    return row, quality, graph


if __name__ == "__main__":
    # 支持单工况独立核查。
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    print(evaluate(parser.parse_args().run)[:2])
