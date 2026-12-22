#!/usr/bin/env python3
"""
sim_build_map.py
================
Builds a point cloud map from a simulated ROS2 bag with the TRUE sensor poses.
There is no SLAM. The map has no SLAM error. Use it to test Stages 2 to 8 of the
pipeline on the damage only, and to check how much of a pipeline error comes
from SLAM.

HOW IT WORKS
    1. The script reads each frame of the bag.
    2. Each point has a time (field t, nanoseconds from the frame start). The
       script finds the true sensor pose at the time of that point
       (ground_truth/poses_world_dense_tum.txt, 100 Hz). This removes the
       motion distortion exactly.
    3. The points go into one frame:
         --frame first   The frame of the first sensor pose. This is the frame of
                         the Stage 1 map. The baseline map and the damaged map
                         have different frames when the second scan has a start
                         offset. This is as in real data. (default)
         --frame world   The mesh frame. Both maps are in the same frame.
    4. The map is thinned out like the KISS-ICP map: a voxel grid with at most
       N points in each voxel (default: voxel 0.1 m, 20 points).
    5. The script writes a PLY file with x, y, z (float32), like
       slam_kiss_icp.py. With --with-labels, it adds the fields intensity,
       part_id, damage_id, material_id, and flag.

    A point at exactly (0, 0, 0) is a ray with no return (a bag made with
    --zero-dropped). The script always removes it, as the bag reader of
    slam_kiss_icp.py does. The point order of the bag (--point-layout) does not
    matter.

OUTPUT
    <output>                 The map (.ply).
    <output>.map_info.json   Frame, the transform from the mesh frame to the map
                             frame (T_map_from_mesh, 4 x 4), counts, settings.
                             sim_score_stage6.py reads this file.

USAGE
    python sim_build_map.py --sim-dir sim_baseline --output baseline_map.ply
    python sim_build_map.py --sim-dir sim_damaged --output damaged_map.ply --with-labels
    python sim_build_map.py --bag sim_a/bag --poses sim_a/ground_truth/poses_world_dense_tum.txt \\
        --output map.ply --frame world --max-range 10

REQUIRES
    pip install numpy scipy rosbags plyfile
"""

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

# Layout of the PointCloud2 message that sim_lidar_from_mesh.py writes.
POINT_DTYPE = np.dtype({
    "names": ["x", "y", "z", "intensity", "t", "ring"],
    "formats": ["<f4", "<f4", "<f4", "<f4", "<u4", "<u2"],
    "offsets": [0, 4, 8, 12, 16, 20],
    "itemsize": 24,
})

KEY_OFFSET = 1 << 20


# ---------------------------------------------------------------------------
# Poses
# ---------------------------------------------------------------------------

class PoseTrack:
    """Poses in time. Linear position, spherical rotation interpolation."""

    def __init__(self, table):
        table = np.asarray(table, dtype=np.float64)
        if table.ndim != 2 or table.shape[1] != 8 or len(table) < 2:
            raise ValueError("The pose file must be TUM format with at least two rows.")
        self.times = table[:, 0]
        self.positions = table[:, 1:4]
        self.rotation = Rotation.from_quat(table[:, 4:8])
        self._slerp = Slerp(self.times, self.rotation)

    def at(self, query):
        query = np.clip(np.asarray(query, dtype=np.float64), self.times[0], self.times[-1])
        position = np.column_stack([np.interp(query, self.times, self.positions[:, k])
                                    for k in range(3)])
        return position, self._slerp(query)


def load_tum(path):
    rows = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            rows.append([float(v) for v in line.split()])
    return np.asarray(rows)


# ---------------------------------------------------------------------------
# Voxel thinning
# ---------------------------------------------------------------------------

def voxel_keys(points, voxel):
    index = np.floor(points / voxel).astype(np.int64) + KEY_OFFSET
    if index.min() < 0 or index.max() >= 2 * KEY_OFFSET:
        raise ValueError("A point is too far from the origin for this voxel size.")
    return (index[:, 0] << 42) | (index[:, 1] << 21) | index[:, 2]


def first_in_voxel(points, voxel):
    """Index of the first point in each voxel (in the order of the input)."""
    _keys, first = np.unique(voxel_keys(points, voxel), return_index=True)
    return np.sort(first)


def cap_per_voxel(points, voxel, cap):
    """Index of the points that stay when each voxel holds at most cap points.
    The first points (in the order of the input) stay."""
    keys = voxel_keys(points, voxel)
    order = np.argsort(keys, kind="stable")
    sorted_keys = keys[order]
    starts = np.empty(len(order), dtype=bool)
    starts[0] = True
    starts[1:] = sorted_keys[1:] != sorted_keys[:-1]
    start_index = np.maximum.accumulate(np.where(starts, np.arange(len(order)), 0))
    rank = np.arange(len(order)) - start_index
    return np.sort(order[rank < cap])


