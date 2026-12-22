#!/usr/bin/env python3
"""
sim_lidar_from_mesh.py
======================
Simulates an Ouster OS0-128 scan of a compartment mesh. Writes a ROS2 bag
with PointCloud2 messages. Stage 1 (KISS-ICP) can read this bag.

PURPOSE
    The real sensor is not available. This script makes test data
    for the pipeline. The data has known damage and known sensor poses.

INPUT
    A mesh file of the compartment. Use one of these formats:
        .ply .obj .stl .glb .gltf .off     (read with trimesh)
        .usd .usda .usdc .usdz             (read with usd-core)
    The mesh is a surface. It does not need to be watertight.
    Use meters. If the mesh uses other units, set --scale.
    Use Z up. If the mesh uses Y up, set --up-axis y.
    USD files give units and up axis in the file. The default
    (--up-axis auto) reads them.

    The sensor must be inside the compartment. Make sure the
    trajectory does not go through walls or equipment.

OUTPUT (inside the --output folder)
    bag/                       ROS2 bag. Topic: /ouster/points
    ground_truth/poses_world_tum.txt        Sensor pose at the start of each frame.
                                            Frame: mesh frame. Format: TUM.
    ground_truth/poses_first_frame_tum.txt  Same poses. First pose is the origin.
                                            KISS-ICP output uses this frame.
    ground_truth/poses_world_dense_tum.txt  The pose every 10 ms (100 Hz). The map builder
                                            (sim_build_map.py) uses it to remove the
                                            motion distortion exactly.
    ground_truth/map_info.json              The transform from the mesh frame to the frame of
                                            the first sensor pose (T_map_from_mesh, 4 x 4).
                                            A SLAM map of this bag (KISS-ICP) is in this
                                            frame. sim_score_stage6.py reads the file with
                                            --map-info. Use the file of the baseline scan.
                                            It is not exact after Stage 2 (Level) has moved
                                            the cloud.
    ground_truth/labels/       Only with --write-labels. One .npz file per frame and
                               legend.json. For each point: part_id, damage_id,
                               material_id, and flag (false return type).
    manifest.json              All settings used for this run.
    frames_ply/                Only with --write-ply. One PLY file per frame.

POINT FIELDS
    x y z (float32, sensor frame), intensity (float32),
    t (uint32, nanoseconds from frame start), ring (uint16).
    The t field is important. KISS-ICP uses it to correct motion
    distortion. If the t field is missing, KISS-ICP does not correct it.

POINT LAYOUT (order of the points in each message)
    --point-layout firing   (default) The points are in firing order: column after
                            column, and the beams of one column together. A ray with
                            no return is not in the message.
    --point-layout ouster   The points are in the Ouster order: row after row, and
                            the columns of one row together. A row is one beam. The
                            field ring is the row number (0 is the top beam). The
                            field t is the same for every point of one column, and
                            it rises with the column. The stage 1 flying-pixel
                            filter needs this layout.
    --zero-dropped          Every ray has a point in the message. A ray with no
                            return (miss, dropout, range limit) is written as
                            exactly (0, 0, 0), with intensity 0. Its t and ring are
                            kept. A real Hesai driver does this (about 8 percent of
                            the points). The message then has rows x columns points.
                            With --point-layout ouster this is the full grid of the
                            Ouster driver. The labels of such a point are 0 and its
                            flag is 16.
    Both options change only the order and the number of the points. The returns, the
    noise, and the random numbers are the same as without the options. The message
    stays flat (height 1, width = number of points).
    --rows 64 or 128        The number of beams (rows) of the built-in sensor (default
                            128). With 64, the beams are evenly spaced from +45 to -45
                            degrees (like an OS0-64). Use it with --sensor-meta only
                            if the metadata has the same number of beams.

SENSOR MODEL
    128 beams. Default beam angles are 45 to -45 degrees.
    For exact beam angles, give the real sensor metadata with
    --sensor-meta. Use the JSON from the /ouster/metadata topic.
    The sensor turns during each sweep. The sensor also moves.
    Each column of the sweep uses the pose at its own time.
    This gives the same motion distortion as a real sensor.

NOISE MODEL (set with --noise-preset or the single options)
    range noise      Gaussian. Grows with range and with incidence angle.
    range drift      Slow change of the range bias (--range-drift-mm). Default: none.
    dropouts         Missing returns. More at grazing angles and at long range.
    flying pixels    False points between a near surface and a far surface.
    multipath        Late returns from a second bounce on a shiny surface.
    backscatter      False returns close to the sensor (dust, spray).
    The default values are starting values. They are not measured.
    To set them from real data, use sim_fit_noise.py on one real frame of a flat
    wall. It writes a file for --noise-file.

MATERIALS
    The scan script reads materials.json and baseline.faces.npz (they are next to the
    mesh; make_demo_compartment.py writes them). Each material has a reflectance, a
    roughness, a specular share, and multipliers for the dropouts, the multipath, and
    the noise. A shiny surface (bare steel, wet surface) gives more multipath. Glass
    lets part of the beams through (flag 8). A dark surface (rubber, rust) loses
    weak returns. Use --no-materials to give all surfaces the material "default".
    A mesh without a face data file also has the material "default".

TRAJECTORY (choose one)
    --trajectory FILE   Timed poses. CSV with columns t,x,y,z,yaw_deg
                        or TUM format (t x y z qx qy qz qw).
    --waypoints FILE    CSV with columns x,y. The sensor turns in place,
                        stops, drives straight to the next point, and stops.
                        This copies the QBot stop-and-pivot motion.
    (none)              A rectangular loop inside the mesh bounds.
    --start-offset DX DY DYAW_DEG   Moves and turns the waypoints as a group.
                        It does not work with --trajectory.

MOTION (with --waypoints)
    --motion stop       Stop, turn in place, drive straight, stop (default).
    --motion smooth     The corners are round arcs (--corner-radius). The speed goes
                        up and down with a limit on the acceleration (--accel), and
                        is lower in a curve. The sensor tilts a little with the
                        acceleration (--tilt-gain) and shakes a little
                        (--vibration-deg, --vibration-mm, --vibration-hz). The sensor
                        rests at the start and at the end (--dwell).
                        The shake has its own random numbers (seed + 7919), so the
                        scan noise does not change when you change the shake.
    Check a path before the scan: python sim_check_path.py.

INTERACTIVE MODE
    Run the script with no options, or with --interactive.
    The script asks for the mesh, the output folder, the sensor path,
    the noise preset, and the seed. It shows the mesh size and asks you
    to confirm it. For each file, press Enter to open a file window,
    or type the path. If the file window is not available, type the path.
    The script does not ask for an option that you give on the command line.
    At the end, the script prints the full command for the same run.
    Use this command again for the next scan.
    If you give both --mesh and --output, the script does not ask questions.
    Add --interactive to make it ask the other questions.
    Add --no-prompt to stop all questions (for batch files).

EXAMPLES
    python sim_lidar_from_mesh.py
    python sim_lidar_from_mesh.py --mesh baseline.ply --output sim_baseline
    python sim_lidar_from_mesh.py --mesh damaged.ply --output sim_damaged \\
        --waypoints path.csv --noise-preset high --seed 2
    python sim_lidar_from_mesh.py --mesh room.glb --up-axis y --output sim_a \\
        --sensor-meta metadata.json --max-frames 50
    python sim_lidar_from_mesh.py --mesh baseline.ply --output sim_a \\
        --waypoints waypoints.csv --motion smooth --write-labels --seed 1

Use the same --waypoints file for the baseline run and for the damaged run.
Use a different --seed for each run. Then the noise is independent, as in
two real scans. Use --start-offset to move the start pose a small amount.
A real second scan never starts at exactly the same pose.

Requires:
    pip install numpy scipy open3d trimesh rosbags
    pip install usd-core        (only for USD input)
    pip install plyfile         (only for --write-ply)
"""

import argparse
import json
import math
import sys
import time
from dataclasses import dataclass, asdict
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

# Fixed start time for the bag (seconds). Any positive value works.
BAG_EPOCH_S = 1_700_000_000

# ---------------------------------------------------------------------------
# Mesh loading
# ---------------------------------------------------------------------------

USD_SUFFIXES = {".usd", ".usda", ".usdc", ".usdz"}


def _y_up_to_z_up(vertices):
    """Rotate Y-up coordinates to Z-up. (x, y, z) -> (x, -z, y)."""
    return np.column_stack([vertices[:, 0], -vertices[:, 2], vertices[:, 1]])


def load_usd_mesh(path):
    """Reads all visible meshes from a USD file. Applies the transforms,
    the stage units, and the up axis. Returns (vertices, triangles, up_axis)."""
    try:
        from pxr import Usd, UsdGeom
    except ImportError:
        sys.exit("ERROR: USD input needs usd-core. Run: pip install usd-core")

    stage = Usd.Stage.Open(str(path))
    if not stage:
        sys.exit(f"ERROR: Cannot open USD file: {path}")
    meters_per_unit = UsdGeom.GetStageMetersPerUnit(stage) or 1.0
    up_axis = str(UsdGeom.GetStageUpAxis(stage)).lower()

    all_vertices, all_triangles, offset = [], [], 0
    prim_range = Usd.PrimRange(stage.GetPseudoRoot(), Usd.TraverseInstanceProxies())
    for prim in prim_range:
        if not prim.IsA(UsdGeom.Mesh):
            continue
        imageable = UsdGeom.Imageable(prim)
        if imageable.ComputeVisibility() == UsdGeom.Tokens.invisible:
            continue
        if imageable.ComputePurpose() not in (UsdGeom.Tokens.default_, UsdGeom.Tokens.render):
            continue
        mesh = UsdGeom.Mesh(prim)
        points = mesh.GetPointsAttr().Get()
        counts = mesh.GetFaceVertexCountsAttr().Get()
        indices = mesh.GetFaceVertexIndicesAttr().Get()
        if points is None or counts is None or indices is None:
            continue
        points = np.asarray(points, dtype=np.float64)
        counts = np.asarray(counts, dtype=np.int64)
        indices = np.asarray(indices, dtype=np.int64)

        matrix = np.array(UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(
            Usd.TimeCode.Default()), dtype=np.float64)
        points = points @ matrix[:3, :3] + matrix[3, :3]  # USD uses row vectors

        # Fan triangulation of each polygon.
        tris = []
        cursor = 0
        for count in counts:
            face = indices[cursor:cursor + count]
            for k in range(1, count - 1):
                tris.append((face[0], face[k], face[k + 1]))
            cursor += count
        if not tris:
            continue
        all_vertices.append(points)
        all_triangles.append(np.asarray(tris, dtype=np.int64) + offset)
        offset += len(points)

    if not all_vertices:
        sys.exit(f"ERROR: No visible meshes found in USD file: {path}")
    vertices = np.vstack(all_vertices) * meters_per_unit
    return vertices, np.vstack(all_triangles), up_axis


