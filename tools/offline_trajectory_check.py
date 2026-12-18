#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline checker for under-bridge inspection trajectory CSV files. Uses the Python standard library only and does not connect to a flight controller or simulator."""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

KINDS = {"ground_truth": "ground truth", "measured": "measured", "synthetic": "synthetic"}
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
                raise ValidationError(f"{path}: missing columns: {', '.join(missing)}")
            raw_rows = list(reader)
    except OSError as exc:
        raise ValidationError(f"cannot read {path}: {exc}") from exc
    if len(raw_rows) < 2:
        raise ValidationError(f"{path}: at least 2 trajectory records are required, got {len(raw_rows)}")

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
            errors.append(f"line {line_no} sample_id is empty")
        elif sample_id in seen_ids:
            errors.append(f"line {line_no} duplicate sample_id: {sample_id}")
        seen_ids.add(sample_id)
        if not frame_id:
            errors.append(f"line {line_no} frame_id is empty")
        frame_ids.add(frame_id)
        if kind != expected_kind:
            errors.append(f"line {line_no} class is {kind!r}, command requires {expected_kind!r}")
        if not source:
            errors.append(f"line {line_no} source is empty; state the source or generation method")

        values = {}
        for field in ("timestamp_s", "x_m", "y_m", "z_m"):
            try:
                number = float(raw.get(field, ""))
                if not math.isfinite(number):
                    raise ValueError("non-finite number")
                values[field] = number
            except (TypeError, ValueError):
                errors.append(f"line {line_no} {field} is not a finite number")
        if "timestamp_s" in values:
            t = values["timestamp_s"]
            if previous_time is not None and t <= previous_time:
                errors.append(f"line {line_no} timestamp is not strictly increasing ({t:g} s)")
            previous_time = t
        if all(k in values for k in ("timestamp_s", "x_m", "y_m", "z_m")):
            rows.append({"sample_id": sample_id, "frame_id": frame_id, "data_class": kind,
                         "source": source, **values})

    if len(frame_ids) != 1:
        errors.append(f"one file must use a single frame, found {len(frame_ids)} frame_id values")
    if errors:
        shown = errors[:20]
        extra = f"\nand {len(errors) - 20} more items" if len(errors) > 20 else ""
        raise ValidationError(f"{path}:\n- " + "\n- ".join(shown) + extra)
    return {"path": str(path), "data_class": expected_kind, "rows": rows,
            "frame_id": next(iter(frame_ids)), "count": len(rows)}


def compare_tracks(estimate: dict, truth: dict) -> dict:
    if estimate["frame_id"] != truth["frame_id"]:
        raise ValidationError(
            f"frame mismatch: trajectory {estimate['frame_id']!r}, truth {truth['frame_id']!r}"
        )
    estimated = {r["sample_id"]: r for r in estimate["rows"]}
    reference = {r["sample_id"]: r for r in truth["rows"]}
    if estimated.keys() != reference.keys():
        missing_est = sorted(reference.keys() - estimated.keys())
        missing_truth = sorted(estimated.keys() - reference.keys())
        raise ValidationError(
            f"sample_id values are not paired; estimate is missing {missing_est[:5]}, truth is missing {missing_truth[:5]}"
        )
    errors_3d = []
    errors_xy = []
    for sample_id in estimated:
        e, t = estimated[sample_id], reference[sample_id]
        if abs(e["timestamp_s"] - t["timestamp_s"]) > 1e-6:
            raise ValidationError(f"sample_id={sample_id}: timestamps differ between the two files")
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
        description="Check an under-bridge inspection trajectory CSV offline. Does not start a simulator, connect to ROS or PX4, or send control commands."
    )
    parser.add_argument("--input", required=True, type=Path, help="CSV to check")
    parser.add_argument("--expect-class", required=True, choices=KINDS,
                        help="declared input class: ground_truth, measured, or synthetic")
    parser.add_argument("--truth", type=Path, help="optional ground-truth CSV for paired comparison")
    parser.add_argument("--max-rmse-3d-m", type=float, help="optional 3D RMSE limit in meters for the ground-truth comparison")
    parser.add_argument("--json", action="store_true", help="write JSON for script use")
    args = parser.parse_args()
    if args.expect_class == "ground_truth":
        parser.error("--input is the trajectory to evaluate; provide ground truth with --truth")
    if args.max_rmse_3d_m is not None and (not math.isfinite(args.max_rmse_3d_m) or args.max_rmse_3d_m < 0):
        parser.error("--max-rmse-3d-m must be a finite non-negative number")
    if args.max_rmse_3d_m is not None and args.truth is None:
        parser.error("--truth is required when an RMSE limit is set")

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
            print(f"offline structure check: {result['status']}")
            print(f"data class: {traj['data_class_zh']} ({traj['data_class']}; declared on every row)")
            print(f"records: {traj['samples']}; frame: {traj['frame_id']}")
            print(f"input: {traj['file']}")
            if "comparison" in result:
                m = result["comparison"]
                print(f"paired truth: {result['truth']['file']} ({m['paired_samples']} paired samples)")
                print(f"XY RMSE: {m['rmse_xy_m']:.6f} m; 3D RMSE: {m['rmse_3d_m']:.6f} m; max 3D error: {m['max_error_3d_m']:.6f} m")
                if "threshold" in result:
                    print(f"user RMSE limit: {args.max_rmse_3d_m:.6f} m; {'passed' if result['threshold']['passed'] else 'failed'}")
            print("This result only means the offline format and consistency check passed. It does not certify flight safety, obstacle avoidance, or under-bridge clearance.")
        return 0 if result["status"] == "PASS" else 2
    except ValidationError as exc:
        if args.json:
            print(json.dumps({"status": "FAIL", "error": str(exc)}, ensure_ascii=False, indent=2))
        else:
            print(f"offline check failed:\n{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
