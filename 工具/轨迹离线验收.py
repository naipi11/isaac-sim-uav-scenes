#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""桥下巡检轨迹 CSV 离线验收器；仅使用 Python 标准库，不连接飞控或仿真器。"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

KINDS = {"ground_truth": "真值", "measured": "实测", "synthetic": "合成"}
FIELDS = ("sample_id", "timestamp_s", "frame_id", "x_m", "y_m", "z_m", "data_class", "source")


class ValidationError(Exception):
    pass


def load_track(path: Path, expected_kind: str) -> dict:
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            headers = reader.fieldnames or []
            missing = [name for name in FIELDS if name not in headers]
            if missing:
                raise ValidationError(f"{path}: 缺少列：{', '.join(missing)}")
            raw_rows = list(reader)
    except OSError as exc:
        raise ValidationError(f"无法读取 {path}: {exc}") from exc
    if len(raw_rows) < 2:
        raise ValidationError(f"{path}: 至少需要 2 条轨迹记录，当前 {len(raw_rows)} 条")

    rows = []
    errors = []
    seen_ids = set()
    frame_ids = set()
    previous_time = None
    for line_no, raw in enumerate(raw_rows, start=2):
        sample_id = (raw.get("sample_id") or "").strip()
        frame_id = (raw.get("frame_id") or "").strip()
        kind = (raw.get("data_class") or "").strip()
        source = (raw.get("source") or "").strip()
        if not sample_id:
            errors.append(f"第 {line_no} 行 sample_id 为空")
        elif sample_id in seen_ids:
            errors.append(f"第 {line_no} 行 sample_id 重复：{sample_id}")
        seen_ids.add(sample_id)
        if not frame_id:
            errors.append(f"第 {line_no} 行 frame_id 为空")
        frame_ids.add(frame_id)
        if kind != expected_kind:
            errors.append(f"第 {line_no} 行分类为 {kind!r}，命令要求 {expected_kind!r}")
        if not source:
            errors.append(f"第 {line_no} 行 source 为空；请写明来源或生成方法")

        values = {}
        for field in ("timestamp_s", "x_m", "y_m", "z_m"):
            try:
                number = float(raw.get(field, ""))
                if not math.isfinite(number):
                    raise ValueError("非有限数")
                values[field] = number
            except (TypeError, ValueError):
                errors.append(f"第 {line_no} 行 {field} 不是有限数值")
        if "timestamp_s" in values:
            t = values["timestamp_s"]
            if previous_time is not None and t <= previous_time:
                errors.append(f"第 {line_no} 行时间戳未严格递增（{t:g} 秒）")
            previous_time = t
        if all(k in values for k in ("timestamp_s", "x_m", "y_m", "z_m")):
            rows.append({"sample_id": sample_id, "frame_id": frame_id, "data_class": kind,
                         "source": source, **values})

    if len(frame_ids) != 1:
        errors.append(f"同一文件必须使用单一坐标系，发现 {len(frame_ids)} 个 frame_id")
    if errors:
        shown = errors[:20]
        extra = f"\n……另有 {len(errors) - 20} 项" if len(errors) > 20 else ""
        raise ValidationError(f"{path}:\n- " + "\n- ".join(shown) + extra)
    return {"path": str(path), "data_class": expected_kind, "rows": rows,
            "frame_id": next(iter(frame_ids)), "count": len(rows)}