def load_mesh(path, scale, up_axis):
    """Returns (vertices float64 Nx3, triangles int Mx3) in meters, Z up."""
    path = Path(path)
    if not path.exists():
        sys.exit(f"ERROR: Mesh file not found: {path}")

    if path.suffix.lower() in USD_SUFFIXES:
        vertices, triangles, file_up = load_usd_mesh(path)
        if up_axis == "auto":
            up_axis = file_up
    else:
        try:
            import trimesh
        except ImportError:
            sys.exit("ERROR: Mesh input needs trimesh. Run: pip install trimesh")
        loaded = trimesh.load(str(path), force="scene")
        parts = [g for g in loaded.dump() if isinstance(g, trimesh.Trimesh)]
        if not parts:
            sys.exit(f"ERROR: No triangle mesh found in: {path}")
        mesh = trimesh.util.concatenate(parts)
        vertices = np.asarray(mesh.vertices, dtype=np.float64)
        triangles = np.asarray(mesh.faces, dtype=np.int64)
        if up_axis == "auto":
            up_axis = "z"

    if up_axis == "y":
        vertices = _y_up_to_z_up(vertices)
    vertices = vertices * scale
    if len(triangles) == 0:
        sys.exit("ERROR: The mesh has no triangles.")
    return vertices, triangles


def face_data_file(mesh_path):
    """The face data file of a mesh: baseline.ply -> baseline.faces.npz."""
    return Path(mesh_path).with_suffix(".faces.npz")


def load_face_data(path, n_faces):
    """Reads per-face labels that make_demo_compartment.py writes.
    Returns a dict with part_id, damage_id, material_id (one value for each
    face) and part_names, or None if the file is missing or does not fit."""
    path = Path(path)
    if not path.is_file():
        return None
    try:
        with np.load(path, allow_pickle=False) as data:
            result = {key: np.asarray(data[key]) for key in data.files}
    except (OSError, ValueError) as error:
        print(f"  WARNING: Cannot read the face data {path}: {error}. It is ignored.")
        return None
    for key in ("part_id", "damage_id", "material_id"):
        if key not in result or len(result[key]) != n_faces:
            print(f"  WARNING: The face data {path} does not fit the mesh "
                  f"({n_faces} faces). It is ignored.")
            return None
    return result


# ---------------------------------------------------------------------------
# Sensor model
# ---------------------------------------------------------------------------

@dataclass
class SensorModel:
    altitudes_deg: np.ndarray        # (B,) beam elevation angles, top beam first
    azimuth_offsets_deg: np.ndarray  # (B,) beam azimuth offsets
    columns: int = 1024
    rate_hz: float = 10.0
    beam_origin_offset_m: float = 0.02767   # lidar origin to beam origin
    min_range_m: float = 0.3
    max_range_m: float = 50.0

    @property
    def beams(self):
        return len(self.altitudes_deg)

    @property
    def period_s(self):
        return 1.0 / self.rate_hz


ROWS_CHOICES = (64, 128)
POINT_LAYOUTS = ("firing", "ouster")


def default_sensor(rows=128):
    """OS0-128 with evenly spaced beams. Use --sensor-meta for exact angles.
    rows=64 gives 64 evenly spaced beams over the same field of view."""
    return SensorModel(
        altitudes_deg=np.linspace(45.0, -45.0, rows),
        azimuth_offsets_deg=np.zeros(rows),
    )


def sensor_from_metadata(path):
    """Reads beam angles and columns from an Ouster metadata JSON file."""
    with open(path, "r", encoding="utf-8") as handle:
        meta = json.load(handle)
    intr = meta.get("beam_intrinsics", meta)
    alt = intr.get("beam_altitude_angles")
    azi = intr.get("beam_azimuth_angles")
    if alt is None or azi is None:
        sys.exit(f"ERROR: No beam angles found in metadata file: {path}")
    sensor = SensorModel(altitudes_deg=np.asarray(alt, dtype=np.float64),
                         azimuth_offsets_deg=np.asarray(azi, dtype=np.float64))
    offset_mm = intr.get("lidar_origin_to_beam_origin_mm",
                         meta.get("lidar_origin_to_beam_origin_mm"))
    if offset_mm is not None:
        sensor.beam_origin_offset_m = float(offset_mm) / 1000.0
    fmt = meta.get("lidar_data_format", {})
    if "columns_per_frame" in fmt:
        sensor.columns = int(fmt["columns_per_frame"])
    mode = str(meta.get("config_params", {}).get("lidar_mode", meta.get("lidar_mode", "")))
    if "x" in mode:
        try:
            sensor.rate_hz = float(mode.split("x")[1])
        except ValueError:
            pass
    return sensor


# ---------------------------------------------------------------------------
# Trajectory
# ---------------------------------------------------------------------------

class Trajectory:
    """Timed sensor poses. Linear position, spherical rotation interpolation."""

    def __init__(self, times, positions, rotation):
        times = np.asarray(times, dtype=np.float64)
        if np.any(np.diff(times) <= 0):
            raise ValueError("Trajectory times must increase.")
        self.times = times
        self.positions = np.asarray(positions, dtype=np.float64)
        self.rotation = rotation
        self._slerp = Slerp(times, rotation)

    @property
    def duration(self):
        return float(self.times[-1] - self.times[0])

    def pose_at(self, query):
        query = np.clip(np.asarray(query, dtype=np.float64), self.times[0], self.times[-1])
        pos = np.column_stack([np.interp(query, self.times, self.positions[:, k])
                               for k in range(3)])
        return pos, self._slerp(query)


def _yaw_rotation(yaw_rad):
    """Rotations about Z for an array of yaw angles in radians."""
    yaw_rad = np.asarray(yaw_rad, dtype=np.float64)
    return Rotation.from_rotvec(np.column_stack([np.zeros_like(yaw_rad),
                                                 np.zeros_like(yaw_rad), yaw_rad]))


def _wrap_pi(angle):
    return (angle + math.pi) % (2.0 * math.pi) - math.pi


def trajectory_from_waypoints(waypoints_xy, z, speed, turn_rate_deg, dwell_s):
    """Stop-and-pivot motion. Turn in place, stop, drive straight, stop."""
    wps = np.asarray(waypoints_xy, dtype=np.float64)
    if len(wps) < 2:
        raise ValueError("At least two waypoints are necessary.")
    turn_rate = math.radians(turn_rate_deg)
    first = wps[1] - wps[0]
    yaw = math.atan2(first[1], first[0])

    t = 0.0
    times, pos, yaws = [t], [(wps[0][0], wps[0][1], z)], [yaw]

    def add(dt, p, y):
        nonlocal t
        if dt <= 0:
            return
        t += dt
        times.append(t)
        pos.append(p)
        yaws.append(y)

    here = (wps[0][0], wps[0][1], z)
    add(dwell_s, here, yaw)
    for target in wps[1:]:
        delta = target - np.array(here[:2])
        dist = float(np.hypot(*delta))
        if dist < 1e-6:
            continue
        heading = math.atan2(delta[1], delta[0])
        dyaw = _wrap_pi(heading - yaw)
        if abs(dyaw) > 1e-6:
            steps = max(1, math.ceil(abs(dyaw) / (math.pi / 2)))  # keep each slerp step < 90 deg
            for _ in range(steps):
                step = dyaw / steps
                yaw += step
                add(abs(step) / turn_rate, here, yaw)
        add(dwell_s, here, yaw)
        here = (target[0], target[1], z)
        add(dist / speed, here, yaw)
        add(dwell_s, here, yaw)

    rot = _yaw_rotation(np.asarray(yaws))
    return Trajectory(times, pos, rot)


# ---------------------------------------------------------------------------
# Smooth motion
# ---------------------------------------------------------------------------
# --motion smooth drives the waypoints as one smooth path: the corners are arcs, the speed
# goes up and down with a limit on the acceleration, and the sensor tilts a little with
# the acceleration and shakes a little. (--motion stop is the first version: stop, turn in
# place, drive straight, stop.)

MOTION_STYLES = ("stop", "smooth")
SMOOTH_STEP_S = 0.005              # time step of the smooth trajectory (200 Hz)
MIN_CURVE_SPEED_MPS = 0.05


def _fillet_path(waypoints, radius, step=0.02):
    """The waypoints as a path with round corners.
    Returns arrays: s (distance along the path), xy, heading (rad), curvature (1/m, positive
    for a left turn). A corner has the radius, or less if the lines are short."""
    pts = np.asarray(waypoints, dtype=np.float64)
    keep = [0]
    for i in range(1, len(pts)):                                   # no repeated points
        if np.hypot(*(pts[i] - pts[keep[-1]])) > 1e-6:
            keep.append(i)
    pts = pts[keep]
    if len(pts) < 2:
        raise ValueError("At least two different waypoints are necessary.")
    n = len(pts)
    lengths = np.hypot(*(pts[1:] - pts[:-1]).T)
    directions = (pts[1:] - pts[:-1]) / lengths[:, None]
    # Cut for each inner corner: tangent length and arc radius.
    cut = np.zeros(n)
    arc_radius = np.zeros(n)
    turn = np.zeros(n)
    for i in range(1, n - 1):
        d_in, d_out = directions[i - 1], directions[i]
        cross = d_in[0] * d_out[1] - d_in[1] * d_out[0]
        angle = math.atan2(cross, float(np.dot(d_in, d_out)))     # signed turn, -pi..pi
        if abs(angle) < 1e-3:
            continue
        # a corner can use half of each line (a line has a corner at both ends)
        room_in = lengths[i - 1] * (1.0 if i == 1 else 0.5)
        room_out = lengths[i] * (1.0 if i == n - 2 else 0.5)
        tangent = min(radius * math.tan(abs(angle) / 2), room_in, room_out)
        tangent = max(tangent, 1e-3)
        cut[i], turn[i] = tangent, angle
        arc_radius[i] = tangent / math.tan(abs(angle) / 2)

    s_list, xy_list, heading_list, curvature_list = [], [], [], []
    travelled = 0.0

    def add_line(a, b, heading):
        nonlocal travelled
        length = float(np.hypot(*(b - a)))
        count = max(1, int(math.ceil(length / step)))
        for k in range(count):
            f = k / count
            s_list.append(travelled + f * length)
            xy_list.append(a + f * (b - a))
            heading_list.append(heading)
            curvature_list.append(0.0)
        travelled += length

    def add_arc(centre, r, start_angle, sweep):
        nonlocal travelled
        length = abs(sweep) * r
        count = max(2, int(math.ceil(length / step)))
        for k in range(count):
            f = k / count
            a = start_angle + sweep * f
            s_list.append(travelled + f * length)
            xy_list.append(centre + r * np.array([math.cos(a), math.sin(a)]))
            heading_list.append(a + math.copysign(math.pi / 2, sweep))
            curvature_list.append(math.copysign(1.0 / r, sweep))
        travelled += length

    here = pts[0]
    for i in range(1, n):
        d = directions[i - 1]
        heading = math.atan2(d[1], d[0])
        line_end = pts[i] - d * cut[i] if i < n - 1 else pts[i]
        add_line(here, line_end, heading)
        if i < n - 1 and cut[i] > 0:
            r = arc_radius[i]
            side = math.copysign(1.0, turn[i])
            normal = np.array([-d[1], d[0]]) * side                # to the centre of the arc
            centre = line_end + normal * r
            start_angle = math.atan2(*(line_end - centre)[::-1])
            add_arc(centre, r, start_angle, turn[i])
            here = pts[i] + directions[i] * cut[i]
        else:
            here = line_end
    s_list.append(travelled)
    xy_list.append(pts[-1])
    last_d = directions[-1]
    heading_list.append(math.atan2(last_d[1], last_d[0]))
    curvature_list.append(0.0)
    heading = np.unwrap(np.asarray(heading_list))
    return (np.asarray(s_list), np.asarray(xy_list), heading, np.asarray(curvature_list))


