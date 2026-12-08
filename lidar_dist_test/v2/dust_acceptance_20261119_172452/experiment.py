import csv
import hashlib
import importlib.util
import json
import math
import shutil
import statistics
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

# 所有路径从命令行工作区解析，成果隔离保存。
ws = Path(sys.argv[1]).resolve()
root = ws / "src/coal_heading"
prefix = ws / "install/coal_face_sim"
out = ws / "lidar_dist_test/v2" / ("dust_acceptance_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
out.mkdir()
(out / "failed_runs").mkdir()
shutil.copy2(__file__, out / "experiment.py")

def save(path, value):
    """保存JSON；输入路径与对象；返回无。"""
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))

def table(path, rows):
    """保存完整精度CSV；输入路径与行列表；返回无。"""
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def digest(path):
    """计算文件哈希；输入路径；返回SHA256。"""
    return hashlib.sha256(path.read_bytes()).hexdigest()

# 从源码场景构建固定标定距离工况，不修改日常场景。
tree = ET.parse(root / "worlds/heading_overview.sdf")
world = tree.getroot().find("world")
machine = world.find("model[@name='ebz200h']")
sensor = machine.find("plugin[@name='total_station_sensor']")
station = list(map(float, sensor.findtext("station").split()))
offset = list(map(float, machine.findtext("link[@name='prism_optical_center']/pose").split()))[:3]
body = list(map(float, machine.findtext("pose").split()))
assert body[3:] == [0, 0, 0] and machine.findtext("static") == "true"
body[1] = station[1] + math.sqrt(8.149**2 - (body[0]+offset[0]-station[0])**2 - (body[2]+offset[2]-station[2])**2) - offset[1]
machine.find("pose").text = " ".join(map(repr, body))
machine.remove(machine.find("plugin[@name='heading_motion']"))
world.remove(world.find("model[@name='occlusion_panel']"))
for key in ["acceptance", "noise_enabled"]:
    for child in list(sensor.findall(key)):
        sensor.remove(child)
    ET.SubElement(sensor, key).text = "false"
tree.write(out / "static_world.sdf")
sys.path.insert(0, str(root / "scripts"))
from reference_static import geometry
geo = geometry(root, tree)
save(out / "geometry_audit.json", geo)
assert geo["passed"]
module = prefix / "share/coal_face_sim/dust/lidar_v2/upstream/dust_bias.py"
spec = importlib.util.spec_from_file_location("independent_model", module)
model_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model_module)
model = model_module.DustBiasModel(str(module.with_name("calib_params_v2.json")))
cfg = json.loads((root / "config/dust/fixed.json").read_text())
cfg["policy"]["allow_range_scaling"] = False
candidates = []
for c in [0, 20, 100, 300]:
    result = model.evaluate(c, r_true=8.149, phi=cfg["phi"])
    candidates.append({"concentration": c, "bias_m": float(result["bias_m"]), "status": result["status"], "tau": float(result["tau_single"])})
    assert math.isfinite(float(result["bias_m"])) and result["status"] == "ok"
    assert all(c*p <= b["c_max"] for p,b in zip(cfg["phi"], model.bins))
save(out / "preflight.json", {"candidates": candidates, "window_ns": [5000000000,35000000000], "station": station, "phi": cfg["phi"], "psd_source": cfg["psd_source"]})
files = [module, module.with_name("calib_params_v2.json"), module.parent.parent/"dust_model.py", prefix/"lib/libtotal_station_sensor.so", root/"src/total_station_sensor.cpp", root/"scripts/dust_run.py"]
save(out / "provenance.json", {str(p): digest(p) for p in files})
for p in files:
    shutil.copy2(p, out / p.name)