def compare_tracks(estimate: dict, truth: dict) -> dict:
    if estimate["frame_id"] != truth["frame_id"]:
        raise ValidationError(
            f"坐标系不一致：轨迹 {estimate['frame_id']!r}，真值 {truth['frame_id']!r}"
        )
    estimated = {r["sample_id"]: r for r in estimate["rows"]}
    reference = {r["sample_id"]: r for r in truth["rows"]}
    if estimated.keys() != reference.keys():
        missing_est = sorted(reference.keys() - estimated.keys())
        missing_truth = sorted(estimated.keys() - reference.keys())
        raise ValidationError(
            f"sample_id 未一一配对；估计数据缺少 {missing_est[:5]}，真值数据缺少 {missing_truth[:5]}"
        )
    errors_3d = []
    errors_xy = []
    for sample_id in estimated:
        e, t = estimated[sample_id], reference[sample_id]
        if abs(e["timestamp_s"] - t["timestamp_s"]) > 1e-6:
            raise ValidationError(f"sample_id={sample_id}: 两份数据时间戳不一致")
        dx, dy, dz = (e[k] - t[k] for k in ("x_m", "y_m", "z_m"))
        errors_xy.append(math.hypot(dx, dy))
        errors_3d.append(math.sqrt(dx * dx + dy * dy + dz * dz))
    return {
        "paired_samples": len(errors_3d),
        "rmse_xy_m": math.sqrt(sum(x * x for x in errors_xy) / len(errors_xy)),
        "rmse_3d_m": math.sqrt(sum(x * x for x in errors_3d) / len(errors_3d)),
        "max_error_3d_m": max(errors_3d),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="离线检查桥下巡检轨迹 CSV。不会启动仿真器、连接 ROS/PX4 或发送控制指令。"
    )
    parser.add_argument("--input", required=True, type=Path, help="待验收 CSV")
    parser.add_argument("--expect-class", required=True, choices=KINDS,
                        help="声明输入数据类别：ground_truth / measured / synthetic")
    parser.add_argument("--truth", type=Path, help="可选：用于配对比较的真值 CSV")
    parser.add_argument("--max-rmse-3d-m", type=float, help="可选：真值对比的三维 RMSE 上限（米）")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出，便于脚本调用")
    args = parser.parse_args()
    if args.expect_class == "ground_truth":
        parser.error("--input 是待评估轨迹；真值请用 --truth 提供")
    if args.max_rmse_3d_m is not None and (not math.isfinite(args.max_rmse_3d_m) or args.max_rmse_3d_m < 0):
        parser.error("--max-rmse-3d-m 必须是有限的非负数")
    if args.max_rmse_3d_m is not None and args.truth is None:
        parser.error("设置 RMSE 上限时必须同时提供 --truth")

    try:
        estimate = load_track(args.input, args.expect_class)
        result = {"status": "PASS", "trajectory": {
            "file": estimate["path"], "data_class": estimate["data_class"],
            "data_class_zh": KINDS[estimate["data_class"]],
            "samples": estimate["count"], "frame_id": estimate["frame_id"]}}
        if args.truth:
            truth = load_track(args.truth, "ground_truth")
            metrics = compare_tracks(estimate, truth)
            result["truth"] = {"file": truth["path"], "data_class": "ground_truth",
                               "data_class_zh": KINDS["ground_truth"],
                               "samples": truth["count"], "frame_id": truth["frame_id"]}
            result["comparison"] = metrics
            if args.max_rmse_3d_m is not None:
                passed = metrics["rmse_3d_m"] <= args.max_rmse_3d_m
                result["threshold"] = {"max_rmse_3d_m": args.max_rmse_3d_m, "passed": passed}
                if not passed:
                    result["status"] = "FAIL"
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            traj = result["trajectory"]
            print(f"离线结构验收：{result['status']}")
            print(f"数据类别：{traj['data_class_zh']}（{traj['data_class']}；由文件逐行声明）")
            print(f"记录数：{traj['samples']}；坐标系：{traj['frame_id']}")
            print(f"输入：{traj['file']}")
            if "comparison" in result:
                m = result["comparison"]
                print(f"配对真值：{result['truth']['file']}（{m['paired_samples']} 对样本）")
                print(f"XY RMSE：{m['rmse_xy_m']:.6f} m；三维 RMSE：{m['rmse_3d_m']:.6f} m；最大三维误差：{m['max_error_3d_m']:.6f} m")
                if "threshold" in result:
                    print(f"用户给定 RMSE 上限：{args.max_rmse_3d_m:.6f} m；{'通过' if result['threshold']['passed'] else '未通过'}")
            print("说明：该结果只表示离线格式/一致性检查通过，不代表飞行安全、避障能力或桥下净空合格。")
        return 0 if result["status"] == "PASS" else 2
    except ValidationError as exc:
        if args.json:
            print(json.dumps({"status": "FAIL", "error": str(exc)}, ensure_ascii=False, indent=2))
        else:
            print(f"离线验收失败：\n{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
