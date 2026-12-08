cmake_minimum_required(VERSION 3.8)
project(coal_face_sim)

if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

# find dependencies
find_package(ament_cmake REQUIRED)
find_package(gazebo_ros REQUIRED)

if(BUILD_TESTING)
  find_package(ament_lint_auto REQUIRED)
  # the following line skips the linter which checks for copyrights
  # comment the line when a copyright and license is added to all source files
  set(ament_cmake_copyright_FOUND TRUE)
  # the following line skips cpplint (only works in a git repo)
  # comment the line when this package is in a git repo and when
  # a copyright and license is added to all source files
  set(ament_cmake_cpplint_FOUND TRUE)
  ament_lint_auto_find_test_dependencies()
endif()

install(DIRECTORY models worlds launch config DESTINATION share/${PROJECT_NAME})
install(PROGRAMS scripts/shearer_motion.py DESTINATION lib/${PROJECT_NAME})

install(PROGRAMS scripts/shearer_truth_tf.py DESTINATION lib/${PROJECT_NAME})

install(PROGRAMS scripts/shearer_imu.py DESTINATION lib/${PROJECT_NAME})

install(DIRECTORY scenarios/coal_face_v1/models scenarios/coal_face_v1/worlds
  DESTINATION share/${PROJECT_NAME}/scenarios/coal_face_v1)

install(PROGRAMS scripts/coal_face_motion.py DESTINATION lib/${PROJECT_NAME})


find_package(gazebo REQUIRED)
find_package(rclcpp REQUIRED)
find_package(nav_msgs REQUIRED)
add_library(coal_face_trajectory SHARED src/coal_face_trajectory.cpp)
target_compile_features(coal_face_trajectory PUBLIC cxx_std_17)
target_include_directories(coal_face_trajectory PRIVATE ${GAZEBO_INCLUDE_DIRS})
target_link_libraries(coal_face_trajectory ${GAZEBO_LIBRARIES})
ament_target_dependencies(coal_face_trajectory gazebo_ros rclcpp nav_msgs)
install(TARGETS coal_face_trajectory LIBRARY DESTINATION lib)


# 构建掘进实验运动与几何射线插件。
add_library(heading_experiment SHARED src/heading_experiment.cpp)
target_compile_features(heading_experiment PUBLIC cxx_std_17)
target_include_directories(heading_experiment PRIVATE ${GAZEBO_INCLUDE_DIRS})
target_link_libraries(heading_experiment ${GAZEBO_LIBRARIES})
install(TARGETS heading_experiment LIBRARY DESTINATION lib)


# 独立真值与角距传感器插件；解算器为单独ROS进程。
find_package(geometry_msgs REQUIRED)
find_package(std_msgs REQUIRED)
ament_target_dependencies(heading_experiment gazebo_ros rclcpp geometry_msgs)
foreach(plugin prism_truth total_station_sensor)
  add_library(${plugin} SHARED src/${plugin}.cpp)
  target_compile_features(${plugin} PUBLIC cxx_std_17)
  target_include_directories(${plugin} PRIVATE ${GAZEBO_INCLUDE_DIRS})
  target_link_libraries(${plugin} ${GAZEBO_LIBRARIES})
  ament_target_dependencies(${plugin} gazebo_ros rclcpp geometry_msgs std_msgs)
  install(TARGETS ${plugin} LIBRARY DESTINATION lib)
endforeach()
install(PROGRAMS scripts/station_solver.py DESTINATION lib/${PROJECT_NAME})

install(PROGRAMS scripts/measurement_gui.py DESTINATION lib/${PROJECT_NAME})

install(PROGRAMS scripts/route_monitor.py DESTINATION lib/${PROJECT_NAME})

install(PROGRAMS scripts/dust_observer.py DESTINATION lib/${PROJECT_NAME})
install(DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/../../lidar_dist/lidar_v2/
  DESTINATION share/${PROJECT_NAME}/dust/lidar_v2
  PATTERN "__pycache__" EXCLUDE)
install(PROGRAMS scripts/scene_validator.py DESTINATION lib/${PROJECT_NAME})
install(PROGRAMS scripts/inclinometer.py DESTINATION lib/${PROJECT_NAME})
install(PROGRAMS scripts/body_position_solver.py DESTINATION lib/${PROJECT_NAME})
ament_package()

# 安装校验器依赖的真实网格读取工具。
install(DIRECTORY scenarios/coal_face_v1/tools DESTINATION share/${PROJECT_NAME}/scenarios/coal_face_v1)

# 安装双棱镜原始数据采集与接口校验程序。
install(PROGRAMS scripts/capture_prism_interfaces.py scripts/check_prism_interfaces.py DESTINATION lib/${PROJECT_NAME})

# 安装独立实验加噪层，普通启动入口保持不变。
install(PROGRAMS scripts/gaussian_observer.py DESTINATION lib/${PROJECT_NAME})

# 安装实验专用异步采样器。
install(PROGRAMS scripts/alternating_observer.py DESTINATION lib/${PROJECT_NAME})

# 安装v3独立模型和原始交接文件，不使用软链接。
install(DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/../../lidar_dist/lidar_v3/
  DESTINATION share/${PROJECT_NAME}/dust/lidar_v3
  PATTERN "__pycache__" EXCLUDE)
