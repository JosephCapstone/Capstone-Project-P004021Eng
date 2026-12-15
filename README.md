# DELTA UI

DELTA compares LiDAR scans of a compartment and displays potential changes in NVIDIA Isaac Sim. This branch contains the [version 09 application](Delta%20UI/09-current-pipeline/README.md), including the Qt processing pipeline and Blender recipe.

| Goal | Start here |
| --- | --- |
| Inspect an existing USD scene | [Viewer setup](Delta%20UI/09-current-pipeline/README.md#viewer) |
| Process new scans on Windows or Linux | [Processing setup](Delta%20UI/09-current-pipeline/pipeline/pc_setup_guide.md) |
| Run headless checks or process PLY files | [Docker instructions](Delta%20UI/09-current-pipeline/README.md#docker) |
| Verify a development checkout | [Developer checks](Delta%20UI/09-current-pipeline/README.md#developer-checks) |

The viewer and processing app run separately. You can open existing scenes without installing the processing packages. You can also run the processing app without Isaac Sim.

Bring your own recordings, sample scenes and referenced USD assets. The repository excludes local Python environments, generated results and external applications.
