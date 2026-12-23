# QBot Platform

The Windows application starts and stops the QBot and records ROS 2 bags on the Jetson over SSH. It displays the QBot’s built-in RGB camera through the Jetson Foxglove bridge.

## Windows setup

Open PowerShell in the repository root. Install the dependencies once.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\QBot_Platform\requirements.txt
```

## LiDAR selection

Set `DELTA_LIDAR_TYPE` in the same PowerShell window before starting the application. It overrides `BackendConfig.lidar_type` in [delta_backend.py](delta_backend.py). The default is `hesai`. To use the Ouster, change the value to `ouster` and restart the application.

```powershell
$env:DELTA_LIDAR_TYPE = "hesai"
.\.venv\Scripts\python.exe .\QBot_Platform\DeltaUI_V2.py
```

| LiDAR | Launch script | Recording script | Bag folder on the Jetson |
| --- | --- | --- | --- |
| Hesai XT32 | [run_qbot_h.sh](run_qbot_h.sh) | [run_record_h.sh](run_record_h.sh) | `~/bags/test_hesai_<name>` |
| Ouster OS0-128 | [run_qbot.sh](run_qbot.sh) | [run_record.sh](run_record.sh) | `~/ros2/bags/test_<name>` |

**Live 2D mapping is available with the Ouster only.** The mapping controls can still appear with the Hesai selected. See the [live mapping guide](../docs/live_mapping_lab_guide.md) for Ouster setup.

## Record a scan

1. Connect to the QBot network and open the application with the required LiDAR selected.
2. Click **Start**. Check the QBot status and camera feed.
3. Enter a unique recording name. Use 1–32 letters, digits, underscores or hyphens. Start with a letter or digit.
4. Click **Start Recording**. Check that the status shows `recording`, then complete the scan.
5. Click **Stop Recording**. Wait for the recorder to stop, then click **Stop**.

Closing the window leaves the QBot software and any active recording running.

Copy the entire bag folder, including `metadata.yaml` and all data files, to the processing PC. The built-in camera provides a live view. The supplied recording scripts omit camera images.

- **Hesai** records decoded points on `/lidar_points` and raw packets on `/lidar_packets`. Select the bag folder, **KISS-ICP** and **Hesai XT32** in Stage 1.
- **Ouster** records raw LiDAR and IMU packets, metadata and `/ouster/scan`. Use the Ouster CLI backend or decode the packets to PointCloud2 before running KISS-ICP.

See the [processing guide](https://github.com/JosephCapstone/Capstone-Project-P004021Eng/blob/QT-Processing-PipelineV2/QT-Processing-PipelineV2/pc_setup_guide.md) for application setup.

## Jetson setup

The scripts assume an existing Quanser installation with ROS 2 Humble and the QBot workspace at `~/ros2`. The [qbot_platform](qbot_platform/) folder contains modified package files for reference. A complete build also requires the vendor source files, configuration and runtime models from the installed package.

Place the selected launch and recording scripts in `/home/nvidia/`. Check the sensor hostname in `run_qbot.sh` or the Hesai driver configuration in `~/hesai_ws/src/HesaiLidar_ROS_2.0/config/config.yaml`. The Ouster script builds the workspace at startup. The Hesai script uses the existing builds in `~/ros2` and `~/hesai_ws`.

## Backend configuration

Set overrides in PowerShell before launch.

| Variable | Use |
| --- | --- |
| `DELTA_JETSON_HOST` | Override automatic selection between `192.168.137.33` and `192.168.0.157`. |
| `DELTA_JETSON_USERNAME`, `DELTA_JETSON_PASSWORD` | SSH login for the Jetson. |
| `DELTA_ROS_DOMAIN_ID` | ROS domain for the Jetson scripts and WSL worker. Defaults to `0`. |
| `DELTA_WSL_DISTRO`, `DELTA_ROS_WS` | WSL distribution and Linux workspace path for mapping. The default distribution is `Ubuntu-22.04`. |
| `DELTA_MAPS_WINDOWS_DIR` | Destination for saved maps. Defaults to `Documents\DELTA Maps` under OneDrive when configured, otherwise under the Windows user profile. |

## Using another platform

For offline processing, record a decoded `sensor_msgs/msg/PointCloud2` topic with timestamps and per-point timing for deskew. Check a short moving scan in Stage 1 before collecting a baseline.

For remote operation, adapt the SSH working directory, script names, process checks and bag paths in [delta_backend.py](delta_backend.py). The recording script receives the recording name as its first argument.

| Interface | QBot implementation |
| --- | --- |
| Camera | [delta_camera.py](delta_camera.py) reads `/camera/color_image/compressed` through `ws://<jetson-host>:8765`. |
| Hesai health | The backend checks the driver and looks for data on `/lidar_points` or `/lidar_packets`. Verify that the bag contains decoded points for KISS-ICP. |
| Ouster health | The backend checks `/ouster/scan`, `/ouster/imu` and `/qbot_speed_feedback`. Adapt the speed check to the replacement platform. |
| Optional QBot odometry | The Hesai recorder includes `/qbot_imu` (Imu) and `/qbot_speed_feedback` (TwistStamped). Check the sensor mounting and motion conventions before using an odometry prior. |
