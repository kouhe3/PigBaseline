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

# ResponseCurve.Get sample points, filled in Tail::Start / Wings::Start (F104/F105).
WINGS_LIFT_CURVE = [
    (-180, 0.0), (-135, -0.2), (-90, 0.0), (-45, -0.2), (-10, 0.0), (10, 1.5), (15, 1.75),
    (20, 0.8), (25, 0.1), (45, 0.2), (90, 0.0), (135, -0.2), (180, 0.0),
]
TAIL_LIFT_CURVE = [
    (-180, 0.0), (-135, -1.5), (-90, 0.0), (-45, -1.5), (-10, 0.0), (10, 1.0), (45, 1.5),
    (90, 0.0), (135, -1.5), (180, 0.0),
]


def _il_number(value):
    if isinstance(value, int):
        return str(value)
    if value == 0:
        return "0.0"
    if value == int(value):
        return str(int(value))
    return repr(value)


def curve_sequence(curve):
    tokens = []
    for x, y in curve:
        tokens += [
            ("ldc.r4", _il_number(x)),
            ("ldc.r4", _il_number(y)),
            ("callvirt", "ResponseCurve::AddPoint"),
        ]
    return tokens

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
    "Umbrella::InitializeEngine": [
        ("call", "BasePart::get_ConnectedComponent"),
        ("callvirt", "Contraption::ComponentPartCount"),
        ("stfld", "Umbrella::m_isConnected"),
        ("ldc.r4", "0.25"),
        ("ldfld", "Umbrella::m_force"),
        ("mul", None),
        ("stfld", "Umbrella::m_maximumForce"),
    ],
    "PoweredUmbrella::InitializeEngine": [
        ("callvirt", "Contraption::GetEnginePowerFactor"),
        ("ldc.r4", "0.75"),
        ("call", "Mathf::Pow"),
        ("callvirt", "Contraption::HasComponentEngine"),
        ("ldc.r4", "7"),
        ("ldc.r4", "1.1"),
        ("stfld", "PoweredUmbrella::MaxScale"),
        ("ldc.r4", "0.5"),
        ("ldfld", "PoweredUmbrella::m_force"),
        ("mul", None),
        ("stfld", "PoweredUmbrella::m_maximumForce"),
    ],
    "Umbrella::FixedUpdate": [
        ("ldc.r4", "0.2"),
        ("call", "Vector3::op_Multiply"),
        ("call", "Vector3::op_Addition"),
        ("call", "BasePart::get_WindVelocity"),
        ("call", "Vector3::op_Subtraction"),
        ("call", "BasePart::set_WindVelocity"),
        ("call", "Vector3::Dot"),
        ("call", "Vector3::get_magnitude"),
        ("call", "Vector3::Cross"),
        ("call", "Mathf::Sign"),
        ("ldc.r4", "1"),
        ("mul", None),
        ("mul", None),
        ("mul", None),
        ("call", "Mathf::Abs"),
        ("ldc.r4", "60"),
        ("ble.un", None),
        ("ldc.r4", "60"),
        ("call", "Mathf::Sign"),
        ("mul", None),
        ("callvirt", "Transform::get_up"),
        ("callvirt", "Rigidbody::AddForceAtPosition"),
        ("call", "Vector3::Dot"),
        ("call", "Vector3::get_magnitude"),
        ("call", "Vector3::Cross"),
        ("call", "Mathf::Sign"),
        ("ldc.r4", "0.5"),
        ("mul", None),
        ("mul", None),
        ("mul", None),
        ("call", "Mathf::Abs"),
        ("ldc.r4", "60"),
        ("ble.un", None),
        ("ldc.r4", "60"),
        ("call", "Mathf::Sign"),
        ("mul", None),
        ("callvirt", "Transform::get_right"),
        ("callvirt", "Rigidbody::AddForceAtPosition"),
        ("ldfld", "Umbrella::m_enabled"),
        ("call", "Time::get_deltaTime"),
        ("add", None),
        ("stfld", "Umbrella::m_timer"),
        ("ldfld", "Umbrella::m_open"),
        ("call", "Vector3::Slerp"),
        ("ldfld", "Umbrella::m_maximumForce"),
        ("callvirt", "Transform::get_up"),
        ("callvirt", "Rigidbody::AddForce"),
        ("ldc.r4", "-0.2"),
        ("ldfld", "Umbrella::m_maximumForce"),
        ("mul", None),
        ("callvirt", "Transform::get_up"),
        ("callvirt", "Rigidbody::AddForce"),
        ("ldc.r4", "0.0"),
        ("stfld", "Umbrella::m_timer"),
        ("ldfld", "Umbrella::m_open"),
        ("stfld", "Umbrella::m_open"),
        ("stfld", "Umbrella::m_enabled"),
    ],
    "PoweredUmbrella::FixedUpdate": [
        ("ldc.r4", "0.2"),
        ("call", "Vector3::op_Multiply"),
        ("call", "Vector3::op_Addition"),
        ("call", "BasePart::get_WindVelocity"),
        ("call", "Vector3::op_Subtraction"),
        ("call", "BasePart::set_WindVelocity"),
        ("call", "Vector3::Dot"),
        ("call", "Vector3::get_magnitude"),
        ("call", "Vector3::Cross"),
        ("call", "Mathf::Sign"),
        ("ldc.r4", "1"),
        ("mul", None),
        ("mul", None),
        ("mul", None),
        ("call", "Mathf::Abs"),
        ("ldc.r4", "60"),
        ("ble.un", None),
        ("ldc.r4", "60"),
        ("call", "Mathf::Sign"),
        ("mul", None),
        ("callvirt", "Transform::get_up"),
        ("callvirt", "Rigidbody::AddForceAtPosition"),
        ("call", "Vector3::Dot"),
        ("call", "Vector3::get_magnitude"),
        ("call", "Vector3::Cross"),
        ("call", "Mathf::Sign"),
        ("ldc.r4", "0.5"),
        ("mul", None),
        ("mul", None),
        ("mul", None),
        ("call", "Mathf::Abs"),
        ("ldc.r4", "60"),
        ("ble.un", None),
        ("ldc.r4", "60"),
        ("call", "Mathf::Sign"),
        ("mul", None),
        ("callvirt", "Transform::get_right"),
        ("callvirt", "Rigidbody::AddForceAtPosition"),
        ("ldfld", "PoweredUmbrella::m_enabled"),
        ("call", "Time::get_deltaTime"),
        ("add", None),
        ("stfld", "PoweredUmbrella::m_timer"),
        ("ldfld", "PoweredUmbrella::m_open"),
        ("call", "Vector3::Slerp"),
        ("ldfld", "PoweredUmbrella::m_maximumForce"),
        ("callvirt", "Transform::get_up"),
        ("callvirt", "Rigidbody::AddForce"),
        ("ldc.r4", "-0.2"),
        ("ldfld", "PoweredUmbrella::m_maximumForce"),
        ("mul", None),
        ("callvirt", "Transform::get_up"),
        ("callvirt", "Rigidbody::AddForce"),
        ("ldc.r4", "0.0"),
        ("stfld", "PoweredUmbrella::m_timer"),
        ("ldfld", "PoweredUmbrella::m_open"),
        ("stfld", "PoweredUmbrella::m_open"),
    ],
    "Tail::FixedUpdate": [
        ("callvirt", "Contraption::get_isRunning"),
        ("callvirt", "Rigidbody::get_velocity"),
        ("call", "BasePart::get_WindVelocity"),
        ("call", "Vector3::op_Subtraction"),
        ("call", "BasePart::set_WindVelocity"),
        ("callvirt", "Transform::get_right"),
        ("call", "BasePart::IsFlipped"),
        ("call", "Vector3::Angle"),
        ("call", "Vector3::Cross"),
        ("call", "Mathf::Sign"),
        ("ldc.r4", "0.5"),
        ("ldc.r4", "30"),
        ("sub", None),
        ("mul", None),
        ("call", "Quaternion::AngleAxis"),
        ("call", "Quaternion::op_Multiply"),
        ("call", "Vector3::Angle"),
        ("ldfld", "Tail::liftCoefficients"),
        ("callvirt", "ResponseCurve::Get"),
        ("callvirt", "Transform::get_forward"),
        ("call", "Vector3::get_normalized"),
        ("call", "Vector3::Cross"),
        ("ldfld", "Tail::liftConstant"),
        ("call", "Vector3::get_sqrMagnitude"),
        ("mul", None),
        ("mul", None),
        ("call", "Vector3::op_Multiply"),
        ("ldc.r4", "100"),
        ("call", "Vector3::ClampMagnitude"),
        ("callvirt", "Rigidbody::AddForce"),
    ],
    "Wings::FixedUpdate": [
        ("callvirt", "Contraption::get_isRunning"),
        ("callvirt", "Rigidbody::get_velocity"),
        ("call", "BasePart::get_WindVelocity"),
        ("call", "Vector3::op_Subtraction"),
        ("call", "BasePart::set_WindVelocity"),
        ("callvirt", "Transform::get_right"),
        ("call", "BasePart::IsFlipped"),
        ("call", "Vector3::Cross"),
        ("call", "Mathf::Sign"),
        ("call", "Vector3::Angle"),
        ("ldfld", "Wings::liftCoefficients"),
        ("callvirt", "ResponseCurve::Get"),
        ("callvirt", "Transform::get_forward"),
        ("call", "Vector3::get_normalized"),
        ("call", "Vector3::Cross"),
        ("ldfld", "Wings::liftConstant"),
        ("call", "Vector3::get_sqrMagnitude"),
        ("ldc.r4", "100"),
        ("call", "Vector3::ClampMagnitude"),
        ("callvirt", "Rigidbody::AddForce"),
    ],
    "Tail::Start": curve_sequence(TAIL_LIFT_CURVE),
    "Wings::Start": curve_sequence(WINGS_LIFT_CURVE),
    "WindArea::FixedUpdate": [
        ("ldfld", "WindArea::windEnabled"),
        ("call", "WindArea::WindDirection"),
        ("ldfld", "WindArea::m_windPowerFactor"),
        ("call", "Vector3::op_Multiply"),
        ("callvirt", "Rigidbody::AddForce"),
        ("ldc.r4", "4"),
        ("call", "Vector3::get_normalized"),
        ("call", "Vector3::op_Multiply"),
        ("callvirt", "BasePart::set_WindVelocity"),
    ],
}

