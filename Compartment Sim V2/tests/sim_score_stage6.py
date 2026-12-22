#!/usr/bin/env python3
"""
sim_score_stage6.py
===================
Compares the damage sites that Stage 6 (Classify) found with the true damage
(damage.json of the simulated room). It tells which damage items were
found, which were missed, and which sites are false.

INPUT
    --clusters   The .clusters.json file of Stage 6 (next to the Stage 6 output).
    --damage     damage.json of the room (make_demo_compartment.py).
    The Stage 6 sites are in the frame of the map. damage.json is in the mesh
    frame. The script needs the transform between the two frames. Choose one:
      --map-info FILE   The .map_info.json file of sim_build_map.py. It holds the
                        transform. Use this when the map is the baseline map of
                        sim_build_map.py and no stage moved the cloud.
      --transform FILE  A JSON file with a 4 x 4 matrix (T_map_from_mesh).
      --align-cloud FILE --mesh FILE
                        Find the transform by ICP. Give a cloud in the frame of
                        the Stage 6 sites (for example the Stage 6 output) and the
                        baseline mesh. Use this after Stage 2 (Level) moved the
                        cloud. Add --map-info to give a start value.
      (none)            The transform is the identity.

HOW IT MATCHES (default)
    An item has a sphere. Its centre is the centre of the item. Its radius is half the
    diagonal of the item (width, height, and depth) plus --near-margin (default 0.25 m).
    A site belongs to an item when the centre of the site is inside the sphere of the
    item, or when the item centre is inside the half size of the site (a large site that
    covers the item). The limit for one pair is the larger of the item radius and half the
    larger side of the site. A site belongs to one item at most: the item for which the
    distance is the smallest part of its limit. An item can have many sites. Then:
      found   the item has at least one site
      missed  the item has no site (and the item is not optional)
      false   the site belongs to no item (it is not near an item)
    A large damage that Stage 6 splits into many sites is found, and its sites are not
    false. For each item the table shows the number of sites, an estimate of the share of
    the item area that the sites cover, and "BIG" if a site is much larger than the item
    (the larger side of the site is more than --too-large-factor times the larger side of
    the item, but at least the gate). The estimate adds the areas of the sites and does not
    remove overlap. The first site of an item (the type, the error, and the size in the
    table) is the site nearest to the item centre. If some sites have a correct type, it is
    the nearest of those.
    --one-site-per-item gives the first version of the matching: the centre of the
    site is near the centre of the item (the limit is --gate, and at least 0.75 times
    the larger item size), each item has at most one site, and each site has at most one
    item (best match, by distance). A site without an item is false. The numbers
    "false_sites_near_item" and "false_sites_not_near_item" in the summary split the false
    sites: a site is near an item when its centre is inside the sphere of the item.
    The type is correct when it fits the damage kind:
      hole -> hole, raised -> added, dent -> removed.
    (The type "changed" also fits raised and dent: Stage 6 uses it when the file
    has no point normals.) An item of a new kind has its own "expected_stage6_type"
    and a list "acceptable_stage6_types" in damage.json. The list is used first.
    The new kinds that move or remove an object (equipment_moved) have
    "extra_sites": a second place where Stage 6 must find a change (the old place of
    the object, or one piece of a debris scatter). Each extra site is scored as its own
    item. Its id has the letters b, c, d, ... after the number of the item. An extra site can
    have its own "depth", "detectable_in_geometry", and types. A debris item with
    "pieces_scored_separately": true is a group: its pieces are the items. The group
    itself is not counted. It only takes the sites in its area that no piece takes.
    An item with "detectable_in_geometry": false (for example water on the deck)
    does not have to be found. It is "optional": if it is not found, it is not
    "missed". If it is found, it is a "found" item, and its site is not "false".
    The center of an item is "center_xyz_m" if the item has it. If not, it is
    "center_on_inner_face_xyz_m".

OUTPUT
    A table on the screen. With --json, the same numbers in a JSON file.
    Exit code: 0. With --fail-on-error: 2 if an item was missed or a site is false.

USAGE
    python sim_score_stage6.py --clusters classify.clusters.json \\
        --damage sim_room/damage.json --map-info baseline_map.ply.map_info.json

REQUIRES
    pip install numpy scipy   (open3d and trimesh only for --align-cloud)
"""

import argparse
import json
import sys

import numpy as np
from scipy.optimize import linear_sum_assignment

NEAR_MARGIN_M = 0.25          # added to half the diagonal of an item to make its sphere
TOO_LARGE_FACTOR = 2.0        # a site is too large above this multiple of the item size
EXPECTED_TYPE = {"hole": "hole", "raised": "added", "dent": "removed"}
EQUIVALENT = {"added": {"added", "changed"}, "removed": {"removed", "changed"},
              "hole": {"hole"}, "unmatched": {"unmatched"}}


