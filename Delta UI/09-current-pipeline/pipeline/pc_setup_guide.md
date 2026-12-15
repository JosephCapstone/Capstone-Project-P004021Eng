# DELTA processing setup

Start in `Delta UI/09-current-pipeline`, the folder containing the launchers. Keep `pipeline/Gui`, `pipeline/Scripts`, `pipeline/Configs` and `exts` together. Folder names are case-sensitive on Linux.

Use 64-bit Python 3.12 for this checkout. The [requirements file](requirements.txt) installs [PySide6](https://doc.qt.io/qtforpython-6/gettingstarted.html), [Open3D](https://www.open3d.org/docs/release/getting_started.html), NumPy, SciPy, plyfile, scikit-learn, PyYAML, rosbags, the Ouster SDK, [KISS-ICP 1.2.3](https://pypi.org/project/kiss-icp/1.2.3/) and usd-core. Keep KISS-ICP pinned because the SLAM script relies on that API. Isaac Sim uses its own runtime. See [viewer setup](../README.md#viewer) to open USD scenes or [Docker](../README.md#docker) for headless processing.

## Windows

1. Install [Python 3.12 for Windows](https://www.python.org/downloads/windows/) with the Python launcher. Check `py -3.12 --version` in PowerShell.
2. Double-click `SETUP_PROCESSING.bat`. It creates `.venv` next to the launcher if missing, then installs the requirements. If an environment already exists, check its Python version before reusing it.
3. Verify the installation in PowerShell.

```powershell
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -c "import PySide6, open3d, kiss_icp, rosbags, sklearn; from pxr import Usd"
.\.venv\Scripts\ouster-cli.exe --help
```

Double-click `OPEN_PROCESSING_PIPELINE.bat` for processing alone, or use **USD Builder** in the viewer. To use an existing environment, set `$env:DELTA_PIPELINE_PYTHON = 'D:\path\to\venv\Scripts\python.exe'` and run the launcher from that PowerShell session. The setup batch file always targets the local environment.

## Linux

Install Python 3.12 with virtual environment support and a working graphical desktop. These Bash commands leave the system interpreter unchanged.

```bash
python3.12 --version
python3.12 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r pipeline/requirements.txt
.venv/bin/python -m pip check
.venv/bin/python -c "import PySide6, open3d, kiss_icp, rosbags, sklearn; from pxr import Usd"
.venv/bin/ouster-cli --help
.venv/bin/python exts/delta.robot.ui/delta/robot/ui/pipeline_launcher.py
```

The wrapper adds the interpreter directory to `PATH` so the Qt app can find `ouster-cli`. It writes the app log to `logs/pipeline.log`. To see startup errors in the terminal instead, activate the environment with `source .venv/bin/activate` and run `python pipeline/Gui/main.py`. For a separate environment, export `DELTA_PIPELINE_PYTHON` with the absolute path to its Python executable before starting the viewer or wrapper.

## External tools

### CloudCompare

Install [CloudCompare](https://www.cloudcompare.org/) with [command-line support](https://www.cloudcompare.org/doc/wiki/index.php/Command_line_mode) for Cleanup and the [M3C2 plugin](https://www.cloudcompare.org/doc/wiki/index.php/M3C2_%28plugin%29) for Diff. Both stages invoke `CloudCompare` by name. Add the directory containing the executable to `PATH` and restart the terminal and viewer. Verify with `where.exe CloudCompare` on Windows or `command -v CloudCompare` on Linux. Linux command names are case-sensitive. Check the installed plugins in CloudCompare before running Diff.

CloudCompare can write results next to the inputs. Use writable working copies of both scans. Check alignment and registration RMS after Cleanup. Leave the registration error blank if unknown. In Diff, select the result containing the M3C2 distance field. Uncertainty and significance fields cannot substitute for distance.

### Blender

Install [Blender 5.2 or newer](https://www.blender.org/download/) for Stage 7. The supplied `pipeline/Configs/ExtraDownsampling.blend` was saved with 5.2. In **Surface → Advanced**, select the Blender executable if automatic detection fails. You can also set `DELTA_BLENDER` to the executable before starting the app. Keep `pipeline/Scripts/blender_surface.py` with the recipe. On Linux choose the `blender` executable, on Windows choose `blender.exe`.

## Starting a project

1. Choose **New Project**, a parent directory outside the source recording, a compartment name and a baseline. Use simple names without path separators or wildcard characters. The GUI copies the source, so allow space for the original recording and processing outputs.
2. Add later recordings with **New Scan**. Select the baseline or a scan for stages 1–4. An imported PLY is normalized and recorded as the stage 1 output.
3. Use **New Diff** to compare a scan against the baseline or a previous scan. Choose the comparison for stages 5–8. See the [stage list](../README.md#processing).
4. Check units on each field. Small lengths often display in centimetres. The pipeline stores distances in metres. Inspect the exported USD in the viewer.

Use **Stop** to interrupt a stage. Discard incomplete results and rerun that stage before using its outputs.

## Hesai XT32 recording and SLAM

1. Start the Hesai driver on the Jetson. Record a ROS 2 bag containing a decoded `sensor_msgs/msg/PointCloud2` topic such as `/lidar_points`. Raw Hesai `/lidar_packets` alone is insufficient. Copy the entire bag directory including `metadata.yaml` and all data files.
2. In Stage 1 choose **KISS-ICP**, select the bag folder, then choose the **Hesai XT32** preset. Ouster CLI is for Ouster recordings. If there are multiple point clouds, specify the topic in **Rosbag topic**.
3. Check **Advanced** for `kiss_icp_config_hesai.yaml`, select an output PLY and run. Check the log for the selected topic, timing field and deskew summary. If you see `WITHOUT deskew`, inspect the per-point timestamps before relying on a moving scan.
4. Verify the map using a moving recording with a known trajectory. The Hesai preset uses a 0.1–15 m range. The indoor Ouster preset uses 0.3–10 m. Both use 0.05 m voxels. These are starting values. Adjust the minimum range to exclude visible robot parts only after inspecting the recording.

## Troubleshooting

- **Missing modules or wheels** — Check the Python version and run `-m pip check` with the same interpreter used to launch the app. A pre-existing environment may use another Python version.
- **Qt fails to start** — Check the display session and [Qt Linux dependencies](https://doc.qt.io/qt-6/linux-requirements.html). The offscreen platform is for tests. The app recompiles the Qt UI module when missing or older than its source, so use a writable checkout.
- **Missing script or recipe** — Restore the original directory structure and capitalization. Check the executable paths and `logs/pipeline.log`.
- **No PointCloud2 topic** — Check the recorded topic types. Record decoded points for Hesai. The bundled raw packet decoder is for Ouster.
- **Verification** — Run the [developer checks](../README.md#developer-checks). The automated checks do not exercise external tools on real recordings.