# Methods that are absent in some builds: TNTBox::AddExplosionForce is inlined in 1.0 and
# Frame::FixedUpdate is gone in 1.5.0/1.5.1. Assert them whenever the method exists.
OPTIONAL_CHECKS = {
    "Frame::FixedUpdate": [
        ("ldfld", "Frame::isInWater"),
        ("ldc.r4", "460"),
        ("call", "Time::get_fixedDeltaTime"),
        ("call", "Vector3::op_Multiply"),
        ("callvirt", "Rigidbody::AddForce"),
    ],
    "TNTBox::AddExplosionForce": [
        ("ldc.r4", "1"),
        ("call", "Mathf::Max"),
        ("ldfld", "TNTBox::m_explosionImpulse"),
        ("mul", None),
        ("ldc.r4", "1.5"),
        ("call", "Mathf::Pow"),
        ("div", None),
        ("ldc.r4", "0.1"),
        ("bge.un", None),
        ("ldc.r4", "0.4"),
        ("bge.un", None),
        ("ldc.r4", "0.4"),
        ("div", None),
        ("mul", None),
        ("call", "Vector3::get_normalized"),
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


UNITY_ANGLE_SCALE = 57.29578
LIFT_CLAMP = 100.0
UMBRELLA_DRAG_CLAMP = 60.0


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]


def magnitude(v):
    return math.sqrt(dot(v, v))


def unity_normalized(v):
    """Vector3.normalized in Unity 3.5: zero below the 1e-5 magnitude epsilon."""
    size = magnitude(v)
    if size > 1e-5:
        return [value / size for value in v]
    return [0.0, 0.0, 0.0]


def unity_sign(value):
    """Mathf.Sign: +1 for zero as well (f >= 0 ? 1 : -1)."""
    return 1.0 if value >= 0.0 else -1.0


def unity_angle(left, right):
    """Vector3.Angle in Unity 3.5: acos(clamp(dot(l.normalized, r.normalized))) * 57.29578."""
    a = unity_normalized(left)
    b = unity_normalized(right)
    return math.acos(max(-1.0, min(1.0, dot(a, b)))) * UNITY_ANGLE_SCALE


def response_curve(points, x):
    """ResponseCurve.Get: piecewise linear, clamped outside the sample range."""
    if x < points[0][0]:
        return points[0][1]
    if x > points[-1][0]:
        return points[-1][1]
    low, high = points[0], points[-1]
    for a, b in zip(points, points[1:]):
        if a[0] <= x <= b[0]:
            low, high = a, b
            break
    t = max(0.0, min(1.0, (x - low[0]) / (high[0] - low[0])))
    return low[1] + (high[1] - low[1]) * t


def rotate_about(axis, degrees, vector):
    """Quaternion.AngleAxis(degrees, axis) * vector (Rodrigues rotation)."""
    size = magnitude(axis)
    if size == 0.0:
        return list(vector)
    unit = [value / size for value in axis]
    angle = math.radians(degrees)
    cosine = math.cos(angle)
    sine = math.sin(angle)
    crossed = cross(unit, vector)
    along = dot(unit, vector)
    return [
        vector[i] * cosine + crossed[i] * sine + unit[i] * along * (1.0 - cosine)
        for i in range(3)
    ]


def umbrella_drag(velocity, direction, coefficient, sign_left, sign_right):
    """Umbrella::FixedUpdate drag block: sign * coeff * |dot(dir, v_hat) * v_rel|^2, clamped to 60."""
    heading = unity_normalized(velocity)
    projection = [dot(direction, heading) * value for value in velocity]
    speed = magnitude(projection)
    value = unity_sign(cross(sign_left, sign_right)[2]) * coefficient * speed * speed
    if abs(value) > UMBRELLA_DRAG_CLAMP:
        value = UMBRELLA_DRAG_CLAMP * unity_sign(value)
    return [value * value_axis for value_axis in direction]


def lift_force(velocity, right, forward, flipped, lift_constant, curve):
    """Wings::FixedUpdate: ClampMagnitude(liftConstant * |v_rel|^2 * curve(angle) * cross(forward, v_hat), 100)."""
    sign = -1.0 if flipped else 1.0
    side = cross(velocity, right)
    angle = sign * unity_sign(side[2]) * unity_angle(velocity, right)
    coefficient = response_curve(curve, angle)
    direction = cross(forward, unity_normalized(velocity))
    scale = lift_constant * dot(velocity, velocity) * coefficient
    lift = [scale * value for value in direction]
    if dot(lift, lift) > LIFT_CLAMP * LIFT_CLAMP:
        size = magnitude(lift)
        return [value / size * LIFT_CLAMP for value in lift]
    return lift


def tail_lift(velocity, right, forward, flipped, lift_constant):
    """Tail::FixedUpdate: rotate the right axis by 0.5 * (signed angle - 30) about forward first."""
    sign = -1.0 if flipped else 1.0
    base_angle = unity_angle([sign, 0.0, 0.0], right)
    side = cross([1.0, 0.0, 0.0], right)
    turn = unity_sign(side[2]) * base_angle
    offset = 0.5 * (turn - 30.0)
    turned = rotate_about(forward, offset, right)
    return lift_force(velocity, turned, forward, flipped, lift_constant, TAIL_LIFT_CURVE)


def wind_force(handle, position, power):
    """WindArea::FixedUpdate: AddForce(WindDirection() * m_windPowerFactor), WindDirection = handle - pos."""
    return [(handle[i] - position[i]) * power for i in range(3)]


def wind_velocity(handle, position, power):
    """WindArea::FixedUpdate: WindVelocity = 4 * WindDirection().normalized * m_windPowerFactor."""
    direction = [handle[i] - position[i] for i in range(3)]
    heading = unity_normalized(direction)
    return [4.0 * heading[i] * power for i in range(3)]


def frame_buoyancy(dt):
    """Frame::FixedUpdate: AddForce((0, 460, 0) * fixedDeltaTime) while isInWater."""
    return [0.0, 460.0 * dt, 0.0]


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
        "umbrella_up_drag": umbrella_drag([2.0, -0.5, 0.0], [0.0, 1.0, 0.0], 1.0, [2.0, -0.5, 0.0], [1.0, 0.0, 0.0]),
        "umbrella_right_drag": umbrella_drag([2.0, -0.5, 0.0], [1.0, 0.0, 0.0], 0.5, [0.0, 1.0, 0.0], [2.0, -0.5, 0.0]),
        "wings_lift": lift_force([4.0, 1.5, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0], False, 0.8, WINGS_LIFT_CURVE),
        "tail_lift": tail_lift([0.5, -3.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0], False, 0.2),
        "wind_force": wind_force([1.0, 2.0, 0.0], [0.0, 0.0, 0.0], 2.0),
        "wind_velocity": wind_velocity([1.0, 2.0, 0.0], [0.0, 0.0, 0.0], 2.0),
        "frame_buoyancy": frame_buoyancy(0.02),
    }


def report():
    return {"constants": collect_constants(), "cases": cases()}


def check_il(assembly, checks=None, setters=None, optional=None):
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
    if checks is None:
        for name, sequence in (optional or OPTIONAL_CHECKS).items():
            try:
                insns = assembly.method(name)
            except ilcode.DumpMissing:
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
        try:
            assembly.method("TNTBox::AddExplosionForce")
        except ilcode.DumpMissing:
            pass
        else:
            broken_optional = copy.deepcopy(OPTIONAL_CHECKS)
            broken_optional["TNTBox::AddExplosionForce"] = [
                ("ldc.r4", "1.25") if token == ("ldc.r4", "1.5") else token
                for token in broken_optional["TNTBox::AddExplosionForce"]
            ]
            if not check_il(assembly, optional=broken_optional):
                print("SELFTEST FAIL: mutated optional IL constant still passed")
                return 1
        print("SELFTEST OK")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())