// 模拟全站仪：独立读取场景，输出角距与有效性；不输出目标坐标。
#include <gazebo/gazebo.hh>
#include <gazebo/physics/physics.hh>
#include <gazebo/common/Events.hh>
#include <gazebo_ros/node.hpp>
#include <std_msgs/msg/string.hpp>
#include <random>
#include <sstream>
#include <iomanip>

class TotalStationSensor : public gazebo::ModelPlugin {
 public:
  void Load(gazebo::physics::ModelPtr model, sdf::ElementPtr sdf) override {
    // 加载测站外参及采样配置；输入模型与配置；无返回值。
    model_ = model;
    target_ = sdf->Get<std::string>("target_link", "prism_optical_center").first;
    link_ = model->GetLink(target_);
    if (!link_) throw std::runtime_error("Missing target link: " + target_);
    station_ = sdf->Get<ignition::math::Vector3d>("station");
    yaw_ = sdf->Get<double>("station_yaw");
    acceptance_ = sdf->Get<bool>("acceptance", false).first;
    noise_enabled_ = sdf->Get<bool>("noise_enabled", true).first;
    node_ = gazebo_ros::Node::Get(sdf);
    pub_ = node_->create_publisher<std_msgs::msg::String>(sdf->Get<std::string>("output_topic", "/total_station/raw_observation").first, 1000);
    ray_ = boost::dynamic_pointer_cast<gazebo::physics::RayShape>(
        model->GetWorld()->Physics()->CreateShape("ray", gazebo::physics::CollisionPtr()));
    update_ = gazebo::event::Events::ConnectWorldUpdateEnd(std::bind(&TotalStationSensor::Update, this));
  }
 private:
  void Update() {
    // 同步采集角距并执行实体遮挡判断；无入参；无返回值。
    const auto t = model_->GetWorld()->SimTime();
    const int64_t ns = int64_t(t.sec) * 1000000000 + t.nsec;
    if (ns < last_) { rng_.seed(20261118); normal_.reset(); last_ = -1; }
    if (ns % 100000000 != 0 || ns == last_) return;
    last_ = ns;
    auto p = link_->WorldPose().Pos();
    const auto delta = p - station_;
    const double ideal_range = delta.Length();
    double d = ideal_range, hit_distance;
    std::string hit;
    ray_->SetPoints(station_, p);
    ray_->GetIntersection(hit_distance, hit);
    const bool valid = hit.empty() || hit_distance >= d - 0.001;
    const bool noise = noise_enabled_ && acceptance_ && ns >= 28000000000LL && ns < 88000000000LL;
    double a = std::atan2(delta.Y(), delta.X()) - yaw_;
    double e = std::atan2(delta.Z(), std::hypot(delta.X(), delta.Y()));
    if (noise && valid) {
      d += normal_(rng_) * (0.001 + 1.5e-6 * d);
      a += normal_(rng_) * (2 * std::acos(-1.0) / (180 * 3600));
      e += normal_(rng_) * (2 * std::acos(-1.0) / (180 * 3600));
    }
    std::ostringstream out;
    out << std::setprecision(17) << "{\"stamp_ns\":" << ns
        << ",\"frame_id\":\"station\",\"target_id\":\"" << target_ << "\",\"units\":\"m,rad\",\"valid\":"
        << (valid ? "true" : "false") << ",\"noise\":" << (noise ? "true" : "false")
        << ",\"reason\":\"" << (valid ? "" : "OCCLUDED") << "\",\"hit\":\"" << hit << "\"";
    if (valid) out << ",\"range_m\":" << d << ",\"azimuth_rad\":" << a << ",\"elevation_rad\":" << e;
    else out << ",\"range_m\":null,\"azimuth_rad\":null,\"elevation_rad\":null";
    out << ",\"ideal_range_m\":" << ideal_range << '}';
    std_msgs::msg::String message;
    message.data = out.str();
    pub_->publish(message);
  }
  gazebo::physics::ModelPtr model_;
  gazebo::physics::LinkPtr link_;
  gazebo::physics::RayShapePtr ray_;
  gazebo_ros::Node::SharedPtr node_;
  rclcpp::Publisher<std_msgs::msg::String>::SharedPtr pub_;
  gazebo::event::ConnectionPtr update_;
  ignition::math::Vector3d station_;
  std::string target_;
  double yaw_{};
  bool acceptance_{false};
  bool noise_enabled_{true};
  int64_t last_{-1};
  std::mt19937 rng_{20261118};
  std::normal_distribution<double> normal_{0, 1};
};
GZ_REGISTER_MODEL_PLUGIN(TotalStationSensor)
