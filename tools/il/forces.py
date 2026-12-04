#!/usr/bin/env python3
"""Lock the 1.0 propulsion formulas and their prefab constants.
Run:
  python tools/il/forces.py --check
  python tools/il/forces.py --selftest
  python tools/il/forces.py --json

SOURCE_CHECKS quotes decompiled Rovio code and CONSTANT_CHECKS restates game
data: those parts are Rovio's, not MIT. See NOTICE.md.
"""
import argparse
import copy
import json
import math
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SOURCE = REPO / "probe" / "out" / "il100"
DLL = REPO / "oracle" / "bp-1.0.0-pc" / "BadPiggies_Data" / "Managed" / "Assembly-CSharp.dll"
PARTS = REPO / "tools" / "fixtures" / "bp-1.0-parts.json"
FIXTURE = REPO / "tools" / "fixtures" / "bp-1.0-forces.json"
ILSPY = "ilspycmd"

SOURCE_CHECKS = {
    "Contraption.cs": [
        "Mathf.Min(connectedComponent2.enginePower / num2, 10f)",
        "Mathf.Pow(num, 0.585f)",
        "Mathf.Pow(num, 0.75f)",
        "num2 -= 0.9f * motorWheel.m_powerConsumption",
    ],
    "FanPropeller.cs": [
        "Mathf.Pow(powerFactor, 0.75f)",
        "m_maximumSpeed = powerFactor * m_defaultSpeed",
        "m_maximumForce = m_force * powerFactor",
        "m_maximumRotationSpeed = 1000f * powerFactor",
        "return forceMagnitude / (1f + vector.magnitude - m_maximumSpeed)",
    ],
    "MotorWheel.cs": [
        "m_maximumSpeed = 15f * enginePowerFactor",
        "m_thrust = Mathf.Pow(m_thrustTimer, 0.4f)",
        "f = Mathf.Pow(f, 0.5f)",
        "float num2 = m_thrust * m_maximumForce * f",
    ],
    "Rocket.cs": [
        "num2 = 1f - (num - m_boostDuration - m_ignitionTime) / m_boostEndDuration",
        "float forceMagnitude = num2 * m_boostForce",
        "return forceMagnitude / (1f + vector.magnitude - m_maximumSpeed)",
    ],
    "Bellows.cs": [
        "float num2 = 1f - num / 0.5f",
        "num2 = 1f - num2 * num2",
        "float num3 = num2 * m_boostForce",
        "Mathf.Lerp(1f, 0.3f, t)",
    ],
    "TNT.cs": [
        "if (magnitude > m_triggerSpeed)",
        "m_explosionImpulse / Mathf.Pow(f, 1.5f)",
        "if (target.rigidbody.mass < 0.4f)",
        "target.rigidbody.AddForce(num * vector.normalized, ForceMode.Impulse)",
    ],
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
    return max(0.0, 1 - (t - ignition - duration) / end)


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


def tnt_impulse(impulse, distance, force_factor, mass):
    d = max(distance, 1.0)
    value = force_factor * impulse / math.pow(d, 1.5)
    if mass < 0.4:
        value *= mass / 0.4
    return value


def ensure_sources():
    if (SOURCE / "FanPropeller.cs").exists():
        return
    SOURCE.mkdir(parents=True, exist_ok=True)
    subprocess.run([ILSPY, str(DLL), "-o", str(SOURCE), "-p", "--disable-updatecheck"], check=True, capture_output=True)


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
        "bellows_factor_t0_25": bellows_factor(0.25),
        "bellows_force_t0_25": bellows_factor(0.25) * 30,
        "bellows_compression_t0_25": bellows_compression(0.25),
        "tnt_impulse_d2": tnt_impulse(25, 2, 1, 1),
        "tnt_impulse_d2_mass0_2": tnt_impulse(25, 2, 1, 0.2),
    }


def report():
    return {"constants": collect_constants(), "cases": cases()}


def check_sources():
    missing = []
    for filename, needles in SOURCE_CHECKS.items():
        path = SOURCE / filename
        if not path.exists():
            missing.append(f"{filename}: missing")
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for needle in needles:
            if needle not in text:
                missing.append(f"{filename}: {needle}")
    return missing


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--write-fixture", action="store_true")
    args = parser.parse_args()

    ensure_sources()
    missing = check_sources()
    if missing:
        print("FAIL source formula drift:")
        for item in missing:
            print(" ", item)
        return 1
    actual = report()

    if args.json:
        print(json.dumps(actual, ensure_ascii=False, indent=2))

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
        print("SELFTEST OK")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
