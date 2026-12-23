from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    use_sim_time = LaunchConfiguration("use_sim_time")
    start_bridge = LaunchConfiguration("start_bridge")
    bridge_address = LaunchConfiguration("bridge_address")
    bridge_port = LaunchConfiguration("bridge_port")

    foxglove_bridge = Node(
        package="foxglove_bridge",
        executable="foxglove_bridge",
        name="wsl_foxglove_bridge",
        output="screen",
        condition=IfCondition(start_bridge),
        parameters=[
            {
                "address": bridge_address,
                "port": ParameterValue(bridge_port, value_type=int),
                "use_sim_time": ParameterValue(use_sim_time, value_type=bool),
                "topic_whitelist": [
                    "^/navigation/global_map$",
                    "^/navigation/global_pose$",
                ],
            }
        ],
    )

    return LaunchDescription(
        [
            DeclareLaunchArgument("use_sim_time", default_value="false"),
            DeclareLaunchArgument(
                "start_bridge",
                default_value="true",
                description="Start Foxglove Bridge in WSL for the Windows client",
            ),
            DeclareLaunchArgument("bridge_address", default_value="0.0.0.0"),
            DeclareLaunchArgument("bridge_port", default_value="8765"),
            foxglove_bridge,
        ]
    )
