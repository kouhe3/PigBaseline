#!/usr/bin/env python3
"""Lock the 1.0 propulsion formulas and their prefab constants.

Formulas are asserted on IL instructions (L2), not on decompiled C# text. The
asserted bytecode and constants are Rovio's, not MIT. See NOTICE.md.

Run:
  python tools/il/forces.py --check
  python tools/il/forces.py --selftest
  python tools/il/forces.py --json
  python tools/il/forces.py --json --oracle bp-1.1.0-pc
"""
import argparse
import copy
import json
import math
import sys
from pathlib import Path

import ilcode

REPO = Path(__file__).resolve().parents[2]
DLL = REPO / "oracle" / "bp-1.0.0-pc" / "BadPiggies_Data" / "Managed" / "Assembly-CSharp.dll"
PARTS = REPO / "tools" / "fixtures" / "bp-1.0-parts.json"
FIXTURE = REPO / "tools" / "fixtures" / "bp-1.0-forces.json"

# Ordered instruction subsequences: (opcode, operand substring or exact constant).
IL_CHECKS = {
    "Contraption::GetEnginePowerFactor": [
        ("ldc.r4", "0.9"),
        ("ldfld", "BasePart::m_powerConsumption"),
        ("mul", None),
        ("sub", None),
        ("ldc.r4", "1"),
        ("ble.un", None),
        ("ldfld", "ConnectedComponent::enginePower"),
        ("div", None),
        ("ldc.r4", "10"),
        ("call", "Mathf::Min"),
        ("ldc.r4", "0.585"),
        ("call", "Mathf::Pow"),
        ("ldc.r4", "0.75"),
        ("call", "Mathf::Pow"),
    ],
    "Contraption::AddFixedJointBetweenParts": [
        ("callvirt", "BasePart::GetJointConnectionStrength"),
        ("call", "Contraption::GetJointConnectionStrength"),
        ("callvirt", "BasePart::GetJointConnectionStrength"),
        ("call", "Contraption::GetJointConnectionStrength"),
        ("add", None),
        ("callvirt", "Joint::set_breakForce"),
    ],
    "FanPropeller::InitializeEngine": [
        ("ldfld", "FanPropeller::powerFactor"),
        ("ldc.r4", "1"),
        ("ble.un", None),
        ("ldfld", "FanPropeller::powerFactor"),
        ("ldc.r4", "0.75"),
        ("call", "Mathf::Pow"),
        ("stfld", "FanPropeller::powerFactor"),
        ("ldfld", "FanPropeller::m_defaultSpeed"),
        ("mul", None),
        ("stfld", "FanPropeller::m_maximumSpeed"),
        ("ldfld", "FanPropeller::m_force"),
        ("ldfld", "FanPropeller::powerFactor"),
        ("mul", None),
        ("stfld", "FanPropeller::m_maximumForce"),
        ("ldc.r4", "1000"),
        ("ldfld", "FanPropeller::powerFactor"),
        ("mul", None),
        ("stfld", "FanPropeller::m_maximumRotationSpeed"),
        ("ldc.r4", "700"),
        ("add", None),
        ("stfld", "FanPropeller::m_maximumRotationSpeed"),
    ],
    "FanPropeller::LimitForceForSpeed": [
        ("ldc.r4", "1"),
        ("call", "Vector3::get_magnitude"),
        ("add", None),
        ("ldfld", "FanPropeller::m_maximumSpeed"),
        ("sub", None),
        ("div", None),
        ("ret", None),
    ],
    "MotorWheel::InitializeEngine": [
        ("ldfld", "MotorWheel::m_force"),
        ("mul", None),
        ("stfld", "MotorWheel::m_maximumForce"),
        ("ldc.r4", "15"),
        ("mul", None),
        ("stfld", "MotorWheel::m_maximumSpeed"),
    ],
    "MotorWheel::FixedUpdate": [
        ("ldc.r4", "0.4"),
        ("call", "Mathf::Pow"),
        ("stfld", "MotorWheel::m_thrust"),
        ("ldc.r4", "1"),
        ("ldfld", "MotorWheel::m_maximumSpeed"),
        ("div", None),
        ("sub", None),
        ("ldc.r4", "0.5"),
        ("call", "Mathf::Pow"),
        ("ldfld", "MotorWheel::m_thrust"),
        ("ldfld", "MotorWheel::m_maximumForce"),
        ("mul", None),
        ("callvirt", "Rigidbody::AddForceAtPosition"),
    ],
    "Rocket::FixedUpdate": [
        ("ldc.r4", "1"),
        ("ldfld", "Rocket::m_boostDuration"),
        ("sub", None),
        ("ldfld", "Rocket::m_ignitionTime"),
        ("sub", None),
        ("ldfld", "Rocket::m_boostEndDuration"),
        ("div", None),
        ("sub", None),
        ("ldfld", "Rocket::m_boostForce"),
        ("mul", None),
        ("call", "Rocket::LimitForceForSpeed"),
    ],
    "Rocket::LimitForceForSpeed": [
        ("ldc.r4", "1"),
        ("call", "Vector3::get_magnitude"),
        ("add", None),
        ("ldfld", "Rocket::m_maximumSpeed"),
        ("sub", None),
        ("div", None),
        ("ret", None),
    ],
    "Bellows::FixedUpdate": [
        ("ldc.r4", "1.1"),
        ("ble.un", None),
        ("ldc.r4", "0.5"),
        ("bge.un", None),
        ("ldc.r4", "1"),
        ("ldc.r4", "0.5"),
        ("div", None),
        ("sub", None),
        ("ldc.r4", "1"),
        ("mul", None),
        ("sub", None),
        ("ldfld", "Bellows::m_boostForce"),
        ("mul", None),
        ("callvirt", "Rigidbody::AddForceAtPosition"),
        ("call", "Bellows::CompressionScale"),
    ],
    "Bellows::CompressionScale": [
        ("ldc.r4", "0.5"),
        ("div", None),
        ("ldc.r4", "0.8"),
        ("bge.un", None),
        ("ldc.r4", "1"),
        ("ldc.r4", "0.3"),
        ("sub", None),
        ("ldc.r4", "0.3"),
        ("div", None),
        ("sub", None),
        ("ldc.r4", "1"),
        ("ldc.r4", "0.3"),
        ("call", "Mathf::Lerp"),
    ],
    "TNT::AddExplosionForce": [
        ("ldc.r4", "1"),
        ("call", "Mathf::Max"),
        ("ldfld", "TNT::m_explosionImpulse"),
        ("mul", None),
        ("ldc.r4", "1.5"),
        ("call", "Mathf::Pow"),
        ("div", None),
        ("ldc.r4", "0.4"),
        ("bge.un", None),
        ("ldc.r4", "0.4"),
        ("div", None),
        ("mul", None),
        ("callvirt", "Rigidbody::AddForce("),
    ],
    "Balloon::.ctor": [
        ("ldc.r4", "10"),
        ("stfld", "Balloon::m_force"),
        ("ldc.r4", "10"),
        ("stfld", "Balloon::m_maximumSpeed"),
        ("ldc.i4.1", None),
        ("stfld", "Balloon::m_inWorldCoordinates"),
        ("call", "Vector3::get_up"),
        ("stfld", "Balloon::m_direction"),
        ("ldc.i4.1", None),
        ("stfld", "Balloon::m_numberOfBalloons"),
    ],
    "Balloon::FixedUpdate": [
        ("ldfld", "Balloon::m_force"),
        ("ldfld", "Balloon::m_direction"),
        ("call", "Balloon::LimitForceForSpeed"),
        ("call", "Component::get_rigidbody"),
        ("ldfld", "Balloon::m_direction"),
        ("call", "Vector3::op_Multiply"),
        ("callvirt", "Rigidbody::AddForce"),
    ],
    "Balloon::LimitForceForSpeed": [
        ("ldc.r4", "1"),
        ("call", "Vector3::get_magnitude"),
        ("add", None),
        ("ldfld", "Balloon::m_maximumSpeed"),
        ("sub", None),
        ("div", None),
        ("ret", None),
    ],
    "Balloon::Initialize": [
        ("ldc.r4", "0.8"),
        ("ldc.r4", "1.2"),
        ("call", "Random::Range"),
        ("mul", None),
        ("add", None),
        ("callvirt", "SpringJoint::set_maxDistance"),
        ("call", "Vector3::get_up"),
        ("ldc.r4", "-0.5"),
        ("call", "Vector3::op_Multiply"),
        ("callvirt", "Joint::set_anchor"),
    ],
    "Sandbag::Initialize": [
        ("ldc.r4", "0.0"),
        ("ldc.r4", "-0.1"),
        ("ldc.r4", "0.0"),
        ("newobj", "Vector3::.ctor"),
        ("callvirt", "SphereCollider::set_center"),
        ("ldc.r4", "0.0"),
        ("callvirt", "SpringJoint::set_minDistance"),
        ("ldloc.s", "6"),
        ("callvirt", "SpringJoint::set_maxDistance"),
        ("call", "Vector3::get_up"),
        ("ldc.r4", "0.5"),
        ("call", "Vector3::op_Multiply"),
        ("callvirt", "Joint::set_anchor"),
        ("ldc.r4", "100"),
        ("callvirt", "SpringJoint::set_spring"),
        ("ldc.r4", "10"),
        ("callvirt", "SpringJoint::set_damper"),
    ],
    "Sandbag::Drop": [
        ("ldc.r4", "5"),
        ("call", "Vector3::get_up"),
        ("call", "Vector3::op_Multiply"),
        ("ldc.i4.1", None),
        ("callvirt", "Rigidbody::AddForce"),
        ("ldc.r4", "-4"),
        ("call", "Vector3::get_up"),
        ("call", "Vector3::op_Multiply"),
        ("ldc.i4.1", None),
        ("callvirt", "Rigidbody::AddForce"),
    ],
}

