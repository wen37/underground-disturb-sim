# 参数来源与待确认项

正式四项参数均保留null；用户确认前不生成正式煤尘结果。需要波长nm、颗粒密度kg/m³，以及同波长颗粒复折射率n与非负k及对应依据。

已查实际旧包lidar_dist/lidar_v2/upstream/calib_params_v2.json：685.7nm明确属于手持测距仪标定且含迁移占位说明，因此不迁入正式配置。博士论文可从WSL挂载盘读取，检索摘录保存在本目录thesis_parameter_search.txt（若已生成）。表3.4接近1的折射率描述含尘环境，并非Mie所需颗粒复折射率。

测试配置600nm、1000kg/m³、n=1.5、k=0.1均为合成测试假设，无煤样物理有效性主张。对应tests/synthetic_material.yaml，禁止当正式配置使用。

miepython.efficiencies(m,d,lambda0,n_env)：m为颗粒复折射率，d与真空波长同单位，n_env为非吸收周围介质实折射率；代码传入n−ik，库内部进行介质相对变换，不重复除以介质折射率。当前安装版本记录于requirements.lock与每轮manifest。

官方API：https://miepython.readthedocs.io/en/latest/api/miepython.core.efficiencies.html
官方参考算例：https://miepython.readthedocs.io/en/latest/07_algorithm.html
官方算法页面固定参考：m=1.5−0.1j、x=1000，Qext=2.0197025、Qsca=1.1069324。此参考用于软件核验，不是煤尘参数。
