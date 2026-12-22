#!/usr/bin/env python3
"""
sim_check_path.py
=================
Checks a sensor path BEFORE the scan. It finds the places where SLAM (KISS-ICP)
can drift or fail. No SLAM run is needed. The check takes a few seconds.

WHY THIS EXISTS
    SLAM drifts when the scene does not hold the sensor in all directions. A long
    straight corridor does not hold the sensor along the corridor. A bare room with
    big openings gives few returns. A start with no structure ahead gives a bad first
    map. This script finds these places on the planned path, so you can change the
    path before the scan.

HOW IT WORKS
    1. The script reads the mesh and the path (waypoints or timed poses).
    2. It puts a sensor pose every --step m along the path.
    3. At each pose it casts a reduced scan (a part of the beams of the OS0-128, and
       --columns columns). It uses ranges from --min-range to --max-range.
    4. Each hit gives a surface normal n and a point p (sensor frame). The script
       builds the point-to-plane matrix of ICP:  H = sum of J^T J,  J = [n, p x n].
       The 3x3 translation part is  Ht = sum of n n^T.
    5. It finds these values at each pose:
         trans_min      Smallest eigenvalue of Ht, divided by the number of hits.
                        It is the information in the weakest direction. A box room
                        gives about 0.33. A long corridor gives a value near 0.
         along_travel   Information in the direction of travel (d^T Ht d / hits).
                        This is the value that matters for drift along the path.
         rot_min        Smallest eigenvalue of the rotation part, divided by the sum
                        of the squared ranges. It is the weakest rotation direction.
         hit_fraction   Rays with a hit between --min-range and --max-range.
         min_range      Distance to the nearest surface (m).
    6. Each pose gets a risk class: ok, watch, or high (see the limits below).

RISK LIMITS (set with --high-info and --watch-info)
    high    along_travel or trans_min below 0.03, or hit_fraction below 0.30
    watch   along_travel or trans_min below 0.08, or hit_fraction below 0.50
    These limits are set from short SLAM tests (see SIM_AND_SLAM_NOTES.md). They are
    a guide, not a guarantee. A geometry check does not know the sensor noise, the
    surface material, or the speed.

OTHER CHECKS
    start       The first --start-length m of the path. The script reports the
                information along the travel direction and the distance to the structure
                ahead. Structure ahead is a surface that faces the travel direction,
                inside a cone of 45 degrees, and within --max-range. A first pose with no
                structure ahead is "high". This is a warning, not a proof. In two short
                SLAM tests (corridors 18 m and 24 m long), the start had no wall in range
                and SLAM lost about 1 m of the first motion. In a third test (24 m, KISS-ICP
                max_range 25 m) the wall was in range and SLAM lost 2 m. So a wall in
                range does not make a start safe. Use the information values too.
    clearance   Poses with min_range below --clearance (default 0.4 m) are reported.
                They can be too near a wall, or inside an object.
    closure     The distance between the first and the last pose. A loop path should
                end at the start. SLAM needs this to close the loop.
    openings    Poses where hit_fraction is low.

INPUT
    --mesh         The compartment mesh (.ply .obj .stl .glb .gltf .off). USD is not
                   supported here. Use the same mesh as for the scan.
    --waypoints    CSV with columns x,y (the same file as for sim_lidar_from_mesh.py).
    --trajectory   Timed poses: CSV t,x,y,z,yaw_deg or TUM (t x y z qx qy qz qw).
                   Use one of --waypoints and --trajectory.
    --start-offset DX DY DYAW_DEG  Moves and turns the waypoints (as in the simulator).

OUTPUT
    A table on the screen and a JSON file (--output). The JSON has the summary and
    the values for each pose. The exit code is 2 with --fail-on-high if any pose is
    "high". The exit code is 0 in other cases. The exit code is 1 for an input error.

USAGE
    python sim_check_path.py --mesh baseline.ply --waypoints waypoints.csv
    python sim_check_path.py --mesh baseline.ply --waypoints waypoints.csv \\
        --output path_check.json --fail-on-high

REQUIRES
    pip install numpy scipy open3d trimesh
"""

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

DEFAULT_SENSOR_HEIGHT_M = 0.5
HIGH_INFO = 0.03
WATCH_INFO = 0.08
HIGH_HIT_FRACTION = 0.30
WATCH_HIT_FRACTION = 0.50
CLASS_ORDER = ("ok", "watch", "high")
FRONT_MIN_RAYS = 5          # rays on a surface ahead, to count it as structure


