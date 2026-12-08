// 独立读取Gazebo棱镜链接位置，发布带整数仿真时间戳的真值。
#include <gazebo/gazebo.hh>
#include <gazebo/physics/physics.hh>
#include <gazebo/common/Events.hh>
#include <gazebo_ros/node.hpp>
#include <geometry_msgs/msg/point_stamped.hpp>

class PrismTruth : public gazebo::ModelPlugin {
 public:
  void Load(gazebo::physics::ModelPtr model, sdf::ElementPtr sdf) override {
    // 绑定真实光学中心链接；输入模型及插件配置；无返回值。
    model_ = model;
    // 默认保留1号接口，允许第二实例指定2号光学中心与话题。
    const auto target = sdf->Get<std::string>("target_link", "prism_optical_center").first;
    link_ = model->GetLink(target);
    if (!link_) throw std::runtime_error("Missing prism truth link: " + target);
    node_ = gazebo_ros::Node::Get(sdf);
    const auto topic = sdf->Get<std::string>("output_topic", "/prism/truth").first;
    publisher_ = node_->create_publisher<geometry_msgs::msg::PointStamped>(topic, 1000);
    update_ = gazebo::event::Events::ConnectWorldUpdateEnd(std::bind(&PrismTruth::Update, this));
  }
 private:
  void Update() {
    // 在物理步结束读取链接世界位置；无入参；无返回值。
    const auto t = model_->GetWorld()->SimTime();
    const int64_t ns = int64_t(t.sec) * 1000000000 + t.nsec;
    if (ns < last_) last_ = -1;
    if (ns % 100000000 != 0 || ns == last_) return;
    last_ = ns;
    const auto p = link_->WorldPose().Pos();
    geometry_msgs::msg::PointStamped msg;
    msg.header.stamp.sec = t.sec;
    msg.header.stamp.nanosec = t.nsec;
    msg.header.frame_id = "world";
    msg.point.x = p.X(); msg.point.y = p.Y(); msg.point.z = p.Z();
    publisher_->publish(msg);
  }
  gazebo::physics::ModelPtr model_;
  gazebo::physics::LinkPtr link_;
  gazebo_ros::Node::SharedPtr node_;
  rclcpp::Publisher<geometry_msgs::msg::PointStamped>::SharedPtr publisher_;
  gazebo::event::ConnectionPtr update_;
  int64_t last_{-1};
};
GZ_REGISTER_MODEL_PLUGIN(PrismTruth)
