# QBot Navigation Visualization

Cartographer uses the Ouster OS0-128 scan and IMU data to build a 2D occupancy map. DeltaUI displays the accumulated map and current sensor pose. See the [live mapping guide](../docs/live_mapping_lab_guide.md) for installation, operation and map saving.

| Topic | Message type | Use |
| --- | --- | --- |
| `/ouster/scan` | LaserScan | Horizontal scan |
| `/ouster/imu` | Imu | Sensor motion |
| `/navigation/global_map` | OccupancyGrid | Accumulated 2D map |
| `/navigation/global_pose` | PoseStamped | Sensor pose in the map frame |

The mapping adapter aligns the scan and IMU data to the `os_lidar` frame. See the [Cartographer configuration](config/ouster_2d.lua).

## Manual launch

DeltaUI manages mapping through `delta_mapping_worker` on port `8766`. To run the mapper independently, source the workspace in WSL and run

```bash
ros2 launch qbot_navigation_visualization wsl_2d_mapping.launch.py
```

This starts the Ouster mapping adapter, Cartographer and the Foxglove bridge. Use `start_bridge:=false` if the WSL bridge is already running.
