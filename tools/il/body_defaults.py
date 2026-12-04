#!/usr/bin/env python3
"""Extract rigidbody defaults from the original Assembly-CSharp.dll.

Values and the low-speed drag ramp are read from IL instructions (L2), not
from decompiled C# text. The asserted bytecode is Rovio's, not MIT. See
NOTICE.md.

Run:
  python tools/il/body_defaults.py --check
  python tools/il/body_defaults.py --selftest
  python tools/il/body_defaults.py --oracle bp-1.3.0-pc --json
"""

import argparse
import copy
import json
import os
import sys
from pathlib import Path

import ilcode

REPO = Path(__file__).resolve().parents[2]
DEFAULT_DLL = str(REPO / "oracle" / "bp-1.0.0-pc" / "BadPiggies_Data" / "Managed" / "Assembly-CSharp.dll")
FIXTURE = REPO / "tools" / "fixtures" / "bp-1.0-body-defaults.json"
TYPES = [
    "BasePart",
    "Balloon",
    "KingPig",
    "Pig",
    "Sandbag",
    "Tail",
    "Wings",
    "FanPropeller",
]

SETTERS = {
    "drag": "Rigidbody::set_drag(",
    "angularDrag": "Rigidbody::set_angularDrag(",
    "constraints": "Rigidbody::set_constraints(",
}

# F13: EnsureRigidbody loads the Rigidbody from component get_ridigbody (1.0),
# a local (1.3) or the m_rigidBody field (1.5.1); the parser must not depend
# on the form.
RECEIVER_METHOD = "BasePart::EnsureRigidbody"
RECEIVER_SETTER = "Rigidbody::set_drag("

# F03: below 1 m/s both drag values ramp to 0.2 + 2.5 * (1 - |v|).
RAMP_CHECKS = {
    "Pig::FixedUpdate": [
        ("ldc.r4", "1"),
        ("bge.un", None),
        ("ldc.r4", "0.2"),
        ("ldc.r4", "2.5"),
        ("ldc.r4", "1"),
        ("sub", None),
        ("mul", None),
        ("add", None),
        ("callvirt", "Rigidbody::set_drag(float32)"),
        ("ldc.r4", "0.2"),
        ("ldc.r4", "2.5"),
        ("ldc.r4", "1"),
        ("sub", None),
        ("mul", None),
        ("add", None),
        ("callvirt", "Rigidbody::set_angularDrag(float32)"),
    ],
}


def read_defaults(assembly):
    """Per type: sorted constants written straight to drag/angularDrag/constraints."""
    out = {}
    for name in TYPES:
        values = {"drag": set(), "angularDrag": set(), "constraints": set()}
        for method in assembly.methods_of(name):
            insns = assembly.method(method)
            for key, setter in SETTERS.items():
                for value, _ in ilcode.constants_before(insns, setter):
                    values[key].add(int(value) if key == "constraints" else value)
        out[name] = {key: sorted(found) for key, found in values.items()}
    return out


def receiver_shape(assembly):
    """How EnsureRigidbody loads the Rigidbody before set_drag: call / local / field."""
    try:
        insns = assembly.method(RECEIVER_METHOD)
    except ilcode.DumpMissing:
        return "missing"
    for index, (op, arg) in enumerate(insns):
        if op not in ("call", "callvirt") or RECEIVER_SETTER not in arg:
            continue
        window = insns[max(0, index - 4) : index]
        if any("::get_rigidbody(" in window_arg for _, window_arg in window):
            return "call"
        if any(window_op.startswith("ldloc") for window_op, _ in window):
            return "local"
        if any(window_op == "ldfld" and "BasePart::m_rigidBody" in window_arg for window_op, window_arg in window):
            return "field"
        return "other"
    return "missing"


def compare(actual, expected):
    diffs = []
    for key in sorted(set(actual) | set(expected)):
        if actual.get(key) != expected.get(key):
            diffs.append((key, actual.get(key), expected.get(key)))
    return diffs


def check_il(assembly, checks=None):
    missing = []
    for name, sequence in (checks or RAMP_CHECKS).items():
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
    parser.add_argument("--assembly", default=os.environ.get("BP_ASSEMBLY", DEFAULT_DLL))
    parser.add_argument("--oracle", help="oracle id under oracle/ (e.g. bp-1.3.0-pc)")
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--write-fixture", action="store_true")
    parser.add_argument("--expect-receiver", choices=["call", "local", "field", "other", "missing"],
                        help="Assert how BasePart::EnsureRigidbody loads the Rigidbody")
    args = parser.parse_args()

    assembly_path = (
        str(REPO / "oracle" / args.oracle / "BadPiggies_Data" / "Managed" / "Assembly-CSharp.dll")
        if args.oracle
        else args.assembly
    )
    assembly = ilcode.Assembly.load(assembly_path, force=args.force)
    shape = receiver_shape(assembly)
    if args.expect_receiver:
        print(f"receiver={shape}")
        if shape != args.expect_receiver:
            print(f"FAIL receiver shape {shape} != {args.expect_receiver}")
            return 1
    missing = check_il(assembly)
    if missing:
        print("FAIL IL formula drift:")
        for item in missing:
            print(" ", item)
        return 1
    actual = read_defaults(assembly)

    if args.json:
        print(json.dumps(actual, indent=2, ensure_ascii=False, sort_keys=True))

    if args.write_fixture:
        args.fixture.parent.mkdir(parents=True, exist_ok=True)
        tmp = args.fixture.with_suffix(args.fixture.suffix + ".tmp")
        tmp.write_text(
            json.dumps(actual, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        tmp.replace(args.fixture)
        print(f"WROTE {args.fixture}")

    if args.check or args.selftest:
        expected = json.loads(args.fixture.read_text(encoding="utf-8"))
        diffs = compare(actual, expected)
        if diffs:
            for key, got, want in diffs:
                print(f"DIFF {key}: actual={got!r} expected={want!r}")
            print(f"FAIL {len(diffs)} difference(s)")
            return 1
        print("PASS body defaults")

    if args.selftest:
        again = read_defaults(assembly)
        if again != actual:
            print("SELFTEST FAIL: two reads differ")
            return 1
        mutated = copy.deepcopy(expected)
        mutated["BasePart"]["drag"] = [0.3]
        if not compare(actual, mutated):
            print("SELFTEST FAIL: negative case did not diverge")
            return 1
        broken = copy.deepcopy(RAMP_CHECKS)
        broken["Pig::FixedUpdate"] = [
            ("ldc.r4", "2.6") if token == ("ldc.r4", "2.5") else token
            for token in broken["Pig::FixedUpdate"]
        ]
        if not check_il(assembly, broken):
            print("SELFTEST FAIL: mutated ramp constant still passed")
            return 1
        if receiver_shape(assembly) not in ("call", "local", "field"):
            print(f"SELFTEST FAIL: unknown receiver shape {receiver_shape(assembly)}")
            return 1
        print("SELFTEST OK")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())