print(str(out), flush=True)
all_rows, summaries, checks = [], [], {}
for name, concentration in zip("ABCDEF", [0,0,20,100,300,100]):
    # 每组独立进程和原始记录，固定窗口不随有效性移动。
    config = dict(cfg, enabled=name!="A", concentration_mg_m3=concentration)
    config_path = out / (name+".json")
    save(config_path, config)
    folder = out/name
    command = [sys.executable, str(root/"scripts/dust_run.py"), "--output", str(folder), "--config", str(config_path), "--world", str(out/"static_world.sdf"), "--no-noise", "--duration", "36"]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    (out/(name+"_collector.log")).write_text(result.stdout)
    assert result.returncode == 0, result.stdout
    streams = {}
    duplicates = []
    for line in (folder/"stream.jsonl").read_text().splitlines():
        record = json.loads(line)
        key = (record["kind"],record["stamp_ns"])
        if key in streams:
            duplicates.append(key)
        streams[key] = record
    loaded = ET.parse(folder/"world.sdf").find(".//plugin[@name='total_station_sensor']")
    s = list(map(float, loaded.findtext("station").split()))
    assert all(v.text=="false" for v in loaded.findall("noise_enabled"))
    sha = digest(folder/"dust_config.json")
    rows, failures = [], []
    for ns in range(5000000000,35000000000,100000000):
        try:
            raw, obs, truth, diag = [streams[(k,ns)] for k in ["raw","observation","truth","diagnostic"]]
            p = truth["position"]
            r = math.dist(p,s)
            expected = float(model.evaluate(concentration,r_true=r,phi=config["phi"])["bias_m"]) if config["enabled"] else 0.
            delta = obs["range_m"]-raw["range_m"]
            assert raw["valid"] and obs["valid"] and diag["valid"] and diag["observation_valid"]
            assert not raw["noise"] and not obs["noise"]
            assert truth["frame_id"]=="world" and raw["units"]=="m,rad"
            assert abs(raw["range_m"]-r)<=1e-6 and abs(delta-expected)<=1e-6 and abs(diag["bias_m"]-expected)<=1e-6
            assert all(abs(obs[k]-raw[k])<=1e-12 for k in ["azimuth_rad","elevation_rad"])
            assert diag["enabled"]==config["enabled"] and diag["config_sha256"]==sha and diag["phi"]==config["phi"]
            assert diag["config_source"]=="dust_config.json"
            assert diag["concentration_mg_m3"]==(concentration if config["enabled"] else None)
            row = dict(scheme=name,run_id=out.name+"_"+name,stamp_ns=ns,dust_enabled=config["enabled"],concentration_mg_m3=concentration)
            row.update({f"P_{a}_m":v for a,v in zip("xyz",p)})
            row.update({f"S_{a}_m":v for a,v in zip("xyz",s)})
            row.update(R_truth_m=r,R0_m=raw["range_m"],R1_m=obs["range_m"],R0_minus_truth_mm=(raw["range_m"]-r)*1000,R1_minus_R0_mm=delta*1000,R1_minus_truth_mm=(obs["range_m"]-r)*1000,bias_expected_mm=expected*1000,bias_diagnostic_mm=diag["bias_m"]*1000,bias_residual_mm=(delta-expected)*1000,config_sha256=sha)
            assert all(math.isfinite(v) for v in row.values() if isinstance(v,(float,int)))
            rows.append(row)
        except Exception as error:
            failures.append({"stamp_ns":ns,"error":repr(error)})
    assert not [k for k in duplicates if k[0] in ["raw", "observation", "truth", "diagnostic"] and 5000000000 <= k[1] < 35000000000]
    check = dict(passed=not failures and len(rows)==300,expected_frames=300,complete_valid_frames=len(rows),failures=failures,window="[5,35) simulation seconds",all_valid=not failures,config_sha256=sha,run_id=out.name+"_"+name,disabled_concentration_note="Disabled adapter reports null concentration; zero verified from hashed loaded configuration." if name=="A" else "")
    save(folder/"checks.json",check)
    checks[name]=check
    if not check["passed"]:
        shutil.move(str(folder),str(out/"failed_runs"/name))
        save(out/"acceptance.json",checks)
        raise RuntimeError("Failed "+name)
    assert all([row[f"P_{a}_m"] for a in "xyz"]==[rows[0][f"P_{a}_m"] for a in "xyz"] for row in rows)
    table(folder/"frames.csv",rows)
    all_rows.extend(rows)
    summaries.append(dict(scheme=name,complete_valid_frames=len(rows),baseline_max_abs_mm=max(abs(r["R0_minus_truth_mm"]) for r in rows),injection_mean_mm=statistics.mean(r["R1_minus_R0_mm"] for r in rows),injection_population_std_mm=statistics.pstdev(r["R1_minus_R0_mm"] for r in rows),bias_max_abs_residual_mm=max(abs(r["bias_residual_mm"]) for r in rows),passed=True))
    print(name, summaries[-1], flush=True)
# 汇总及重复性严格比较。
assert [r["R1_m"] for r in all_rows if r["scheme"]=="D"] == [r["R1_m"] for r in all_rows if r["scheme"]=="F"]
table(out/"all_frames.csv",all_rows)
table(out/"representative_frames.csv",[all_rows[i*300] for i in range(6)])
table(out/"summary.csv",summaries)
save(out/"acceptance.json",dict(passed=True,schemes=checks,repeatability_D_F=True,total_frames=len(all_rows),distance_tolerance_m=1e-6,angle_tolerance_rad=1e-12))
(out/"README.md").write_text("# 粉尘注入验收\n\n本次实际运行六组，每组固定 [5,35) 仿真秒，10 Hz，300 帧。原始消息见各组 stream.jsonl。坐标为 world 米，角度为 station 弧度；测站外参直接来自实际 world.sdf，传感器源码直接将其作为世界坐标。标准差使用总体标准差。独立参考直接调用安装的 DustBiasModel.evaluate，未调用适配器。粒径分布为 upstream/demo.py 的 phi_fine 示例，非实测；未验证物理真实性或设备波长迁移。关闭粉尘时诊断浓度为 null，A 组零浓度由实际配置及哈希验证。所有有效性保留在原始记录，checks.json 逐组验收。\n")

