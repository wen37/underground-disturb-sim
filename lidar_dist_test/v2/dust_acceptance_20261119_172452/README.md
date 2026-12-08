# 粉尘注入验收

本次实际运行六组，每组固定 [5,35) 仿真秒，10 Hz，300 帧。原始消息见各组 stream.jsonl。坐标为 world 米，角度为 station 弧度；测站外参直接来自实际 world.sdf，传感器源码直接将其作为世界坐标。标准差使用总体标准差。独立参考直接调用安装的 DustBiasModel.evaluate，未调用适配器。粒径分布为 upstream/demo.py 的 phi_fine 示例，非实测；未验证物理真实性或设备波长迁移。关闭粉尘时诊断浓度为 null，A 组零浓度由实际配置及哈希验证。所有有效性保留在原始记录，checks.json 逐组验收。
