// 掘进场景规定运动与几何观测；不实现定位解算或履带动力学。
#include <gazebo/gazebo.hh>
#include <gazebo/physics/physics.hh>
#include <gazebo/common/Events.hh>
#include <fstream>
#include <iomanip>
#include <cmath>

class HeadingExperiment : public gazebo::ModelPlugin {
 public:
  void Load(gazebo::physics::ModelPtr model, sdf::ElementPtr sdf) override {
    // 加载运动和射线日志；输入模型与配置；无返回值。
    model_ = model;
    world_ = model->GetWorld();
    ray_ = boost::dynamic_pointer_cast<gazebo::physics::RayShape>(
        world_->Physics()->CreateShape("ray", gazebo::physics::CollisionPtr()));
    if (sdf->HasElement("output")) {
      output_.open(sdf->Get<std::string>("output"));
      output_ << "t,case_id,body_x,body_y,body_z,prism_x,prism_y,prism_z,range_m,visible,hit\n";
      output_ << std::setprecision(15);
    }
    motion_enabled_ = sdf->Get<bool>("motion_enabled", true).first;
    initial_y_ = sdf->Get<double>("initial_y", 30.0).first;
    station_ = sdf->Get<ignition::math::Vector3d>("station", ignition::math::Vector3d(-1.9, 5, 2.1)).first;
    prism_offset_ = sdf->Get<ignition::math::Vector3d>("prism_offset", ignition::math::Vector3d(0, -5.25, 2.15)).first;
    acceptance_ = sdf->Get<bool>("acceptance", false).first;
    experiment_ = sdf->Get<bool>("experiment", false).first;
    update_ = gazebo::event::Events::ConnectWorldUpdateBegin(
        std::bind(&HeadingExperiment::Update, this, std::placeholders::_1));
  }

 private:
  void Update(const gazebo::common::UpdateInfo &info) {
    // 设置规定轨迹并读取射线遮挡；输入仿真时刻；无返回值。
    const double t = info.simTime.Double();
    double x = 0, y = 30;
    int phase = 0;
    bool blocked = false;
    if (acceptance_) {
      // 四阶段验收：静态、运动无噪声、运动有噪声、遮挡恢复。
      if (t < 8) {
        const double xs[] = {0, -0.1, 0.1, 0};
        x = xs[std::min(3, int(t / 2))];
        y = t >= 6 ? 50 : 30;
      } else if (t < 28) {
        y = 30 + 5.0 * std::min(1.0, (t - 8) / 19.9);
      } else if (t < 88) {
        y = 30 + 0.1 * (t - 28);
      } else {
        y = 40;
        blocked = t >= 91 && t < 96;
      }
    } else if (experiment_) {
      if (t < 35) {
        const double distances[] = {10, 20, 30, 50, 75, 100, 150};
        phase = std::min(6, int(t / 5));
        y = 10.25 + distances[phase];
      } else if (t < 110) {
        phase = 7 + std::min(2, int((t - 35) / 25));
        x = phase == 8 ? -0.1 : (phase == 9 ? 0.1 : 0);
        y = 30 + 0.2 * std::fmod(t - 35, 25.0);
      } else {
        phase = 10;
        y = 40;
        blocked = t >= 113 && t < 118;
      }
    } else {
      // 日常演示单向前进5米后停止。
      y = initial_y_ + (motion_enabled_ ? 0.1 : 0.0) * std::min(50.0, std::max(0.0, t - 5.0));
    }
    model_->SetWorldPose(ignition::math::Pose3d(x, y, 0.001, 0, 0, 0));
    auto obstacle = world_->ModelByName("occlusion_panel");
    if (obstacle) obstacle->SetWorldPose(ignition::math::Pose3d(
        blocked ? -0.94 : 10, 20, 1.2, 0, 0, 0));
    if (t < last_) last_ = -1;
    if (t - last_ < 0.099999) return;
    last_ = t;
    // 光学中心无实体碰撞，射线保留支架和机身的实际遮挡。
    const auto station = station_;
    auto pose = model_->WorldPose();
    auto prism = pose.Pos() + pose.Rot().RotateVector(prism_offset_);
    const double distance = station.Distance(prism);
    ray_->SetPoints(station, prism);
    double hit_distance;
    std::string hit;
    ray_->GetIntersection(hit_distance, hit);
    const bool visible = hit.empty() || hit_distance >= distance - 0.001;
    if (output_) {
      output_ << t << ',' << phase << ',' << pose.Pos().X() << ',' << pose.Pos().Y()
              << ',' << pose.Pos().Z() << ',' << prism.X() << ',' << prism.Y()
              << ',' << prism.Z() << ',' << distance << ',' << visible << ',' << hit << '\n';
      output_.flush();
    }
  }
  gazebo::physics::ModelPtr model_;
  gazebo::physics::WorldPtr world_;
  gazebo::physics::RayShapePtr ray_;
  gazebo::event::ConnectionPtr update_;
  std::ofstream output_;
  // 实验静止开关默认不改变普通场景运动。
  bool motion_enabled_{true};
  bool experiment_{false};
  bool acceptance_{false};
  double last_{-1};
  double initial_y_{30};
  ignition::math::Vector3d station_, prism_offset_;
};
GZ_REGISTER_MODEL_PLUGIN(HeadingExperiment)
