cmake_minimum_required(VERSION 3.10)
project(total_station_scene)
# 构建仅负责运动的原生插件，真值由Gazebo P3D独立发布。
find_package(gazebo REQUIRED)
add_library(ts_straight_motion SHARED motion.cpp)
target_compile_features(ts_straight_motion PUBLIC cxx_std_17)
target_include_directories(ts_straight_motion PRIVATE ${GAZEBO_INCLUDE_DIRS})
target_link_libraries(ts_straight_motion ${GAZEBO_LIBRARIES})
