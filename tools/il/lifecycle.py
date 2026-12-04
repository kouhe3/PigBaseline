#!/usr/bin/env python3
"""Lock the 1.0 contraption lifecycle entry points from IL (L0, first pass).

- bodies are assembled only where `BasePart::EnsureRigidbody` is called
- `Contraption::Update` runs only while `m_running`
- `Contraption::StopContraption` destroys every part GameObject and clears `m_running`

The asserted bytecode is Rovio's, not MIT. See NOTICE.md.

Run:
  python tools/il/lifecycle.py --check
  python tools/il/lifecycle.py --selftest
  python tools/il/lifecycle.py --json
  python tools/il/lifecycle.py --json --oracle bp-1.1.0-pc
"""

import argparse
import copy
import json
import sys
from pathlib import Path

import ilcode

REPO = Path(__file__).resolve().parents[2]
DLL = REPO / "oracle" / "bp-1.0.0-pc" / "BadPiggies_Data" / "Managed" / "Assembly-CSharp.dll"
FIXTURE = REPO / "tools" / "fixtures" / "bp-1.0-lifecycle.json"

ENSURE = "BasePart::EnsureRigidbody"
RUNNING = "Contraption::m_running"
RIGIDBODY_COMPONENT = "AddComponent<class [UnityEngine]UnityEngine.Rigidbody>"
COLLIDER_COMPONENT = "AddComponent<class [UnityEngine]UnityEngine."
EXPECTED_RIGIDBODY_SITES = [
    "Balloon::EnsureRigidbody",
    "Balloon::Initialize",
    "BasePart::EnsureRigidbody",
    "Pig::EnsureRigidbody",
    "Sandbag::Initialize",
    "Tail::EnsureRigidbody",
    "Wings::EnsureRigidbody",
]
EXPECTED_COLLIDER_SITES = [
    "Balloon::Initialize",
    "Sandbag::Initialize",
    "e2dTerrainMesh::EnsureMeshColliderExists",
]
EXPECTED_CALLERS = [
    "Balloon::Initialize",
    "Contraption::AddCustomConnectionBetweenParts",
    "Contraption::AddFixedJointBetweenParts",
    "Contraption::StartContraption",
]

# Ordered instruction checks for the two transitions.
IL_CHECKS = {
    "Contraption::Update": [
        ("ldfld", RUNNING),
        ("brtrue", None),
        ("ret", None),
        ("call", "Contraption::FindConnectedComponents"),
        ("call", "Contraption::InitializeEngines"),
        ("call", "Contraption::CountActiveParts"),
        ("call", "Vector3::get_magnitude"),
        ("ldc.r4", "0.2"),
        ("bge.un", None),
    ],
    "Contraption::StopContraption": [
        ("callvirt", "List`1<class BasePart>::get_Item(int32)"),
        ("callvirt", "Component::get_gameObject"),
        ("call", "Object::Destroy"),
        ("ldc.i4.0", None),
        ("stfld", RUNNING),
    ],
}


def scan(assembly):
    callers = sorted(
        name
        for name in assembly.methods
        if any(op in ("call", "callvirt") and ENSURE in arg for op, arg in assembly.method(name))
    )
    start_calls = sum(
        1 for op, arg in assembly.method("Contraption::StartContraption") if op in ("call", "callvirt") and ENSURE in arg
    )
    rigidbody_sites = sorted(
        name for name in assembly.methods if any(RIGIDBODY_COMPONENT in arg for _, arg in assembly.method(name))
    )
    collider_sites = sorted(
        name
        for name in assembly.methods
        if any(COLLIDER_COMPONENT in arg and "Collider>" in arg for _, arg in assembly.method(name))
    )
    return {
        "ensure_rigidbody_callers": callers,
        "start_contraption_ensure_calls": start_calls,
        "add_rigidbody_sites": rigidbody_sites,
        "add_collider_sites": collider_sites,
    }


def check_il(assembly, checks=None):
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
    actual = scan(assembly)

    if args.json:
        print(json.dumps(actual, ensure_ascii=False, indent=2, sort_keys=True))

    drift = []
    for key, expected in (
        ("ensure_rigidbody_callers", EXPECTED_CALLERS),
        ("add_rigidbody_sites", EXPECTED_RIGIDBODY_SITES),
        ("add_collider_sites", EXPECTED_COLLIDER_SITES),
    ):
        if actual[key] != expected:
            drift.append(f"{key} changed: {actual[key]}")
    drift.extend(check_il(assembly))
    if drift:
        print("FAIL lifecycle drift:")
        for item in drift:
            print(" ", item)
        return 1

    if args.write_fixture:
        args.fixture.parent.mkdir(parents=True, exist_ok=True)
        tmp = args.fixture.with_suffix(args.fixture.suffix + ".tmp")
        tmp.write_text(
            json.dumps(actual, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        tmp.replace(args.fixture)
        print(f"WROTE {args.fixture}")

    if args.check or args.selftest:
        expected = json.loads(args.fixture.read_text(encoding="utf-8"))
        if actual != expected:
            print("FAIL lifecycle fixture mismatch")
            print(json.dumps({"actual": actual, "expected": expected}, ensure_ascii=False, indent=2))
            return 1
        print(f"PASS lifecycle ({actual['start_contraption_ensure_calls']} bodies at StartContraption)")

    if args.selftest:
        if scan(ilcode.Assembly.load(str(dll))) != actual:
            print("SELFTEST FAIL: two scans differ")
            return 1
        expected = json.loads(args.fixture.read_text(encoding="utf-8"))
        mutated = copy.deepcopy(expected)
        mutated["start_contraption_ensure_calls"] += 1
        if mutated == actual:
            print("SELFTEST FAIL: fixture mutation invisible")
            return 1
        broken = copy.deepcopy(IL_CHECKS)
        broken["Contraption::Update"] = [
            ("ldc.r4", "0.3") if token == ("ldc.r4", "0.2") else token for token in broken["Contraption::Update"]
        ]
        if not check_il(assembly, broken):
            print("SELFTEST FAIL: mutated stop threshold still passed")
            return 1
        print("SELFTEST OK")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())