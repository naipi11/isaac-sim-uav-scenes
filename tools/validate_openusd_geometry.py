# -*- coding: utf-8 -*-
"""Check composed USD layers, airframe attribute types, and relative references with an isolated OpenUSD 26.11 Python package."""
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

from pxr import Usd, UsdGeom, UsdPhysics


scene_path, airframe_path, report_path = sys.argv[1:4]


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


scene = Usd.Stage.Open(os.path.abspath(scene_path))
airframe = Usd.Stage.Open(os.path.abspath(airframe_path))
if scene is None or airframe is None:
    raise RuntimeError("OpenUSD could not open the composed scene or airframe USD.")

meters_per_unit = float(UsdGeom.GetStageMetersPerUnit(scene))
up_axis = str(UsdGeom.GetStageUpAxis(scene))
if meters_per_unit != 1.0 or up_axis != "Z":
    raise AssertionError(f"Scene frame mismatch: metersPerUnit={meters_per_unit}, upAxis={up_axis}")

required_cameras = ["/World/InspectionCamera", "/World/OverviewCamera"]
missing_cameras = [path for path in required_cameras if not scene.GetPrimAtPath(path).IsValid()]
if missing_cameras:
    raise AssertionError(f"Composed scene is missing cameras: {missing_cameras}")

bridge_references = [
    layer.realPath
    for layer in scene.GetUsedLayers()
    if layer.realPath and "three_span_concrete_bridge_metric_z_up.usda" in layer.realPath
]
if not bridge_references:
    raise AssertionError("The composed scene did not resolve the relative bridge USD reference.")

collider_count = sum(1 for prim in scene.Traverse() if prim.HasAPI(UsdPhysics.CollisionAPI))
if collider_count < 1:
    raise AssertionError("The composed scene has no recognizable USD Physics collider.")

airframe_root = airframe.GetDefaultPrim()
if not airframe_root or not airframe_root.IsValid():
    raise AssertionError("The airframe USD has no valid defaultPrim.")
if not airframe_root.HasAPI(UsdPhysics.RigidBodyAPI):
    raise AssertionError("The airframe root does not apply PhysicsRigidBodyAPI.")

mass_api = UsdPhysics.MassAPI(airframe_root)
mass_attr = mass_api.GetMassAttr()
center_attr = mass_api.GetCenterOfMassAttr()
inertia_attr = mass_api.GetDiagonalInertiaAttr()
type_check = {
    "physics:mass": str(mass_attr.GetTypeName()),
    "physics:centerOfMass": str(center_attr.GetTypeName()),
    "physics:diagonalInertia": str(inertia_attr.GetTypeName()),
}
expected_types = {
    "physics:mass": "float",
    "physics:centerOfMass": "point3f",
    "physics:diagonalInertia": "float3",
}
if type_check != expected_types:
    raise AssertionError(f"USD Physics schema field types do not match: {type_check}")

cube_size_types = []
cylinder_types = []
for prim in airframe.Traverse():
    if prim.IsA(UsdGeom.Cube):
        cube_size_types.append(str(UsdGeom.Cube(prim).GetSizeAttr().GetTypeName()))
    if prim.IsA(UsdGeom.Cylinder):
        cylinder = UsdGeom.Cylinder(prim)
        cylinder_types.extend([
            str(cylinder.GetRadiusAttr().GetTypeName()),
            str(cylinder.GetHeightAttr().GetTypeName()),
        ])
if not cube_size_types or set(cube_size_types) != {"double"}:
    raise AssertionError(f"UsdGeomCube.size must be double, got {sorted(set(cube_size_types))}")
if not cylinder_types or set(cylinder_types) != {"double"}:
    raise AssertionError(f"UsdGeomCylinder.radius/height must be double, got {sorted(set(cylinder_types))}")

report = {
    "status": "passed",
    "time_utc": datetime.now(timezone.utc).isoformat(),
    "openusd_runtime": "26.11 isolated Python package",
    "scene": os.path.abspath(scene_path),
    "scene_sha256": sha256(scene_path),
    "scene_meters_per_unit": meters_per_unit,
    "scene_up_axis": up_axis,
    "camera_prims": required_cameras,
    "resolved_bridge_references": bridge_references,
    "scene_collider_count": collider_count,
    "airframe_usd": os.path.abspath(airframe_path),
    "airframe_usd_sha256": sha256(airframe_path),
    "usdgeom_cube_size_types": sorted(set(cube_size_types)),
    "usdgeom_cylinder_radius_height_types": sorted(set(cylinder_types)),
    "usdphysics_attribute_types": type_check,
}
os.makedirs(os.path.dirname(os.path.abspath(report_path)), exist_ok=True)
with open(report_path, "w", encoding="utf-8") as handle:
    json.dump(report, handle, ensure_ascii=False, indent=2, allow_nan=False)
    handle.write("\n")
print(json.dumps(report, ensure_ascii=False, indent=2))
