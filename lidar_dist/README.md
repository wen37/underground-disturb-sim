> 当前全站仪启动安装lidar_v2，默认关闭粉尘。下文v0/v1运行命令属于旧工程，不能直接用于当前src/coal_heading。当前用法见[lidar_v2说明](lidar_v2/README.md)。旧模型与复现结果保留用于追溯，不是新毕设的必做任务。

# LiDAR版本目录

- lidar_v0/：原lidar_dist内容，消光与阈值丢点研究模型。
- lidar_v1/：原lidar_dist_v1内容，师弟相位偏差的距离专用适配，属于历史LiDAR入口的默认版本。

扰动入口为各版本dust_model.py中的measure()。v1的upstream目录保留师弟交接原文。
以后迭代建立lidar_v2等目录，不覆盖已有版本；新公式需要对应的独立验收规则。

Ubuntu运行：
```bash
source /opt/ros/humble/setup.bash
cd ~/cave_eval_ws/src/coal_heading_scene
LIDAR_DIST_VERSION=lidar_v1 python3 runtime/run_experiment.py --mode motion --concentration 20 --gui --output-root /mnt/c/Users/ll/Desktop/lidar_v1_motion
```
回退旧模型将版本值改为lidar_v0。未设置变量默认lidar_v1。
旧变量值lidar_dist、lidar_dist_v1分别兼容映射到lidar_v0、lidar_v1，无软链接。
历史实验中的原路径保留用于追溯，不表示当前目录。


## 当前全站仪接入说明（2026-11-19）

lidar_v2用于当前src/coal_heading的全站仪棱镜测距，默认关闭粉尘；旧v0/v1及上述旧工程命令保留作历史说明。当前入口和配置见 [lidar_v2/README.md](lidar_v2/README.md)，旧LIDAR_DIST_VERSION变量不控制当前入口。
