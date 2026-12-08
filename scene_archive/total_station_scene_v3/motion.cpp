#include <algorithm>
#include <gazebo/common/Plugin.hh>
#include <gazebo/common/Events.hh>
#include <gazebo/physics/physics.hh>

// 只规定运动学轨迹，不计算或发布任何模拟测量结果。
class StraightMotion : public gazebo::ModelPlugin {
 public:
  void Load(gazebo::physics::ModelPtr model, sdf::ElementPtr sdf) override {
    // 加载模型及速度/运动时间配置；输入Gazebo模型和SDF；无返回值。
    model_ = model;
    initial_ = model->WorldPose();
    speed_ = sdf->Get<double>("speed");
    duration_ = sdf->Get<double>("duration");
    update_ = gazebo::event::Events::ConnectWorldUpdateBegin(
        [this](const gazebo::common::UpdateInfo &info) {
          // 每次更新按仿真时钟设定位姿；reset_simulation后时间归零即可复位。
          auto pose = initial_;
          pose.Pos().Y() += speed_ * std::clamp(info.simTime.Double() - 5., 0., duration_);
          model_->SetWorldPose(pose);
        });
  }
 private:
  gazebo::physics::ModelPtr model_;
  ignition::math::Pose3d initial_;
  double speed_, duration_;
  gazebo::event::ConnectionPtr update_;
};
GZ_REGISTER_MODEL_PLUGIN(StraightMotion)
