"""同源激光扫描的双模型离线回放；不修改场景和原始模型。"""
import argparse
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
from random import Random
import sys
import numpy as np

ROOT = Path(__file__).resolve().parent


def load_module(name, path):
    """功能：载入隔离模型；入参为模块名和路径；返回模块。"""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def digest(path):
    """功能：计算文件摘要；入参为路径；返回SHA256字符串。"""
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def peer_adapter(model, ranges, concentration):
    """功能：适配师弟核心库；入参为模型、距离数组和浓度；返回统一结果字典。"""
    # 原始无效值单独保留，禁止计入粉尘新增丢点。
    if not np.isfinite(concentration) or not 0 <= concentration <= model.cap:
        raise ValueError('浓度必须有限且处于交接模型允许范围')
    eligible = np.isfinite(ranges) & (ranges > 0)
    output = ranges.copy()
    dropped = np.zeros(ranges.shape, dtype=bool)
    result = model.inject_scan(ranges[eligible], concentration)
    output[eligible] = result['ranges']
    dropped[eligible] = result['drop_mask']
    return dict(observed_range_m=output, raw_valid=eligible, dust_drop=dropped)


def own_adapter(module, config, ranges, concentration):
    """功能：逐束调用当前原版函数；入参为模块、配置、距离和浓度；返回统一结果字典。"""
    eligible = np.isfinite(ranges) & (ranges > 0)
    output = ranges.copy()
    dropped = np.zeros(ranges.shape, dtype=bool)
    rng = Random(42)
    for index in np.flatnonzero(eligible):
        result = module.measure(raw_range_m=float(ranges[index]),
            concentration_mg_m3=float(concentration), enabled=True, rng=rng,
            mode='research', config=config)
        output[index] = result.observed_range_m if result.valid else np.nan
        dropped[index] = not result.valid
    return dict(observed_range_m=output, raw_valid=eligible, dust_drop=dropped)