def load_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def load_sites(path):
    data = load_json(path)
    sites = data.get("clusters", []) if isinstance(data, dict) else data
    return [s for s in sites if "centroid" in s]


def extra_id(item_id, k):
    """b, c, d, ... z, then x27, x28, ... (a scatter can have more than 25 pieces)."""
    return f"{item_id}{chr(ord('b') + k)}" if k < 25 else f"{item_id}x{k + 2}"


def load_damage(path):
    data = load_json(path)
    items = data.get("damage", []) if isinstance(data, dict) else data
    expanded = []
    for item in items:
        expanded.append(item)
        for k, extra in enumerate(item.get("extra_sites") or []):
            expanded.append({
                "id": extra_id(item.get("id", len(expanded)), k),
                "kind": f"{item.get('kind')}:{extra.get('label', 'extra')}",
                "wall": item.get("wall"), "width": extra.get("width"),
                "height": extra.get("height"), "depth": extra.get("depth"),
                "parent_id": item.get("id", len(expanded)),
                "center_xyz_m": extra["center_xyz_m"],
                "expected_stage6_type": extra.get("expected_stage6_type"),
                "acceptable_stage6_types": extra.get("acceptable_stage6_types"),
                "detectable_in_geometry": extra.get(
                    "detectable_in_geometry", item.get("detectable_in_geometry", True))})
    return expanded


def is_group(item):
    """A debris item whose pieces are scored as items of their own."""
    return bool(item.get("pieces_scored_separately"))


def apply_transform(transform, points):
    points = np.asarray(points, dtype=np.float64).reshape(-1, 3)
    return points @ transform[:3, :3].T + transform[:3, 3]


def expected_type(item):
    return item.get("expected_stage6_type") or EXPECTED_TYPE.get(item.get("kind"))


def accepted_types(item):
    """The Stage 6 types that are correct for the item. None: the item has no rule."""
    listed = item.get("acceptable_stage6_types")
    if listed:
        return set(listed)
    expected = expected_type(item)
    return None if expected is None else EQUIVALENT.get(expected, {expected})


def is_optional(item):
    return item.get("detectable_in_geometry") is False


def item_center(item):
    return item.get("center_xyz_m") or item["center_on_inner_face_xyz_m"]


def item_size(item):
    return sorted([float(item.get("width") or 0.0), float(item.get("height") or 0.0)],
                  reverse=True)


def site_size(site):
    if site.get("width") is not None and site.get("height") is not None:
        return sorted([float(site["width"]), float(site["height"])], reverse=True)
    extent = sorted([float(v) for v in site.get("extent", [])], reverse=True)
    return extent[:2] if len(extent) >= 2 else []


def item_dims(item):
    """Width, height, and depth of the item in m (depth: the height above the deck for a
    deck item). An unknown size is 0."""
    depth = item.get("depth")
    if depth is None:
        depth = item.get("top_above_deck_m")
    return [float(item.get("width") or 0.0), float(item.get("height") or 0.0),
            float(depth or 0.0)]


def item_radius(item, margin):
    """Radius of the sphere of an item: half the diagonal plus the margin."""
    return 0.5 * float(np.linalg.norm(item_dims(item))) + margin


def site_long_side(site):
    size = site_size(site)
    return float(size[0]) if size else 0.0


def site_area(site):
    if site.get("area") is not None:
        return float(site["area"])
    size = site_size(site)
    return float(size[0] * size[1]) if len(size) == 2 else 0.0


def match(items, sites, item_centers, site_centers, gate):
    """Best one-to-one match by distance. Returns {item_index: site_index}."""
    if not items or not sites:
        return {}
    cost = np.linalg.norm(item_centers[:, None, :] - site_centers[None, :, :], axis=2)
    limit = np.array([max(gate, 0.75 * max(item_size(i) or [0])) for i in items])
    big = 1e6
    masked = np.where(cost <= limit[:, None], cost, big)
    rows, cols = linear_sum_assignment(masked)
    return {int(r): int(c) for r, c in zip(rows, cols) if masked[r, c] < big}


