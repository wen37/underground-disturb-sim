"""汇总实际运行并导出代码快照与原始记录。"""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import shutil
import sys
from audit import audit


def main():
    """审核并导出结果；输入工作空间和输出路径；返回无。"""
    ws, dest = [Path(p).resolve() for p in sys.argv[1:3]]
    root = ws/'experiments/async_experiment3'
    summaries, rows = [], []
    for name in ['A0', 'A1', 'A1_repeat']:
        with contextlib.redirect_stdout(io.StringIO()):
            report, detail = audit(root/'runs'/name)
        assert report['passed'], report
        summaries.append(report)
        rows += detail
    # 重复性按采样身份与角距逐条比较，容差与最大差均记录。
    one = [r for r in rows if r['run_id'] == 'A1']
    two = [r for r in rows if r['run_id'] == 'A1_repeat']
    same = all((a['stamp_ns'], a['target_index']) == (b['stamp_ns'], b['target_index']) for a, b in zip(one, two))
    differences = {f: max(abs(a[f]-b[f]) for a, b in zip(one, two)) for f in ['range_m', 'azimuth_rad', 'elevation_rad']}
    repeat = {'identity_equal': same, 'max_differences': differences, 'range_tolerance_m': 1e-12,
              'angle_tolerance_rad': 1e-12, 'passed': same and all(d <= 1e-12 for d in differences.values())}
    assert repeat['passed']
    (root/'analysis.json').write_text(json.dumps({'summary': summaries, 'observations': rows, 'repeat': repeat}, ensure_ascii=False, indent=2))
    stage = Path(__file__).resolve().parent
    shutil.copytree(stage, root/'reproduce', dirs_exist_ok=True, ignore=shutil.ignore_patterns('node_modules', '__pycache__'))
    source = ws/'src/coal_heading'
    for name in ['CMakeLists.txt', 'src/heading_experiment.cpp', 'src/total_station_sensor.cpp', 'scripts/alternating_observer.py',
                 'scripts/inclinometer.py', 'scripts/dust_observer.py', 'scripts/body_position_solver.py',
                 'launch/heading.launch.py', 'worlds/heading_200m.sdf', 'config/heading_reference.json', 'config/inclinometer.yaml']:
        target = root/'snapshot'/name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source/name, target)
    manifest = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in root.rglob('*') if p.is_file() and (p.name == 'raw.jsonl.gz' or 'snapshot' in p.parts)}
    (root/'sha256.json').write_text(json.dumps(manifest, indent=2))
    shutil.copytree(root, dest, dirs_exist_ok=True)
    print(json.dumps({'summary': summaries, 'repeat': repeat}, ensure_ascii=False))


if __name__ == '__main__':
    main()
