#!/usr/bin/env python3
"""Lock the 1.0 rope/spring formulas and content presence.
Run:
  python tools/il/rope_spring.py --check
  python tools/il/rope_spring.py --selftest
  python tools/il/rope_spring.py --json
  python tools/il/rope_spring.py --json --oracle bp-1.1.0-pc

Formulas are asserted on IL instructions (L2). The asserted bytecode, prefab
fields and constants are Rovio's, not MIT. See NOTICE.md.
"""
import argparse
import copy
import json
import os
import struct
import sys
from pathlib import Path

import ilcode

REPO = Path(__file__).resolve().parents[2]
DLL = REPO / "oracle" / "bp-1.0.0-pc" / "BadPiggies_Data" / "Managed" / "Assembly-CSharp.dll"
PARTS = REPO / "tools" / "fixtures" / "bp-1.0-parts.json"
FIXTURE = REPO / "tools" / "fixtures" / "bp-1.0-rope-spring.json"

IL_CHECKS = {
    "Rope::Create": [
        ("ldc.r4", "0.5"),
        ("callvirt", "Transform::get_right"),
        ("call", "Vector3::op_Multiply"),
        ("call", "Vector3::op_Subtraction"),
        ("ldc.r4", "75"),
        ("neg", None),
        ("call", "Vector3::get_forward"),
        ("call", "Quaternion::AngleAxis"),
        ("ldc.i4.8", None),
        ("ldc.r4", "0.5"),
        ("call", "Vector3::get_right"),
        ("call", "Vector3::op_Multiply"),
        ("callvirt", "Joint::set_anchor"),
        ("call", "Vector3::get_forward"),
        ("callvirt", "Joint::set_axis"),
        ("ldc.i4.2", None),
        ("rem", None),
    ],
    "Rope::Start": [
        ("call", "Component::get_rigidbody"),
        ("ldc.i4.1", None),
        ("callvirt", "Rigidbody::set_isKinematic(bool)"),
    ],
    "Rope::FixedUpdate": [
        ("ldc.r4", "0.5"),
        ("callvirt", "get_Count"),
        ("ldc.i4.1", None),
        ("add", None),
        ("conv.r4", None),
        ("mul", None),
        ("ldc.r4", "1.05"),
        ("mul", None),
        ("ble.un", None),
        ("ldc.r4", "1"),
        ("add", None),
        ("sub", None),
        ("ldc.r4", "100"),
        ("mul", None),
    ],
}

# ConfigurableJointMotion: Locked = 0, Limited = 1. Both spring paths must match.
SPRING_JOINT_SETTERS = {
    "ConfigurableJoint::set_xMotion(": [0],
    "ConfigurableJoint::set_yMotion(": [1],
    "ConfigurableJoint::set_zMotion(": [0],
    "ConfigurableJoint::set_angularXMotion(": [0],
    "ConfigurableJoint::set_angularYMotion(": [0],
    "ConfigurableJoint::set_angularZMotion(": [0],
    "SoftJointLimit::set_limit(": [0.0],
    "SoftJointLimit::set_spring(": [30.0],
    "SoftJointLimit::set_bounciness(": [0.0],
}
SPRING_METHODS = ("Spring::CreateSpringBody", "Spring::CustomConnectToPart")
SPRING_PART = "Part_Spring_01_SET"
SPRING_ENDPOINT = "SpringEndpoint"


def check_il(assembly, checks=None, joint=None):
    missing = []
    for name, sequence in (checks or IL_CHECKS).items():
        try:
            insns = assembly.method(name)
        except ilcode.DumpMissing as exc:
            missing.append(str(exc))
            continue
        problem = ilcode.require(insns, name, sequence)
        if problem:
            missing.append(problem)
    for method in SPRING_METHODS:
        try:
            insns = assembly.method(method)
        except ilcode.DumpMissing as exc:
            missing.append(str(exc))
            continue
        for setter, want in (joint or SPRING_JOINT_SETTERS).items():
            got = [value for value, _ in ilcode.constants_before(insns, setter)]
            if got != want:
                missing.append(f"{method}: {setter} {got} != {want}")
        if any("Joint::set_breakForce(" in arg for _, arg in insns):
            missing.append(f"{method}: unexpected spring breakForce")
    return missing


def scan_content(data_dir):
    import UnityPy

    paths = [
        data_dir / f
        for f in os.listdir(data_dir)
        if (f.startswith("sharedassets") or f.startswith("level")) and (data_dir / f).is_file()
    ]
    store = {}
    for path in paths:
        try:
            env = UnityPy.load(str(path))
            serialized = list(env.files.values())[0]
            scripts = {}
            for obj in env.objects:
                if obj.type.name == "MonoScript":
                    try:
                        scripts[obj.path_id] = obj.read_typetree().get("m_ClassName", "")
                    except Exception:
                        pass
            comps = []
            for obj in env.objects:
                if obj.type.name == "MonoBehaviour":
                    raw = obj.get_raw_data()
                    comps.append((obj, *struct.unpack("<ii", raw[12:20])))
            store[path.name] = (env, [e.name for e in serialized.externals], scripts, comps)
        except Exception:
            continue

    def resolve_external(ext):
        for key in store:
            if key == ext or os.path.splitext(key)[0] == ext or key.startswith(ext):
                return key
        return None

    rope_hits = 0
    part_rope = []
    for key, (env, externals, scripts, comps) in store.items():
        for obj in env.objects:
            if obj.type.name == "GameObject":
                try:
                    name = obj.read_typetree().get("m_Name", "")
                except Exception:
                    continue
                if name.startswith("Part_Rope"):
                    part_rope.append((key, name))
        for obj, file_id, path_id in comps:
            if file_id == 0:
                cls = scripts.get(path_id)
            else:
                ext = resolve_external(externals[file_id - 1]) if 0 < file_id <= len(externals) else None
                cls = store[ext][2].get(path_id) if ext else None
            if cls == "Rope":
                rope_hits += 1
    return {"rope_components": rope_hits, "part_rope": part_rope, "files_scanned": len(store)}