def score_one_site(items, sites, transform, gate, margin=NEAR_MARGIN_M,
                   too_large_factor=TOO_LARGE_FACTOR):
    """The first version of the matching (--one-site-per-item)."""
    item_centers = apply_transform(
        transform, [item_center(i) for i in items]) if items else np.zeros((0, 3))
    site_centers = np.array([s["centroid"] for s in sites], dtype=np.float64).reshape(-1, 3)
    pairs = match(items, sites, item_centers, site_centers, gate)

    rows = []
    for index, item in enumerate(items):
        row = {"id": item.get("id", index + 1), "kind": item.get("kind"),
               "wall": item.get("wall"), "found": index in pairs,
               "optional": is_optional(item),
               "expected_type": expected_type(item), "true_size_m": item_size(item)}
        if index in pairs:
            site = sites[pairs[index]]
            row.update({"site_id": site.get("cluster_id"), "site_type": site.get("type"),
                        "centroid_error_m": float(np.linalg.norm(
                            item_centers[index] - site_centers[pairs[index]])),
                        "site_size_m": site_size(site),
                        "point_count": site.get("point_count")})
            accepted = accepted_types(item)
            row["type_ok"] = (None if accepted is None or site.get("type") is None
                              else site["type"] in accepted)
            true_size, found_size = row["true_size_m"], row["site_size_m"]
            row["size_ratio"] = ([f / t if t > 0 else None for f, t in zip(found_size, true_size)]
                                 if found_size else None)
        rows.append(row)
    matched_sites = set(pairs.values())
    radius = np.array([item_radius(i, margin) for i in items])
    for index, row in enumerate(rows):
        row["site_count"] = 1 if index in pairs else 0
        row["radius_m"] = float(radius[index])
        if index in pairs:
            site = sites[pairs[index]]
            row.update(_size_numbers(items[index], [site], gate, too_large_factor))
    false_sites = []
    for k, s in enumerate(sites):
        if k in matched_sites:
            continue
        near = bool(len(items) and np.any(
            np.linalg.norm(item_centers - site_centers[k], axis=1) <= radius))
        false_sites.append({"site_id": s.get("cluster_id"), "type": s.get("type"),
                            "centroid": [round(float(v), 3) for v in s["centroid"]],
                            "point_count": s.get("point_count"), "near_item": near})
    return _finish(items, sites, rows, false_sites)


def _size_numbers(item, member_sites, gate, too_large_factor):
    """Area ratio, coverage estimate, and too-large flag of the sites of one item."""
    dims = sorted(item_dims(item)[:2], reverse=True)
    item_area = dims[0] * dims[1]
    areas = [site_area(s) for s in member_sites]
    reference = max(dims[0], gate)
    return {"area_ratio": (sum(areas) / item_area) if item_area > 0 else None,
            "coverage": (min(1.0, sum(min(a, item_area) for a in areas) / item_area)
                         if item_area > 0 else None),
            "too_large": any(site_long_side(s) > too_large_factor * reference
                             for s in member_sites)}


def _finish(items, sites, rows, false_sites):
    for index, item in enumerate(items):
        if item.get("parent_id") is not None:
            rows[index]["parent_id"] = item["parent_id"]
    for row in rows:
        if row.get("group"):
            pieces = [r for r in rows if r.get("parent_id") == row["id"]]
            row["pieces"] = len(pieces)
            row["pieces_found"] = sum(r["found"] for r in pieces)
    counted = [r for r in rows if not r.get("group")]
    summary = {"items": len(counted), "sites": len(sites),
               "found": sum(r["found"] for r in counted),
               "missed": sum(not r["found"] and not r["optional"] for r in counted),
               "optional_not_found": sum(not r["found"] and r["optional"] for r in counted),
               "false_sites": len(false_sites),
               "false_sites_near_item": sum(1 for f in false_sites if f.get("near_item")),
               "false_sites_not_near_item": sum(1 for f in false_sites if not f.get("near_item")),
               "sites_in_items": sum(r["site_count"] for r in rows),
               "sites_beyond_first": sum(max(0, r["site_count"] - 1) for r in rows),
               "too_large": sum(1 for r in counted if r.get("too_large")),
               "groups": sum(1 for r in rows if r.get("group")),
               "type_correct": sum(1 for r in counted if r.get("type_ok")),
               "type_wrong": sum(1 for r in counted if r.get("type_ok") is False)}
    return {"summary": summary, "items": rows, "false_sites": false_sites}


