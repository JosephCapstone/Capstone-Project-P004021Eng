#!/usr/bin/env python3
"""
sim_check_slam.py
=================
Runs KISS-ICP on a simulated ROS2 bag and compares the estimated poses with
the true poses that sim_lidar_from_mesh.py wrote. Use it to see how much
position error SLAM makes on a simulated run, before the run goes into the
pipeline.

WHY THIS EXISTS
    A SLAM map that has a wrong start (the first scans are not in the same
    place as the rest) shows as a band of "interior noise" in the map. This
    tool shows the error per frame, so the cause is easy to find.

INPUT
    --bag           ROS2 bag folder made by sim_lidar_from_mesh.py
    --ground-truth  ground_truth/poses_first_frame_tum.txt of the same run

OUTPUT
    A table on the screen: the position error at set times after the first
    move, and the mean yaw error. With --out, the estimated poses are saved
    as a .npy file (N x 4 x 4).

USAGE
    python sim_check_slam.py --bag simA/bag \\
        --ground-truth simA/ground_truth/poses_first_frame_tum.txt \\
        --max-range 10 --max-frames 450

    Settings tested in October 2026 (see SIM_AND_SLAM_NOTES.md):
        --max-range 15      about 3 cm less error on the empty box room
        --no-deskew         slightly more error
        --min-motion-th, --initial-threshold, --fixed-threshold: no change

REQUIRES
    pip install kiss-icp rosbags numpy scipy

NOTE
    This script reads the bag with the rosbags package, not with the
    rosbag loader of kiss-icp. The loader of kiss-icp 1.2.3 does not work
    with rosbags 0.11.x (it imports rosbags.typesys.types).

    A point at exactly (0, 0, 0) is a ray with no return (a bag made with
    --zero-dropped). The script removes these points before KISS-ICP, as the bag
    reader of slam_kiss_icp.py does.
"""

import argparse
import sys
import time
from pathlib import Path

import numpy as np

# Layout of the PointCloud2 message that sim_lidar_from_mesh.py writes.
POINT_DTYPE = np.dtype({
    "names": ["x", "y", "z", "intensity", "t", "ring"],
    "formats": ["<f4", "<f4", "<f4", "<f4", "<u4", "<u2"],
    "offsets": [0, 4, 8, 12, 16, 20],
    "itemsize": 24,
})


def run_slam(bag, max_range, voxel, use_timestamps, deskew, max_frames, overrides):
    from rosbags.rosbag2 import Reader
    from rosbags.typesys import Stores, get_typestore
    from kiss_icp.config import load_config
    from kiss_icp.kiss_icp import KissICP

    typestore = get_typestore(Stores.ROS2_HUMBLE)
    config = load_config(None, max_range=max_range)
    if voxel:
        config.mapping.voxel_size = voxel
    config.data.deskew = deskew
    for name, value in overrides.items():
        setattr(config.adaptive_threshold, name, value)
    print(f"voxel {config.mapping.voxel_size}, max_range {config.data.max_range}, "
          f"timestamps {use_timestamps}, deskew {deskew}", flush=True)

    odometry = KissICP(config=config)
    poses = []
    start = time.time()
    with Reader(Path(bag)) as reader:
        connections = [c for c in reader.connections if c.msgtype.endswith("PointCloud2")]
        for connection, _stamp, raw in reader.messages(connections=connections):
            if len(poses) >= max_frames:
                break
            message = typestore.deserialize_cdr(raw, connection.msgtype)
            data = np.frombuffer(bytes(message.data), dtype=POINT_DTYPE)
            points = np.c_[data["x"], data["y"], data["z"]].astype(np.float64)
            stamps = data["t"].astype(np.float64) if use_timestamps else np.array([])
            has_return = np.any(points != 0.0, axis=1)     # a point at (0, 0, 0) has no return
            if not has_return.all():
                points = points[has_return]
                if use_timestamps:
                    stamps = stamps[has_return]
            odometry.register_frame(points, stamps)
            poses.append(odometry.last_pose.copy())
            if len(poses) % 100 == 0:
                print(f"  {len(poses)} frames, {time.time() - start:.0f} s", flush=True)
    return np.array(poses)


def compare(poses, truth_file):
    from scipy.spatial.transform import Rotation

    truth = np.loadtxt(truth_file)
    n = min(len(poses), len(truth))
    true_pos = truth[:n, 1:4]
    est_pos = poses[:n, :3, 3]
    true_yaw = np.degrees(Rotation.from_quat(truth[:n, 4:8]).as_euler("zyx")[:, 0])
    est_yaw = np.degrees(Rotation.from_matrix(poses[:n, :3, :3]).as_euler("zyx")[:, 0])
    yaw_error = (est_yaw - true_yaw + 180.0) % 360.0 - 180.0
    error = np.linalg.norm(est_pos - true_pos, axis=1) * 100.0

    moving = np.where(np.linalg.norm(true_pos - true_pos[0], axis=1) > 0.01)[0]
    first_move = int(moving[0]) if len(moving) else n - 1
    print(f"\nFrames compared: {n}. The first move is at frame {first_move}.")
    print("Position error (cm) after the first move:")
    for k in (10, 30, 60, 100):
        index = min(first_move + k, n - 1)
        print(f"  frame {first_move}+{k:<3d}: {error[index]:7.1f}")
    print(f"  last frame   : {error[-1]:7.1f}")
    print(f"  largest      : {error.max():7.1f}")
    print(f"Mean yaw error after the first move: {yaw_error[first_move:].mean():+.2f} deg")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bag", required=True, help="ROS2 bag folder")
    parser.add_argument("--ground-truth", required=True,
                        help="poses_first_frame_tum.txt of the same run")
    parser.add_argument("--max-range", type=float, default=10.0,
                        help="KISS-ICP data.max_range in m (default 10)")
    parser.add_argument("--voxel-size", type=float, default=None,
                        help="KISS-ICP mapping.voxel_size in m (default: KISS-ICP default)")
    parser.add_argument("--max-frames", type=int, default=10 ** 9, help="Stop after this many frames")
    parser.add_argument("--no-timestamps", action="store_true",
                        help="Do not give the per-point time field to KISS-ICP")
    parser.add_argument("--no-deskew", action="store_true", help="Turn deskew off")
    parser.add_argument("--min-motion-th", type=float, default=None)
    parser.add_argument("--initial-threshold", type=float, default=None)
    parser.add_argument("--fixed-threshold", type=float, default=None)
    parser.add_argument("--out", default=None, help="Save the estimated poses (.npy)")
    args = parser.parse_args()

    overrides = {}
    if args.min_motion_th is not None:
        overrides["min_motion_th"] = args.min_motion_th
    if args.initial_threshold is not None:
        overrides["initial_threshold"] = args.initial_threshold
    if args.fixed_threshold is not None:
        overrides["fixed_threshold"] = args.fixed_threshold

    try:
        poses = run_slam(args.bag, args.max_range, args.voxel_size,
                         not args.no_timestamps, not args.no_deskew, args.max_frames, overrides)
    except ImportError as error:
        print(f"ERROR: {error}. Run: pip install kiss-icp rosbags numpy scipy")
        return 1
    if len(poses) == 0:
        print("ERROR: no frames were read from the bag.")
        return 1
    if args.out:
        np.save(args.out, poses)
        print(f"Poses saved to: {args.out}")
    compare(poses, args.ground_truth)
    return 0


if __name__ == "__main__":
    sys.exit(main())
