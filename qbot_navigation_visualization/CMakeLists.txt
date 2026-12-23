cmake_minimum_required(VERSION 3.8)
project(qbot_navigation_visualization)

if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

find_package(ament_cmake REQUIRED)
find_package(ament_cmake_python REQUIRED)
find_package(diagnostic_msgs REQUIRED)
find_package(rclcpp REQUIRED)
find_package(sensor_msgs REQUIRED)
add_library(ouster_mapping_adapter_core src/ouster_mapping_adapter_core.cpp)
target_compile_features(ouster_mapping_adapter_core PUBLIC cxx_std_17)
target_include_directories(ouster_mapping_adapter_core PUBLIC
  $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
  $<INSTALL_INTERFACE:include>)
ament_target_dependencies(ouster_mapping_adapter_core sensor_msgs)

add_executable(ouster_mapping_adapter src/ouster_mapping_adapter.cpp)
target_compile_features(ouster_mapping_adapter PUBLIC cxx_std_17)
target_link_libraries(ouster_mapping_adapter ouster_mapping_adapter_core)
ament_target_dependencies(ouster_mapping_adapter
  diagnostic_msgs
  rclcpp
  sensor_msgs)

install(TARGETS
  ouster_mapping_adapter_core
  ouster_mapping_adapter
  ARCHIVE DESTINATION lib
  LIBRARY DESTINATION lib
  RUNTIME DESTINATION lib/${PROJECT_NAME})
install(DIRECTORY include/ DESTINATION include)
install(DIRECTORY config launch foxglove DESTINATION share/${PROJECT_NAME})
ament_python_install_package(${PROJECT_NAME})
install(PROGRAMS
  scripts/delta_mapping_worker
  DESTINATION lib/${PROJECT_NAME})

ament_export_include_directories(include)
ament_export_libraries(ouster_mapping_adapter_core)
ament_package()