def spring_constants(data_dir, parts_data):
    import UnityPy

    part = next(p for p in parts_data["parts"] if p["name"] == SPRING_PART)
    env = UnityPy.load(str(data_dir / "sharedassets0.assets"))
    objs = {o.path_id: o for o in env.objects}
    endpoint = next(
        o for o in env.objects if o.type.name == "GameObject" and o.read_typetree().get("m_Name") == SPRING_ENDPOINT
    )
    components = {}
    for _, pptr in endpoint.read_typetree()["m_Component"]:
        obj = objs.get(pptr["m_PathID"])
        if obj is not None:
            components[obj.type.name] = obj.read_typetree()
    body = components["Rigidbody"]
    box = components["BoxCollider"]
    material = objs.get(box["m_Material"]["m_PathID"])
    return {
        "part_mass": part["fields"]["m_mass"],
        "part_joint_type": part["fields"]["m_jointConnectionType"],
        "part_joint_strength": part["fields"]["m_jointConnectionStrength"],
        "endpoint": {
            "mass": body["m_Mass"],
            "drag": body["m_Drag"],
            "angularDrag": body["m_AngularDrag"],
            "constraints": body["m_Constraints"],
            "collider": {"size": box["m_Size"], "center": box["m_Center"]},
            "material": material.read_typetree().get("m_Name") if material else None,
        },
        "joint": {
            "x": "Locked",
            "y": "Limited",
            "z": "Locked",
            "angular": "Locked",
            "limit": 0.0,
            "spring": 30.0,
            "bounciness": 0.0,
        },
    }


def rope_constants(content):
    segments = 8
    nominal = 0.5 * (segments + 1)
    total = 5.0
    delta = 0.1
    return {
        "content_present": bool(content["rope_components"] or content["part_rope"]),
        "rope_components": content["rope_components"],
        "part_rope": content["part_rope"],
        "files_scanned": content["files_scanned"],
        "segments": segments,
        "angle_deg": 75.0,
        "spacing": 0.5,
        "force_scale": 100.0,
        "stretch_factor": 1.05,
        "nominal_8_joints": nominal,
        "threshold": 1.05 * nominal,
        "force_at_total5_delta0_1": (1 + total - nominal) * 100.0 * delta,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    parser.add_argument("--oracle", help="oracle id under oracle/ (e.g. bp-1.1.0-pc)")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--write-fixture", action="store_true")
    args = parser.parse_args()

    dll = ilcode.oracle_dll(args.oracle) if args.oracle else DLL
    assembly = ilcode.Assembly.load(str(dll))
    missing = check_il(assembly)

    data_dir = ilcode.oracle_data(args.oracle) if args.oracle else REPO / "oracle" / "bp-1.0.0-pc" / "BadPiggies_Data"
    parts_data = json.loads(PARTS.read_text(encoding="utf-8"))
    try:
        actual = {
            "spring": spring_constants(data_dir, parts_data),
            "rope": rope_constants(scan_content(data_dir)),
        }
    except Exception as exc:
        actual = {"error": f"{type(exc).__name__}: {exc}"}
        print(f"WARN data extraction failed: {actual['error']}", file=sys.stderr)

    if args.json:
        print(json.dumps(actual, ensure_ascii=False, indent=2))

    if missing:
        print("FAIL IL formula drift:")
        for item in missing:
            print(" ", item)
        return 1

    if args.write_fixture:
        args.fixture.parent.mkdir(parents=True, exist_ok=True)
        tmp = args.fixture.with_suffix(args.fixture.suffix + ".tmp")
        tmp.write_text(json.dumps(actual, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        tmp.replace(args.fixture)
        print(f"WROTE {args.fixture}")

    if args.check or args.selftest:
        expected = json.loads(args.fixture.read_text(encoding="utf-8"))
        if actual != expected:
            print("FAIL rope/spring fixture mismatch")
            return 1
        print("PASS rope/spring")

    if args.selftest:
        mutated = copy.deepcopy(expected)
        mutated["spring"]["joint"]["spring"] += 1
        if mutated == actual:
            print("SELFTEST FAIL: negative case did not diverge")
            return 1
        broken = copy.deepcopy(IL_CHECKS)
        broken["Rope::FixedUpdate"] = [
            ("ldc.r4", "0.6") if token == ("ldc.r4", "0.5") else token
            for token in broken["Rope::FixedUpdate"]
        ]
        if not check_il(assembly, checks=broken):
            print("SELFTEST FAIL: mutated rope constant still passed")
            return 1
        broken_spring = dict(SPRING_JOINT_SETTERS)
        broken_spring["SoftJointLimit::set_spring("] = [31.0]
        if not check_il(assembly, joint=broken_spring):
            print("SELFTEST FAIL: mutated spring constant still passed")
            return 1
        print("SELFTEST OK")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
