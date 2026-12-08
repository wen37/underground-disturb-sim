#!/usr/bin/env python3
"""实验专用观测加噪层：独立通道、同刻可复现，不订阅位置真值。"""
import argparse
import json
import math
from pathlib import Path
import numpy as np
import rclpy
from rclpy.node import Node
from std_msgs.msg import String


def inject(obs, kind, cfg):
    """生成带噪观测及诊断；输入理想消息、来源编号和配置；返回二元组。"""
    result = dict(obs)
    fields = ['range_m', 'azimuth_rad', 'elevation_rad'] if kind < 2 else ['pitch_rad', 'roll_rad']
    channels = [kind*3+i for i in range(3)] if kind < 2 else [6, 7]
    diagnostic = {'stamp_ns': obs['stamp_ns'], 'kind': kind, 'seed': cfg['seed'], 'channels': []}
    enabled = [cfg['range'], cfg['angle'], cfg['angle']] if kind < 2 else [cfg['tilt']]*2
    if not obs['valid']:
        return result, diagnostic
    # 显式参数可覆盖参考值；默认值与本轮已记录的实验模型完全一致。
    sigmas = ([cfg.get('range_sigma_m', .001)+cfg.get('range_ppm', 1.5)*1e-6*obs['range_m'],
               math.radians(cfg.get('azimuth_sigma_arcsec', 2.0)/3600),
               math.radians(cfg.get('elevation_sigma_arcsec', 2.0)/3600)]
              if kind < 2 else [math.radians(cfg.get('pitch_sigma_deg', .02)), math.radians(cfg.get('roll_sigma_deg', .02))])
    if not all(math.isfinite(sigma) and sigma >= 0 for sigma in sigmas):
        raise ValueError('噪声标准差必须为非负有限数')
    for field, channel, active, base in zip(fields, channels, enabled, sigmas):
        # 以种子、通道和整数时间为独立随机流键，回放或回调先后不影响抽样。
        stamp = int(obs['stamp_ns'])
        rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence(
            [cfg['seed'], channel, stamp & 0xffffffff, stamp >> 32])))
        z = float(rng.standard_normal())
        sigma = base*cfg['multiplier'] if active else 0.0
        error = z*sigma
        result[field] = obs[field]+error
        diagnostic['channels'].append({'channel': channel, 'field': field, 'ideal': obs[field],
                                       'z': z, 'sigma': sigma, 'error': error, 'measured': result[field]})
    result['noise'] = any(enabled)
    if kind == 2:
        result['pitch_variance_rad2'] = diagnostic['channels'][0]['sigma']**2
        result['roll_variance_rad2'] = diagnostic['channels'][1]['sigma']**2
    return result, diagnostic


class GaussianObserver(Node):
    """将三路理想观测转换为实验观测，诊断与解算输入分离。"""

    def __init__(self, cfg):
        """建立三路输入输出；输入实验配置；返回节点。"""
        super().__init__('gaussian_observer')
        self.cfg = cfg
        self.publishers_out = []
        self.diagnostic = self.create_publisher(String, '/experiment/noise_diagnostic', 2000)
        for i, target in enumerate(['/total_station/raw_observation', '/total_station/prism2/raw_observation', '/inclinometer/observation']):
            self.publishers_out.append(self.create_publisher(String, target, 1000))
            self.create_subscription(String, '/experiment/ideal/p'+str(i), lambda m, k=i: self.receive(m, k), 1000)

    def receive(self, msg, kind):
        """发布一次噪声实现；输入原始消息与通道组；返回无。"""
        result, diagnostic = inject(json.loads(msg.data), kind, self.cfg)
        self.publishers_out[kind].publish(String(data=json.dumps(result, allow_nan=False)))
        self.diagnostic.publish(String(data=json.dumps(diagnostic, allow_nan=False)))


def main():
    """加载实验参数并运行节点；输入命令行配置文件；返回无。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', type=Path, required=True)
    args, ros = parser.parse_known_args()
    cfg = json.loads(args.config.read_text())
    assert cfg['seed'] >= 0 and math.isfinite(cfg['multiplier']) and cfg['multiplier'] > 0
    rclpy.init(args=ros)
    node = GaussianObserver(cfg)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
