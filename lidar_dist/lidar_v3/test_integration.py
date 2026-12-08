import csv
import json
import sys
from pathlib import Path

# 核对交接样例和观测边界，不启动仿真。
root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))
from dust_model import DustAdapter, load_config
cfg = load_config(root / 'fixed.json')
raw = dict(stamp_ns=1000000000, frame_id='station', target_id='prism_optical_center', units='m,rad', valid=True, noise=True, reason='', hit='', range_m=8.15, ideal_range_m=8.149, azimuth_rad=0.1, elevation_rad=0.2)
for row in csv.DictReader((root / 'upstream/concentration_scenario_errors.csv').open(encoding='utf-8-sig')):
    cfg['concentration_mg_m3'] = float(row['total_concentration_mg_m3'])
    obs, diag = DustAdapter(cfg).measure(raw)
    expected = float(row['predicted_distance_bias_mm_at_8.149m']) / 1000
    assert abs(diag['bias_m'] - expected) < 1e-12
    assert abs(obs['range_m'] - (raw['range_m'] + expected)) < 1e-12
    assert 'ideal_range_m' not in obs
    json.dumps(obs, allow_nan=False)
for value, reason in [(-1, 'DUST_INPUT_INVALID'), (float('nan'), 'DUST_INPUT_INVALID'), (10000, 'DUST_OUT_OF_DOMAIN')]:
    cfg['concentration_mg_m3'] = value
    obs, diag = DustAdapter(cfg).measure(raw)
    assert not obs['valid'] and obs['reason'] == reason and obs['range_m'] is None
cfg['enabled'] = False
obs, _ = DustAdapter(cfg).measure(raw)
assert obs['range_m'] == raw['range_m']
cfg.update(enabled=True, concentration_mg_m3=500)
obs, _ = DustAdapter(cfg).measure(dict(raw, valid=False, reason='OCCLUDED', range_m=None))
assert obs['reason'] == 'OCCLUDED' and obs['range_m'] is None
print('PASS: 9 reference cases, invalid inputs, disabled baseline, occlusion, no truth leakage')
