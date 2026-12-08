# Heading integration decisions

## Current research integration

Active model: workspace-root `lidar_dist/dust_model.py`. It serves baseline, Mock and research branches; legacy `lidar_fixed_distance_test` remains hash-protected historical input. Invoke `python3 runtime/run_experiment.py --mode both --output-root /mnt/c/Users/ll/Desktop/待验收/scene_zones`. `--output-root` is required; optional `--model-config` and `--concentration` select explicit research inputs. Outputs are beneath the selected root. The observer independently checks raw/baseline/mock/research plus compact validity/state diagnostics. This is an uncalibrated research model, not a hardware-validated dust predictor.

Current route: 0.1 m/s, IDLE 0–2 s, TRAVEL 2–22 s, CUTTING_SIMULATED 22–25 s; duration is read from route end plus 0.5 s. The historical source/repository decisions below predate this model integration. Historical failures remain evidence and are not rewritten as current failures.


Baseline: `815540bc640cc58975ab2d158c01ede960b99272` (`main`). Feature branch: `coal_scene_heading`.

| Local artifact | Repository destination | Decision |
|---|---|---|
| S01_subt_heading | src/coal_scene_tools/experiments/heading/scenes/S01_subt_heading | Add an explicitly scoped experiment profile |
| Kinematic trajectory | Existing coal_face_sim C++ plugin build | Add an experiment-only model plugin; execute the configured route on world updates without pausing the world |
| Runtime adapter | src/coal_scene_tools/experiments/heading/runtime | Adapt paths, startup synchronization, processing and diagnostics |
| Fixed-distance scripts and JSON | src/coal_scene_tools/experiments/lidar_fixed_distance_test | Preserve exact bytes; preserved_sha256.json verifies copies |
| SubT assets | Existing coal_face_sim asset catalog and restore_assets.py | Reuse; no new meshes/textures |
| Generic schema and loader | Existing coal_scene_tools | Unchanged; profile is not compatible with the mobile base_link schema |
| Public SimHeader/QueryRay/UWB modules | Existing packages | Unchanged; /heading topics are experiment-local, not a replacement public interface |
| Generated reports and logs | Ignored results/evidence directories | Keep locally; only compact reviewed acceptance evidence is tracked |

This source-run experiment is located outside the generic loader's scene discovery directory. It is not installed as a new ROS package and does not silently extend the public platform interface. The shared validator's duplicate-key/finite-value YAML parsing is reused. The generic geometry query engine is not duplicated: Gazebo supplies first-surface scan ranges; the added finite-segment zone integration serves a different concentration-input contract.

## Startup failure and repair

Historical failure: static109 frames/36Hz, baseline/mock about35.68Hz, two alignment rejects and a0.332s initial processing gap. Geometry/TF/Mock values passed. Existing logs cannot uniquely distinguish transport loss from startup scheduling, so CPU saturation is not asserted as the proven cause.

The previous adapter started timing at the first scan, used a depth5 best-effort subscription, drained pending frames inside one timer callback, and revalidated unchanged zones for every beam. The new adapter requires2s of stable scan/pose/clock readiness before formal sampling, uses bounded-depth256 reception, processes one frame per timer callback, and precompiles zone bounds once. Warmup gaps are reported separately. Formal raw reception, processing, alignment rejects, interval gaps and peak queue length are explicit. An independent subscriber verifies all formal frames for both static and motion, not just the first100 static frames.

Frequency remains 40 Hz in simulation time (measured mean tolerance ±1 Hz). Formal windows contain 120–121 frames for 3 s or 1020–1021 frames for the current 25.5 s: the one-frame range accounts for whether the final timestamp falls within the inclusive window. All received frames must be processed and independently paired across raw/baseline/Mock/research with corresponding research diagnostics, with zero alignment rejects and no source interval reaching 50 ms. Intervals outside 24–26 ms remain reported as jitter, not silently discarded or automatically classified as lost frames. A 1 ns comparison epsilon handles floating-point boundaries. Gazebo runs with --lockstep and a configured real-time factor of 0.5 to leave processing headroom; the sensor remains 40 Hz in simulation time, not 40 Hz wall-clock time. All failed runs remain in local evidence, with no automatic retry masking failure. These gates detect missing processing and long source gaps; they do not prove perfectly uniform hardware timing or exhaustive stability.

## Native motion scheduling

The ROS `set_entity_state` upstream implementation pauses and resumes the world for each pose update ([source](https://raw.githubusercontent.com/ros-simulation/gazebo_ros_pkgs/ros2/gazebo_ros/src/gazebo_ros_state.cpp)). Repeated 40 Hz calls are removed from this experiment. A small model plugin in the existing `coal_face_sim` package executes the validated route from the experiment start time during `WorldUpdateBegin`, without changing world pause state. The existing trajectory plugin and public interfaces remain unchanged. `std_msgs` is declared as a build/runtime dependency. The original 1 ms physics step is retained: a 5 ms trial worsened gaps and center error and was rejected. Actual P3D odometry remains the truth source; commands never substitute for measured pose. The first native pose-command trial still showed a 5 cm center error despite no long source gap, so high-frequency Python pose commands were also removed. The native trajectory receives one start timestamp, uses the configured speed and travel interval, and avoids delayed command jumps. The validator checks SDF trajectory parameters against demo_route.yaml. The historical route version passed three consecutive headless full runs and one GUI full run; see HEADING_VALIDATION.md. These historical counts do not claim GUI validation of the current research model; current evidence is indexed by the delivery experiment_index.json. This is evidence for the tested configuration, not proof that all scheduler failures are impossible.

## Current motion and model acceptance

P3D pose differences at original pose timestamps provide actual velocity; route speed is separately recorded as a command. Alignment tolerance is 25 ms and center geometry error must remain below 1 cm. Interior velocity component error must be below 0.001 m/s; intervals within 50 ms of mode boundaries are separately counted rather than interpreted as instantaneous speed. The 2 s readiness window, velocity/geometry tolerances, Gazebo port 11357 and ROS_DOMAIN_ID 137 are engineering choices. Research None becomes +inf in LaserScan and an empty distance with invalid state in saved tables. No-return errors never become zero-error observations. The regional statistics sheet explicitly labels its bias/RMSE as Mock metrics.

## 当前逐帧追溯策略

当前默认 `logging_mode=full_frames`，每个已处理帧的全部1081束均写入 `beam_detail.csv`，包含原始无效和研究无回波，不设时间间隔闸门。`csv_record_hz` 根据实际记录帧时间计算，不能把名义40Hz写成实测频率；这是持久化策略及运行统计，不是传感器性能证明。

独立审计要求 `saved_frames==frames`、`csv_rows==frames*1081`，帧ID连续、每帧束号唯一完整，并逐帧匹配运动记录时间。旧10Hz采样CSV保持不变，审计标为 `legacy_sampled_frames`，不能据此声称每帧输入输出均已保存。

本次全帧复跑目录为交付根 `final_reproduction_20261113T210503`，包含分区静态/运动、固定20静态/运动、无尘静态五组；查看各组summary与independent_audit判断运行和审计两个层次。旧experiment_index中早期结果不可冒充新的全帧复跑证据。