class Accumulator:
    """Keeps the map points and thins them out from time to time."""

    def __init__(self, voxel, cap):
        self.voxel, self.cap = voxel, cap
        self.parts = []
        self.pending = 0

    def add(self, arrays):
        self.parts.append(arrays)
        self.pending += len(arrays["xyz"])
        if self.pending > 3_000_000:
            self.thin()

    def thin(self):
        if not self.parts:
            return
        merged = {key: np.concatenate([p[key] for p in self.parts]) for key in self.parts[0]}
        keep = cap_per_voxel(merged["xyz"], self.voxel, self.cap)
        self.parts = [{key: value[keep] for key, value in merged.items()}]
        self.pending = len(keep)

    def result(self):
        self.thin()
        return self.parts[0] if self.parts else None


# ---------------------------------------------------------------------------
# Main work
# ---------------------------------------------------------------------------

def build_map(bag, poses, frame, voxel, cap, min_range, max_range, labels_dir,
              max_frames, drop_flagged, quiet=False):
    from rosbags.rosbag2 import Reader
    from rosbags.typesys import Stores, get_typestore

    typestore = get_typestore(Stores.ROS2_HUMBLE)
    track = PoseTrack(poses)
    first_position, first_rotation = track.at([track.times[0]])
    first_rotation_inv = first_rotation.inv()
    accumulator = Accumulator(voxel, cap)
    first_stamp = None
    n_frames, n_points_in = 0, 0
    start = time.time()

    with Reader(Path(bag)) as reader:
        connections = [c for c in reader.connections if c.msgtype.endswith("PointCloud2")]
        for connection, stamp, raw in reader.messages(connections=connections):
            if n_frames >= max_frames:
                break
            message = typestore.deserialize_cdr(raw, connection.msgtype)
            if message.point_step != POINT_DTYPE.itemsize:
                raise ValueError("The bag does not have the point layout of "
                                 "sim_lidar_from_mesh.py (24 bytes for each point).")
            data = np.frombuffer(bytes(message.data), dtype=POINT_DTYPE)
            if first_stamp is None:
                first_stamp = stamp
            frame_time = (stamp - first_stamp) * 1e-9 + track.times[0]

            local = np.column_stack([data["x"], data["y"], data["z"]]).astype(np.float64)
            keep = np.any(local != 0.0, axis=1)       # a point at (0, 0, 0) has no return
            distance = np.linalg.norm(local, axis=1)
            if min_range > 0:
                keep &= distance >= min_range
            if max_range > 0:
                keep &= distance <= max_range

            extras = {"intensity": data["intensity"].astype(np.float32)}
            if labels_dir is not None:
                label_file = Path(labels_dir) / f"frame_{n_frames:06d}.npz"
                with np.load(label_file) as labels:
                    for key in ("part_id", "damage_id", "material_id", "flag"):
                        extras[key] = labels[key]
                    if len(labels["flag"]) != len(data):
                        raise ValueError(f"{label_file} does not fit frame {n_frames}.")
                if drop_flagged:
                    keep &= extras["flag"] == 0
            n_points_in += int(len(local))
            local = local[keep]
            extras = {key: value[keep] for key, value in extras.items()}

            # Pose at the time of each point. There are only 1024 different times.
            point_time = frame_time + data["t"][keep].astype(np.float64) * 1e-9
            unique_time, inverse = np.unique(point_time, return_inverse=True)
            position, rotation = track.at(unique_time)
            matrices = rotation.as_matrix()[inverse]
            world = np.einsum("nij,nj->ni", matrices, local) + position[inverse]
            if frame == "first":
                world = first_rotation_inv.apply(world - first_position[0])

            thin = first_in_voxel(world, voxel / 2.0)
            part = {"xyz": world[thin]}
            part.update({key: value[thin] for key, value in extras.items()})
            accumulator.add(part)

            n_frames += 1
            if not quiet and n_frames % 50 == 0:
                print(f"  {n_frames} frames, {time.time() - start:.0f} s", flush=True)

    result = accumulator.result()
    if result is None:
        raise ValueError("No frames were read from the bag.")

    # T_map_from_mesh: moves a point of the mesh frame into the map frame.
    transform = np.eye(4)
    if frame == "first":
        transform[:3, :3] = first_rotation_inv.as_matrix()
        transform[:3, 3] = -first_rotation_inv.apply(first_position[0])
    info = {"frames": n_frames, "points_in": n_points_in, "points_out": int(len(result["xyz"])),
            "T_map_from_mesh": transform.tolist()}
    return result, info


