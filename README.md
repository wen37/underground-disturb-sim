# cave_eval_ws 工作空间

当前毕设：**基于回波强度的自适应激光测距校正方法研究与实现**。

本工作空间提供掘进全站仪、双棱镜、倾角观测、定位解算和误差评价底座。旧粉尘论文复现属于历史研究材料，不再作为新毕设必须完成的主线。现有粉尘偏差注入不等于回波强度自适应校正。

## 使用入口

- [当前场景与启动说明](src/coal_heading/README.md)
- [场景布置和重建](src/coal_heading/DUAL_PRISM_SCENE.md)
- [双棱镜接口](src/coal_heading/PRISM2_INTERFACE.md)
- [倾角仪](src/coal_heading/INCLINOMETER.md)
- [机身联合定位](src/coal_heading/BODY_POSITION.md)
- [粉尘模型及版本](lidar_dist/README.md)
- [能力、评价与历史实验索引](docs/CURRENT_STATUS.md)
- [本次文档核查记录](docs/DOCUMENT_AUDIT_20261126.md)

源码位于src/coal_heading，ROS包名仍为coal_face_sim；包版本0.0.0不代表研究模型版本。构建依赖以package.xml和CMakeLists.txt为准，使用ROS2 Humble、Gazebo Classic及Python节点。build/install/log为构建和运行产物，不直接修改其中的文档副本。

本次文档核查基于2026-11-26实际文件和轻量检查。未重新运行Gazebo实验，历史通过记录不代表当前版本已全面验收。
