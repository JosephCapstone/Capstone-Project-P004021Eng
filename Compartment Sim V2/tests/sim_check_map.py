#!/usr/bin/env python3
"""
sim_check_map.py
================
Compares a SLAM map (.ply) of a simulated run with the true mesh that the
simulator used. It tells how many map points are far from any real surface
("interior noise") and where those points are.

HOW IT WORKS
    1. The mesh is moved into the SLAM frame. The SLAM frame has its origin
       at the first sensor pose. The first pose comes from
       ground_truth/poses_world_tum.txt of the same run.
    2. ICP aligns the map to the mesh (large steps first, then small).
       The map can start more than 1 m from the true place.
    3. For each map point, the distance to the nearest mesh surface is
       found by ray casting (Open3D).
    4. The script prints the distance statistics and, with --png, writes
       a top view of the points that are more than 10 cm from the mesh.

USAGE
    python sim_check_map.py --map sim3_slam_001.ply --mesh mesh.ply \\
        --poses-world simA/ground_truth/poses_world_tum.txt --png far_points.png

READ THE RESULT
    Median distance 1 cm or less: the surfaces are right.
    "Far" share (more than 10 cm): points on ghost surfaces, stray points or
    a wrong start. With no sim noise, all of these points come from SLAM.
    The printed ICP shift shows how far the bulk of the map is from the
    first scans. A large shift (more than 0.5 m) means the first scans were
    placed wrongly.

REQUIRES
    pip install open3d trimesh plyfile numpy scipy   (matplotlib for --png)
"""

import argparse
import sys

import numpy as np


def load_xyz(path):
    from plyfile import PlyData
    vertex = PlyData.read(path)["vertex"].data
    return np.column_stack([vertex["x"], vertex["y"], vertex["z"]]).astype(np.float64)


def mesh_in_slam_frame(mesh_path, poses_world):
    """Mesh vertices and faces in the frame of the first sensor pose."""
    import trimesh
    from scipy.spatial.transform import Rotation
    mesh = trimesh.load(mesh_path)
    first = np.loadtxt(poses_world)[0]
    position = first[1:4]
    rotation = Rotation.from_quat(first[4:8])
    vertices = rotation.inv().apply(np.asarray(mesh.vertices, dtype=np.float64) - position)
    return vertices, np.asarray(mesh.faces)


def distances_to_mesh(scene, points):
    import open3d as o3d
    out = []
    for start in range(0, len(points), 500000):
        chunk = o3d.core.Tensor(points[start:start + 500000].astype(np.float32))
        out.append(scene.compute_distance(chunk).numpy())
    return np.concatenate(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--map", required=True, help="SLAM map .ply")
    parser.add_argument("--mesh", required=True, help="True mesh used by the simulator")
    parser.add_argument("--poses-world", required=True, help="ground_truth/poses_world_tum.txt")
    parser.add_argument("--sample", type=int, default=1500000,
                        help="Number of map points to test (default 1500000)")
    parser.add_argument("--far", type=float, default=0.10,
                        help="Distance (m) above which a point counts as far (default 0.10)")
    parser.add_argument("--png", default=None, help="Write a top view of the far points")
    args = parser.parse_args()

    try:
        import open3d as o3d
    except ImportError:
        print("ERROR: this script needs open3d. Run: pip install open3d trimesh plyfile")
        return 1

    points = load_xyz(args.map)
    print(f"Map: {len(points)} points.")
    vertices, faces = mesh_in_slam_frame(args.mesh, args.poses_world)

    scene = o3d.t.geometry.RaycastingScene()
    scene.add_triangles(o3d.core.Tensor(vertices.astype(np.float32)),
                        o3d.core.Tensor(faces.astype(np.uint32)))
    mesh = o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector(vertices),
                                     o3d.utility.Vector3iVector(faces))
    target = mesh.sample_points_uniformly(800000)
    target.estimate_normals()

    rng = np.random.default_rng(0)
    sample = points[rng.choice(len(points), min(len(points), 300000), replace=False)]
    source = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(sample))
    transform = np.eye(4)
    estimation = o3d.pipelines.registration.TransformationEstimationPointToPlane()
    criteria = o3d.pipelines.registration.ICPConvergenceCriteria(max_iteration=60)
    for max_distance in (1.5, 0.6, 0.3, 0.15):
        result = o3d.pipelines.registration.registration_icp(
            source, target, max_distance, transform, estimation, criteria)
        transform = result.transformation
    shift = transform[:3, 3]
    yaw = np.degrees(np.arctan2(transform[1, 0], transform[0, 0]))
    print(f"ICP shift of the map onto the mesh: x {shift[0]:+.3f} m, y {shift[1]:+.3f} m, "
          f"z {shift[2]:+.3f} m, yaw {yaw:+.2f} deg")

    aligned = points @ transform[:3, :3].T + transform[:3, 3]
    if len(aligned) > args.sample:
        aligned = aligned[rng.choice(len(aligned), args.sample, replace=False)]
    distance = distances_to_mesh(scene, aligned)
    print(f"Distance to the true surface ({len(aligned)} points):")
    print(f"  median {np.median(distance) * 100:.2f} cm; "
          f"within 3 cm {(distance < 0.03).mean() * 100:.1f} %; "
          f"within 5 cm {(distance < 0.05).mean() * 100:.1f} %")
    print(f"  more than {args.far * 100:.0f} cm: {(distance > args.far).mean() * 100:.1f} %; "
          f"more than 30 cm: {(distance > 0.30).mean() * 100:.1f} %")

    if args.png:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        far = distance > args.far
        figure, axis = plt.subplots(figsize=(9, 7))
        axis.scatter(aligned[far, 0], aligned[far, 1], s=0.2, c=distance[far],
                     cmap="viridis", vmax=0.5)
        axis.set_aspect("equal")
        axis.set_title(f"Points more than {args.far * 100:.0f} cm from the true surface (top view)")
        figure.savefig(args.png, dpi=90)
        print(f"Top view saved to: {args.png}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
