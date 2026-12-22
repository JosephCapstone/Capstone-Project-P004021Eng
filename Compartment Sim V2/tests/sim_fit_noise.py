#!/usr/bin/env python3
"""
sim_fit_noise.py
================
Finds the range noise of a real scan from a flat wall. It writes a noise file that
sim_lidar_from_mesh.py can read (--noise-file), so the simulated scans have the
same noise as the real sensor.

HOW IT WORKS
    1. The script reads a point cloud of ONE real frame, in the sensor frame
       (x, y, z; the sensor is at the origin). Use a frame that has a large flat
       wall, deck, or overhead. If the cloud is not in the sensor frame, give the
       sensor position with --origin.
    2. It fits the largest plane (RANSAC, then least squares).
    3. For each point, it finds the distance to the plane, the range from the sensor,
       and the angle between the beam and the plane normal (incidence angle).
    4. It groups the points by range. In each group it finds the standard deviation of
       the distance to the plane (robust: median absolute deviation).
    5. It fits  sigma(range) = a + b * range.   a is --range-sigma (m).
       b is --range-sigma-per-m.
    Only points with an incidence angle of less than 70 degrees are used. The distance
    to the plane is the range error times the cosine of the incidence angle. The
    simulator makes the range error larger by 1/cos(incidence) (up to 3 times). The
    two effects cancel, so the distance to the plane does not depend on the angle. The
    script checks this and tells if it is not true for your data.

OUTPUT
    A table on the screen and a JSON file (--output) with the fitted values. Use it:
        python sim_lidar_from_mesh.py ... --noise-file noise_fit.json

USAGE
    python sim_fit_noise.py --cloud wall_frame.ply --output noise_fit.json
    python sim_fit_noise.py --cloud wall_frame.ply --roi -3 3 1 6 -1 2 --output noise_fit.json

NOTE
    The noise of one frame is not the noise of all surfaces. Surface roughness, color,
    and wetness change it (see the materials of the simulator). Use a clean, painted,
    flat surface for this fit. Flying pixels and dropouts are not fitted.

REQUIRES
    pip install numpy plyfile open3d
"""

import argparse
import json
import sys

import numpy as np

MAX_INCIDENCE_DEG = 70.0
MIN_RANGE_SPAN_M = 2.0      # smaller range span: the slope cannot be fitted
DEFAULT_SLOPE = 0.0005      # m per m, the slope of the medium preset


def load_points(path):
    if path.lower().endswith(".npy"):
        data = np.load(path)
        return np.asarray(data[:, :3], dtype=np.float64)
    from plyfile import PlyData
    vertex = PlyData.read(path)["vertex"].data
    return np.column_stack([vertex["x"], vertex["y"], vertex["z"]]).astype(np.float64)


def fit_plane(points, threshold=0.03, seed=0):
    """Largest plane. RANSAC, then least squares on the inliers. Returns (normal, d, inliers)
    with the plane  normal . x + d = 0."""
    import open3d as o3d
    cloud = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(points))
    o3d.utility.random.seed(seed)
    model, inliers = cloud.segment_plane(distance_threshold=threshold, ransac_n=3,
                                         num_iterations=3000)
    normal = np.array(model[:3], dtype=np.float64)
    d = float(model[3])
    inliers = np.asarray(inliers)
    for _ in range(3):                                  # refine
        selected = points[inliers]
        centre = selected.mean(axis=0)
        _u, _s, vt = np.linalg.svd(selected - centre, full_matrices=False)
        normal = vt[2] / np.linalg.norm(vt[2])
        d = -float(normal @ centre)
        distance = points @ normal + d
        spread = 1.4826 * np.median(np.abs(distance[inliers] - np.median(distance[inliers])))
        inliers = np.nonzero(np.abs(distance) < max(4.0 * spread, 0.004))[0]
    return normal, d, inliers


