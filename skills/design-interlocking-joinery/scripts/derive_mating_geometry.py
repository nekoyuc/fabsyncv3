#!/usr/bin/env python3
"""Derive complementary joint dimensions from one nominal interface profile.

The male profile stays nominal. The female profile receives the entire fit
allowance so callers do not accidentally apply clearance twice.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any


EXAMPLE: dict[str, Any] = {
    "units": "mm",
    "fit": {"clearance_per_side": 0.15, "depth_clearance": 0.25},
    "host": {
        "profile_width": 24.0,
        "profile_height": 30.0,
        "available_depth": 22.0,
        "minimum_wall": 3.0,
        "through": False,
        "process": "cnc-router",
    },
    "feature": {
        "shape": "rectangular",
        "width": 10.0,
        "height": 8.0,
        "engagement_depth": 16.0,
        "tool_diameter": 6.0,
        "corner_relief": "dogbone",
    },
    "assembly": {"insertion_vector": [1, 0, 0]},
}


class SpecError(ValueError):
    pass


def number(mapping: dict[str, Any], key: str, *, positive: bool = True) -> float:
    value = mapping.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SpecError(f"{key!r} must be a number")
    result = float(value)
    if not math.isfinite(result):
        raise SpecError(f"{key!r} must be finite")
    if positive and result <= 0:
        raise SpecError(f"{key!r} must be greater than zero")
    return result


def rounded(value: float) -> float:
    return round(value, 6)


def check(level: str, code: str, message: str, **values: float) -> dict[str, Any]:
    item: dict[str, Any] = {"level": level, "code": code, "message": message}
    if values:
        item["values"] = {key: rounded(value) for key, value in values.items()}
    return item


def wall_check(name: str, actual: float, minimum: float) -> dict[str, Any]:
    if actual < 0:
        return check(
            "error",
            f"negative-{name}",
            f"The derived female cut exceeds the host at {name}.",
            actual=actual,
            minimum=minimum,
        )
    if actual < minimum:
        return check(
            "warning",
            f"thin-{name}",
            f"The remaining {name} is below the declared minimum wall.",
            actual=actual,
            minimum=minimum,
        )
    return check(
        "pass",
        f"wall-{name}",
        f"The remaining {name} meets the declared minimum wall.",
        actual=actual,
        minimum=minimum,
    )


def validate_assembly(spec: dict[str, Any], checks: list[dict[str, Any]]) -> None:
    assembly = spec.get("assembly")
    if assembly is None:
        checks.append(
            check(
                "warning",
                "missing-assembly-vector",
                "Declare an insertion vector and verify the swept assembly path in CAD.",
            )
        )
        return
    if not isinstance(assembly, dict):
        raise SpecError("'assembly' must be an object")
    vector = assembly.get("insertion_vector")
    if not isinstance(vector, list) or len(vector) != 3:
        raise SpecError("assembly.insertion_vector must contain three numbers")
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in vector):
        raise SpecError("assembly.insertion_vector must contain three numbers")
    magnitude = math.sqrt(sum(float(value) ** 2 for value in vector))
    if magnitude == 0:
        raise SpecError("assembly.insertion_vector must not be the zero vector")
    normalized = [rounded(float(value) / magnitude) for value in vector]
    checks.append(
        check(
            "pass",
            "assembly-vector",
            f"Use normalized insertion vector {normalized}; test the full swept volume.",
        )
    )


def derive(spec: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(spec, dict):
        raise SpecError("The root JSON value must be an object")

    units = spec.get("units", "mm")
    if not isinstance(units, str) or not units.strip():
        raise SpecError("'units' must be a non-empty string")

    fit = spec.get("fit", {})
    host = spec.get("host")
    feature = spec.get("feature")
    if not isinstance(fit, dict):
        raise SpecError("'fit' must be an object")
    if not isinstance(host, dict):
        raise SpecError("'host' must be an object")
    if not isinstance(feature, dict):
        raise SpecError("'feature' must be an object")

    clearance = number(fit, "clearance_per_side", positive=False)
    depth_clearance = number(fit, "depth_clearance", positive=False)
    if depth_clearance < 0:
        raise SpecError("'depth_clearance' must not be negative")

    host_width = number(host, "profile_width")
    host_height = number(host, "profile_height")
    available_depth = number(host, "available_depth")
    minimum_wall = number(host, "minimum_wall", positive=False)
    if minimum_wall < 0:
        raise SpecError("'minimum_wall' must not be negative")
    through = bool(host.get("through", False))

    shape = feature.get("shape")
    if shape not in {"rectangular", "round", "dovetail"}:
        raise SpecError("feature.shape must be rectangular, round, or dovetail")

    checks: list[dict[str, Any]] = []
    male: dict[str, Any] = {"shape": shape}
    female: dict[str, Any] = {"shape": shape}

    if shape == "rectangular":
        width = number(feature, "width")
        height = number(feature, "height")
        engagement = number(feature, "engagement_depth")
        female_width = width + 2 * clearance
        female_height = height + 2 * clearance
        female_depth = engagement + depth_clearance
        if min(female_width, female_height) <= 0:
            raise SpecError("The requested interference collapses the female profile")
        male.update(width=rounded(width), height=rounded(height), engagement_depth=rounded(engagement))
        female.update(
            width=rounded(female_width),
            height=rounded(female_height),
            cut_depth=rounded(female_depth),
        )
        side_wall = (host_width - female_width) / 2
        face_wall = (host_height - female_height) / 2
        checks.extend(
            [
                wall_check("side-wall", side_wall, minimum_wall),
                wall_check("face-wall", face_wall, minimum_wall),
            ]
        )
        tool_diameter = feature.get("tool_diameter")
        process = str(host.get("process", "")).lower()
        if tool_diameter is not None:
            diameter = number(feature, "tool_diameter")
            female["minimum_internal_radius"] = rounded(diameter / 2)
            if process in {"router", "cnc-router", "mill", "milling"} and not feature.get("corner_relief"):
                checks.append(
                    check(
                        "warning",
                        "router-corner-relief",
                        "A round cutter cannot make sharp internal corners; round the male or add dogbone/T-bone relief.",
                        minimum_internal_radius=diameter / 2,
                    )
                )

    elif shape == "round":
        diameter = number(feature, "diameter")
        engagement = number(feature, "engagement_depth")
        female_diameter = diameter + 2 * clearance
        female_depth = engagement + depth_clearance
        if female_diameter <= 0:
            raise SpecError("The requested interference collapses the female bore")
        male.update(diameter=rounded(diameter), engagement_depth=rounded(engagement))
        female.update(diameter=rounded(female_diameter), cut_depth=rounded(female_depth))
        checks.extend(
            [
                wall_check("side-wall", (host_width - female_diameter) / 2, minimum_wall),
                wall_check("face-wall", (host_height - female_diameter) / 2, minimum_wall),
            ]
        )

    else:
        neck_width = number(feature, "neck_width")
        profile_depth = number(feature, "profile_depth")
        flank_angle = number(feature, "flank_angle_deg")
        engagement = number(feature, "engagement_length")
        if not 0 < flank_angle < 45:
            raise SpecError("feature.flank_angle_deg must be between 0 and 45 degrees")
        radians = math.radians(flank_angle)
        outer_width = neck_width + 2 * profile_depth * math.tan(radians)
        horizontal_flank_offset = clearance / math.cos(radians)
        female_neck = neck_width + 2 * horizontal_flank_offset
        female_depth = profile_depth + depth_clearance
        female_outer = female_neck + 2 * female_depth * math.tan(radians)
        female_engagement = engagement + depth_clearance
        if min(female_neck, female_outer, female_depth) <= 0:
            raise SpecError("The requested interference collapses the female dovetail profile")
        male.update(
            neck_width=rounded(neck_width),
            outer_width=rounded(outer_width),
            profile_depth=rounded(profile_depth),
            flank_angle_deg=rounded(flank_angle),
            engagement_length=rounded(engagement),
        )
        female.update(
            neck_width=rounded(female_neck),
            outer_width=rounded(female_outer),
            profile_depth=rounded(female_depth),
            flank_angle_deg=rounded(flank_angle),
            cut_length=rounded(female_engagement),
            horizontal_flank_offset=rounded(horizontal_flank_offset),
        )
        checks.extend(
            [
                wall_check("side-wall", (host_width - female_outer) / 2, minimum_wall),
                wall_check("floor-wall", host_height - female_depth, minimum_wall),
            ]
        )
        process = str(host.get("process", "")).lower()
        if process in {"router", "cnc-router", "mill", "milling"}:
            cutter_angle = feature.get("dovetail_cutter_angle_deg")
            if cutter_angle is None or abs(
                number(feature, "dovetail_cutter_angle_deg") - flank_angle
            ) > 0.25:
                checks.append(
                    check(
                        "warning",
                        "dovetail-cutter",
                        "Verify cutter access and use a cutter whose flank angle matches the modeled dovetail.",
                    )
                )

    female_cut_depth = float(
        female.get("cut_depth", female.get("cut_length", feature.get("engagement_length", 0.0)))
    )
    if through:
        checks.append(check("pass", "through-cut", "The host declares this interface as through-cut."))
    else:
        checks.append(wall_check("end-wall", available_depth - female_cut_depth, minimum_wall))

    if clearance < 0:
        checks.append(
            check(
                "warning",
                "interference-fit",
                "Negative clearance requests interference; validate material strain, grain direction, and a physical coupon.",
                clearance_per_side=clearance,
            )
        )
    elif clearance == 0:
        checks.append(
            check(
                "warning",
                "zero-clearance",
                "Zero modeled clearance rarely survives real process variation; calibrate with a coupon.",
            )
        )
    else:
        checks.append(
            check(
                "pass",
                "clearance-policy",
                "The male stays nominal and the female receives the full per-side clearance once.",
                clearance_per_side=clearance,
                total_profile_allowance=2 * clearance,
            )
        )

    validate_assembly(spec, checks)
    summary = {
        "errors": sum(item["level"] == "error" for item in checks),
        "warnings": sum(item["level"] == "warning" for item in checks),
        "passes": sum(item["level"] == "pass" for item in checks),
    }
    return {
        "units": units,
        "fit_policy": "male nominal; apply fit offset to female once",
        "male": male,
        "female": female,
        "summary": summary,
        "checks": checks,
    }


def self_test() -> None:
    rectangular = derive(EXAMPLE)
    assert rectangular["female"]["width"] == 10.3
    assert rectangular["female"]["height"] == 8.3
    assert rectangular["female"]["cut_depth"] == 16.25

    round_spec = json.loads(json.dumps(EXAMPLE))
    round_spec["feature"] = {"shape": "round", "diameter": 6.0, "engagement_depth": 12.0}
    round_result = derive(round_spec)
    assert round_result["female"]["diameter"] == 6.3

    dovetail_spec = json.loads(json.dumps(EXAMPLE))
    dovetail_spec["host"]["process"] = "hand"
    dovetail_spec["feature"] = {
        "shape": "dovetail",
        "neck_width": 8.0,
        "profile_depth": 5.0,
        "flank_angle_deg": 10.0,
        "engagement_length": 16.0,
    }
    dovetail_result = derive(dovetail_spec)
    assert dovetail_result["male"]["outer_width"] > 9.7
    assert dovetail_result["female"]["outer_width"] > dovetail_result["male"]["outer_width"]
    print("self-test passed")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", nargs="?", type=Path, help="JSON joint-interface specification")
    parser.add_argument("--output", type=Path, help="write JSON result to this path")
    parser.add_argument("--example", action="store_true", help="print an example specification")
    parser.add_argument("--self-test", action="store_true", help="run built-in checks")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.self_test:
        self_test()
        return 0
    if args.example:
        print(json.dumps(EXAMPLE, indent=2, ensure_ascii=False))
        return 0
    if args.spec is None:
        raise SpecError("Provide a JSON spec, --example, or --self-test")
    with args.spec.open("r", encoding="utf-8") as handle:
        spec = json.load(handle)
    result = derive(spec)
    rendered = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 2 if result["summary"]["errors"] else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, json.JSONDecodeError, SpecError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
