"""全站仪角距观测模型；仿真真值与定位解算接口明确隔离。"""
import math
import numpy as np


def rotation(yaw):
    """构造平面旋转；入参为弧度；返回三维旋转矩阵。"""
    c, s = math.cos(yaw), math.sin(yaw)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def generate_observation(prism_truth, stamp, cfg, rng):
    """生成观测；入参为棱镜真值、秒、配置和随机源；返回不含真值的角距字典。"""
    # 角度定义为从测站局部X轴逆时针的水平角和相对水平面的仰角。
    local = rotation(cfg['station_yaw_rad']).T @ (
        np.asarray(prism_truth) - np.asarray(cfg['station_xyz_m']))
    distance = float(np.linalg.norm(local))
    invalid = any(a <= stamp < b for a, b in cfg['outage_s'])
    lo, hi = cfg['range_limits_m']
    reason = 'EXPLICIT_OUTAGE' if invalid else ('RANGE_LIMIT' if not lo <= distance <= hi else '')
    record = {'sample_s': stamp, 'receive_s': stamp + cfg['latency_s'],
              'valid': not bool(reason), 'reason': reason,
              'range_m': None, 'azimuth_rad': None, 'elevation_rad': None}
    if reason:
        return record
    sigma = cfg['range_sigma_m'] + cfg['range_ppm'] * 1e-6 * distance
    angle_sigma = math.radians(cfg['angle_sigma_arcsec'] / 3600)
    record.update(range_m=distance + rng.normal(0, sigma),
                  azimuth_rad=math.atan2(local[1], local[0]) + rng.normal(0, angle_sigma),
                  elevation_rad=math.atan2(local[2], math.hypot(local[0], local[1]))
                  + rng.normal(0, angle_sigma))
    return record


def solve_observation(observation, calibration):
    """解算坐标；只接收角距观测及标定参数；返回棱镜和车体估计，无效时返回None。"""
    if not observation['valid']:
        return None
    d, a, e = (observation[key] for key in ['range_m', 'azimuth_rad', 'elevation_rad'])
    local = np.array([d * math.cos(e) * math.cos(a),
                      d * math.cos(e) * math.sin(a), d * math.sin(e)])
    prism = rotation(calibration['yaw_rad']) @ local + calibration['xyz_m']
    body = prism - rotation(calibration['body_yaw_rad']) @ calibration['prism_offset_m']
    return {'prism': prism, 'body': body}


def calibration_from_config(cfg):
    """提取解算器标定；输入实验配置；返回不含仿真真值的标定字典。"""
    return {'xyz_m': np.asarray(cfg['station_xyz_m']) + cfg['station_est_error_xyz_m'],
            'yaw_rad': cfg['station_yaw_rad'] + cfg['station_est_yaw_error_rad'],
            'body_yaw_rad': cfg['known_body_yaw_rad'],
            'prism_offset_m': np.asarray(cfg['prism_offset_m'])}


def cross_track(xy, cfg):
    """计算带符号横向偏距；输入位置和路线；返回米，朝路线右侧为正。"""
    direction = np.asarray(cfg['route_direction_xy'], dtype=float)
    direction /= np.linalg.norm(direction)
    delta = np.asarray(xy) - cfg['route_point_xy_m']
    return float(direction[1] * delta[0] - direction[0] * delta[1])