# ---------------------------------------------------------------------------
# Input
# ---------------------------------------------------------------------------

def load_mesh(path, scale, up_axis):
    try:
        import trimesh
    except ImportError:
        sys.exit("ERROR: This script needs trimesh. Run: pip install trimesh")
    path = Path(path)
    if not path.exists():
        sys.exit(f"ERROR: Mesh file not found: {path}")
    if path.suffix.lower() in (".usd", ".usda", ".usdc", ".usdz"):
        sys.exit("ERROR: USD input is not supported by this script. Export the mesh to .ply or .glb.")
    loaded = trimesh.load(str(path), force="scene")
    parts = [g for g in loaded.dump() if isinstance(g, trimesh.Trimesh)]
    if not parts:
        sys.exit(f"ERROR: No triangle mesh found in: {path}")
    mesh = trimesh.util.concatenate(parts)
    vertices = np.asarray(mesh.vertices, dtype=np.float64)
    triangles = np.asarray(mesh.faces, dtype=np.int64)
    if up_axis == "y":
        vertices = np.column_stack([vertices[:, 0], -vertices[:, 2], vertices[:, 1]])
    return vertices * scale, triangles


def load_xy_file(path):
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
        sys.exit("ERROR: The waypoint file needs at least two x,y rows.")
    return np.asarray(rows)


def load_trajectory_xyyaw(path):
    """Returns x, y, z, yaw (rad) of each row of a CSV (5 columns) or TUM (8 columns) file."""
    rows = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip().replace(",", " ")
            if not line or line.startswith("#"):
                continue
            try:
                rows.append([float(v) for v in line.split()])
            except ValueError:
                continue
    data = np.asarray(rows, dtype=np.float64)
    if data.ndim != 2 or data.shape[1] not in (5, 8):
        sys.exit("ERROR: The trajectory file must have 5 columns (t,x,y,z,yaw_deg) or 8 columns (TUM).")
    if data.shape[1] == 5:
        yaw = np.radians(data[:, 4])
    else:
        from scipy.spatial.transform import Rotation
        yaw = Rotation.from_quat(data[:, 4:8]).as_euler("ZYX")[:, 0]
    return data[:, 1:4], yaw


def offset_waypoints(wps, dx, dy, dyaw_deg):
    angle = math.radians(dyaw_deg)
    c, s = math.cos(angle), math.sin(angle)
    rot = np.array([[c, -s], [s, c]])
    return wps[0] + (wps - wps[0]) @ rot.T + np.array([dx, dy])


def sample_polyline(waypoints, step):
    """Poses every `step` m along the polyline. Returns xy (N,2), heading (N,), station (N,)."""
    segments = np.diff(waypoints, axis=0)
    lengths = np.linalg.norm(segments, axis=1)
    keep = lengths > 1e-9
    segments, lengths = segments[keep], lengths[keep]
    starts = waypoints[:-1][keep]
    if len(lengths) == 0:
        sys.exit("ERROR: All waypoints are at the same place.")
    cumulative = np.concatenate([[0.0], np.cumsum(lengths)])
    stations = np.arange(0.0, cumulative[-1] + 1e-9, step)
    if cumulative[-1] - stations[-1] > 1e-6:
        stations = np.append(stations, cumulative[-1])
    index = np.clip(np.searchsorted(cumulative, stations, side="right") - 1, 0, len(lengths) - 1)
    local = (stations - cumulative[index]) / lengths[index]
    xy = starts[index] + segments[index] * local[:, None]
    heading = np.arctan2(segments[index, 1], segments[index, 0])
    return xy, heading, stations


def sample_trajectory(positions, yaw, step):
    """Poses at about `step` m along a timed trajectory. The heading is the travel direction
    if the sensor moves, else the yaw of the row."""
    xy = positions[:, :2]
    z = positions[:, 2]
    moves = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    cumulative = np.concatenate([[0.0], np.cumsum(moves)])
    if cumulative[-1] < 1e-6:
        sys.exit("ERROR: The trajectory does not move.")
    stations = np.arange(0.0, cumulative[-1] + 1e-9, step)
    if cumulative[-1] - stations[-1] > 1e-6:
        stations = np.append(stations, cumulative[-1])
    x = np.interp(stations, cumulative, xy[:, 0])
    y = np.interp(stations, cumulative, xy[:, 1])
    zz = np.interp(stations, cumulative, z)
    ahead = np.interp(np.minimum(stations + 0.3, cumulative[-1]), cumulative, xy[:, 0]) - x
    ahead_y = np.interp(np.minimum(stations + 0.3, cumulative[-1]), cumulative, xy[:, 1]) - y
    back = x - np.interp(np.maximum(stations - 0.3, 0.0), cumulative, xy[:, 0])
    back_y = y - np.interp(np.maximum(stations - 0.3, 0.0), cumulative, xy[:, 1])
    heading = np.arctan2(ahead_y + back_y, ahead + back)
    return np.column_stack([x, y]), heading, stations, zz


