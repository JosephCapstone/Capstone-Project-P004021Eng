# D.E.L.T.A.

D.E.L.T.A. compares LiDAR scans of a compartment to identify and visualise potential damage.

Record a baseline scan, then scan the same compartment again. The processing pipeline compares the scans and exports a USD scene for inspection in NVIDIA Isaac Sim.

## Project structure

The software is distributed across the following branches. Open the guide for the component you need.

| Branch | Software | Documentation |
| --- | --- | --- |
| [main](QBot_Platform/) | QBot control, camera feed and LiDAR recording | [QBot Platform](QBot_Platform/README.md) |
| [Lidar-Sim](https://github.com/JosephCapstone/Capstone-Project-P004021Eng/tree/Lidar-Sim/Compartment%20Sim%20V2) | Room generation, simulated damage and LiDAR scans | [Simulated LiDAR Scan – Operator Guide](https://github.com/JosephCapstone/Capstone-Project-P004021Eng/blob/Lidar-Sim/Compartment%20Sim%20V2/SIM_LIDAR_GUIDE.md) |
| [QT-Processing-PipelineV2](https://github.com/JosephCapstone/Capstone-Project-P004021Eng/tree/QT-Processing-PipelineV2) | Standalone Qt processing application | [PC Setup Guide](https://github.com/JosephCapstone/Capstone-Project-P004021Eng/blob/QT-Processing-PipelineV2/QT-Processing-PipelineV2/pc_setup_guide.md) |
| [DELTA-UI-v09](https://github.com/JosephCapstone/Capstone-Project-P004021Eng/tree/DELTA-UI-v09) | Isaac Sim viewer and associated processing pipeline | [DELTA UI 09](https://github.com/JosephCapstone/Capstone-Project-P004021Eng/blob/DELTA-UI-v09/Delta%20UI/09-current-pipeline/README.md) |

## Room generation and LiDAR simulation

To test the pipeline without a physical sensor, select the `Lidar-Sim` branch and open `Compartment Sim V2`.

1. Run `make_demo_compartment.py` to generate a baseline mesh, a damaged mesh and a sensor path.
2. Run `sim_lidar_from_mesh.py` for each mesh using the same waypoint file.
3. Open each resulting ROS 2 bag in Stage 1 (SLAM) using KISS-ICP and the `/ouster/points` topic.

The [operator guide](https://github.com/JosephCapstone/Capstone-Project-P004021Eng/blob/Lidar-Sim/Compartment%20Sim%20V2/SIM_LIDAR_GUIDE.md) covers room geometry, damage types, scan settings and ground truth.

## Platform integration

The project used a Quanser QBot Platform with its built-in RGB camera and either a Hesai XT32 or an Ouster OS0-128 LiDAR. The Hesai is selected by default. Live 2D mapping is available with the Ouster only.

The processing pipeline works independently of the QBot. To use another platform, first record a ROS 2 bag with a supported LiDAR point cloud and check that Stage 1 produces a map. To use the control interface, adapt the launch and recording scripts, remote connection and topic checks for the new platform.

See [Using another platform](QBot_Platform/README.md#using-another-platform) for the interfaces used by the QBot implementation.
