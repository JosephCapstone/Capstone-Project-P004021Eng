# DELTA UI 09

Use **Open USD** to inspect a scene in Isaac Sim. Use **USD Builder** to launch the separate Qt processing app. Both apps can also start independently.

Run commands below from `Delta UI/09-current-pipeline`. From the repository root, use `cd "Delta UI/09-current-pipeline"`.

## Viewer

Install the [Isaac Sim 6.1 standalone workstation build](https://docs.isaacsim.omniverse.nvidia.com/latest/installation/install_workstation.html) on a supported GPU workstation. The launcher needs the installation directory containing the Kit executable. The Python processing environment is separate.

### Windows

Double-click `DELTA_Ui_LAUNCHER.bat`. It checks `ISAAC_SIM_ROOT` if set, otherwise the configured `ISAAC_SIM_LOCATION` (default `C:\isaacsim`). It also checks the standard 6.1.0 standalone folder in Downloads. For a custom install, edit the batch file or use PowerShell in the application directory.

```powershell
$env:ISAAC_SIM_ROOT = 'D:\isaacsim'
Test-Path "$env:ISAAC_SIM_ROOT\kit\kit.exe"
.\DELTA_Ui_LAUNCHER.bat
```

### Linux

The default location is `$HOME/isaacsim`. Change the first line to match your installation. The second line should report an executable file.

```bash
export ISAAC_SIM_ROOT="$HOME/isaacsim"
ls -l "$ISAAC_SIM_ROOT/kit/kit"
bash DELTA_Ui_LAUNCHER.sh
```

### Inspection

Choose **Open USD**. Keep referenced assets alongside the scene in their original relative locations. Damage cards require site metadata from export. Selecting a site shows its ID, dimensions, severity and baseline displacement. **View details** opens Configuration. Missing severity appears as **Not assessed**. Displacement is a measurement, not a percentage change.

Navigate between sites, isolate layers, rename sites temporarily or slice the scene. Inspection changes use the USD session layer. Temporary names and slicing reset on scene close. Slicing filters points and hides whole mesh faces crossing or beyond the plane. The cut follows mesh edges. Large meshes may take several seconds on the first cut or axis change. Reset restores the original holes.

## Processing

Follow the [Windows and Linux setup guide](pipeline/pc_setup_guide.md) for Python 3.12, CloudCompare, Blender and sensor setup. The viewer launches `pipeline/Gui/main.py` using the local `.venv` or the interpreter selected by `DELTA_PIPELINE_PYTHON`. The launcher appends output to `logs/pipeline.log`.

| Stage | Purpose | Tool |
| --- | --- | --- |
| 1. SLAM | Build a point cloud from a recording | KISS-ICP or Ouster CLI |
| 2. Level | Align the cloud with a floor plane | Open3D |
| 3. Cleanup | Remove outliers and optionally register scans | CloudCompare |
| 4. Segment | Identify planes and surfaces | Open3D |
| 5. Diff | Compare reference and comparison clouds | CloudCompare with M3C2 |
| 6. Classify | Filter measurements and group changed points | Python processing packages |
| 7. Surface | Reconstruct a mesh | Blender 5.2+ and the bundled recipe |
| 8. Export | Write a USD scene with the selected layers and site data | USD Python bindings |

In project mode, stages 1–4 belong to the baseline or a selected scan. Stages 5–8 belong to a comparison. Importing a PLY supplies stage 1. Level can be skipped for already aligned data. Segmentation is optional. Each project stores its state in `project.json` (schema 3). Keep the project folder together. Earlier schemas require re-import.

## Docker

This Linux x86-64 image runs the Python processing scripts and offscreen tests on CPU. It includes the Qt panels, viewer helper modules and Blender recipe. It excludes Isaac Sim, the desktop display, CloudCompare and Blender. Use the native applications for interactive inspection, Cleanup, Diff and the Blender Surface stage. No GPU or display forwarding is required for these container examples.

Install [Docker Engine or Docker Desktop](https://docs.docker.com/get-started/get-docker/) with Linux containers. Check that `docker version` reports a server. Allow several GB for downloads and image layers. Build from this directory.

```bash
docker build -t delta-processing:09 .
docker run --rm delta-processing:09
docker run --rm delta-processing:09 python tests/check_project_workflow.py
docker run --rm delta-processing:09 python tests/check_slam_global_map.py
```

The default command runs unit tests. For a real file, place a point cloud at `input/scan.ply` and create a separate output folder. These examples use Bash. The first command below creates both directories if needed.

```bash
mkdir -p input output
# Put scan.ply in input before continuing.
docker run --rm --user "$(id -u):$(id -g)" \
  --mount "type=bind,src=$PWD/input,dst=/input,readonly" \
  --mount "type=bind,src=$PWD/output,dst=/output" \
  delta-processing:09 python pipeline/Scripts/import_pointcloud.py \
  --input /input/scan.ply --output /output/normalized.ply
```

The result stays on the host at `output/normalized.ply`. Use a fresh output filename to preserve earlier results. On SELinux hosts, if access is denied, use `-v "$PWD/input:/input:ro,Z" -v "$PWD/output:/output:Z"` in place of the two mounts for dedicated project directories. This relabels those directories for private container use. See [Docker bind mounts](https://docs.docker.com/engine/storage/bind-mounts/). Rebuild after source or dependency changes. Python dependencies use the version constraints in `pipeline/requirements.txt`.

## Developer checks

After [processing setup](pipeline/pc_setup_guide.md), run these commands in Bash. In PowerShell replace `.venv/bin/python` with `.\.venv\Scripts\python.exe`.

```bash
.venv/bin/python -m pip check
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python tests/check_project_workflow.py
.venv/bin/python tests/check_slam_global_map.py
```

The panel test runs offscreen. The 290-site export check skips when `~/Downloads/qtv2test_export_002.usd` is absent. The simulated map check skips without KISS-ICP. For the optional viewer check, set `ISAAC_SIM_ROOT` and run `.venv/bin/python tests/run_kit_smoke.py kit_quick_info_smoke.py` using the same platform-specific Python path. Kit logs and result JSON files appear under `tests/`.

For additional Kit tests, pass a test filename to the same runner.

- `kit_slice_smoke.py` produces the screenshots consumed by `tests/verify_slice_render.py`. Install Pillow in the processing environment to run that optional image check.
- `kit_real_mesh_slice.py` reads `DELTA_MESH_SAMPLE` or defaults to `~/Downloads/Lproj_export_001.usd`. Use a mesh export with the change layer at `/World/Compartment/ChangeHighlight`.
- `kit_smoke.py` requires the 290-site sample in Downloads.

## Source layout

- `exts/delta.robot.ui/` contains the Kit extension, selection tools, damage display and section plane.
- `pipeline/Gui/` contains the Qt application, project state and process control.
- `pipeline/Scripts/` contains processing and export commands.
- `pipeline/Configs/` contains KISS-ICP presets and `ExtraDownsampling.blend`.
- `tests/` contains unit, workflow, simulation and Kit checks.

The bundled pipeline was imported from `QT-Processing-PipelineV2` at [e024463](https://github.com/JosephCapstone/Capstone-Project-P004021Eng/commit/e024463667c4e093d1a7607dcb503eb06b368563) on 21 October 2026 and has local changes. It does not automatically track that branch.