# Constant written straight to one setter: (method -> setter -> constants).
SETTER_CHECKS = {
    "Balloon::Initialize": {
        "SpringJoint::set_minDistance(": [0.0],
        "SpringJoint::set_spring(": [100.0],
        "SpringJoint::set_damper(": [10.0],
        "SphereCollider::set_radius(": [0.5],
        "Rigidbody::set_mass(": [0.1],
        "Rigidbody::set_drag(": [2.0],
        "Rigidbody::set_angularDrag(": [0.5],
        "Rigidbody::set_constraints(": [48],
    },
    "Sandbag::Initialize": {
        "SphereCollider::set_radius(": [0.13],
        "Rigidbody::set_drag(": [1.0],
        "Rigidbody::set_angularDrag(": [10.0],
        "Rigidbody::set_constraints(": [56],
        "SpringJoint::set_minDistance(": [0.0],
        "SpringJoint::set_spring(": [100.0],
        "SpringJoint::set_damper(": [10.0],
    },
}

CONSTANT_CHECKS = {
    "Part_Fan_01_SET": {"class": "FanPropeller", "m_force": 7.0, "m_defaultSpeed": 3.0, "m_forceDirection": 2, "m_isRotor": 0},
    "Part_PlanePropeller_01_SET": {"class": "FanPropeller", "m_force": 37.0, "m_defaultSpeed": 16.0, "m_forceDirection": 0, "m_isRotor": 0},
    "Part_Rotor_01_SET": {"class": "FanPropeller", "m_force": 120.0, "m_defaultSpeed": 7.0, "m_forceDirection": 1, "m_isRotor": 1},
    "Part_MotorWheel_01_SET": {"class": "MotorWheel", "m_force": 50.0},
    "Part_Bellows_01_SET": {"class": "Bellows", "m_boostForce": 30.0},
    "Part_TNT_01_SET": {"class": "TNT", "m_explosionImpulse": 25.0, "m_explosionRadius": 8.0, "m_triggerSpeed": 4.0},
    "Part_Rocket_01_SET": {"class": "Rocket", "m_boostForce": 50.0, "m_ignitionTime": 1.0, "m_boostDuration": 3.0, "m_boostEndDuration": 1.0, "m_maximumSpeed": 18.0},
    "Part_CokeBottle_01_SET": {"class": "Rocket", "m_boostForce": 35.0, "m_ignitionTime": 1.0, "m_boostDuration": 1.0, "m_boostEndDuration": 0.5, "m_maximumSpeed": 10.0},
    "Part_Balloon_01_SET": {"class": "Balloon", "m_force": 11.5, "m_maximumSpeed": 10.0, "m_numberOfBalloons": 1},
    "Part_Balloons2_01_SET": {"class": "Balloon", "m_force": 11.5, "m_maximumSpeed": 10.0, "m_numberOfBalloons": 2},
    "Part_Balloons3_01_SET": {"class": "Balloon", "m_force": 11.5, "m_maximumSpeed": 10.0, "m_numberOfBalloons": 3},
}