def score(items, sites, transform, gate, margin=NEAR_MARGIN_M, too_large_factor=TOO_LARGE_FACTOR):
    """Several sites for one item (the default matching, see HOW IT MATCHES)."""
    item_centers = apply_transform(
        transform, [item_center(i) for i in items]) if items else np.zeros((0, 3))
    site_centers = np.array([s["centroid"] for s in sites], dtype=np.float64).reshape(-1, 3)
    n_items, n_sites = len(items), len(sites)
    radius = np.array([item_radius(i, margin) for i in items])
    half_site = np.array([0.5 * site_long_side(s) for s in sites])
    distance = (np.linalg.norm(item_centers[:, None, :] - site_centers[None, :, :], axis=2)
                if n_items and n_sites else np.zeros((n_items, n_sites)))
    limit = np.maximum(radius[:, None], half_site[None, :])
    part = np.where(distance <= limit, distance / np.maximum(limit, 1e-9), np.inf)
    owner = np.full(n_sites, -1, dtype=np.int64)
    groups = np.array([is_group(i) for i in items], dtype=bool)
    for take in (~groups, groups):          # a piece takes a site before its group does
        if not n_items or not take.any():
            continue
        candidates = np.where(take[:, None], part, np.inf)
        best = candidates.argmin(axis=0)
        best_value = candidates[best, np.arange(n_sites)]
        free = (owner < 0) & np.isfinite(best_value)
        owner[free] = best[free]

    rows = []
    for index, item in enumerate(items):
        members = [k for k in range(n_sites) if owner[k] == index]
        group = bool(groups[index])
        row = {"id": item.get("id", index + 1), "kind": item.get("kind"),
               "wall": item.get("wall"), "found": bool(members),
               "optional": is_optional(item),
               "expected_type": expected_type(item), "true_size_m": item_size(item),
               "site_count": len(members), "radius_m": float(radius[index])}
        if group:
            row["group"] = True
        if members:
            accepted = accepted_types(item)
            fitting = [k for k in members if accepted is not None
                       and sites[k].get("type") in accepted]
            first = min(fitting or members, key=lambda k: distance[index, k])
            site = sites[first]
            row.update({"site_id": site.get("cluster_id"), "site_type": site.get("type"),
                        "centroid_error_m": float(distance[index, first]),
                        "site_size_m": site_size(site),
                        "point_count": site.get("point_count"),
                        "site_ids": [sites[k].get("cluster_id") for k in members]})
            counts = {}
            for k in members:
                counts[str(sites[k].get("type"))] = counts.get(str(sites[k].get("type")), 0) + 1
            row["site_types"] = counts
            row["type_ok"] = (None if accepted is None or site.get("type") is None
                              else site["type"] in accepted)
            true_size, found_size = row["true_size_m"], row["site_size_m"]
            row["size_ratio"] = ([f / t if t > 0 else None for f, t in zip(found_size, true_size)]
                                 if found_size else None)
            row.update(_size_numbers(item, [sites[k] for k in members], gate, too_large_factor))
        rows.append(row)
    false_sites = [{"site_id": s.get("cluster_id"), "type": s.get("type"),
                    "centroid": [round(float(v), 3) for v in s["centroid"]],
                    "point_count": s.get("point_count"), "near_item": False}
                   for k, s in enumerate(sites) if owner[k] < 0]
    return _finish(items, sites, rows, false_sites)


def align_by_icp(cloud_path, mesh_path, start):
    import open3d as o3d
    import trimesh
    mesh = trimesh.load(mesh_path)
    target_mesh = o3d.geometry.TriangleMesh(
        o3d.utility.Vector3dVector(np.asarray(mesh.vertices, dtype=np.float64)),
        o3d.utility.Vector3iVector(np.asarray(mesh.faces)))
    target = target_mesh.sample_points_uniformly(600000)
    target.estimate_normals()
    cloud = o3d.io.read_point_cloud(cloud_path)
    source = cloud.random_down_sample(min(1.0, 300000 / max(1, len(cloud.points))))
    # ICP finds T_mesh_from_map. The result is its inverse.
    transform = np.linalg.inv(start)
    estimation = o3d.pipelines.registration.TransformationEstimationPointToPlane()
    criteria = o3d.pipelines.registration.ICPConvergenceCriteria(max_iteration=80)
    result = None
    for max_distance in (1.5, 0.6, 0.3, 0.15, 0.08):
        result = o3d.pipelines.registration.registration_icp(
            source, target, max_distance, transform, estimation, criteria)
        transform = result.transformation
    return np.linalg.inv(transform), float(result.inlier_rmse), float(result.fitness)


