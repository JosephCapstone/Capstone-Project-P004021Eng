"""Shared point-cloud loading and change-field selection."""


def find_distance_field(vertex):
    """Prefer signed M3C2 distances. Uncertainty and significance are not displacements."""
    candidates = []
    for name in vertex.data.dtype.names or ():
        key = name.lower().replace("_", " ").strip().removeprefix("scalar ")
        if key == "m3c2 distance":
            return name
        if "uncertain" in key or "signif" in key:
            continue
        if "distance" in key or key == "m3c2":
            candidates.append((0 if "m3c2" in key else 1, name))
    return min(candidates, key=lambda item: item[0])[1] if candidates else None


def find_change_field(vertex):
    """The field that colours a layer."""
    if "change_inward" in (vertex.data.dtype.names or ()):
        return "change_inward"
    return find_distance_field(vertex)


def load_cloud(path):
    import open3d as o3d

    pcd = o3d.io.read_point_cloud(str(path))
    if len(pcd.points) == 0:
        raise ValueError(f"'{path}' loaded but has zero points.")
    return pcd
