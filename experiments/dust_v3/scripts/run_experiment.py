"""串行执行v3真实场景实验，保留失败尝试并支持断点续跑。"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time


def config(concentration, noise, seed, dynamic=False, duration=120):
    """生成可执行配置；输入浓度、噪声、种子、动态标记及秒数；返回字典。"""
    dust = dict(enabled=True, concentration_mode='fixed', concentration_mg_m3=concentration,
                policy=dict(allow_range_scaling=True, allow_device_transfer=True))
    if dynamic:
        dust.update(concentration_mode='sequence', segments=[dict(start_s=2+i*20, end_s=2+(i+1)*20,
                    concentration_mg_m3=c) for i, c in enumerate([0, 300, 800, 1500, 500, 0])])
        # 记录窗口之外继续零浓度，避免结束排空期间产生无关的缺值状态。
        dust['segments'].extend([dict(start_s=0, end_s=2, concentration_mg_m3=0),
                                 dict(start_s=122, end_s=1e9, concentration_mg_m3=0)])
    return dict(seed=seed, range=noise, angle=noise, tilt=noise, multiplier=1.0,
                start_s=2.0, duration_s=duration, dust=dust,
                trajectory='heading_200m default: hold 5 s, advance 5 m at 0.1 m/s, hold',
                psd='fixed upstream Rosin-Rammler mass fractions', model='dust_error_v3_adapter_1.0')


def main():
    """顺序运行工况并记录状态；输入CLI实验和筛选参数；无返回值。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage', choices=['probe', 'pilot', 'formal', 'single'], required=True)
    parser.add_argument('--experiment', choices=['B', 'D'], default='B')
    parser.add_argument('--concentration', type=float, default=500)
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--noise', action='store_true')
    parser.add_argument('--duration', type=float, default=120)
    parser.add_argument('--dynamic-repeats', type=int, default=10)
    parser.add_argument('--retry-run', help='显式重试一个已有工况，原尝试保留')
    parser.add_argument('--only-experiment', choices=['B', 'D'], help='正式批次只执行指定实验，默认执行B和D')
    args = parser.parse_args()
    if args.seed < 0 or args.duration <= 0 or args.dynamic_repeats < 1:
        parser.error('种子须非负、时长须为正、动态重复次数须至少1')
    root = Path(__file__).resolve().parent
    for name in ['reports', 'results', 'configs', 'logs', 'figures', 'scripts']:
        (args.output / name).mkdir(parents=True, exist_ok=True)
    if args.stage != 'probe':
        assert json.loads((args.output / 'results/experiment_a/gate.json').read_text())['passed'], 'A未通过'
    if args.stage == 'formal':
        assert json.loads((args.output / 'reports/pilot_gate.json').read_text())['passed'], '试运行未通过'
    cases = []
    if args.stage == 'probe':
        cases.append(('a_probe', config(500, True, 0, duration=10)))
    elif args.stage == 'pilot':
        for noise, c in [(False, 0), (False, 500), (True, 0), (True, 500)]:
            cases.append((f'pilot_B_n{int(noise)}_c{c}_s0', config(c, noise, 0)))
        cases.append(('pilot_D_n0_s0', config(0, False, 0, True)))
    elif args.stage == 'single':
        cases.append((f'single_{args.experiment}_n{int(args.noise)}_c{args.concentration:g}_s{args.seed}',
                      config(args.concentration, args.noise, args.seed, args.experiment == 'D', args.duration)))
    else:
        for noise in [False, True]:
            for seed in (range(10) if noise else [0]):
                for c in [0, 100, 300, 500, 800, 1000, 1500]:
                    cases.append((f'B_n{int(noise)}_c{c}_s{seed}', config(c, noise, seed)))
        for noise in [False, True]:
            for seed in (range(args.dynamic_repeats) if noise else [0]):
                cases.append((f'D_n{int(noise)}_s{seed}', config(0, noise, seed, True)))
    config_dir = args.output / 'configs'
    config_dir.mkdir(exist_ok=True)
    if args.stage == 'formal' and args.only_experiment:
        cases = [(name, cfg) for name, cfg in cases if name.startswith(args.only_experiment+'_')]
    if args.retry_run and args.retry_run not in {name for name, cfg in cases}:
        parser.error('重试工况不在所选实验矩阵中')
    for index, (name, cfg) in enumerate(cases):
        if args.retry_run and name != args.retry_run:
            continue
        (config_dir / (name+'.json')).write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
        dest = args.output / 'results' / name
        if not args.retry_run and (dest / 'manifest.json').exists() and json.loads((dest / 'manifest.json').read_text()).get('status') == 'captured':
            print('SKIP captured', name, flush=True)
            continue
        if dest.exists():
            dest.rename(dest.with_name(name+'_failed_'+str(time.time_ns())))
        print(f'RUN {index+1}/{len(cases)} {name}', flush=True)
        command = [sys.executable, str(root / 'run_one.py'), '--out', str(dest), '--config', json.dumps(cfg)]
        result = subprocess.run(command)
        if result.returncode:
            raise RuntimeError('失败已保留，可重新执行断点续跑：'+name)
        # 每次保存所用模型和工具哈希，便于排除跨工况代码漂移。
        ws = root.parents[2]
        paths = list((ws / 'lidar_dist/lidar_v3').rglob('*.py')) + list((ws / 'lidar_dist/lidar_v3/upstream').glob('*.csv'))
        paths += list(root.glob('*.py'))
        (dest / 'sha256.json').write_text(json.dumps({str(p.relative_to(ws)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}, indent=2))
    print('STAGE CAPTURED', args.stage, flush=True)


if __name__ == '__main__':
    main()