def main():
    """功能：执行回放并保存指标和图片；入参为命令行；返回无。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    own = load_module('comparison_own', ROOT / 'vendor/current/dust_model.py')
    peer = load_module('comparison_peer', ROOT / 'vendor/peer/dust_error.py')
    config = own.load_config(ROOT / 'vendor/current/model_config.json')
    peer_path = ROOT / 'vendor/peer/dust_params.json'
    # 显式提供参数文件，绕过交接节点传入None的启动问题；不改动核心公式。
    make_peer = lambda seed: peer.DustErrorModel(params_path=str(peer_path), seed=seed)
    probe = peer_adapter(make_peer(42), np.array([5., np.inf, np.nan, -1.]), 0.)
    assert not probe['dust_drop'].any() and np.isposinf(probe['observed_range_m'][1])
    try:
        peer_adapter(make_peer(42), np.array([5.]), -1.)
        raise AssertionError('非法浓度没有拒绝')
    except ValueError:
        pass
    # 只读取原始扫描和索引；已保存研究输出仅用于复现核查。
    rows = []
    with args.input.open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream):
            rows.append((int(row['frame_id']), int(row['beam_index']), float(row['elapsed_s']),
                float(row['raw_range_m']), float(row['path_average_concentration_mg_m3']),
                row['observed_valid'].lower() == 'true'))
    data = np.asarray(rows, dtype=float)
    del rows
    frame, beam, elapsed, ranges, concentrations, saved_valid = data.T
    if not np.all(concentrations == concentrations[0]):
        raise ValueError('本回放入口要求原始数据为固定浓度，禁止静默替换逐束浓度')
    concentration = float(concentrations[0])
    eligible = np.isfinite(ranges) & (ranges > 0)
    count = int(eligible.sum())
    seeds = list(range(42, 52))
    current = own_adapter(own, config, ranges, concentration)
    assert np.array_equal(current['dust_drop'][eligible], ~saved_valid[eligible].astype(bool))
    peer_masks, rates = [], []
    sample = None
    # 每个种子完整回放相同输入，数组顺序等于原始帧和束顺序。
    for seed in seeds:
        result = peer_adapter(make_peer(seed), ranges, concentration)
        peer_masks.append(result['dust_drop'])
        rates.append(float(result['dust_drop'].sum() / count))
        if seed == seeds[0]:
            sample = result
    masks = np.asarray(peer_masks)
    expected = 1 - np.exp(-2 * make_peer(42).kappa * concentration * ranges[eligible])
    sd_rate = float(np.sqrt(np.sum(expected * (1 - expected))) / count)
    assert all(abs(rate - expected.mean()) <= 5 * sd_rate for rate in rates)
    own_rate = float(current['dust_drop'].sum() / count)
    # 按距离分组，观察整体比例是否掩盖局部差异。
    bins = [0, 2, 5, 6, 7, 10, 20, 30.000001]
    grouped = []
    for low, high in zip(bins[:-1], bins[1:]):
        select = eligible & (ranges >= low) & (ranges < high)
        if not select.any():
            continue
        grouped.append(dict(range_m=f'[{low},{min(high,30):g})', count=int(select.sum()),
            own_drop_rate=float(current['dust_drop'][select].mean()),
            peer_drop_rate_mean=float(masks[:, select].mean())))
    summary = dict(input=str(args.input.resolve()), input_sha256=digest(args.input),
        raw_rows=len(ranges), raw_valid=count, raw_invalid=int((~eligible).sum()),
        frames=len(np.unique(frame)), concentration_mg_m3=concentration, seeds=seeds,
        practical_margin_percentage_points=1.0, own_drops=int(current['dust_drop'].sum()),
        own_rate=own_rate, peer_rates=rates, peer_mean=float(np.mean(rates)),
        peer_seed_min=float(min(rates)), peer_seed_max=float(max(rates)),
        peer_analytical_expected_rate=float(expected.mean()),
        peer_single_run_mc_sd=sd_rate,
        difference_percentage_points=float((own_rate-np.mean(rates))*100),
        disagreement_seed42=float(np.mean(current['dust_drop'][eligible] != masks[0,eligible])),
        equivalent_on_this_replay=bool(abs(own_rate-np.mean(rates)) <= .01 and
            all(abs(g['own_drop_rate']-g['peer_drop_rate_mean']) <= .01 for g in grouped)),
        validation=dict(adapter_invalid_preserved=True, negative_concentration_rejected=True,
            current_matches_saved_mask=True, peer_frequency_within_5_mc_sd=True),
        range_groups=grouped, own_parameters=own.model_parameters(config),
        source_hashes={str(p.relative_to(ROOT)): digest(p) for p in (ROOT/'vendor').rglob('*') if p.is_file() and '__pycache__' not in str(p)},
        limitations=['单次场景回放，随机种子重复不等于独立现场实验',
            '丢点率不是物理准确率；无实测丢点真值不能评判谁更真实',
            '两套参数浓度口径未标定统一；相同数值仅作工程对比',
            '20 mg/m3低于师弟全局相位拟合范围；相位偏差不参与本次评分',
            '仅离线核心接入，未验证师弟ROS节点、QoS或实时性能'])
    (args.output/'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    # 保存逐帧统计与一个种子的逐束输出，其余种子保留丢点掩码。
    with (args.output/'frame_rates.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['frame_id','elapsed_s','raw_valid','own_drop_rate','peer_mean_drop_rate'])
        for fid in np.unique(frame):
            select = (frame == fid) & eligible
            writer.writerow([int(fid), elapsed[select][0], int(select.sum()),
                current['dust_drop'][select].mean(), masks[:,select].mean()])
    np.savez_compressed(args.output/'replay_outputs.npz', frame_id=frame.astype(int),
        beam_index=beam.astype(int), raw_range_m=ranges, raw_valid=eligible,
        own_range_m=current['observed_range_m'], own_drop=current['dust_drop'],
        peer_seed42_range_m=sample['observed_range_m'], peer_drop_masks=masks, seeds=seeds)
    # 绘制真实回放统计；随机范围只表示本模型抽样波动。
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), constrained_layout=True)
    axes[0].bar(['Current threshold', 'Peer stochastic'], [own_rate*100, np.mean(rates)*100], color=['#1479ac','#d98638'])
    axes[0].set_ylabel('Added drop rate (%)')
    x = np.arange(len(grouped))
    axes[1].bar(x-.2, [g['own_drop_rate']*100 for g in grouped], .4, label='Current')
    axes[1].bar(x+.2, [g['peer_drop_rate_mean']*100 for g in grouped], .4, label='Peer: 10 seeds')
    axes[1].set_xticks(x, [g['range_m'] for g in grouped], rotation=30)
    axes[1].set_xlabel('Raw distance bin (m)')
    axes[1].set_ylabel('Added drop rate (%)')
    axes[1].legend()
    fig.suptitle('Same-input offline replay: C=20 mg/m3; not physical validation')
    fig.savefig(args.output/'drop_rate_comparison.png', dpi=160)
    plt.close(fig)
    print(json.dumps({key: summary[key] for key in ['raw_valid','own_rate','peer_mean','peer_seed_min','peer_seed_max','difference_percentage_points','equivalent_on_this_replay','validation','range_groups']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