def power_factor(engine_power, consumption):
    num2 = consumption
    if num2 > 1:
        num = min(engine_power / num2, 10.0)
    elif engine_power > 0:
        num = 1.0
    else:
        num = 0.0
    return math.pow(num, 0.585) if num > 1 else math.pow(num, 0.75)


def fan_factor(pf):
    return math.pow(pf, 0.75) if pf > 1 else pf


def limit_force(force, speed, max_speed):
    if speed > max_speed:
        return force / (1 + speed - max_speed)
    return force


def motor_force(thrust, max_force, speed, max_speed):
    if max_speed <= 0 or speed >= max_speed:
        return 0.0
    return thrust * max_force * math.sqrt(1 - speed / max_speed)


def rocket_factor(t, ignition, duration, end):
    if t < ignition:
        return 0.0
    if t <= ignition + duration:
        return 1.0
    return 1 - (t - ignition - duration) / end


def bellows_factor(t):
    if t >= 0.5:
        return 0.0
    u = 1 - t / 0.5
    return 1 - u * u


def bellows_compression(t):
    if t < 0.5:
        u = t / 0.5
    elif t < 0.8:
        u = 1.0
    elif t < 1.1:
        u = 1 - (t - 0.8) / 0.3
    else:
        u = 0.0
    return 1 + (0.3 - 1) * u