# ---------------------------------------------------------------------------
# The check
# ---------------------------------------------------------------------------

def beam_directions(beam_stride, columns):
    """Unit vectors of a reduced OS0-128 scan: every beam_stride-th beam, `columns` azimuths."""
    altitudes = np.radians(np.linspace(45.0, -45.0, 128))[::beam_stride]
    azimuths = np.linspace(0.0, 2.0 * np.pi, columns, endpoint=False)
    alt, azi = np.meshgrid(altitudes, azimuths, indexing="ij")
    return np.column_stack([(np.cos(alt) * np.cos(azi)).ravel(),
                            (np.cos(alt) * np.sin(azi)).ravel(),
                            np.sin(alt).ravel()])


def pose_metrics(scene, o3d, origin, directions, min_range, max_range, travel):
    """Information of one scan at `origin`. travel is a unit 2D vector, or None."""
    rays = np.hstack([np.tile(origin, (len(directions), 1)), directions]).astype(np.float32)
    result = scene.cast_rays(o3d.core.Tensor(rays))
    t = result["t_hit"].numpy().astype(np.float64)
    normals = result["primitive_normals"].numpy().astype(np.float64)
    hit = np.isfinite(t) & (t >= min_range) & (t <= max_range)
    total = len(directions)
    out = {"hit_fraction": float(hit.sum() / total), "hits": int(hit.sum())}
    finite = np.isfinite(t)
    out["min_range"] = float(t[finite].min()) if finite.any() else float("nan")
    if hit.sum() < 12:
        out.update(trans_min=0.0, along_travel=0.0, rot_min=0.0, weak_direction=[0.0, 0.0, 0.0],
                   front_distance=float("nan"))
        return out
    n = normals[hit]
    p = directions[hit] * t[hit][:, None]
    ht = n.T @ n
    cross = np.cross(p, n)
    hr = cross.T @ cross
    count = float(hit.sum())
    eigval, eigvec = np.linalg.eigh(ht)
    out["trans_min"] = float(eigval[0] / count)
    out["weak_direction"] = [float(v) for v in eigvec[:, 0]]
    if travel is not None:
        d = np.array([travel[0], travel[1], 0.0])
        out["along_travel"] = float(d @ ht @ d / count)
        # Structure ahead: a surface that faces the travel direction (|n.d| above 0.7) inside a
        # cone of 45 degrees about the travel direction. The value is the nearest such hit.
        cos_angle = directions[hit] @ d
        facing = np.abs(n @ d) > 0.7
        front = (cos_angle > math.cos(math.radians(45.0))) & facing
        out["front_distance"] = float(t[hit][front].min()) if front.sum() >= FRONT_MIN_RAYS else float("nan")
    else:
        out["along_travel"] = out["trans_min"]
        out["front_distance"] = float("nan")
    scale = float(np.sum(p * p))
    out["rot_min"] = float(np.linalg.eigvalsh(hr)[0] / max(scale, 1e-9))
    return out


def classify(m, high_info, watch_info):
    info = min(m["along_travel"], m["trans_min"])
    if info < high_info or m["hit_fraction"] < HIGH_HIT_FRACTION:
        return "high"
    if info < watch_info or m["hit_fraction"] < WATCH_HIT_FRACTION:
        return "watch"
    return "ok"


def check_path(vertices, triangles, xy, heading, stations, z, args):
    import open3d as o3d
    scene = o3d.t.geometry.RaycastingScene()
    scene.add_triangles(o3d.core.Tensor(vertices.astype(np.float32)),
                        o3d.core.Tensor(triangles.astype(np.uint32)))
    directions = beam_directions(args.beam_stride, args.columns)
    rows = []
    for i in range(len(xy)):
        travel = np.array([math.cos(heading[i]), math.sin(heading[i])])
        origin = np.array([xy[i, 0], xy[i, 1], z[i]])
        m = pose_metrics(scene, o3d, origin, directions, args.min_range, args.max_range, travel)
        m.update(x=float(xy[i, 0]), y=float(xy[i, 1]), station_m=float(stations[i]))
        m["risk"] = classify(m, args.high_info, args.watch_info)
        rows.append(m)
    return rows


