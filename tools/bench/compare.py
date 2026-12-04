#!/usr/bin/env python3
"""Compare two canonical load-state documents under the bench contract.

Classes follow docs/bench-contract.md:
  E exact, C constant float (abs 1e-6), T transform (1e-4 m, 1e-5 rad).

Run:
  python tools/bench/compare.py base.json head.json
  python tools/bench/compare.py --json base.json head.json
  python tools/bench/compare.py --selftest
"""

import argparse
import copy
import json
import math
import sys

TOL_C = 1e-6
TOL_T = 1e-4
TOL_R = 1e-5

BODY_EXACT = ("name", "type", "part_type", "layer", "rb", "constraints", "kinematic", "interpolation")
BODY_C = ("mass", "drag", "angular_drag")
BODY_T = {"pos": TOL_T, "rot": TOL_R, "scale": TOL_T}

COLLIDER_EXACT = ("body", "type", "enabled", "trigger", "direction", "convex")
COLLIDER_C = ("radius", "height")
COLLIDER_T = {"bounds_center": TOL_T, "bounds_size": TOL_T, "size": TOL_T, "center": TOL_T}

MATERIAL_EXACT = ("friction_combine", "bounce_combine")
MATERIAL_C = ("dynamic", "static", "bounciness")

JOINT_EXACT = ("type", "a", "b", "use_limits")
JOINT_C = ("anchor", "axis", "break_force", "break_torque")
JOINT_LIMITS_C = ("min", "max", "min_bounce", "max_bounce")
JOINT_SPRING_C = ("spring", "damper", "min", "max")