def _speed_profile(s, curvature, v_max, accel):
    """Speed along the path. Stops at both ends. The speed in a curve is limited so that
    the sideways acceleration is at most accel. The acceleration along the path is at
    most accel. Returns v (m/s) at each s."""
    kappa = np.abs(curvature)
    with np.errstate(divide="ignore"):
        limit = np.where(kappa > 1e-9, np.sqrt(accel / np.maximum(kappa, 1e-9)), v_max)
    limit = np.clip(limit, MIN_CURVE_SPEED_MPS, v_max)
    v2 = limit ** 2
    v2[0], v2[-1] = 0.0, 0.0
    ds = np.diff(s)
    for i in range(1, len(s)):                                     # forward: the speed can grow
        v2[i] = min(v2[i], v2[i - 1] + 2 * accel * ds[i - 1])
    for i in range(len(s) - 2, -1, -1):                            # backward: the speed can fall
        v2[i] = min(v2[i], v2[i + 1] + 2 * accel * ds[i])
    return np.sqrt(v2)


def _bandpass_noise(rng, count, centre_hz, step_s):
    """Random numbers with most energy near centre_hz. Mean 0, RMS 1."""
    from scipy.signal import butter, sosfiltfilt
    nyquist = 0.5 / step_s
    low, high = max(0.3 * centre_hz, 0.1), min(2.0 * centre_hz, 0.9 * nyquist)
    sos = butter(2, [low / nyquist, high / nyquist], btype="band", output="sos")
    padded = rng.normal(size=count + 400)
    filtered = sosfiltfilt(sos, padded)[200:200 + count]
    return filtered / max(float(np.std(filtered)), 1e-12)


def trajectory_smooth(waypoints_xy, z, speed, accel, corner_radius, dwell_s, tilt_gain_deg,
                      vibration_deg, vibration_mm, vibration_hz, seed):
    """A smooth trajectory (see Smooth motion above). Returns a Trajectory."""
    s, xy, heading, curvature = _fillet_path(waypoints_xy, corner_radius)
    v = _speed_profile(s, curvature, speed, accel)
    ds = np.diff(s)
    dt = np.where(v[:-1] + v[1:] > 1e-9, 2 * ds / np.maximum(v[:-1] + v[1:], 1e-9), 0.0)
    # The first and the last step start or end at rest: use the exact time for constant acceleration.
    dt[0] = math.sqrt(2 * ds[0] / accel) if v[0] == 0 and v[1] > 0 else dt[0]
    dt[-1] = math.sqrt(2 * ds[-1] / accel) if v[-1] == 0 and v[-2] > 0 else dt[-1]
    t_path = np.concatenate([[0.0], np.cumsum(dt)])
    duration_move = float(t_path[-1])

    total = dwell_s + duration_move + dwell_s
    times = np.arange(0.0, total + 1e-9, SMOOTH_STEP_S)
    move_t = np.clip(times - dwell_s, 0.0, duration_move)
    # Position along the path as a function of time: a cubic Hermite curve through (t, s) with the
    # speed v at each node. The speed is then continuous (no steps) and is zero at both ends.
    from scipy.interpolate import CubicHermiteSpline
    keep = np.concatenate([[True], np.diff(t_path) > 1e-9])
    along = CubicHermiteSpline(t_path[keep], s[keep], v[keep])
    s_t = np.clip(along(move_t), s[0], s[-1])
    x = np.interp(s_t, s, xy[:, 0])
    y = np.interp(s_t, s, xy[:, 1])
    yaw = np.interp(s_t, s, heading)
    kappa_t = np.interp(s_t, s, curvature)
    v_t = np.maximum(along(move_t, 1), 0.0)
    v_t[(times < dwell_s) | (times > dwell_s + duration_move)] = 0.0

    # Accelerations. The acceleration along the path is smoothed over 0.25 s.
    a_long = np.gradient(v_t, SMOOTH_STEP_S)
    window = max(1, int(0.25 / SMOOTH_STEP_S))
    kernel = np.ones(window) / window
    a_long = np.convolve(np.pad(a_long, window, mode="edge"), kernel, mode="same")[window:-window]
    a_lat = v_t ** 2 * kappa_t                                     # positive when turning left

    rng = np.random.default_rng(seed + 7919)                       # separate from the scan noise
    moving = np.clip(v_t / 0.2, 0.0, 1.0)
    shake = 0.2 + 0.8 * moving
    pitch = -math.radians(tilt_gain_deg) * a_long
    roll = math.radians(tilt_gain_deg) * a_lat
    if vibration_deg > 0:
        pitch = pitch + math.radians(vibration_deg) * shake * _bandpass_noise(rng, len(times), vibration_hz, SMOOTH_STEP_S)
        roll = roll + math.radians(vibration_deg) * shake * _bandpass_noise(rng, len(times), vibration_hz, SMOOTH_STEP_S)
    height = np.full(len(times), z)
    if vibration_mm > 0:
        height = height + vibration_mm / 1000.0 * shake * _bandpass_noise(rng, len(times), vibration_hz, SMOOTH_STEP_S)

    rotation = Rotation.from_euler("ZYX", np.column_stack([yaw, pitch, roll]))
    return Trajectory(times, np.column_stack([x, y, height]), rotation)


def load_trajectory_file(path):
    """CSV or TUM file. 5 columns: t,x,y,z,yaw_deg. 8 columns: TUM."""
    rows = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip().replace(",", " ")
            if not line or line.startswith("#"):
                continue
            try:
                rows.append([float(v) for v in line.split()])
            except ValueError:
                continue  # header line
    data = np.asarray(rows, dtype=np.float64)
    if data.ndim != 2 or data.shape[1] not in (5, 8):
        sys.exit("ERROR: Trajectory file must have 5 columns (t,x,y,z,yaw_deg) "
                 "or 8 columns (TUM: t x y z qx qy qz qw).")
    if data.shape[1] == 5:
        rotation = _yaw_rotation(np.radians(data[:, 4]))
    else:
        rotation = Rotation.from_quat(data[:, 4:8])  # TUM order is x y z w
    return Trajectory(data[:, 0] - data[0, 0], data[:, 1:4], rotation)


def load_waypoint_file(path):
    rows = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip().replace(",", " ")
            if not line or line.startswith("#"):
                continue
            try:
                values = [float(v) for v in line.split()]
            except ValueError:
                continue
            if len(values) >= 2:
                rows.append(values[:2])
    if len(rows) < 2:
        sys.exit("ERROR: Waypoint file needs at least two x,y rows.")
    return np.asarray(rows)


def offset_waypoints(wps, dx, dy, dyaw_deg):
    """Turns the waypoints about the first waypoint, then moves them."""
    angle = math.radians(dyaw_deg)
    c, s = math.cos(angle), math.sin(angle)
    rot = np.array([[c, -s], [s, c]])
    origin = wps[0]
    return origin + (wps - origin) @ rot.T + np.array([dx, dy])


def default_loop(vertices, inset_fraction=0.25):
    """A rectangular loop inside the mesh bounds."""
    lo = vertices.min(axis=0)
    hi = vertices.max(axis=0)
    margin = (hi[:2] - lo[:2]) * inset_fraction
    x0, y0 = lo[:2] + margin
    x1, y1 = hi[:2] - margin
    return np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]])


# ---------------------------------------------------------------------------
# Noise model
# ---------------------------------------------------------------------------

NOISE_PRESETS = {
    "none":   dict(range_sigma=0.0,   range_sigma_per_m=0.0,    dropout_base=0.0,
                   dropout_grazing=0.0, flying_prob=0.0,  multipath_prob=0.0,
                   backscatter_rate=0.0),
    "low":    dict(range_sigma=0.005, range_sigma_per_m=0.0002, dropout_base=0.002,
                   dropout_grazing=0.3, flying_prob=0.15, multipath_prob=0.0005,
                   backscatter_rate=2e-5),
    "medium": dict(range_sigma=0.010, range_sigma_per_m=0.0005, dropout_base=0.005,
                   dropout_grazing=0.6, flying_prob=0.30, multipath_prob=0.002,
                   backscatter_rate=1e-4),
    "high":   dict(range_sigma=0.020, range_sigma_per_m=0.0010, dropout_base=0.010,
                   dropout_grazing=0.8, flying_prob=0.50, multipath_prob=0.005,
                   backscatter_rate=3e-4),
}


@dataclass
class NoiseModel:
    range_sigma: float          # m, constant part of range noise
    range_sigma_per_m: float    # m per m of range
    dropout_base: float         # probability, all returns
    dropout_grazing: float      # probability at 88 deg incidence
    flying_prob: float          # probability at a depth edge
    multipath_prob: float       # probability per return
    backscatter_rate: float     # false returns per ray
    incidence_noise_cap: float = 3.0   # maximum noise gain from incidence angle
    dropout_far: float = 0.05          # extra probability at maximum range
    flying_edge_abs: float = 0.15      # m, depth step that counts as an edge
    flying_edge_rel: float = 0.05      # fraction of range added to the step
    backscatter_max_range: float = 1.5  # m


def apply_multipath(o3d, scene, t, normals, origins, dirs, prob, rng):
    """Adds the second-bounce path length to a few returns."""
    if not np.any(np.asarray(prob) > 0):
        return
    selected = np.isfinite(t) & (rng.random(t.shape) < prob)
    ij = np.nonzero(selected)
    if len(ij[0]) == 0:
        return
    d = dirs[ij]
    n = normals[ij].astype(np.float64)
    hit = origins[ij] + d * t[ij][:, None]
    facing = np.sign(-(n * d).sum(axis=1))
    facing[facing == 0] = 1.0
    n = n * facing[:, None]
    reflected = d - 2.0 * (d * n).sum(axis=1)[:, None] * n
    start = hit + n * 1e-3
    rays = np.hstack([start, reflected]).astype(np.float32)
    ans = scene.cast_rays(o3d.core.Tensor(rays))
    t2 = ans["t_hit"].numpy()
    ok = np.isfinite(t2)
    t[ij[0][ok], ij[1][ok]] += t2[ok]