def summarize(rows, xy, stations, args):
    classes = [r["risk"] for r in rows]
    counts = {c: classes.count(c) for c in CLASS_ORDER}
    worst = min(rows, key=lambda r: min(r["along_travel"], r["trans_min"]))
    start_rows = [r for r in rows if r["station_m"] <= args.start_length] or rows[:1]
    start_info = float(np.mean([min(r["along_travel"], r["trans_min"]) for r in start_rows]))
    front = [r["front_distance"] for r in start_rows if np.isfinite(r["front_distance"])]
    start_front = float(np.min(front)) if front else float("nan")
    start_class = "ok"
    # The first pose must have a surface ahead. KISS-ICP has no map at the start. In short
    # tests, SLAM lost the first metre of motion when there was no wall ahead in range
    # (see SIM_AND_SLAM_NOTES.md). A wall in range does not make a start safe.
    if start_info < args.high_info or not np.isfinite(start_rows[0]["front_distance"]):
        start_class = "high"
    elif start_info < args.watch_info:
        start_class = "watch"
    close = [r for r in rows if np.isfinite(r["min_range"]) and r["min_range"] < args.clearance]
    openings = [r for r in rows if r["hit_fraction"] < WATCH_HIT_FRACTION]
    closure = float(np.linalg.norm(xy[-1] - xy[0]))
    path_length = float(stations[-1])
    overall = "ok"
    if counts["high"] > 0 or start_class == "high":
        overall = "high"
    elif counts["watch"] > 0 or start_class == "watch" or close:
        overall = "watch"
    return {
        "overall": overall,
        "poses": len(rows),
        "path_length_m": round(path_length, 2),
        "counts": counts,
        "fraction_high": round(counts["high"] / len(rows), 3),
        "worst_pose": {"x": round(worst["x"], 2), "y": round(worst["y"], 2),
                       "station_m": round(worst["station_m"], 2),
                       "info": round(min(worst["along_travel"], worst["trans_min"]), 4),
                       "risk": worst["risk"]},
        "start": {"class": start_class, "mean_info": round(start_info, 4),
                  "front_distance_m": None if not np.isfinite(start_front) else round(start_front, 2),
                  "length_m": args.start_length},
        "clearance": {"limit_m": args.clearance, "poses_too_close": len(close),
                      "min_range_m": round(min((r["min_range"] for r in rows if np.isfinite(r["min_range"])),
                                               default=float("nan")), 3)},
        "openings": {"poses_low_hit_fraction": len(openings)},
        "closure_error_m": round(closure, 3),
        "limits": {"high_info": args.high_info, "watch_info": args.watch_info,
                   "high_hit_fraction": HIGH_HIT_FRACTION, "watch_hit_fraction": WATCH_HIT_FRACTION},
        "scan": {"beam_stride": args.beam_stride, "columns": args.columns,
                 "min_range_m": args.min_range, "max_range_m": args.max_range, "step_m": args.step},
    }