def is_num(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def close(left, right, tol):
    if left is None or right is None:
        return left is None and right is None
    if not is_num(left) or not is_num(right):
        return left == right
    return math.isclose(left, right, rel_tol=1e-9, abs_tol=tol)


def report(diffs, missing, path, left, right, kind):
    if left is None and right is None:
        return
    if is_num(left) and is_num(right):
        if close(left, right, TOL_C if kind == "C" else TOL_T):
            return
        diffs.append({"path": path, "kind": kind, "expected": left, "actual": right})
        return
    if isinstance(left, list) and isinstance(right, list):
        if len(left) != len(right):
            diffs.append({"path": path, "kind": kind, "expected": left, "actual": right})
            return
        for index, (a, b) in enumerate(zip(left, right)):
            report(diffs, missing, f"{path}/{index}", a, b, kind)
        return
    if left != right:
        diffs.append({"path": path, "kind": "E", "expected": left, "actual": right})


def compare_fields(diffs, missing, path, left, right, exact=(), const=(), transform=None):
    transform = transform or {}
    keys = set(left) | set(right)
    for key in sorted(keys):
        if key not in left or key not in right:
            missing.append({"path": f"{path}/{key}", "present": key in left and key in right})
            continue
        if key in exact:
            report(diffs, missing, f"{path}/{key}", left[key], right[key], "E")
        elif key in const:
            report(diffs, missing, f"{path}/{key}", left[key], right[key], "C")
        elif key in transform:
            report(diffs, missing, f"{path}/{key}", left[key], right[key], "T")


def index_by(items, path, diffs, missing):
    if not isinstance(items, list):
        missing.append({"path": path, "present": False})
        return {}
    out = {}
    for index, item in enumerate(items):
        if not isinstance(item, dict) or "id" not in item:
            missing.append({"path": f"{path}/{index}/id", "present": False})
            continue
        if item["id"] in out:
            diffs.append({"path": f"{path}/{index}", "kind": "E", "expected": "unique id", "actual": item["id"]})
            continue
        out[item["id"]] = item
    return out


def compare_body(diffs, missing, left, right):
    path = f"/bodies/{left['id']}"
    compare_fields(diffs, missing, path, left, right, exact=BODY_EXACT, const=BODY_C, transform=BODY_T)


def compare_collider(diffs, missing, left, right):
    path = f"/colliders/{left['id']}"
    compare_fields(diffs, missing, path, left, right, exact=COLLIDER_EXACT, const=COLLIDER_C, transform=COLLIDER_T)


def compare_material(diffs, missing, name, left, right):
    path = f"/materials/{name}"
    compare_fields(diffs, missing, path, left, right, exact=MATERIAL_EXACT, const=MATERIAL_C)


def compare_joint(diffs, missing, left, right):
    path = f"/joints/{left['id']}"
    compare_fields(diffs, missing, path, left, right, exact=JOINT_EXACT, const=JOINT_C, transform={"anchor": TOL_C, "axis": TOL_C})
    for section, fields in (("limits", JOINT_LIMITS_C), ("spring", JOINT_SPRING_C)):
        if section in left or section in right:
            if section not in left or section not in right:
                missing.append({"path": f"{path}/{section}", "present": section in left and section in right})
                continue
            compare_fields(diffs, missing, f"{path}/{section}", left[section], right[section], const=fields)


def compare(base, head):
    diffs = []
    missing = []
    for section in ("globals",):
        if section not in base or section not in head:
            missing.append({"path": f"/{section}", "present": section in base and section in head})
            continue
        compare_fields(diffs, missing, f"/{section}", base[section], head[section], const=tuple(base[section]))
    for section in ("bodies", "colliders", "joints"):
        left = index_by(base.get(section), f"/{section}", diffs, missing)
        right = index_by(head.get(section), f"/{section}", diffs, missing)
        for key in sorted(set(left) | set(right)):
            if key not in left or key not in right:
                missing.append({"path": f"/{section}/{key}", "present": key in left and key in right})
                continue
            if section == "bodies":
                compare_body(diffs, missing, left[key], right[key])
            elif section == "colliders":
                compare_collider(diffs, missing, left[key], right[key])
            else:
                compare_joint(diffs, missing, left[key], right[key])
    left = base.get("materials") or {}
    right = head.get("materials") or {}
    for name in sorted(set(left) | set(right)):
        if name not in left or name not in right:
            missing.append({"path": f"/materials/{name}", "present": name in left and name in right})
            continue
        compare_material(diffs, missing, name, left[name], right[name])
    for section in ("contraption",):
        if section not in base or section not in head:
            missing.append({"path": f"/{section}", "present": section in base and section in head})
            continue
        for key in ("parts", "connections"):
            if key not in base[section] or key not in head[section]:
                missing.append({"path": f"/{section}/{key}", "present": key in base[section] and key in head[section]})
                continue
            if base[section][key] != head[section][key]:
                diffs.append({"path": f"/{section}/{key}", "kind": "E", "expected": base[section][key], "actual": head[section][key]})
    verdict = "FAIL" if diffs else ("UNMEASURED" if missing else "PASS")
    return {"verdict": verdict, "diffs": diffs, "missing": missing}


def selftest():
    doc = {
        "meta": {"unity": "3.5.6f4", "frame": 1},
        "globals": {"fixed_dt": 0.02, "gravity": [0, -9.81, 0], "solver_iterations": 6},
        "bodies": [
            {
                "id": "p0", "name": "Part_Frame", "type": "Frame", "part_type": "WoodenFrame",
                "layer": 0, "rb": True, "mass": 0.5, "drag": 0.2, "angular_drag": 0.05,
                "constraints": 56, "kinematic": False, "interpolation": 0,
                "pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0, 1.0], "scale": [1.0, 1.0, 1.0],
            }
        ],
        "colliders": [],
        "materials": {},
        "joints": [],
        "contraption": {"parts": ["p0"], "connections": []},
        "events": [],
        "trace": [],
    }
    if compare(doc, copy.deepcopy(doc))["verdict"] != "PASS":
        print("SELFTEST FAIL: identical docs")
        return 1
    mutated = copy.deepcopy(doc)
    mutated["bodies"][0]["mass"] = 0.6
    if compare(doc, mutated)["verdict"] != "FAIL":
        print("SELFTEST FAIL: mass mutation invisible")
        return 1
    missing = copy.deepcopy(doc)
    del missing["bodies"][0]["drag"]
    if compare(doc, missing)["verdict"] != "UNMEASURED":
        print("SELFTEST FAIL: missing field accepted")
        return 1
    moved = copy.deepcopy(doc)
    moved["bodies"][0]["pos"] = [0.0, 1e-5, 0.0]
    if compare(doc, moved)["verdict"] != "PASS":
        print("SELFTEST FAIL: transform tolerance too tight")
        return 1
    print("SELFTEST OK")
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("base", nargs="?")
    parser.add_argument("head", nargs="?")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if not args.base or not args.head:
        parser.error("base and head are required")
    with open(args.base, encoding="utf-8") as handle:
        base = json.load(handle)
    with open(args.head, encoding="utf-8") as handle:
        head = json.load(handle)
    result = compare(base, head)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(result["verdict"])
        for item in result["diffs"][:20]:
            print(f"  {item['path']} [{item['kind']}] expected={item['expected']} actual={item['actual']}")
        for item in result["missing"][:20]:
            print(f"  {item['path']} missing")
    return 0 if result["verdict"] == "PASS" else (2 if result["verdict"] == "UNMEASURED" else 1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())