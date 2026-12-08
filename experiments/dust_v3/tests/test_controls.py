"""验证随机种子、浓度边界及源模型与安装模型一致性。"""
import hashlib
import json
from pathlib import Path
import sys
from ament_index_python.packages import get_package_share_directory


def main():
    """运行确定性与保护测试；输入可选结果JSON路径；无返回值。"""
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    ws = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(ws / 'src/coal_heading/scripts'))
    sys.path.insert(0, str(ws / 'lidar_dist/lidar_v3'))
    from gaussian_observer import inject
    from dust_model import concentration_at
    checks = {}
    raw = dict(stamp_ns=2_000_000_000, valid=True, range_m=25.0, azimuth_rad=.1, elevation_rad=.2)
    cfg = dict(seed=0, range=True, angle=True, tilt=True, multiplier=1.0)
    first, _ = inject(raw, 0, cfg)
    repeat, _ = inject(raw, 0, cfg)
    other, _ = inject(raw, 0, dict(cfg, seed=1))
    disabled, _ = inject(raw, 0, dict(cfg, range=False, angle=False, tilt=False))
    checks['same_seed_same_input'] = first == repeat
    checks['different_seed_changes_measurement'] = first != other
    checks['noise_disabled_identity'] = all(disabled[k] == raw[k] for k in ['range_m', 'azimuth_rad', 'elevation_rad'])
    sequence = dict(concentration_mode='sequence', segments=[dict(start_s=2, end_s=22, concentration_mg_m3=0),
                                                           dict(start_s=22, end_s=42, concentration_mg_m3=300)])
    checks['left_closed_right_open'] = (concentration_at(sequence, 21_900_000_000) == (0, '')
                                        and concentration_at(sequence, 22_000_000_000) == (300, '')
                                        and concentration_at(sequence, 42_000_000_000)[1] == 'DUST_INPUT_MISSING')
    checks['simulation_time_rollback'] = concentration_at(sequence, 2_000_000_000) == (0, '')
    root = ws / 'lidar_dist/lidar_v3'
    original = json.loads((root / 'upstream_sha256.json').read_text())
    checks['original_handoff_bytes_unchanged'] = all(hashlib.sha256((root / 'upstream' / name).read_bytes()).hexdigest() == digest
                                                   for name, digest in original.items())
    installed = Path(get_package_share_directory('coal_face_sim')) / 'dust/lidar_v3'
    checks['installed_runtime_matches_source'] = all((root / name).read_bytes() == (installed / name).read_bytes()
                                                    for name in ['dust_model.py', 'model_config.json', 'fixed.json'])
    checks['installed_calibration_matches_source'] = all((root / 'upstream' / name).read_bytes() == (installed / 'upstream' / name).read_bytes()
                                                        for name in original)
    args.output.write_text(json.dumps(dict(passed=all(checks.values()), checks=checks), ensure_ascii=False, indent=2))
    print(json.dumps(checks, ensure_ascii=False))
    assert all(checks.values())


if __name__ == '__main__':
    main()