def beam_neighbors(altitudes_deg, azimuth_offsets_deg, max_azimuth_step_deg=0.5):
    """For each beam, the nearest beam above and below that points in the same
    horizontal direction. Beams that are staggered in azimuth are not neighbors.
    Returns two index arrays. The value -1 means there is no neighbor."""
    alt = np.asarray(altitudes_deg, dtype=np.float64)
    azi = np.asarray(azimuth_offsets_deg, dtype=np.float64)
    order = np.argsort(-alt)                    # top beam first
    up = np.full(len(alt), -1, dtype=np.int64)
    down = np.full(len(alt), -1, dtype=np.int64)
    for rank, b in enumerate(order):
        for k in range(rank - 1, -1, -1):
            if abs(azi[order[k]] - azi[b]) <= max_azimuth_step_deg:
                up[b] = order[k]
                break
        for k in range(rank + 1, len(order)):
            if abs(azi[order[k]] - azi[b]) <= max_azimuth_step_deg:
                down[b] = order[k]
                break
    return up, down


def apply_flying_pixels(t, noise, rng, neighbors=None):
    """Moves some depth-edge returns to a range between the two surfaces.
    t has shape (columns, beams). A miss is NaN.
    A return is on a depth edge when one neighbor is far away in range and the
    neighbor on the other side is not. A slanted flat wall does not give this."""
    if noise.flying_prob <= 0:
        return t
    width, beams = t.shape
    if neighbors is None:
        neighbors = beam_neighbors(np.linspace(45.0, -45.0, beams), np.zeros(beams))
    up, down = neighbors
    safe_up, safe_down = np.where(up < 0, 0, up), np.where(down < 0, 0, down)
    n_up = np.where((up >= 0)[None, :], t[:, safe_up], np.nan)
    n_down = np.where((down >= 0)[None, :], t[:, safe_down], np.nan)
    pairs = ((np.roll(t, 1, axis=0), np.roll(t, -1, axis=0)), (n_up, n_down))
    best_diff = np.zeros_like(t)
    best_neighbor = np.full_like(t, np.nan)
    for first, second in pairs:
        for neighbor, opposite in ((first, second), (second, first)):
            diff = np.nan_to_num(np.abs(neighbor - t), nan=0.0)
            diff_opposite = np.nan_to_num(np.abs(opposite - t), nan=0.0)
            better = (diff > best_diff) & (diff > 2.0 * diff_opposite)
            best_diff = np.where(better, diff, best_diff)
            best_neighbor = np.where(better, neighbor, best_neighbor)
    threshold = noise.flying_edge_abs + noise.flying_edge_rel * np.nan_to_num(t, nan=0.0)
    edge = (best_diff > threshold) & np.isfinite(t)
    chosen = edge & (rng.random(t.shape) < noise.flying_prob)
    blend = rng.uniform(0.15, 0.85, t.shape)
    out = t.copy()
    out[chosen] = t[chosen] + blend[chosen] * (best_neighbor[chosen] - t[chosen])
    return out


# ---------------------------------------------------------------------------
# Frame simulation
# ---------------------------------------------------------------------------

# Bits of the per-point "flag" label. 0 means a true return (with range noise only).
FLAG_FLYING = 1        # moved between two surfaces (flying pixel)
FLAG_MULTIPATH = 2     # longer range from a second bounce
FLAG_BACKSCATTER = 4   # false return close to the sensor (no surface behind it)
FLAG_THROUGH = 8       # real return from the surface behind glass (the beam went through)
FLAG_DROPPED = 16      # no return. The point is written as (0, 0, 0) (--zero-dropped only)

SIGNAL_FLOOR = 0.03          # signal level below which a weak return can be lost
THROUGH_ATTENUATION = 0.7    # intensity factor for a return from behind glass
ROUGHNESS_SIGMA_M = 0.008    # range noise of a surface with roughness 1


DEFAULT_MATERIAL = dict(id=0, name="default", reflectance=0.70, roughness=0.0, specular=0.0,
                        dropout_mult=1.0, multipath_mult=1.0, noise_mult=1.0,
                        transmission=0.0, signal_dropout=False)


