"""验证缺测超时和时间回退的缓存行为。"""
import json
import sys
import time
from pathlib import Path
from ament_index_python.packages import get_package_prefix
from std_msgs.msg import String

# 使用安装后的节点检查异步配对边界。
sys.path.insert(0,str(Path(get_package_prefix('coal_face_sim'))/'lib/coal_face_sim'))
import body_position_solver as module
module.rclpy.init()
node = module.BodyPositionSolver()
rows = []
node.publish = rows.append
node.receive(String(data=json.dumps({'stamp_ns':100,'valid':True})),0)
node.pending[100]['arrival'] = time.monotonic()-2
node.expire()
assert rows[-1]['valid'] is False and rows[-1]['position'] is None
node.receive(String(data=json.dumps({'stamp_ns':200,'valid':True})),0)
node.receive(String(data=json.dumps({'stamp_ns':50,'valid':True})),0)
assert list(node.pending)==[50]
node.destroy_node()
module.rclpy.shutdown()
print('Missing observation and time reset tests passed')
