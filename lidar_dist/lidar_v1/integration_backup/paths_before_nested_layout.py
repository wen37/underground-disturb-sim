"""根据唯一工作区布局解析路径，无需个人主目录或软链接。"""
from pathlib import Path
# 源码与共享输入均从当前文件位置解析。
ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parents[1]
NATIVE_SOURCE = ROOT / 'support/coal_face_sim'
VALIDATOR_TOOLS = ROOT / 'support/scene_tools'
FIXED = WORKSPACE / 'lidar_fixed_distance_test'
MODELS = NATIVE_SOURCE / 'scenarios/coal_face_v1/models'
# 构建产物与验收输出分开存放，不纳入源码备份。
NATIVE_BUILD = WORKSPACE / 'build/heading_native'
NATIVE_INSTALL = WORKSPACE / 'install/heading_native'
NATIVE_LOG = WORKSPACE / 'log/heading_native'

# 默认采用版本化距离扰动；可显式选择旧版或未来版本。
import os
import re
DIST_VERSION = os.environ.get('LIDAR_DIST_VERSION', 'lidar_dist_v1')
if not re.fullmatch(r'lidar_dist(?:_v[1-9][0-9]*)?', DIST_VERSION):
    raise ValueError('扰动版本必须为lidar_dist或lidar_dist_v数字')
DIST = WORKSPACE / DIST_VERSION
if not (DIST / 'dust_model.py').is_file():
    raise FileNotFoundError('扰动版本不存在: ' + str(DIST))
