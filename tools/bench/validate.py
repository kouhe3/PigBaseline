#!/usr/bin/env python3
"""Validate a canonical document against docs/bench-contract.md.

Strict JSON: NaN/Infinity literals are rejected; non-finite floats must be null.

Run:
  python tools/bench/validate.py doc.json
  python tools/bench/validate.py --json doc.json
  python tools/bench/validate.py --selftest
"""

import argparse
import copy
import json
import sys


def is_num(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def err(errors, path, message):
    errors.append(f"{path}: {message}")


def vec(errors, path, value, size):
    if not isinstance(value, list) or len(value) != size:
        err(errors, path, f"expected vec{size}")
    elif not all(is_num(item) for item in value):
        err(errors, path, "non-numeric component")


def number(errors, path, value, allow_null=False):
    if value is None and allow_null:
        return
    if not is_num(value):
        err(errors, path, "expected number")


def integer(errors, path, value):
    if not is_int(value):
        err(errors, path, "expected integer")


def boolean(errors, path, value):
    if not isinstance(value, bool):
        err(errors, path, "expected boolean")


def text(errors, path, value, allow_null=False):
    if value is None and allow_null:
        return
    if not isinstance(value, str):
        err(errors, path, "expected string")


def unique_ids(errors, path, items):
    seen = set()
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            err(errors, f"{path}/{index}", "expected object")
            continue
        key = item.get("id")
        if not isinstance(key, str):
            err(errors, f"{path}/{index}/id", "expected string")
            continue
        if key in seen:
            err(errors, f"{path}/{index}/id", f"duplicate id {key}")
        seen.add(key)


def validate_globals(errors, doc):
    path = "/globals"
    if not isinstance(doc, dict):
        err(errors, path, "expected object")
        return
    for key in ("fixed_dt", "max_dt", "time_scale", "sleep_velocity", "sleep_angular_velocity",
                "max_angular_velocity", "min_penetration", "bounce_threshold"):
        if key not in doc:
            err(errors, f"{path}/{key}", "missing")
        else:
            number(errors, f"{path}/{key}", doc[key])
    if "gravity" not in doc:
        err(errors, f"{path}/gravity", "missing")
    else:
        vec(errors, f"{path}/gravity", doc["gravity"], 3)
    if "solver_iterations" not in doc:
        err(errors, f"{path}/solver_iterations", "missing")
    else:
        integer(errors, f"{path}/solver_iterations", doc["solver_iterations"])


def validate_bodies(errors, items):
    path = "/bodies"
    if not isinstance(items, list):
        err(errors, path, "expected list")
        return
    unique_ids(errors, path, items)
    for index, body in enumerate(items):
        if not isinstance(body, dict):
            continue
        base = f"{path}/{index}"
        for key in ("name", "type", "part_type"):
            if key not in body:
                err(errors, f"{base}/{key}", "missing")
            else:
                text(errors, f"{base}/{key}", body[key])
        if "layer" not in body:
            err(errors, f"{base}/layer", "missing")
        else:
            integer(errors, f"{base}/layer", body["layer"])
        if "rb" not in body:
            err(errors, f"{base}/rb", "missing")
        else:
            boolean(errors, f"{base}/rb", body["rb"])
        for key, size in (("pos", 3), ("rot", 4), ("scale", 3)):
            if key not in body:
                err(errors, f"{base}/{key}", "missing")
            else:
                vec(errors, f"{base}/{key}", body[key], size)
        if body.get("rb") is True:
            for key in ("mass", "drag", "angular_drag"):
                if key not in body:
                    err(errors, f"{base}/{key}", "missing")
                else:
                    number(errors, f"{base}/{key}", body[key])
            for key in ("constraints", "interpolation"):
                if key not in body:
                    err(errors, f"{base}/{key}", "missing")
                else:
                    integer(errors, f"{base}/{key}", body[key])
            if "kinematic" not in body:
                err(errors, f"{base}/kinematic", "missing")
            else:
                boolean(errors, f"{base}/kinematic", body["kinematic"])


def validate_colliders(errors, items):
    path = "/colliders"
    if not isinstance(items, list):
        err(errors, path, "expected list")
        return
    unique_ids(errors, path, items)
    for index, collider in enumerate(items):
        if not isinstance(collider, dict):
            continue
        base = f"{path}/{index}"
        for key in ("body", "type"):
            if key not in collider:
                err(errors, f"{base}/{key}", "missing")
            else:
                text(errors, f"{base}/{key}", collider[key])
        for key in ("enabled", "trigger"):
            if key not in collider:
                err(errors, f"{base}/{key}", "missing")
            else:
                boolean(errors, f"{base}/{key}", collider[key])
        for key in ("bounds_center", "bounds_size"):
            if key not in collider:
                err(errors, f"{base}/{key}", "missing")
            else:
                vec(errors, f"{base}/{key}", collider[key], 3)
        if "material" not in collider:
            err(errors, f"{base}/material", "missing")
        elif collider["material"] is not None and not isinstance(collider["material"], dict):
            err(errors, f"{base}/material", "expected object or null")


def validate_materials(errors, materials):
    path = "/materials"
    if not isinstance(materials, dict):
        err(errors, path, "expected object")
        return
    for name, material in materials.items():
        base = f"{path}/{name}"
        if not isinstance(material, dict):
            err(errors, base, "expected object")
            continue
        text(errors, f"{base}/name", material.get("name"))
        for key in ("dynamic", "static", "bounciness"):
            number(errors, f"{base}/{key}", material.get(key))
        for key in ("friction_combine", "bounce_combine"):
            integer(errors, f"{base}/{key}", material.get(key))


def validate_joints(errors, items):
    path = "/joints"
    if not isinstance(items, list):
        err(errors, path, "expected list")
        return
    unique_ids(errors, path, items)
    for index, joint in enumerate(items):
        if not isinstance(joint, dict):
            continue
        base = f"{path}/{index}"
        for key in ("type", "a"):
            if key not in joint:
                err(errors, f"{base}/{key}", "missing")
            else:
                text(errors, f"{base}/{key}", joint[key])
        if "b" not in joint:
            err(errors, f"{base}/b", "missing")
        else:
            text(errors, f"{base}/b", joint["b"], allow_null=True)
        for key in ("anchor", "axis"):
            if key not in joint:
                err(errors, f"{base}/{key}", "missing")
            else:
                vec(errors, f"{base}/{key}", joint[key], 3)
        for key in ("break_force", "break_torque"):
            number(errors, f"{base}/{key}", joint.get(key), allow_null=True)
        if "use_limits" in joint:
            boolean(errors, f"{base}/use_limits", joint["use_limits"])
        for section, fields in (("limits", ("min", "max", "min_bounce", "max_bounce")),
                                ("spring", ("spring", "damper", "min", "max"))):
            if section not in joint:
                continue
            if not isinstance(joint[section], dict):
                err(errors, f"{base}/{section}", "expected object")
                continue
            for field in fields:
                number(errors, f"{base}/{section}/{field}", joint[section].get(field))


def validate(doc):
    errors = []
    if not isinstance(doc, dict):
        return ["/: expected object"]
    for key in ("meta", "globals", "bodies", "colliders", "materials", "joints", "contraption"):
        if key not in doc:
            err(errors, f"/{key}", "missing")
    if isinstance(doc.get("meta"), dict):
        text(errors, "/meta/unity", doc["meta"].get("unity"))
    elif "meta" in doc:
        err(errors, "/meta", "expected object")
    validate_globals(errors, doc.get("globals"))
    validate_bodies(errors, doc.get("bodies"))
    validate_colliders(errors, doc.get("colliders"))
    validate_materials(errors, doc.get("materials"))
    validate_joints(errors, doc.get("joints"))
    contraption = doc.get("contraption")
    if not isinstance(contraption, dict):
        err(errors, "/contraption", "expected object")
    else:
        parts = contraption.get("parts")
        if not isinstance(parts, list) or not all(isinstance(item, str) for item in parts):
            err(errors, "/contraption/parts", "expected list of strings")
        connections = contraption.get("connections")
        if not isinstance(connections, list) or not all(
            isinstance(item, list) and len(item) == 2 and all(isinstance(x, str) for x in item) for item in connections
        ):
            err(errors, "/contraption/connections", "expected list of [a, b]")
    for key in ("events", "trace"):
        if key in doc and not isinstance(doc[key], list):
            err(errors, f"/{key}", "expected list")
    return errors


def strict_load(path):
    def reject(value):
        raise ValueError(f"non-finite number {value}")

    with open(path, encoding="utf-8") as handle:
        return json.load(handle, parse_constant=reject)


def selftest():
    doc = {
        "meta": {"unity": "3.5.6f4", "frame": 1},
        "globals": {
            "fixed_dt": 0.02, "max_dt": 0.05, "time_scale": 1.0, "gravity": [0, -9.81, 0],
            "solver_iterations": 6, "sleep_velocity": 0.01, "sleep_angular_velocity": 0.01,
            "max_angular_velocity": 7.0, "min_penetration": 0.001, "bounce_threshold": 2.0,
        },
        "bodies": [{
            "id": "p0", "name": "Part_Frame", "type": "Frame", "part_type": "WoodenFrame", "layer": 0,
            "rb": True, "mass": 0.5, "drag": 0.2, "angular_drag": 0.05, "constraints": 56,
            "kinematic": False, "interpolation": 0,
            "pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0, 1.0], "scale": [1.0, 1.0, 1.0],
        }],
        "colliders": [],
        "materials": {},
        "joints": [],
        "contraption": {"parts": ["p0"], "connections": []},
        "events": [],
        "trace": [],
    }
    if validate(doc):
        print("SELFTEST FAIL: valid doc rejected")
        print(validate(doc)[:3])
        return 1
    missing = copy.deepcopy(doc)
    del missing["globals"]["fixed_dt"]
    if not validate(missing):
        print("SELFTEST FAIL: missing globals accepted")
        return 1
    duplicate = copy.deepcopy(doc)
    duplicate["bodies"].append(copy.deepcopy(doc["bodies"][0]))
    if not validate(duplicate):
        print("SELFTEST FAIL: duplicate id accepted")
        return 1
    try:
        json.loads('{"x": NaN}', parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
    except ValueError:
        pass
    else:
        print("SELFTEST FAIL: NaN accepted")
        return 1
    print("SELFTEST OK")
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("doc", nargs="?")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if not args.doc:
        parser.error("doc is required")
    try:
        doc = strict_load(args.doc)
    except ValueError as error:
        print(f"INVALID {args.doc}: {error}")
        return 1
    errors = validate(doc)
    if args.json:
        print(json.dumps({"valid": not errors, "errors": errors}, ensure_ascii=False, indent=2))
    else:
        print("VALID" if not errors else f"INVALID ({len(errors)} errors)")
        for item in errors[:20]:
            print(" ", item)
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())