def tnt_impulse(impulse, distance, force_factor, mass, tiny_mass=False):
    # 1.0 scales by mass/0.4 below 0.4 only; 1.1.0 adds value *= mass below 0.1. On the
    # 1.1.0 player the equal boundary takes the below-0.1 branch (0.1f < 0.1f is true in
    # that runtime), so the branch is written <= here (F103).
    d = max(distance, 1.0)
    value = force_factor * impulse / math.pow(d, 1.5)
    if tiny_mass and mass <= 0.1:
        value *= mass
    elif mass < 0.4:
        value *= mass / 0.4
    return value


def collect_constants():
    data = json.loads(PARTS.read_text(encoding="utf-8"))
    parts = {p["name"]: p for p in data["parts"]}
    out = {}
    for name, expected in CONSTANT_CHECKS.items():
        part = parts[name]
        actual = {"class": part["class"]}
        for key, value in expected.items():
            if key != "class":
                actual[key] = part["class_fields"].get(key)
        out[name] = actual
    return out


def cases():
    pf_fan = power_factor(150, 30)
    pf_motor = power_factor(150, 100)
    fan = fan_factor(pf_fan)
    motor_max = 15 * pf_motor
    return {
        "power_fan_150_30": pf_fan,
        "power_motor_150_100": pf_motor,
        "fan_factor": fan,
        "fan_max_speed": 3 * fan,
        "fan_max_force": 7 * fan,
        "fan_limit_speed": limit_force(7 * fan, 10, 3 * fan),
        "motor_max_speed": motor_max,
        "motor_max_force": 50 * pf_motor,
        "motor_force_half": motor_force(1.0, 50 * pf_motor, motor_max / 2, motor_max),
        "rocket_factor_t0": rocket_factor(0, 1, 3, 1),
        "rocket_factor_t2": rocket_factor(2, 1, 3, 1),
        "rocket_factor_t4_5": rocket_factor(4.5, 1, 3, 1),
        "rocket_factor_t5_2": rocket_factor(5.2, 1, 3, 1),
        "bellows_factor_t0_25": bellows_factor(0.25),
        "bellows_force_t0_25": bellows_factor(0.25) * 30,
        "bellows_compression_t0_25": bellows_compression(0.25),
        "tnt_impulse_d2": tnt_impulse(25, 2, 1, 1),
        "tnt_impulse_d2_mass0_2": tnt_impulse(25, 2, 1, 0.2),
    }


def report():
    return {"constants": collect_constants(), "cases": cases()}


def check_il(assembly, checks=None, setters=None):
    """Return one message per method whose instruction sequence or setter constant drifted."""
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
    for name, spec in (setters or SETTER_CHECKS).items():
        try:
            insns = assembly.method(name)
        except ilcode.DumpMissing as exc:
            missing.append(str(exc))
            continue
        for setter, want in spec.items():
            got = [value for value, _ in ilcode.constants_before(insns, setter)]
            if got != want:
                missing.append(f"{name}: {setter} {got} != {want}")
    return missing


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
    actual = report()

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
            print("FAIL forces fixture mismatch")
            return 1
        print(f"PASS forces ({len(actual['cases'])} cases)")

    if args.selftest:
        mutated = copy.deepcopy(expected)
        mutated["cases"]["fan_max_force"] += 1
        if mutated == actual:
            print("SELFTEST FAIL: negative case did not diverge")
            return 1
        broken = copy.deepcopy(IL_CHECKS)
        broken["Contraption::GetEnginePowerFactor"] = [
            ("ldc.r4", "0.586") if token == ("ldc.r4", "0.585") else token
            for token in broken["Contraption::GetEnginePowerFactor"]
        ]
        if not check_il(assembly, broken):
            print("SELFTEST FAIL: mutated IL constant still passed")
            return 1
        broken_setters = copy.deepcopy(SETTER_CHECKS)
        broken_setters["Balloon::Initialize"]["Rigidbody::set_mass("] = [0.2]
        if not check_il(assembly, setters=broken_setters):
            print("SELFTEST FAIL: mutated setter constant still passed")
            return 1
        print("SELFTEST OK")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())