def load_material_table(path):
    """Reads materials.json (make_demo_compartment.py writes it). Returns a list of dicts."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            table = json.load(handle)["materials"]
        table = sorted(table, key=lambda m: int(m["id"]))
        for number, material in enumerate(table):
            if int(material["id"]) != number:
                raise ValueError("the material numbers must be 0, 1, 2, ... without gaps")
            for key in DEFAULT_MATERIAL:
                material.setdefault(key, DEFAULT_MATERIAL[key])
        return table
    except (OSError, KeyError, ValueError, TypeError) as error:
        sys.exit(f"ERROR: Cannot read the material table {path}: {error}")


def material_arrays(table):
    """Arrays of the material values. The index is the material number."""
    def column(key):
        return np.array([float(m[key]) for m in table], dtype=np.float64)
    return {"reflectance": column("reflectance"), "specular": column("specular"),
            "sigma_surface": column("roughness") * ROUGHNESS_SIGMA_M,
            "dropout_mult": column("dropout_mult"), "multipath_mult": column("multipath_mult"),
            "noise_mult": column("noise_mult"), "transmission": column("transmission"),
            "signal_dropout": np.array([1.0 if m["signal_dropout"] else 0.0 for m in table])}


def material_model_needed(table, face_data):
    """The material model is on if a face has a material other than the default, or if the
    table changes the default material."""
    if face_data is None or table is None:
        return False
    changed = any(abs(float(table[0][k]) - float(DEFAULT_MATERIAL[k])) > 1e-12
                  for k in DEFAULT_MATERIAL if k not in ("id", "name", "signal_dropout")) \
        or bool(table[0]["signal_dropout"]) != DEFAULT_MATERIAL["signal_dropout"]
    return changed or bool(np.any(np.asarray(face_data["material_id"]) != 0))

class Simulator:
    def __init__(self, vertices, triangles, sensor, noise, static_sweep, rng,
                 face_data=None, want_labels=False, materials=None, range_drift_m=0.0,
                 drift_seed=0, point_layout="firing", zero_dropped=False):
        import open3d as o3d
        self.o3d = o3d
        self.sensor = sensor
        self.noise = noise
        self.static_sweep = static_sweep
        self.rng = rng
        self.face_data = face_data
        self.want_labels = want_labels
        if point_layout not in POINT_LAYOUTS:
            raise ValueError(f"point_layout must be one of {POINT_LAYOUTS}.")
        self.row_major = point_layout == "ouster"      # row after row (see POINT LAYOUT)
        self.zero_dropped = bool(zero_dropped)         # no return -> a point at (0, 0, 0)

        # Materials. The material model is on only if the faces have materials other
        # than the default, or if the table changes the default material.
        self.mat = None
        self.has_transmission = False
        if face_data is not None and materials is not None:
            self.mat = material_arrays(materials)
            self.face_material = np.asarray(face_data["material_id"], dtype=np.int64)
            if self.face_material.max(initial=0) >= len(self.mat["reflectance"]):
                sys.exit("ERROR: The mesh uses a material number that the material table "
                         "does not have.")
            used = np.unique(self.face_material)
            self.has_transmission = bool(np.any(self.mat["transmission"][used] > 0))
        self.mat_active = self.mat is not None

        # Slow change of the range bias (temperature drift). It has its own random
        # generator, so the other noise does not change.
        self.range_drift_m = range_drift_m
        self.drift_rng = np.random.default_rng(drift_seed + 7919)
        self.range_bias = 0.0

        self.scene = o3d.t.geometry.RaycastingScene()
        self.scene.add_triangles(
            o3d.core.Tensor(vertices.astype(np.float32)),
            o3d.core.Tensor(triangles.astype(np.uint32)))

        width, beams = sensor.columns, sensor.beams
        col = np.arange(width)
        enc = 2.0 * np.pi * (1.0 - col / width)                       # encoder angle
        psi = enc[:, None] - np.radians(sensor.azimuth_offsets_deg)[None, :]
        phi = np.radians(sensor.altitudes_deg)[None, :] * np.ones((width, 1))
        self.dir_local = np.stack([np.cos(phi) * np.cos(psi),
                                   np.cos(phi) * np.sin(psi),
                                   np.sin(phi)], axis=-1)               # (W, B, 3)
        n = sensor.beam_origin_offset_m
        self.origin_local = np.stack([n * np.cos(enc), n * np.sin(enc),
                                      np.zeros(width)], axis=-1)        # (W, 3)
        self.column_time = col / width * sensor.period_s                # (W,)
        self.column_time_ns = (self.column_time * 1e9).astype(np.uint32)
        self.ring = np.broadcast_to(np.arange(beams, dtype=np.uint16), (width, beams))
        self.neighbors = beam_neighbors(sensor.altitudes_deg, sensor.azimuth_offsets_deg)

    def apply_transmission(self, t, normals, face, origins, dirs, mat):
        """Some beams go through a transmissive surface (glass). They return from the
        surface behind it, or not at all. Changes t, normals, and face in place.
        Returns a mask of the returns that come from behind a surface."""
        o3d, rng = self.o3d, self.rng
        chance = self.mat["transmission"][mat]
        selected = np.isfinite(t) & (chance > 0) & (rng.random(t.shape) < chance)
        through = np.zeros(t.shape, dtype=bool)
        index = np.nonzero(selected)
        if len(index[0]) == 0:
            return through
        d = dirs[index]
        start = origins[index] + d * (t[index] + 1e-3)[:, None]
        ans = self.scene.cast_rays(o3d.core.Tensor(np.hstack([start, d]).astype(np.float32)))
        t2 = ans["t_hit"].numpy().astype(np.float64)
        ok = np.isfinite(t2)
        lost = tuple(a[~ok] for a in index)
        found = tuple(a[ok] for a in index)
        t[lost] = np.nan                                   # nothing behind the glass
        t[found] = t[found] + 1e-3 + t2[ok]
        normals[found] = ans["primitive_normals"].numpy()[ok]
        face[found] = ans["primitive_ids"].numpy()[ok].astype(np.int64)
        through[found] = True
        return through

    def simulate_frame(self, trajectory, t_frame):
        sensor, noise, rng = self.sensor, self.noise, self.rng
        width, beams = sensor.columns, sensor.beams

        # Pose of every column. With --static-sweep every column uses the frame start.
        if self.static_sweep:
            pos, rot = trajectory.pose_at(np.full(width, t_frame))
        else:
            pos, rot = trajectory.pose_at(t_frame + self.column_time)
        matrices = rot.as_matrix()                                       # (W, 3, 3)

        dirs = np.einsum("wab,wcb->wca", matrices, self.dir_local)       # (W, B, 3)
        origins = pos + np.einsum("wab,wb->wa", matrices, self.origin_local)
        origins_full = np.broadcast_to(origins[:, None, :], (width, beams, 3))

        rays = np.concatenate([origins_full, dirs], axis=-1).reshape(-1, 6).astype(np.float32)
        ans = self.scene.cast_rays(self.o3d.core.Tensor(rays))
        t = ans["t_hit"].numpy().reshape(width, beams).astype(np.float64)
        normals = ans["primitive_normals"].numpy().reshape(width, beams, 3)
        t[~np.isfinite(t)] = np.nan
        n_hit_true = int(np.isfinite(t).sum())

        track = self.want_labels or self.mat_active
        through = None
        if track:
            face = ans["primitive_ids"].numpy().reshape(width, beams).astype(np.int64)
            flags = np.zeros((width, beams), dtype=np.uint8)
            if self.mat_active and self.has_transmission:
                normals = normals.copy()
                hit_now = np.isfinite(t)
                first_material = np.where(hit_now, self.face_material[np.where(hit_now, face, 0)], 0)
                through = self.apply_transmission(t, normals, face, origins_full, dirs,
                                                  first_material)
                flags[through] |= FLAG_THROUGH
            hit_face = np.isfinite(t)
            safe_face = np.where(hit_face, face, 0)
            t_hit = t.copy()
            if self.mat_active:
                mat = np.where(hit_face, self.face_material[safe_face], 0)

        # Incidence angle at the hit.
        cos_inc = np.abs(np.einsum("wbc,wbc->wb", normals.astype(np.float64), dirs))
        cos_inc = np.clip(np.nan_to_num(cos_inc, nan=1.0), 0.0, 1.0)

        # 1. Multipath: longer range on a few returns.
        multipath_prob = (noise.multipath_prob * self.mat["multipath_mult"][mat]
                          if self.mat_active else noise.multipath_prob)
        apply_multipath(self.o3d, self.scene, t, normals, origins_full, dirs,
                        multipath_prob, rng)
        if self.want_labels or self.mat_active:
            moved = np.isfinite(t) & np.isfinite(t_hit) & (t != t_hit)
            flags[moved] |= FLAG_MULTIPATH

        # 2. Range noise. Grows with range and with incidence angle.
        sigma = noise.range_sigma + noise.range_sigma_per_m * np.nan_to_num(t, nan=0.0)
        gain = np.clip(1.0 / np.maximum(cos_inc, 1e-3), 1.0, noise.incidence_noise_cap)
        if self.mat_active:
            spread = np.sqrt((sigma * gain * self.mat["noise_mult"][mat]) ** 2
                             + self.mat["sigma_surface"][mat] ** 2)
            t = t + rng.normal(0.0, 1.0, t.shape) * spread
        else:
            t = t + rng.normal(0.0, 1.0, t.shape) * sigma * gain
        if self.range_drift_m > 0:
            self.range_bias += self.drift_rng.normal(0.0, self.range_drift_m * math.sqrt(sensor.period_s))
            t = t + self.range_bias

        # 3. Flying pixels at depth edges.
        t_before_flying = t
        t = apply_flying_pixels(t, noise, rng, self.neighbors)
        if track and t is not t_before_flying:
            moved = np.isfinite(t) & np.isfinite(t_before_flying) & (t != t_before_flying)
            flags[moved] |= FLAG_FLYING

        # 4. Dropouts.
        incidence_deg = np.degrees(np.arccos(cos_inc))
        grazing = np.clip((incidence_deg - 60.0) / (88.0 - 60.0), 0.0, 1.0) ** 2
        far = (np.nan_to_num(t, nan=0.0) / sensor.max_range_m) ** 2
        range_now = np.nan_to_num(t, nan=0.0)
        if self.mat_active:
            m = self.mat
            reflectance = m["reflectance"][mat] * ((1.0 - m["specular"][mat])
                                                   + m["specular"][mat] * cos_inc ** 8)
            signal = reflectance * cos_inc / (1.0 + (range_now / 10.0) ** 2)
            weak = np.clip((SIGNAL_FLOOR - signal) / SIGNAL_FLOOR, 0.0, 1.0) ** 2
            p_drop = ((noise.dropout_base + noise.dropout_grazing * grazing
                       + noise.dropout_far * far) * m["dropout_mult"][mat]
                      + m["signal_dropout"][mat] * 0.9 * weak)
        else:
            p_drop = noise.dropout_base + noise.dropout_grazing * grazing + noise.dropout_far * far
        t[rng.random(t.shape) < p_drop] = np.nan

        # 5. Backscatter: false returns near the sensor.
        if self.mat_active:
            intensity = 255.0 * np.clip(reflectance * cos_inc
                                        / (1.0 + (np.nan_to_num(t, nan=0.0) / 10.0) ** 2)
                                        + rng.normal(0.0, 0.02, t.shape), 0.0, 1.0)
            if through is not None:
                intensity = np.where(through, intensity * THROUGH_ATTENUATION, intensity)
        else:
            intensity = 255.0 * np.clip(0.7 * cos_inc / (1.0 + (np.nan_to_num(t, nan=0.0) / 10.0) ** 2)
                                        + rng.normal(0.0, 0.02, t.shape), 0.0, 1.0)
        n_backscatter = rng.poisson(noise.backscatter_rate * width * beams)
        if n_backscatter > 0:
            wi = rng.integers(0, width, n_backscatter)
            bi = rng.integers(0, beams, n_backscatter)
            t[wi, bi] = rng.uniform(sensor.min_range_m, noise.backscatter_max_range, n_backscatter)
            intensity[wi, bi] = rng.uniform(1.0, 15.0, n_backscatter)
            if track:
                flags[wi, bi] = FLAG_BACKSCATTER
                hit_face[wi, bi] = False

        # 6. Range limits. The reported range includes the beam origin offset.
        reported = t + sensor.beam_origin_offset_m
        valid = np.isfinite(t) & (reported >= sensor.min_range_m) & (reported <= sensor.max_range_m)

        # Points in the sensor frame at the time of each column.
        points = self.origin_local[:, None, :] + t[..., None] * self.dir_local
        stamps = np.broadcast_to(self.column_time_ns[:, None], (width, beams))

        # Which rays go into the message, and in which order (see POINT LAYOUT at the top).
        # The default is the valid returns only, in firing order (column after column).
        # --zero-dropped keeps every ray. --point-layout ouster goes row after row.
        select = np.ones((width, beams), dtype=bool) if self.zero_dropped else valid
        if self.zero_dropped:
            dropped = ~valid
            points = np.where(dropped[..., None], 0.0, points)     # exactly (0, 0, 0)
            intensity = np.where(dropped, 0.0, intensity)

        def message_order(array):
            """An array with the shape (columns, beams, ...) in the order of the message."""
            if self.row_major:
                return np.swapaxes(array, 0, 1)[select.T]
            return array[select]

        info = {"rays": width * beams, "true_hits": n_hit_true, "points": int(valid.sum()),
                "dropped": int((~valid).sum()), "real": message_order(valid)}
        if self.want_labels:
            fd = self.face_data
            zeros16 = np.zeros((width, beams), dtype=np.uint16)
            if fd is not None:
                part = np.where(hit_face, fd["part_id"][safe_face], zeros16).astype(np.uint16)
                damage = np.where(hit_face, fd["damage_id"][safe_face], zeros16).astype(np.uint16)
                material = np.where(hit_face, fd["material_id"][safe_face], 0).astype(np.uint8)
            else:
                part, damage = zeros16, zeros16
                material = np.zeros((width, beams), dtype=np.uint8)
            if self.zero_dropped:           # a point with no return has no part, damage, or material
                part = np.where(valid, part, 0).astype(np.uint16)
                damage = np.where(valid, damage, 0).astype(np.uint16)
                material = np.where(valid, material, 0).astype(np.uint8)
                flags = np.where(valid, flags, FLAG_DROPPED).astype(np.uint8)
            info["labels"] = {"part_id": message_order(part), "damage_id": message_order(damage),
                              "material_id": message_order(material), "flag": message_order(flags)}
        return (message_order(points).astype(np.float32),
                message_order(intensity).astype(np.float32),
                message_order(stamps), message_order(self.ring), info)


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

POINT_DTYPE = np.dtype({
    "names": ["x", "y", "z", "intensity", "t", "ring"],
    "formats": ["<f4", "<f4", "<f4", "<f4", "<u4", "<u2"],
    "offsets": [0, 4, 8, 12, 16, 20],
    "itemsize": 24,
})


def build_pointcloud2(typestore, points, intensity, stamps_ns, ring, stamp_ns, frame_id):
    PointField = typestore.types["sensor_msgs/msg/PointField"]
    PointCloud2 = typestore.types["sensor_msgs/msg/PointCloud2"]
    Header = typestore.types["std_msgs/msg/Header"]
    Time = typestore.types["builtin_interfaces/msg/Time"]

    cloud = np.zeros(len(points), dtype=POINT_DTYPE)
    cloud["x"], cloud["y"], cloud["z"] = points[:, 0], points[:, 1], points[:, 2]
    cloud["intensity"] = intensity
    cloud["t"] = stamps_ns
    cloud["ring"] = ring

    # Datatype codes: UINT16 = 4, UINT32 = 6, FLOAT32 = 7.
    fields = [
        PointField(name="x", offset=0, datatype=7, count=1),
        PointField(name="y", offset=4, datatype=7, count=1),
        PointField(name="z", offset=8, datatype=7, count=1),
        PointField(name="intensity", offset=12, datatype=7, count=1),
        PointField(name="t", offset=16, datatype=6, count=1),
        PointField(name="ring", offset=20, datatype=4, count=1),
    ]
    return PointCloud2(
        header=Header(stamp=Time(sec=int(stamp_ns // 1_000_000_000),
                                 nanosec=int(stamp_ns % 1_000_000_000)),
                      frame_id=frame_id),
        height=1,
        width=len(points),
        fields=fields,
        is_bigendian=False,
        point_step=POINT_DTYPE.itemsize,
        row_step=POINT_DTYPE.itemsize * len(points),
        data=cloud.view(np.uint8),
        is_dense=True,
    )


def open_bag_writer(writer_class, path):
    """Opens a bag writer. New versions of rosbags need a version argument."""
    try:
        return writer_class(path)
    except TypeError:
        return writer_class(path, version=writer_class.VERSION_LATEST)


def write_tum(path, times, positions, rotation):
    quats = rotation.as_quat()  # x y z w
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("# t x y z qx qy qz qw\n")
        for t, p, q in zip(times, positions, quats):
            handle.write(f"{t:.6f} {p[0]:.6f} {p[1]:.6f} {p[2]:.6f} "
                         f"{q[0]:.8f} {q[1]:.8f} {q[2]:.8f} {q[3]:.8f}\n")


DENSE_POSE_STEP_S = 0.01


def write_label_legend(path, face_data, mesh_path):
    """Tells what the numbers in the label files mean."""
    legend = {
        "files": "frame_000000.npz, ... One file for each frame. Each array has one value "
                 "for each point of the bag message of the same frame, in the same order.",
        "arrays": {
            "part_id": "Index in part_names. 0 is unknown (also backscatter).",
            "damage_id": "Number of the damage item in damage.json. 0 is no damage.",
            "material_id": "Index in the materials table.",
            "flag": "Bit 1: flying pixel. Bit 2: multipath. Bit 4: backscatter. "
                    "Bit 8: real return from behind glass. Bit 16: no return, the point "
                    "is written as (0, 0, 0) (only with --zero-dropped). "
                    "0 is a true return.",
        },
        "part_names": [str(n) for n in face_data["part_names"]] if (
            face_data is not None and "part_names" in face_data) else [],
        "mesh": str(mesh_path),
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(legend, handle, indent=2)


def write_ply_frame(path, points, intensity, stamps):
    from plyfile import PlyData, PlyElement
    vertex = np.zeros(len(points), dtype=[("x", "f4"), ("y", "f4"), ("z", "f4"),
                                           ("intensity", "f4"), ("t", "u4")])
    vertex["x"], vertex["y"], vertex["z"] = points[:, 0], points[:, 1], points[:, 2]
    vertex["intensity"] = intensity
    vertex["t"] = stamps
    PlyData([PlyElement.describe(vertex, "vertex")], text=False).write(str(path))


# ---------------------------------------------------------------------------
# Interactive mode
# ---------------------------------------------------------------------------

MESH_FILETYPES = [("Mesh files", "*.ply *.obj *.stl *.glb *.gltf *.off "
                                 "*.usd *.usda *.usdc *.usdz"), ("All files", "*.*")]
CSV_FILETYPES = [("Text or CSV files", "*.csv *.txt"), ("All files", "*.*")]
JSON_FILETYPES = [("JSON files", "*.json"), ("All files", "*.*")]


def _ask(question, default=None):
    """Asks one question. Returns the answer, or the default if the answer is empty."""
    suffix = f" [{default}]" if default not in (None, "") else ""
    try:
        answer = input(f"{question}{suffix}: ").strip()
    except EOFError:
        sys.exit("\nERROR: No input is available. Give the options on the command line.")
    if answer:
        return answer
    return "" if default is None else str(default)


def _ask_yes_no(question, default=True):
    hint = "Y/n" if default else "y/N"
    while True:
        answer = _ask(f"{question} [{hint}]").lower()
        if not answer:
            return default
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("  Type y or n.")


def _clean_path(text):
    """Removes quotes (drag and drop adds them) and expands ~."""
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1]
    return str(Path(text).expanduser())


def _pick_file(title, filetypes):
    """Opens a file window. Returns "" if the window is not available or is closed."""
    try:
        import tkinter
        from tkinter import filedialog
        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        chosen = filedialog.askopenfilename(title=title, filetypes=filetypes)
        root.destroy()
        return chosen or ""
    except Exception:
        print("  (The file window is not available. Type the path.)")
        return ""


def _ask_file(question, filetypes, optional=False):
    """Asks for an existing file. Returns the path, or None if optional and skipped."""
    while True:
        if optional:
            text = _ask(f"{question}\n  Type the path, type 'browse' for a file window, "
                        "or press Enter to skip")
            if not text:
                return None
        else:
            text = _ask(f"{question}\n  Type the path, or press Enter for a file window")
        if not text or text.lower() == "browse":
            chosen = _pick_file(question, filetypes)
            if not chosen:
                print("  No file selected.")
                continue
            text = chosen
        path = _clean_path(text)
        if Path(path).is_file():
            return path
        print(f"  File not found: {path}")


def _ask_number(question, default, cast=float, minimum=None):
    while True:
        text = _ask(question, default)
        try:
            value = cast(text)
        except ValueError:
            print("  Type a number.")
            continue
        if minimum is not None and value < minimum:
            print(f"  The value must be {minimum} or more.")
            continue
        return value


def _suggest_scale(extent):
    """Suggests a scale if the mesh size is not typical for a compartment."""
    longest = float(max(extent))
    if 0.5 <= longest <= 60.0:
        return None
    for factor in (0.01, 0.001):
        if 0.5 <= longest * factor <= 60.0:
            return factor
    return None


def _ask_choice(question, choices, default, labels=None):
    """Shows a numbered list. The answer is the number.
    The name of a choice is also accepted, in any case. The first letters are enough if they
    are unique. An empty answer gives the default."""
    choices = list(choices)
    print(question)
    wide = max(len(choice) for choice in choices)
    for number, choice in enumerate(choices, 1):
        note = f"   {labels[choice]}" if labels and choice in labels else ""
        print(f"  {number:>2}  {choice:<{wide}}{note}".rstrip())
    default_number = choices.index(default) + 1
    while True:
        text = _ask(f"Choose 1 to {len(choices)}", default_number).strip()
        if text.isdigit():
            if 1 <= int(text) <= len(choices):
                return choices[int(text) - 1]
        else:
            low = text.lower()
            matches = ([c for c in choices if c.lower() == low]
                       or [c for c in choices if c.lower().startswith(low)])
            if len(matches) == 1:
                return matches[0]
        print(f"  Type a number from 1 to {len(choices)}.")


def _quote(text):
    text = str(text)
    return f'"{text}"' if (" " in text) else text


def _confirm_mesh(args):
    """Loads the mesh. Shows the size. Asks for scale and up axis until correct."""
    given_on_command_line = args.scale is not None and args.up_axis is not None
    while True:
        if not args.mesh:
            args.mesh = _ask_file("Mesh file (.ply .obj .stl .glb .gltf .off .usd .usda .usdc .usdz)",
                                  MESH_FILETYPES)
        scale = args.scale if args.scale is not None else 1.0
        up_axis = args.up_axis or "auto"
        try:
            vertices, triangles = load_mesh(args.mesh, scale, up_axis)
        except SystemExit as error:
            print(f"  {error.code}")
            args.mesh = None
            continue
        lo, hi = vertices.min(axis=0), vertices.max(axis=0)
        size = hi - lo
        print(f"\nMesh: {len(vertices)} vertices, {len(triangles)} triangles")
        print(f"  Size (m): x {size[0]:.2f}   y {size[1]:.2f}   z {size[2]:.2f}  "
              "(z is up)")
        suggestion = _suggest_scale(size)
        if suggestion:
            print(f"  This size is not typical for a compartment. "
                  f"Try a scale of {suggestion:g}.")
        if given_on_command_line:
            return vertices, triangles
        if _ask_yes_no("Is this the real size of the compartment, with the floor at the bottom?"):
            args.scale, args.up_axis = scale, up_axis
            return vertices, triangles
        args.scale = _ask_number("Scale factor (1 = meters, 0.01 = centimeters, "
                                 "0.001 = millimeters)", suggestion or scale, minimum=1e-9)
        args.up_axis = _ask_choice("Up axis of the mesh. Choose y if the room lies on its side:",
                                   ("z", "y"), "z" if up_axis == "auto" else up_axis)


def _enter_waypoints(args, out_dir):
    """Asks for x,y points. Saves them as a CSV file in the output folder."""
    print("Type one waypoint for each line as x,y in meters (same frame as the mesh).")
    print("Press Enter on an empty line to finish. Use at least two waypoints.")
    points = []
    while True:
        text = _ask(f"  Waypoint {len(points) + 1}")
        if not text:
            if len(points) >= 2:
                break
            print("  Type at least two waypoints.")
            continue
        try:
            x, y = [float(v) for v in text.replace(",", " ").split()[:2]]
        except ValueError:
            print("  Type two numbers, for example 1.5,-0.5")
            continue
        points.append((x, y))
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "waypoints.csv"
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("# x,y waypoints (meters, mesh frame)\n")
        for x, y in points:
            handle.write(f"{x},{y}\n")
    print(f"  Saved to {path}. Use this file again for the next scan.")
    return str(path)


def _ask_trajectory(args, out_dir):
    print("\nHow does the sensor move?")
    print("  1  Waypoint file. The sensor turns, stops, and drives like the QBot.")
    print("  2  Type the waypoints now.")
    print("  3  Timed trajectory file (t,x,y,z,yaw_deg or TUM).")
    print("  4  Default rectangular loop in the mesh. It can hit equipment.")
    while True:
        choice = _ask("Choose 1, 2, 3, or 4", "4")
        if choice == "1":
            while True:
                path = _ask_file("Waypoint file (x,y on each line)", CSV_FILETYPES)
                try:
                    load_waypoint_file(path)
                except SystemExit as error:
                    print(f"  {error.code}")
                    continue
                args.waypoints = path
                return
        if choice == "2":
            args.waypoints = _enter_waypoints(args, out_dir)
            return
        if choice == "3":
            args.trajectory = _ask_file("Trajectory file", CSV_FILETYPES)
            return
        if choice == "4":
            return
        print("  Type 1, 2, 3, or 4.")


def _ask_start_offset():
    while True:
        text = _ask("Start pose offset as DX DY DYAW_DEG (m, m, degrees). "
                    "Use it for the second scan. Press Enter for none")
        if not text:
            return None
        try:
            values = [float(v) for v in text.replace(",", " ").split()]
        except ValueError:
            values = []
        if len(values) == 3:
            return values
        print("  Type three numbers, for example 0.15 -0.10 4")


def build_command_text(args):
    """The full command for the same run."""
    parts = ["python", "sim_lidar_from_mesh.py",
             "--mesh", _quote(args.mesh), "--output", _quote(args.output)]
    if args.scale not in (None, 1.0):
        parts += ["--scale", f"{args.scale:g}"]
    if args.up_axis not in (None, "auto"):
        parts += ["--up-axis", args.up_axis]
    if args.trajectory:
        parts += ["--trajectory", _quote(args.trajectory)]
    elif args.waypoints:
        parts += ["--waypoints", _quote(args.waypoints)]
    if args.start_offset:
        parts += ["--start-offset"] + [f"{v:g}" for v in args.start_offset]
    if args.sensor_meta:
        parts += ["--sensor-meta", _quote(args.sensor_meta)]
    parts += ["--noise-preset", args.noise_preset, "--seed", str(args.seed)]
    if getattr(args, "rows", None):
        parts += ["--rows", str(args.rows)]
    if getattr(args, "point_layout", "firing") != "firing":
        parts += ["--point-layout", args.point_layout]
    if getattr(args, "zero_dropped", False):
        parts += ["--zero-dropped"]
    if getattr(args, "motion", "stop") == "smooth":
        parts += ["--motion", "smooth"]
        for option, key, default in (("--accel", "accel", 0.3), ("--corner-radius", "corner_radius", 0.6),
                                     ("--tilt-gain", "tilt_gain", 1.5),
                                     ("--vibration-deg", "vibration_deg", 0.1),
                                     ("--vibration-mm", "vibration_mm", 1.0),
                                     ("--vibration-hz", "vibration_hz", 8.0)):
            if abs(getattr(args, key) - default) > 1e-12:
                parts += [option, f"{getattr(args, key):g}"]
    if args.max_frames:
        parts += ["--max-frames", str(args.max_frames)]
    return " ".join(parts)


def run_interactive(args):
    """Asks for the information that is not on the command line.
    Returns (vertices, triangles) of the confirmed mesh."""
    print("Simulated LiDAR scan - setup. Press Ctrl+C to stop.\n")

    vertices, triangles = _confirm_mesh(args)

    if not args.output:
        default = "sim_" + Path(args.mesh).stem
        while True:
            args.output = _clean_path(_ask("\nOutput folder", default))
            if (Path(args.output) / "bag").exists():
                print(f"  {Path(args.output) / 'bag'} already exists. Choose a new folder.")
                continue
            break
    out_dir = Path(args.output)

    if not args.trajectory and not args.waypoints:
        _ask_trajectory(args, out_dir)

    if not args.trajectory and args.start_offset is None:
        args.start_offset = _ask_start_offset()

    if args.noise_preset is None:
        args.noise_preset = _ask_choice("\nNoise preset:", tuple(NOISE_PRESETS), "medium")

    if args.seed is None:
        args.seed = _ask_number("Random seed. Use a different seed for each scan", 0, cast=int)

    if not args.sensor_meta:
        args.sensor_meta = _ask_file("Ouster metadata JSON for the exact beam angles",
                                     JSON_FILETYPES, optional=True)

    if not args.max_frames:
        text = _ask("Test run with only the first N frames? Press Enter for all frames")
        if text:
            try:
                args.max_frames = max(2, int(text))
            except ValueError:
                print("  Not a number. The script uses all frames.")

    apply_defaults(args)
    print("\nSettings:")
    print(f"  Mesh:       {args.mesh}")
    print(f"  Output:     {args.output}")
    path_text = (args.trajectory or args.waypoints or "default rectangular loop")
    print(f"  Path:       {path_text}")
    print(f"  Offset:     {args.start_offset if args.start_offset else 'none'}")
    print(f"  Noise:      {args.noise_preset}   Seed: {args.seed}")
    print(f"  Beam data:  {args.sensor_meta or 'built-in (evenly spaced beams)'}")
    print(f"  Frames:     {args.max_frames or 'all'}")
    print("\nThe same run as one command:")
    print("  " + build_command_text(args) + "\n")
    if not _ask_yes_no("Start the scan?"):
        sys.exit("Stopped. No scan was made.")
    return vertices, triangles


def apply_defaults(args):
    if args.scale is None:
        args.scale = 1.0
    if args.up_axis is None:
        args.up_axis = "auto"
    if args.noise_preset is None:
        args.noise_preset = "medium"
    if args.seed is None:
        args.seed = 0


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def parse_args():
    p = argparse.ArgumentParser(
        description="Simulate an Ouster OS0-128 scan of a compartment mesh.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="See the top of this file for the full description.")
    p.add_argument("--mesh", help="Compartment mesh file. If missing, the script asks for it.")
    p.add_argument("--output", help="Output folder. Must not contain a bag folder. "
                   "If missing, the script asks for it.")
    p.add_argument("--scale", type=float,
                   help="Multiply mesh coordinates by this value to get meters "
                        "(default 1; mm: 0.001; cm: 0.01).")
    p.add_argument("--up-axis", choices=["auto", "z", "y"],
                   help="Mesh up axis (default auto: read from USD, else Z).")

    g = p.add_argument_group("sensor")
    g.add_argument("--sensor-meta", help="Ouster metadata JSON (exact beam angles).")
    g.add_argument("--rows", type=int, choices=ROWS_CHOICES,
                   help="Number of beams (rows) of the built-in sensor: 128 (default) or 64. "
                        "64 gives evenly spaced beams from +45 to -45 degrees. With "
                        "--sensor-meta the number must be the same as in the metadata.")
    g.add_argument("--columns", type=int, help="Columns per frame (512, 1024, 2048).")
    g.add_argument("--rate", type=float, help="Frame rate in Hz (10 or 20).")
    g.add_argument("--min-range", type=float, help="Minimum range in meters (default 0.3).")
    g.add_argument("--max-range", type=float, help="Maximum range in meters (default 50).")
    g.add_argument("--static-sweep", action="store_true",
                   help="Do not move the sensor during a sweep (no motion distortion).")

    g = p.add_argument_group("trajectory")
    g.add_argument("--trajectory", help="Timed pose file (t,x,y,z,yaw_deg or TUM).")
    g.add_argument("--waypoints", help="CSV with x,y per line. Stop-and-pivot motion.")
    g.add_argument("--sensor-height", type=float, default=0.5,
                   help="Sensor height above the lowest mesh point, in meters (default 0.5). "
                        "Used with --waypoints and with the default loop.")
    g.add_argument("--speed", type=float, default=0.3, help="Drive speed in m/s (default 0.3).")
    g.add_argument("--turn-rate", type=float, default=30.0,
                   help="Turn rate in degrees per second (default 30).")
    g.add_argument("--dwell", type=float, default=1.0,
                   help="Stop time before and after each move, in seconds (default 1).")
    g.add_argument("--start-offset", nargs=3, type=float, metavar=("DX", "DY", "DYAW_DEG"),
                   help="Move the waypoints by DX, DY (m) and turn them by DYAW_DEG "
                        "about the first waypoint. Not for --trajectory.")
    g.add_argument("--max-frames", type=int, help="Stop after this number of frames.")

    g = p.add_argument_group("motion (with --waypoints)")
    g.add_argument("--motion", choices=MOTION_STYLES, default="stop",
                   help="stop: stop, turn in place, drive straight, stop (default, the first "
                        "version). smooth: round corners, a speed that goes up and down with a "
                        "limit on the acceleration, a small tilt, and a small shake.")
    g.add_argument("--accel", type=float, default=0.3,
                   help="smooth: largest acceleration along and across the path in m/s2 "
                        "(default 0.3).")
    g.add_argument("--corner-radius", type=float, default=0.6,
                   help="smooth: radius of the round corners in m (default 0.6). A corner "
                        "between short lines has a smaller radius.")
    g.add_argument("--tilt-gain", type=float, default=1.5,
                   help="smooth: tilt of the sensor in degrees for each m/s2 of acceleration: "
                        "pitch from the acceleration along the path, roll from the acceleration "
                        "across it (default 1.5).")
    g.add_argument("--vibration-deg", type=float, default=0.1,
                   help="smooth: RMS of the random pitch and roll shake in degrees (default 0.1).")
    g.add_argument("--vibration-mm", type=float, default=1.0,
                   help="smooth: RMS of the random up-down shake in mm (default 1).")
    g.add_argument("--vibration-hz", type=float, default=8.0,
                   help="smooth: main frequency of the shake in Hz (default 8).")

    g = p.add_argument_group("noise (a single option overrides the preset)")
    g.add_argument("--noise-preset", choices=list(NOISE_PRESETS),
                   help="Noise preset (default medium).")
    g.add_argument("--range-sigma", type=float, help="Range noise, constant part (m).")
    g.add_argument("--range-sigma-per-m", type=float, help="Range noise, part per meter of range.")
    g.add_argument("--dropout-base", type=float, help="Dropout probability, all returns.")
    g.add_argument("--dropout-grazing", type=float, help="Dropout probability at grazing angles.")
    g.add_argument("--flying-prob", type=float, help="Flying pixel probability at depth edges.")
    g.add_argument("--multipath-prob", type=float, help="Multipath probability per return.")
    g.add_argument("--backscatter-rate", type=float, help="False near returns per ray.")
    g.add_argument("--noise-file", help="JSON file with noise values (for example from "
                                        "sim_fit_noise.py). It overrides the preset. A single "
                                        "option overrides the file.")
    g.add_argument("--range-drift-mm", type=float, default=0.0,
                   help="Slow drift of the range bias, as a random walk: millimeters per "
                        "square root of a second (default 0, no drift).")
    g.add_argument("--seed", type=int, help="Random seed (default 0).")

    g = p.add_argument_group("output")
    g.add_argument("--topic", default="/ouster/points")
    g.add_argument("--frame-id", default="os_sensor")
    g.add_argument("--point-layout", choices=POINT_LAYOUTS, default="firing",
                   help="Order of the points in each message. firing (default): column after "
                        "column. ouster: row after row, one row for each beam, with the same "
                        "t for all points of a column (the layout that the stage 1 "
                        "flying-pixel filter needs).")
    g.add_argument("--zero-dropped", action="store_true",
                   help="Keep every ray in the message. A ray with no return is written as "
                        "exactly (0, 0, 0), with its t and ring, as the Hesai driver does. "
                        "Without this option, such a ray is not in the message.")
    g.add_argument("--write-ply", action="store_true", help="Also write one PLY file per frame.")
    g.add_argument("--write-labels", action="store_true",
                   help="Also write per-point ground-truth labels (part, damage id, material, "
                        "false-return flag) to ground_truth/labels/. Uses the face data file "
                        "of the mesh (baseline.faces.npz) if it exists.")
    g.add_argument("--face-data", help="Face data file (.npz). Default: the file next to the "
                                       "mesh with the ending .faces.npz.")
    g.add_argument("--material-table", help="Material table (.json). Default: materials.json "
                                            "in the folder of the mesh.")
    g.add_argument("--no-materials", action="store_true",
                   help="Ignore the materials. All surfaces get the material default.")

    g = p.add_argument_group("questions")
    g.add_argument("--interactive", action="store_true",
                   help="Ask for each item that is not on the command line.")
    g.add_argument("--no-prompt", action="store_true",
                   help="Never ask questions. Stop with an error if an item is missing.")
    return p.parse_args()


def main():
    args = parse_args()
    missing = not args.mesh or not args.output
    mesh_data = None
    if args.no_prompt:
        if missing:
            sys.exit("ERROR: --mesh and --output are necessary when --no-prompt is set.")
    elif args.interactive or missing:
        if not args.interactive and not sys.stdin.isatty():
            sys.exit("ERROR: --mesh and --output are necessary. "
                     "Add them, or run the script in a terminal to answer questions.")
        try:
            mesh_data = run_interactive(args)
        except KeyboardInterrupt:
            sys.exit("\nStopped. No scan was made.")
    apply_defaults(args)

    out_dir = Path(args.output)
    bag_dir = out_dir / "bag"
    if bag_dir.exists():
        sys.exit(f"ERROR: {bag_dir} already exists. Choose a new --output or delete the folder.")
    out_dir.mkdir(parents=True, exist_ok=True)

    # Mesh
    vertices, triangles = mesh_data or load_mesh(args.mesh, args.scale, args.up_axis)
    lo, hi = vertices.min(axis=0), vertices.max(axis=0)
    print(f"Mesh: {len(vertices)} vertices, {len(triangles)} triangles")
    print(f"  Bounds (m): x {lo[0]:.2f}..{hi[0]:.2f}  y {lo[1]:.2f}..{hi[1]:.2f}  "
          f"z {lo[2]:.2f}..{hi[2]:.2f}")
    if float((hi - lo).max()) > 200.0:
        print("  WARNING: The mesh is larger than 200 m. The units may be wrong. "
              "Check --scale (millimeter meshes need --scale 0.001).")

    # Sensor
    sensor = sensor_from_metadata(args.sensor_meta) if args.sensor_meta \
        else default_sensor(args.rows or 128)
    if args.rows and args.rows != sensor.beams:
        sys.exit(f"ERROR: --rows {args.rows} does not fit the metadata file "
                 f"({sensor.beams} beams). Remove --rows or use another metadata file.")
    if args.columns:
        sensor.columns = args.columns
    if args.rate:
        sensor.rate_hz = args.rate
    if args.min_range is not None:
        sensor.min_range_m = args.min_range
    if args.max_range is not None:
        sensor.max_range_m = args.max_range
    print(f"Sensor: {sensor.beams} beams x {sensor.columns} columns at {sensor.rate_hz:g} Hz")

    # Noise
    params = dict(NOISE_PRESETS[args.noise_preset])
    overridden = []
    if args.noise_file:
        try:
            with open(args.noise_file, "r", encoding="utf-8") as handle:
                from_file = json.load(handle)
        except (OSError, json.JSONDecodeError) as error:
            sys.exit(f"ERROR: Cannot read the noise file {args.noise_file}: {error}")
        for key in params:
            if key in from_file:
                params[key] = float(from_file[key])
                overridden.append(key + " (file)")
    for key in params:
        value = getattr(args, key)
        if value is not None:
            params[key] = value
            overridden.append(key)
    noise = NoiseModel(**params)
    print(f"Noise preset: {args.noise_preset}"
          + (f"  (overrides: {', '.join(overridden)})" if overridden else ""))

    # Trajectory
    z = float(lo[2]) + args.sensor_height
    if args.trajectory:
        trajectory = load_trajectory_file(args.trajectory)
    else:
        wps = load_waypoint_file(args.waypoints) if args.waypoints else default_loop(vertices)
        if args.start_offset:
            wps = offset_waypoints(wps, *args.start_offset)
        if args.motion == "smooth":
            try:
                trajectory = trajectory_smooth(wps, z, args.speed, args.accel, args.corner_radius,
                                               args.dwell, args.tilt_gain, args.vibration_deg,
                                               args.vibration_mm, args.vibration_hz, args.seed)
            except ValueError as error:
                sys.exit(f"ERROR: {error}")
        else:
            trajectory = trajectory_from_waypoints(wps, z, args.speed, args.turn_rate, args.dwell)
    if args.trajectory and args.start_offset:
        print("  WARNING: --start-offset does not work with --trajectory. It is ignored.")
    if args.trajectory and args.motion == "smooth":
        print("  NOTE: --motion smooth is for --waypoints. The trajectory file is used as it is.")
    n_frames = int(math.floor((trajectory.duration - sensor.period_s) / sensor.period_s)) + 1
    if args.max_frames:
        n_frames = min(n_frames, args.max_frames)
    if n_frames < 2:
        sys.exit("ERROR: The trajectory is too short for two frames.")
    print(f"Trajectory: {trajectory.duration:.1f} s, {n_frames} frames")

    face_data = None
    face_file = Path(args.face_data) if args.face_data else face_data_file(args.mesh)
    if args.write_labels or args.face_data or face_file.is_file():
        face_data = load_face_data(face_file, len(triangles))
        if face_data is not None:
            print(f"Face data: {face_file} ({len(triangles)} faces)")
        elif args.write_labels:
            print("  NOTE: There is no face data for this mesh. The labels hold only the "
                  "false-return flag. The part, damage, and material labels are 0.")

    material_table, material_file = None, None
    if face_data is not None and not args.no_materials:
        material_file = Path(args.material_table) if args.material_table else \
            Path(args.mesh).parent / "materials.json"
        if material_file.is_file():
            material_table = load_material_table(material_file)
        elif np.any(face_data["material_id"] != 0):
            sys.exit(f"ERROR: The mesh has materials, but there is no material table: "
                     f"{material_file}. Give --material-table, or use --no-materials.")
    use_materials = material_model_needed(material_table, face_data)
    if use_materials:
        names = [m["name"] for m in material_table]
        used = sorted(set(int(i) for i in np.unique(face_data["material_id"])))
        print(f"Materials: {material_file} ({', '.join(names[i] for i in used if i < len(names))})")

    rng = np.random.default_rng(args.seed)
    sim = Simulator(vertices, triangles, sensor, noise, args.static_sweep, rng,
                    face_data=face_data, want_labels=args.write_labels,
                    materials=material_table if use_materials else None,
                    range_drift_m=args.range_drift_mm / 1000.0, drift_seed=args.seed,
                    point_layout=args.point_layout, zero_dropped=args.zero_dropped)

    from rosbags.rosbag2 import Writer
    from rosbags.typesys import Stores, get_typestore
    typestore = get_typestore(Stores.ROS2_HUMBLE)
    msgtype = "sensor_msgs/msg/PointCloud2"

    if args.write_ply:
        (out_dir / "frames_ply").mkdir(exist_ok=True)
    label_dir = out_dir / "ground_truth" / "labels"
    if args.write_labels:
        label_dir.mkdir(parents=True, exist_ok=True)

    frame_times = np.arange(n_frames) * sensor.period_s
    start = time.time()
    with open_bag_writer(Writer, bag_dir) as writer:
        connection = writer.add_connection(args.topic, msgtype, typestore=typestore)
        for k, t_frame in enumerate(frame_times):
            pts, inten, stamps, ring, info = sim.simulate_frame(trajectory, float(t_frame))
            if k == 0:
                ratio = info["true_hits"] / info["rays"]
                print(f"  Frame 0: {info['true_hits']}/{info['rays']} rays hit the mesh "
                      f"({100 * ratio:.0f} percent), {info['points']} points kept.")
                if ratio < 0.5:
                    print("  WARNING: Fewer than half of the rays hit the mesh. "
                          "The sensor can be outside the compartment, or the mesh has "
                          "large openings. Check the trajectory and the mesh.")
                if args.zero_dropped:
                    print(f"  {info['dropped']} of {info['rays']} rays have no return "
                          f"({100 * info['dropped'] / info['rays']:.1f} percent). "
                          f"They are written as (0, 0, 0).")
            stamp_ns = BAG_EPOCH_S * 1_000_000_000 + int(round(t_frame * 1e9))
            msg = build_pointcloud2(typestore, pts, inten, stamps, ring, stamp_ns, args.frame_id)
            writer.write(connection, stamp_ns, typestore.serialize_cdr(msg, msgtype))
            if args.write_ply:
                real = info["real"] if args.zero_dropped else slice(None)   # no (0, 0, 0) in the PLY
                write_ply_frame(out_dir / "frames_ply" / f"frame_{k:06d}.ply",
                                pts[real], inten[real], stamps[real])
            if args.write_labels:
                np.savez_compressed(label_dir / f"frame_{k:06d}.npz", **info["labels"])
            if (k + 1) % 20 == 0 or k + 1 == n_frames:
                print(f"  {k + 1}/{n_frames} frames ({time.time() - start:.0f} s)")

    # Ground truth
    gt_dir = out_dir / "ground_truth"
    gt_dir.mkdir(exist_ok=True)
    pos, rot = trajectory.pose_at(frame_times)
    write_tum(gt_dir / "poses_world_tum.txt", frame_times, pos, rot)
    rel_pos = rot[0].inv().apply(pos - pos[0])
    write_tum(gt_dir / "poses_first_frame_tum.txt", frame_times, rel_pos, rot[0].inv() * rot)
    # Poses at 100 Hz, up to the end of the last frame. Tools that need the exact pose
    # of each point (sim_build_map.py) use this file.
    dense_times = np.arange(0.0, frame_times[-1] + sensor.period_s + 1e-9, DENSE_POSE_STEP_S)
    dense_pos, dense_rot = trajectory.pose_at(dense_times)
    write_tum(gt_dir / "poses_world_dense_tum.txt", dense_times, dense_pos, dense_rot)
    # T_map_from_mesh: a point of the mesh frame in the frame of the first sensor pose.
    # Same rule as sim_build_map.py --frame first.
    to_first = rot[0].inv().as_matrix()
    t_map_from_mesh = np.eye(4)
    t_map_from_mesh[:3, :3] = to_first
    t_map_from_mesh[:3, 3] = -to_first @ pos[0]
    with open(gt_dir / "map_info.json", "w", encoding="utf-8") as handle:
        json.dump({"script": "sim_lidar_from_mesh.py", "frame": "first",
                   "T_map_from_mesh": t_map_from_mesh.tolist(),
                   "first_pose_mesh_frame": {"position_m": pos[0].tolist(),
                                             "quaternion_xyzw": rot[0].as_quat().tolist()},
                   "note": "The frame of the first sensor pose (the frame of a KISS-ICP map). "
                           "Not exact after Stage 2 (Level) has moved the cloud."}, handle, indent=2)
    if args.write_labels:
        write_label_legend(label_dir / "legend.json", face_data, args.mesh)

    manifest = {
        "script": "sim_lidar_from_mesh.py",
        "mesh": str(args.mesh),
        "scale": args.scale,
        "up_axis": args.up_axis,
        "mesh_bounds_m": {"min": lo.tolist(), "max": hi.tolist()},
        "frames": int(n_frames),
        "seed": args.seed,
        "topic": args.topic,
        "frame_id": args.frame_id,
        "point_layout": args.point_layout,
        "zero_dropped": bool(args.zero_dropped),
        "static_sweep": args.static_sweep,
        "labels": bool(args.write_labels),
        "face_data": str(face_file) if face_data is not None else None,
        "materials": str(material_file) if use_materials else None,
        "range_drift_mm": args.range_drift_mm,
        "noise_preset": args.noise_preset,
        "noise_file": args.noise_file,
        "noise": asdict(noise),
        "sensor": {"beams": sensor.beams, "columns": sensor.columns, "rate_hz": sensor.rate_hz,
                   "min_range_m": sensor.min_range_m, "max_range_m": sensor.max_range_m,
                   "beam_origin_offset_m": sensor.beam_origin_offset_m,
                   "sensor_meta": args.sensor_meta},
        "trajectory": {"file": args.trajectory, "waypoints": args.waypoints,
                       "start_offset": args.start_offset,
                       "duration_s": trajectory.duration, "sensor_height_m": args.sensor_height,
                       "speed_mps": args.speed, "turn_rate_dps": args.turn_rate,
                       "dwell_s": args.dwell, "motion": args.motion,
                       **({"accel_mps2": args.accel, "corner_radius_m": args.corner_radius,
                           "tilt_gain_deg_per_mps2": args.tilt_gain,
                           "vibration_deg": args.vibration_deg, "vibration_mm": args.vibration_mm,
                           "vibration_hz": args.vibration_hz} if args.motion == "smooth" else {})},
    }
    with open(out_dir / "manifest.json", "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)

    print(f"Done. Bag: {bag_dir}")
    print(f"      Ground truth: {gt_dir}")


if __name__ == "__main__":
    main()