def write_ply(path, result, with_labels):
    from plyfile import PlyData, PlyElement
    fields = [("x", "f4"), ("y", "f4"), ("z", "f4")]
    if with_labels:
        fields += [("intensity", "f4"), ("part_id", "u2"), ("damage_id", "u2"),
                   ("material_id", "u1"), ("flag", "u1")]
    vertex = np.zeros(len(result["xyz"]), dtype=fields)
    vertex["x"], vertex["y"], vertex["z"] = (result["xyz"][:, k] for k in range(3))
    if with_labels:
        for key in ("intensity", "part_id", "damage_id", "material_id", "flag"):
            vertex[key] = result[key]
    PlyData([PlyElement.describe(vertex, "vertex")], text=False).write(str(path))


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sim-dir", help="Output folder of sim_lidar_from_mesh.py. "
                        "Sets --bag, --poses and the label folder.")
    parser.add_argument("--bag", help="ROS2 bag folder")
    parser.add_argument("--poses", help="TUM pose file in the mesh frame. Default: "
                        "ground_truth/poses_world_dense_tum.txt, else poses_world_tum.txt.")
    parser.add_argument("--output", required=True, help="Output map (.ply)")
    parser.add_argument("--frame", choices=["first", "world"], default="first",
                        help="Map frame (default first: the frame of the first sensor pose).")
    parser.add_argument("--voxel", type=float, default=0.1, help="Voxel size in m (default 0.1).")
    parser.add_argument("--max-points-per-voxel", type=int, default=20,
                        help="Points in each voxel (default 20).")
    parser.add_argument("--min-range", type=float, default=0.0, help="Remove points closer than this (m).")
    parser.add_argument("--max-range", type=float, default=0.0,
                        help="Remove points farther than this (m). 0 is no limit (default).")
    parser.add_argument("--with-labels", action="store_true",
                        help="Add the label fields to the PLY (needs a scan made with --write-labels).")
    parser.add_argument("--drop-flagged", action="store_true",
                        help="Remove the false returns (flying pixels, multipath, backscatter). "
                             "Needs the labels.")
    parser.add_argument("--max-frames", type=int, default=10 ** 9)
    args = parser.parse_args()

    if args.sim_dir:
        sim_dir = Path(args.sim_dir)
        args.bag = args.bag or str(sim_dir / "bag")
        if not args.poses:
            for name in ("poses_world_dense_tum.txt", "poses_world_tum.txt"):
                if (sim_dir / "ground_truth" / name).is_file():
                    args.poses = str(sim_dir / "ground_truth" / name)
                    break
    if not args.bag or not args.poses:
        print("ERROR: Give --sim-dir, or give --bag and --poses.")
        return 1
    labels_dir = None
    if args.with_labels or args.drop_flagged:
        base = Path(args.sim_dir) / "ground_truth" / "labels" if args.sim_dir else \
            Path(args.poses).parent / "labels"
        if not base.is_dir():
            print(f"ERROR: No label folder: {base}. Scan again with --write-labels.")
            return 1
        labels_dir = base
    if Path(args.output).exists():
        print(f"ERROR: {args.output} already exists. Choose a new --output.")
        return 1
    if Path(args.poses).name == "poses_world_tum.txt":
        print("NOTE: Only the poses at the frame starts are available. The pose inside a frame "
              "is interpolated. Scan again to get poses_world_dense_tum.txt.")

    poses = load_tum(args.poses)
    try:
        result, info = build_map(args.bag, poses, args.frame, args.voxel,
                                 args.max_points_per_voxel, args.min_range, args.max_range,
                                 labels_dir, args.max_frames, args.drop_flagged)
    except (ValueError, OSError) as error:
        print(f"ERROR: {error}")
        return 1
    write_ply(args.output, result, args.with_labels)
    info.update({"script": "sim_build_map.py", "bag": str(args.bag), "poses": str(args.poses),
                 "frame": args.frame, "voxel_m": args.voxel,
                 "max_points_per_voxel": args.max_points_per_voxel,
                 "min_range_m": args.min_range, "max_range_m": args.max_range,
                 "labels": bool(args.with_labels), "drop_flagged": bool(args.drop_flagged)})
    with open(str(args.output) + ".map_info.json", "w", encoding="utf-8") as handle:
        json.dump(info, handle, indent=2)
    print(f"Map: {info['points_out']} points from {info['frames']} frames "
          f"({info['points_in']} points in). Frame: {args.frame}.")
    print(f"Saved to: {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