def fit_noise(points, origin, bin_width=0.5, min_points=200, max_incidence_deg=MAX_INCIDENCE_DEG):
    rel = points - origin
    normal, d, inliers = fit_plane(points)
    distance = points @ normal + d
    rng = np.linalg.norm(rel, axis=1)
    cos_inc = np.abs(rel @ normal) / np.maximum(rng, 1e-9)
    use = np.abs(distance) < 0.05                                   # near the plane
    use &= cos_inc > np.cos(np.radians(max_incidence_deg))
    ranges, sigmas, counts, angles = [], [], [], []
    edges = np.arange(np.floor(rng[use].min()), rng[use].max() + bin_width, bin_width)
    for lo, hi in zip(edges[:-1], edges[1:]):
        group = use & (rng >= lo) & (rng < hi)
        if group.sum() < min_points:
            continue
        values = distance[group]
        sigma = 1.4826 * np.median(np.abs(values - np.median(values)))
        ranges.append(rng[group].mean())
        sigmas.append(sigma)
        counts.append(int(group.sum()))
        angles.append(float(np.degrees(np.arccos(cos_inc[group].mean()))))
    if len(ranges) < 2:
        raise ValueError("Too few points on the plane. Use a frame with a large flat surface.")
    ranges, sigmas, counts = np.array(ranges), np.array(sigmas), np.array(counts)
    weights = np.sqrt(counts)
    span = float(ranges.max() - ranges.min())
    slope_fitted = span >= MIN_RANGE_SPAN_M and len(ranges) >= 3
    if slope_fitted:
        design = np.column_stack([np.ones_like(ranges), ranges])
        solution, *_ = np.linalg.lstsq(design * weights[:, None], sigmas * weights, rcond=None)
        a, b = float(max(solution[0], 0.0)), float(max(solution[1], 0.0))
    else:
        # The ranges are too close together to find a slope. Keep the typical slope and
        # find the constant part from the mean noise.
        b = DEFAULT_SLOPE
        mean_sigma = float(np.average(sigmas, weights=weights))
        mean_range = float(np.average(ranges, weights=weights))
        a = float(max(mean_sigma - b * mean_range, 0.0))
    fitted = a + b * ranges
    rms = float(np.sqrt(np.mean((fitted - sigmas) ** 2)))

    # Does the distance to the plane depend on the incidence angle? Compare the points
    # at a small angle with the points at a large angle, at the same range.
    angle_deg = np.degrees(np.arccos(cos_inc))
    near_range = use & (rng > np.percentile(rng[use], 30)) & (rng < np.percentile(rng[use], 70))
    small = near_range & (angle_deg < 35)
    large = near_range & (angle_deg > 50)
    angle_ratio = None
    if small.sum() > min_points and large.sum() > min_points:
        s_small = 1.4826 * np.median(np.abs(distance[small] - np.median(distance[small])))
        s_large = 1.4826 * np.median(np.abs(distance[large] - np.median(distance[large])))
        angle_ratio = float(s_large / max(s_small, 1e-9))
    return {"range_sigma": a, "range_sigma_per_m": b, "slope_fitted": bool(slope_fitted),
            "range_span_m": span, "n_plane_points": int(use.sum()), "plane_normal": normal.tolist(), "plane_d": d,
            "bins": [{"range_m": float(r), "sigma_m": float(s), "points": int(c), "incidence_deg": g}
                     for r, s, c, g in zip(ranges, sigmas, counts, angles)],
            "fit_rms_m": rms, "sigma_ratio_large_to_small_incidence": angle_ratio}


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cloud", required=True, help="One real frame (.ply or .npy), sensor frame")
    parser.add_argument("--output", required=True, help="Noise file (.json)")
    parser.add_argument("--origin", nargs=3, type=float, default=[0.0, 0.0, 0.0],
                        metavar=("X", "Y", "Z"), help="Sensor position in the cloud frame (default 0 0 0)")
    parser.add_argument("--roi", nargs=6, type=float, metavar=("XMIN", "XMAX", "YMIN", "YMAX", "ZMIN", "ZMAX"),
                        help="Use only the points in this box (cloud frame). Pick the wall.")
    parser.add_argument("--min-range", type=float, default=0.8, help="Ignore points closer than this (m)")
    parser.add_argument("--bin", type=float, default=0.5, help="Range group size in m (default 0.5)")
    args = parser.parse_args()

    try:
        points = load_points(args.cloud)
    except (OSError, KeyError, ValueError) as error:
        print(f"ERROR: Cannot read {args.cloud}: {error}")
        return 1
    origin = np.array(args.origin)
    if args.roi:
        lo, hi = np.array(args.roi[0::2]), np.array(args.roi[1::2])
        points = points[np.all((points >= lo) & (points <= hi), axis=1)]
    points = points[np.linalg.norm(points - origin, axis=1) >= args.min_range]
    if len(points) < 1000:
        print("ERROR: Fewer than 1000 points remain. Check --roi and --min-range.")
        return 1
    try:
        result = fit_noise(points, origin, bin_width=args.bin)
    except ValueError as error:
        print(f"ERROR: {error}")
        return 1

    print(f"Plane points: {result['n_plane_points']}")
    print("range (m)  incidence (deg)  sigma (mm)  points")
    for row in result["bins"]:
        print(f"  {row['range_m']:6.2f}   {row['incidence_deg']:10.1f}      {row['sigma_m'] * 1000:7.2f}   {row['points']:7d}")
    print(f"\nFit: sigma = {result['range_sigma'] * 1000:.2f} mm + {result['range_sigma_per_m'] * 1000:.3f} mm per m "
          f"(RMS of the fit {result['fit_rms_m'] * 1000:.2f} mm)")
    if not result["slope_fitted"]:
        print(f"  NOTE: The ranges span only {result['range_span_m']:.1f} m. The slope cannot be "
              f"fitted. The script keeps the slope {DEFAULT_SLOPE * 1000:.1f} mm per m and finds "
              "the constant part from the mean noise. Use a frame with a wall that is 2 m or more "
              "deeper than it is near, or fit more than one frame.")
    ratio = result["sigma_ratio_large_to_small_incidence"]
    if ratio is not None:
        print(f"Distance to the plane at large angle / small angle: {ratio:.2f} "
              "(about 1 is as the simulator model expects)")
        if ratio > 1.5:
            print("  NOTE: The noise grows with the incidence angle more than the model says. "
                  "Use a surface at a small incidence angle for the fit, or raise the range noise "
                  "for oblique surfaces by hand.")
    with open(args.output, "w", encoding="utf-8") as handle:
        json.dump({"source": args.cloud, "range_sigma": round(result["range_sigma"], 6),
                   "range_sigma_per_m": round(result["range_sigma_per_m"], 6),
                   "details": {k: v for k, v in result.items()
                               if k not in ("range_sigma", "range_sigma_per_m")}},
                  handle, indent=2)
    print(f"\nNoise file saved to: {args.output}")
    print(f"Use it:  --noise-file {args.output}   (or --range-sigma {result['range_sigma']:.4f} "
          f"--range-sigma-per-m {result['range_sigma_per_m']:.5f})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
