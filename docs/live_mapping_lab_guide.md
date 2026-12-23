# Live 2D mapping with the Ouster OS0-128

The Jetson publishes the Ouster scan and IMU data. Cartographer runs in Ubuntu 22.04 under WSL and sends the accumulated map to DeltaUI. The Hesai XT32 supports recording only for this workflow.

## Set up WSL

Use ROS 2 Humble with colcon and an initialised rosdep installation. The Jetson and WSL must be able to discover each other over DDS. On Windows 11, mirrored networking supports multicast. See [WSL networking](https://learn.microsoft.com/windows/wsl/networking).

From the repository root in WSL, copy the navigation package into the workspace and build it.

```bash
source /opt/ros/humble/setup.bash
mkdir -p ~/ros2_ws/src
cp -a qbot_navigation_visualization ~/ros2_ws/src/
cd ~/ros2_ws
rosdep install --from-paths src/qbot_navigation_visualization --ignore-src -r -y
colcon build --symlink-install --packages-select qbot_navigation_visualization
source install/setup.bash
```

The backend checks the configured workspace, then `~/ros2_ws` and `~/ros2`. Set `DELTA_ROS_WS` to the full Linux workspace path in PowerShell if needed.

## Start the QBot

Follow the [Windows setup](../QBot_Platform/README.md#windows-setup). From PowerShell in the repository root, run

```powershell
$env:DELTA_LIDAR_TYPE = "ouster"
$env:DELTA_ROS_DOMAIN_ID = "0"
.\.venv\Scripts\python.exe .\QBot_Platform\DeltaUI_V2.py
```

Click **Start**. The application starts the Jetson scripts over SSH and connects to the WSL mapping worker. Use the same domain in any separate Jetson or WSL terminal.

```bash
export ROS_DOMAIN_ID=0
export ROS_LOCALHOST_ONLY=0
```

On the Jetson, check the scan ring after the driver starts.

```bash
source /opt/ros/humble/setup.bash
source ~/ros2/install/setup.bash
ros2 param get /ouster/os_cloud scan_ring
```

For the project OS0-128, ring `64` is near horizontal (−0.26°). Ring `0` points towards the overhead. If required, set `scan_ring:=64` on the Ouster launch command in the deployed `run_qbot.sh` and restart the driver. Keep `SCAN` enabled in `proc_mask`.

## Make and save a map

1. Check that `/ouster/scan` and `/ouster/imu` are available in WSL. Use `ros2 topic hz` on each topic.
2. When mapping shows `ready`, click **Start Mapping**. Check that the map and current pose appear as the QBot moves.
3. Enter a unique map name and click **Finish & Save**. Wait for `saved`. The worker finishes the trajectory and writes a PGM image and YAML file to `~/qbot_maps` in WSL.
4. Check the Windows copy in `Documents\DELTA Maps` or the folder set by `DELTA_MAPS_WINDOWS_DIR`. Keep both files together.
5. Use **New Map** for another session. Use **Cancel** to discard an active session. Stop recording and the QBot separately.

## Foxglove

Connect Foxglove to `ws://localhost:8765` and import the [layout](../qbot_navigation_visualization/foxglove/qbot_low_light_foxglove-layout.json). The layout shows the accumulated 2D map and current sensor pose. DeltaUI can display the map independently of Foxglove Desktop.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| No Ouster topics in WSL | Compare `ROS_DOMAIN_ID` on both machines. Check `ROS_LOCALHOST_ONLY=0`, multicast discovery and the network firewall. Restart the ROS daemon after changing domains. |
| Mapping fails to start | Check the age of the scan and IMU messages and look for another Cartographer instance. See `/tmp/delta_mapping_worker.log` and `/tmp/delta_mapping.log` in WSL. |
| Map is blank or distorted | Check the scan ring and inspect `/ouster/scan`. Confirm that the sensor sees the walls. |
| Save fails | Check for an existing file with the same name and confirm the map has known cells. Retry **Finish & Save**. If only the Windows copy fails, retrieve both files from WSL. |
