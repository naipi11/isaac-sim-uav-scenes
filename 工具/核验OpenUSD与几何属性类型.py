# -*- coding: utf-8 -*-
"""用隔离的 OpenUSD 26.11 Python 包检查组合层、机体属性类型与相对引用。"""
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

from pxr import Usd, UsdGeom, UsdPhysics


组合场景路径, 机体路径, 记录路径 = sys.argv[1:4]


def sha256(路径):
    摘要 = hashlib.sha256()
    with open(路径, "rb") as 文件:
        for 块 in iter(lambda: 文件.read(1024 * 1024), b""):
            摘要.update(块)
    return 摘要.hexdigest()


组合层 = Usd.Stage.Open(os.path.abspath(组合场景路径))
机体层 = Usd.Stage.Open(os.path.abspath(机体路径))
if 组合层 is None or 机体层 is None:
    raise RuntimeError("OpenUSD 未能打开组合层或机体 USD。")

米每单位 = float(UsdGeom.GetStageMetersPerUnit(组合层))
向上轴 = str(UsdGeom.GetStageUpAxis(组合层))
if 米每单位 != 1.0 or 向上轴 != "Z":
    raise AssertionError(f"组合场景坐标制不符：metersPerUnit={米每单位}, upAxis={向上轴}")

必需相机 = ["/World/InspectionCamera", "/World/OverviewCamera"]
缺失相机 = [路径 for 路径 in 必需相机 if not 组合层.GetPrimAtPath(路径).IsValid()]
if 缺失相机:
    raise AssertionError(f"组合场景相机缺失：{缺失相机}")

桥梁引用 = [
    层.realPath
    for 层 in 组合层.GetUsedLayers()
    if 层.realPath and "三跨混凝土梁桥_米制Z向上.usda" in 层.realPath
]
if not 桥梁引用:
    raise AssertionError("组合场景没有解析到同级桥梁目录中的桥梁 USD 相对引用。")

碰撞体数 = sum(1 for prim in 组合层.Traverse() if prim.HasAPI(UsdPhysics.CollisionAPI))
if 碰撞体数 < 1:
    raise AssertionError("组合场景没有可识别的 USD Physics 碰撞体。")

机体根 = 机体层.GetDefaultPrim()
if not 机体根 or not 机体根.IsValid():
    raise AssertionError("机体 USD 没有有效 defaultPrim。")
if not 机体根.HasAPI(UsdPhysics.RigidBodyAPI):
    raise AssertionError("机体根节点未应用 PhysicsRigidBodyAPI。")
质量API = UsdPhysics.MassAPI(机体根)
质量属性 = 质量API.GetMassAttr()
质心属性 = 质量API.GetCenterOfMassAttr()
惯量属性 = 质量API.GetDiagonalInertiaAttr()
类型核对 = {
    "physics:mass": str(质量属性.GetTypeName()),
    "physics:centerOfMass": str(质心属性.GetTypeName()),
    "physics:diagonalInertia": str(惯量属性.GetTypeName()),
}
期望类型 = {
    "physics:mass": "float",
    "physics:centerOfMass": "point3f",
    "physics:diagonalInertia": "float3",
}
if 类型核对 != 期望类型:
    raise AssertionError(f"USD Physics schema 字段类型不符：{类型核对}")

Cube尺寸类型 = []
Cylinder类型 = []
for prim in 机体层.Traverse():
    if prim.IsA(UsdGeom.Cube):
        Cube尺寸类型.append(str(UsdGeom.Cube(prim).GetSizeAttr().GetTypeName()))
    if prim.IsA(UsdGeom.Cylinder):
        圆柱 = UsdGeom.Cylinder(prim)
        Cylinder类型.extend([
            str(圆柱.GetRadiusAttr().GetTypeName()),
            str(圆柱.GetHeightAttr().GetTypeName()),
        ])
if not Cube尺寸类型 or set(Cube尺寸类型) != {"double"}:
    raise AssertionError(f"UsdGeomCube.size 应为 double，实得 {sorted(set(Cube尺寸类型))}")
if not Cylinder类型 or set(Cylinder类型) != {"double"}:
    raise AssertionError(f"UsdGeomCylinder.radius/height 应为 double，实得 {sorted(set(Cylinder类型))}")

报告 = {
    "状态": "通过",
    "时间UTC": datetime.now(timezone.utc).isoformat(),
    "OpenUSD运行时": "26.11 隔离 Python 包",
    "组合场景": os.path.abspath(组合场景路径),
    "组合场景SHA256": sha256(组合场景路径),
    "组合场景米每单位": 米每单位,
    "组合场景向上轴": 向上轴,
    "相机Prim": 必需相机,
    "已解析桥梁相对引用": 桥梁引用,
    "场景碰撞体数量": 碰撞体数,
    "机体USD": os.path.abspath(机体路径),
    "机体USDSHA256": sha256(机体路径),
    "UsdGeomCube.size类型": sorted(set(Cube尺寸类型)),
    "UsdGeomCylinder.radius_height类型": sorted(set(Cylinder类型)),
    "UsdPhysics属性类型": 类型核对,
}
os.makedirs(os.path.dirname(os.path.abspath(记录路径)), exist_ok=True)
with open(记录路径, "w", encoding="utf-8") as 文件:
    json.dump(报告, 文件, ensure_ascii=False, indent=2, allow_nan=False)
    文件.write("\n")
print(json.dumps(报告, ensure_ascii=False, indent=2))