def print_report(summary, rows, verbose):
    s = summary
    print(f"\nPath check: {s['poses']} poses, {s['path_length_m']} m, result: {s['overall'].upper()}")
    print(f"  ok {s['counts']['ok']}   watch {s['counts']['watch']}   high {s['counts']['high']}")
    w = s["worst_pose"]
    print(f"  Weakest pose: x={w['x']} y={w['y']} (station {w['station_m']} m), "
          f"information {w['info']} ({w['risk']})")
    st = s["start"]
    front = "none" if st["front_distance_m"] is None else f"{st['front_distance_m']} m"
    print(f"  Start (first {st['length_m']:g} m): {st['class']}, information {st['mean_info']}, "
          f"structure ahead: {front}")
    c = s["clearance"]
    print(f"  Clearance: nearest surface {c['min_range_m']} m, poses closer than {c['limit_m']} m: {c['poses_too_close']}")
    print(f"  Poses with few returns (openings): {s['openings']['poses_low_hit_fraction']}")
    print(f"  Closure error (last pose to first pose): {s['closure_error_m']} m")
    if verbose:
        print("\n station   x      y     hits%  trans_min  along   rot_min  min_range  risk")
        for r in rows:
            print(f" {r['station_m']:7.2f} {r['x']:6.2f} {r['y']:6.2f}  {100 * r['hit_fraction']:5.1f}   "
                  f"{r['trans_min']:8.4f} {r['along_travel']:7.4f} {r['rot_min']:8.5f} "
                  f"{r['min_range']:8.2f}   {r['risk']}")
    else:
        bad = [r for r in rows if r["risk"] != "ok"]
        if bad:
            print("\n  Poses that are not ok (use --verbose for all poses):")
            for r in bad[:15]:
                print(f"    station {r['station_m']:6.2f} m  x={r['x']:6.2f} y={r['y']:6.2f}  "
                      f"information {min(r['along_travel'], r['trans_min']):.4f}  hits {100 * r['hit_fraction']:.0f}%  {r['risk']}")
            if len(bad) > 15:
                print(f"    ... and {len(bad) - 15} more")


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mesh", required=True, help="Compartment mesh (.ply .obj .stl .glb .gltf .off)")
    parser.add_argument("--scale", type=float, default=1.0, help="Mesh units to meters (default 1)")
    parser.add_argument("--up-axis", choices=["z", "y"], default="z", help="Up axis of the mesh (default z)")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--waypoints", help="CSV x,y (the same file as for the scan)")
    source.add_argument("--trajectory", help="Timed poses: CSV t,x,y,z,yaw_deg or TUM")
    parser.add_argument("--start-offset", nargs=3, type=float, metavar=("DX", "DY", "DYAW_DEG"),
                        help="Move and turn the waypoints as a group (as in the simulator)")
    parser.add_argument("--sensor-height", type=float, default=DEFAULT_SENSOR_HEIGHT_M,
                        help="Sensor height in m, for --waypoints (default 0.5)")
    parser.add_argument("--step", type=float, default=0.5, help="Distance between checked poses in m (default 0.5)")
    parser.add_argument("--beam-stride", type=int, default=4,
                        help="Use every N-th beam of the 128 beams (default 4)")
    parser.add_argument("--columns", type=int, default=180, help="Columns of the reduced scan (default 180)")
    parser.add_argument("--min-range", type=float, default=0.5, help="Shortest range used in m (default 0.5)")
    parser.add_argument("--max-range", type=float, default=15.0,
                        help="Longest range used in m. Use the max-range of your KISS-ICP run (default 15)")
    parser.add_argument("--clearance", type=float, default=0.4,
                        help="Report poses with a surface nearer than this, in m (default 0.4)")
    parser.add_argument("--start-length", type=float, default=2.0,
                        help="Length of the start part in m (default 2)")
    parser.add_argument("--high-info", type=float, default=HIGH_INFO, help=f"Limit for class high (default {HIGH_INFO})")
    parser.add_argument("--watch-info", type=float, default=WATCH_INFO, help=f"Limit for class watch (default {WATCH_INFO})")
    parser.add_argument("--output", help="Write the result to this JSON file")
    parser.add_argument("--verbose", action="store_true", help="Print the values of all poses")
    parser.add_argument("--fail-on-high", action="store_true",
                        help="Exit with code 2 if the result is high")
    return parser.parse_args()


def main():
    args = parse_args()
    if args.step <= 0 or args.beam_stride < 1 or args.columns < 16:
        print("ERROR: --step must be above 0, --beam-stride at least 1, --columns at least 16.")
        return 1
    vertices, triangles = load_mesh(args.mesh, args.scale, args.up_axis)
    if args.waypoints:
        wps = load_xy_file(args.waypoints)
        if args.start_offset:
            wps = offset_waypoints(wps, *args.start_offset)
        xy, heading, stations = sample_polyline(wps, args.step)
        z = np.full(len(xy), args.sensor_height)
    else:
        positions, yaw = load_trajectory_xyyaw(args.trajectory)
        xy, heading, stations, z = sample_trajectory(positions, yaw, args.step)
    rows = check_path(vertices, triangles, xy, heading, stations, z, args)
    summary = summarize(rows, xy, stations, args)
    print_report(summary, rows, args.verbose)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump({"summary": summary,
                       "poses": [{k: (round(v, 5) if isinstance(v, float) else v) for k, v in r.items()}
                                 for r in rows]}, handle, indent=2)
        print(f"\nResult saved to: {args.output}")
    if args.fail_on_high and summary["overall"] == "high":
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
