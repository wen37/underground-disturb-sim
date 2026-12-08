// 掘进场景规定运动与几何观测；不实现定位解算或履带动力学。
#include <gazebo/gazebo.hh>
#include <gazebo/physics/physics.hh>
#include <gazebo/common/Events.hh>
#include <fstream>
#include <iomanip>
#include <cmath>
#include <mutex>
#include <gazebo_ros/node.hpp>
#include <geometry_msgs/msg/twist_stamped.hpp>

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
    closed_ = sdf->Get<bool>("closed_loop", false).first;
    if (closed_) {
      // 实验专用模式；一次运行只接受本实例的指令。
      initial_x_ = sdf->Get<double>("initial_x", 0.0).first;
      initial_yaw_ = sdf->Get<double>("initial_yaw", 0.0).first;
      node_ = gazebo_ros::Node::Get(sdf);
      applied_ = node_->create_publisher<Command>("/correction/applied", 100);
      sub_ = node_->create_subscription<Command>("/correction/command", 100,
          [this](Command::SharedPtr msg) {
            std::lock_guard<std::mutex> lock(mutex_);
            if (rclcpp::Time(msg->header.stamp).nanoseconds() > command_ns_ &&
                std::isfinite(msg->twist.linear.x) && std::isfinite(msg->twist.angular.z)) {
              command_ns_ = rclcpp::Time(msg->header.stamp).nanoseconds();
              pending_ = *msg;
            }
          });
    }
    update_ = gazebo::event::Events::ConnectWorldUpdateBegin(
        std::bind(&HeadingExperiment::Update, this, std::placeholders::_1));
  }

 private:
  void Update(const gazebo::common::UpdateInfo &info) {
    // 设置规定轨迹并读取射线遮挡；输入仿真时刻；无返回值。
    const double t = info.simTime.Double();
    if (closed_) {
      Advance(info.simTime);
      return;
    }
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
  using Command = geometry_msgs::msg::TwistStamped;
  void Advance(const gazebo::common::Time &now) {
    // 输入当前仿真时间，积分上一周期已采用的指令，再锁存新指令；无返回值。
    const int64_t ns = static_cast<int64_t>(now.sec) * 1000000000LL + now.nsec;
    std::lock_guard<std::mutex> lock(mutex_);
    if (previous_ns_ < 0 || ns < previous_ns_) {
      x_ = initial_x_; y_ = initial_y_; yaw_ = initial_yaw_;
      command_ns_ = active_ns_ = -1; v_ = omega_ = 0;
      previous_ns_ = ns;
    }
    // 在插件步长内按恒定曲率积分，零角速度使用直线极限。
    const double dt = (ns - previous_ns_) * 1e-9;
    const double half = omega_ * dt / 2;
    const double ds = v_ * dt * (std::abs(half) < 1e-10 ? 1.0 : std::sin(half) / half);
    x_ -= ds * std::sin(yaw_ + half);
    y_ += ds * std::cos(yaw_ + half);
    yaw_ += 2 * half;
    model_->SetWorldPose(ignition::math::Pose3d(x_, y_, .001, 0, 0, yaw_));
    previous_ns_ = ns;
    // 回执沿用请求的序号，时间戳为本步生效时刻；超过0.3秒则停车。
    const bool fresh = command_ns_ >= 0 && ns >= command_ns_ && ns - command_ns_ <= 300000000;
    const int64_t selected = fresh ? command_ns_ : -1;
    if (selected != active_ns_) {
      active_ns_ = selected;
      v_ = fresh ? pending_.twist.linear.x : 0;
      omega_ = fresh ? pending_.twist.angular.z : 0;
      Command reply;
      reply.header.frame_id = fresh ? pending_.header.frame_id : "timeout";
      reply.header.stamp.sec = now.sec;
      reply.header.stamp.nanosec = now.nsec;
      reply.twist.linear.x = v_; reply.twist.angular.z = omega_;
      applied_->publish(reply);
    }
  }
  bool closed_{false};
  double initial_x_{0}, initial_yaw_{0}, x_{0}, y_{0}, yaw_{0}, v_{0}, omega_{0};
  int64_t previous_ns_{-1}, active_ns_{-1}, command_ns_{-1};
  std::mutex mutex_;
  Command pending_;
  gazebo_ros::Node::SharedPtr node_;
  rclcpp::Subscription<Command>::SharedPtr sub_;
  rclcpp::Publisher<Command>::SharedPtr applied_;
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