def print_report(report):
    s = report["summary"]
    print(f"Damage items: {s['items']}   Stage 6 sites: {s['sites']}")
    print(f"  found {s['found']}   missed {s['missed']}   false sites {s['false_sites']}   "
          f"type correct {s['type_correct']}   type wrong {s['type_wrong']}   "
          f"optional, not found {s['optional_not_found']}")
    print(f"  sites on items {s['sites_in_items']} (more than one site: {s['sites_beyond_first']})   "
          f"false sites near an item {s['false_sites_near_item']}, "
          f"not near an item {s['false_sites_not_near_item']}   "
          f"items with a too large site {s['too_large']}")
    print("\nItem  kind                      wall  result  site  type found (expected)   error   "
          "size found/true (m)   sites  cover")
    for r in report["items"]:
        if r.get("group"):
            print(f"{r['id']!s:>4}  {r['kind']:<24}  {r['wall']:<4}  group   "
                  f"{r['pieces_found']} of {r['pieces']} pieces found; "
                  f"{r['site_count']} other site(s) in the area")
        elif r["found"]:
            size = ("-" if not r["site_size_m"] else
                    " x ".join(f"{v:.2f}" for v in r["site_size_m"]) + " / " +
                    " x ".join(f"{v:.2f}" for v in r["true_size_m"]))
            mark = {True: "ok", False: "WRONG", None: "?"}[r["type_ok"]]
            cover = r.get("coverage")
            cover_text = "-" if cover is None else f"{cover * 100:.0f}%"
            print(f"{r['id']!s:>4}  {r['kind']:<24}  {r['wall']:<4}  found   {r['site_id']!s:>4}  "
                  f"{r['site_type']!s:<9} ({r['expected_type']}) {mark:<5} "
                  f"{r['centroid_error_m'] * 100:5.1f} cm  {size}   "
                  f"{r['site_count']:>3}  {cover_text}" + ("  BIG" if r.get("too_large") else ""))
        else:
            print(f"{r['id']!s:>4}  {r['kind']:<24}  {r['wall']:<4}  "
                  + ("not found (optional)" if r["optional"] else "MISSED"))
    if report["false_sites"]:
        print("\nFalse sites (no damage item near them):" if report["summary"][
            "false_sites_near_item"] == 0 else "\nFalse sites (no site of the item matches them):")
        for f in report["false_sites"]:
            near = "  (near an item)" if f.get("near_item") else ""
            print(f"  site {f['site_id']} [{f['type']}] {f['point_count']} points at "
                  f"{f['centroid']}{near}")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clusters", required=True, help=".clusters.json of Stage 6")
    parser.add_argument("--damage", required=True, help="damage.json of the room")
    parser.add_argument("--map-info", help=".map_info.json of sim_build_map.py")
    parser.add_argument("--transform", help="JSON file with a 4 x 4 matrix T_map_from_mesh")
    parser.add_argument("--align-cloud", help="Cloud in the frame of the sites, for ICP")
    parser.add_argument("--mesh", help="Baseline mesh (for --align-cloud)")
    parser.add_argument("--gate", type=float, default=0.35,
                        help="Largest distance between a site and an item in m (default 0.35)")
    parser.add_argument("--near-margin", type=float, default=NEAR_MARGIN_M,
                        help="Added to half the diagonal of an item to make its sphere, in m "
                             f"(default {NEAR_MARGIN_M})")
    parser.add_argument("--too-large-factor", type=float, default=TOO_LARGE_FACTOR,
                        help="A site is too large when its larger side is more than this "
                             f"multiple of the larger side of the item (default {TOO_LARGE_FACTOR})")
    parser.add_argument("--one-site-per-item", action="store_true",
                        help="The first version of the matching: at most one site for each item")
    parser.add_argument("--json", help="Write the result to this JSON file")
    parser.add_argument("--fail-on-error", action="store_true",
                        help="Exit code 2 if an item is missed or a site is false")
    args = parser.parse_args()

    transform = np.eye(4)
    if args.map_info:
        transform = np.array(load_json(args.map_info)["T_map_from_mesh"], dtype=np.float64)
    if args.transform:
        transform = np.array(load_json(args.transform), dtype=np.float64)
    if transform.shape != (4, 4):
        print("ERROR: The transform must be a 4 x 4 matrix.")
        return 1
    if args.align_cloud:
        if not args.mesh:
            print("ERROR: --align-cloud needs --mesh.")
            return 1
        transform, rmse, fitness = align_by_icp(args.align_cloud, args.mesh, transform)
        print(f"ICP alignment: RMS {rmse * 100:.2f} cm, fitness {fitness:.2f}")

    items, sites = load_damage(args.damage), load_sites(args.clusters)
    scorer = score_one_site if args.one_site_per_item else score
    report = scorer(items, sites, transform, args.gate, args.near_margin, args.too_large_factor)
    report["matching"] = "one site per item" if args.one_site_per_item else "sphere"
    report["transform_T_map_from_mesh"] = transform.tolist()
    print_report(report)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
        print(f"\nResult saved to: {args.json}")
    s = report["summary"]
    if args.fail_on_error and (s["missed"] or s["false_sites"]):
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
