#!/usr/bin/env python3
"""Check the spring joint at runtime: its constants and its free-fall response.

PigProbe logs every ConfigurableJoint it dumps (`JOINT p<i>.j<j> ConfigurableJoint
limit=... spring=... bounce=... motion=... angular=... axis=... secondary=...`) and the
trace carries each part's pose. Together they assert:

  1. the runtime joint carries the prefab constants (limit 0 / spring 30 / bounce 0,
     x/z/angular locked, y limited);
  2. the loaded-free response: in a contact-free run the spring returns to its rest
     pose (final |deviation| within the fixture tolerance) and the whole deviation
     series matches the fixture.

Deviation is the connected body's offset in the spring body's frame along the limited
axis, measured from the first trace sample (the joint's rest pose).

Run:
  python tools/game/spring_check.py --log probe/game11/pigprobe.log \\
      --canonical probe/out/cases/ds-Driving_EEngine_PWheel_Umbrella.json \\
      --trace probe/out/cases/ds-Driving_EEngine_PWheel_Umbrella.trace.json
  python tools/game/spring_check.py ... --write   # re-record the fixture
  python tools/game/spring_check.py --selftest
"""

import argparse
import json
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FIXTURE = REPO / "tools" / "fixtures" / "bp-1.1-spring.json"

TOL = 1e-6
DEV_TOL = 1e-4


def numbers(text):
    try:
        return [float(value) for value in text.split(",")]
    except ValueError:
        return None


def parse_log(text):
    """Return the ConfigurableJoint entries of the dump, keyed by joint id."""
    joints = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line.startswith("JOINT p") or " ConfigurableJoint" not in line:
            continue
        fields = line.split()
        joint = {"id": fields[1], "type": fields[2]}
        for field in fields[3:]:
            key, _, value = field.partition("=")
            if key in ("motion", "angular", "axis", "secondary"):
                joint[key] = numbers(value) or []
                continue
            try:
                joint[key] = float(value)
            except ValueError:
                continue
        joints[joint["id"]] = joint
    return joints


def qinv(q):
    return [-q[0], -q[1], -q[2], q[3]]


def rotate(q, v):
    x, y, z, w = q
    vx, vy, vz = v
    t = [y * vz - z * vy, z * vx - x * vz, x * vy - y * vx]
    t = [t[0] + w * vx, t[1] + w * vy, t[2] + w * vz]
    c = [y * t[2] - z * t[1], z * t[0] - x * t[2], x * t[1] - y * t[0]]
    return [vx + 2 * c[0], vy + 2 * c[1], vz + 2 * c[2]]


def local(canonical, samples, joint_id):
    """Return the connected body's position in the spring body's frame, per sample."""
    by_id = {joint["id"]: joint for joint in canonical.get("joints") or []}
    joint = by_id.get(joint_id)
    if joint is None or joint.get("b") is None:
        return None
    a, b = joint["a"], joint["b"]
    out = []
    for sample in samples:
        bodies = {body["id"]: body for body in sample["bodies"]}
        if a not in bodies or b not in bodies:
            return None
        origin = bodies[a]
        offset = [bodies[b]["pos"][i] - origin["pos"][i] for i in range(3)]
        out.append(rotate(qinv(origin["rot"]), offset))
    return out


def deviations(canonical, samples, joint_id):
    positions = local(canonical, samples, joint_id)
    if not positions:
        return None
    rest = positions[0]
    return [position[1] - rest[1] for position in positions]


def close_list(left, right, tol):
    return len(left) == len(right) and all(
        math.isclose(a, b, rel_tol=1e-9, abs_tol=tol) for a, b in zip(left, right)
    )


def compare_joint(got, want):
    problems = []
    for key in ("limit", "spring", "bounce", "motion", "angular", "axis", "secondary"):
        if key not in got or key not in want:
            problems.append(f"{got.get('id')}: missing {key}")
            continue
        left, right = want[key], got[key]
        if isinstance(right, list):
            if not close_list(left, right, TOL):
                problems.append(f"{got['id']}: {key} {right} != {left}")
        elif not math.isclose(right, left, rel_tol=1e-9, abs_tol=TOL):
            problems.append(f"{got['id']}: {key} {right} != {left}")
    return problems


def check(log_joints, canonical, samples, fixture):
    problems = []
    wanted = {joint["id"]: joint for joint in fixture["joints"]}
    for joint_id in sorted(set(wanted) | set(log_joints)):
        if joint_id not in log_joints:
            problems.append(f"{joint_id}: joint missing from the log")
        elif joint_id not in wanted:
            problems.append(f"{joint_id}: unexpected ConfigurableJoint")
        else:
            problems.extend(compare_joint(log_joints[joint_id], wanted[joint_id]))
    for joint_id, series in fixture["deviation"].items():
        actual = deviations(canonical, samples, joint_id)
        if actual is None:
            problems.append(f"{joint_id}: cannot measure the deviation")
            continue
        if not close_list(series, actual, DEV_TOL):
            problems.append(f"{joint_id}: deviation series differs from the fixture")
        limit = fixture.get("final_tolerance", 0.05)
        if abs(actual[-1]) > limit:
            problems.append(f"{joint_id}: final deviation {actual[-1]:.6g} > {limit}")
    return problems, len(fixture["joints"]), len(fixture["deviation"])


SELFTEST_LOG = """\
JOINT p0.j0 ConfigurableJoint limit=0.000000 spring=30.000000 bounce=0.000000 motion=0,1,0 angular=0,0,0 axis=1.000000,0.000000,0.000000 secondary=0.000000,1.000000,0.000000
"""

SELFTEST_CANONICAL = {
    "joints": [{"id": "p0.j0", "type": "ConfigurableJoint", "a": "p0", "b": "p1"}],
}

SELFTEST_TRACE = {
    "samples": [
        {"t": 0.02, "bodies": [
            {"id": "p0", "pos": [0.0, 1.0, 0.0], "rot": [0.0, 0.0, 0.0, 1.0]},
            {"id": "p1", "pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0, 1.0]},
        ]},
        {"t": 0.04, "bodies": [
            {"id": "p0", "pos": [0.0, 1.0, 0.0], "rot": [0.0, 0.0, 0.0, 1.0]},
            {"id": "p1", "pos": [0.0, 0.01, 0.0], "rot": [0.0, 0.0, 0.0, 1.0]},
        ]},
    ],
}

SELFTEST_FIXTURE = {
    "joints": [{
        "id": "p0.j0", "type": "ConfigurableJoint",
        "limit": 0.0, "spring": 30.0, "bounce": 0.0,
        "motion": [0.0, 1.0, 0.0], "angular": [0.0, 0.0, 0.0],
        "axis": [1.0, 0.0, 0.0], "secondary": [0.0, 1.0, 0.0],
    }],
    "deviation": {"p0.j0": [0.0, 0.01]},
    "final_tolerance": 0.05,
}


def selftest():
    failures = 0

    def expect(label, problems, want_empty):
        ok = (not problems) == want_empty
        print(f"SELFTEST {label}: {'ok' if ok else 'MISMATCH'}")
        return 0 if ok else 1

    failures += expect("good", check(parse_log(SELFTEST_LOG), SELFTEST_CANONICAL,
                                     SELFTEST_TRACE["samples"], SELFTEST_FIXTURE)[0], True)
    weak = SELFTEST_LOG.replace("spring=30.000000", "spring=25.000000")
    failures += expect("changed stiffness", check(parse_log(weak), SELFTEST_CANONICAL,
                                                  SELFTEST_TRACE["samples"], SELFTEST_FIXTURE)[0], False)
    moved = json.loads(json.dumps(SELFTEST_TRACE))
    moved["samples"][1]["bodies"][1]["pos"] = [0.0, 0.1, 0.0]
    failures += expect("changed response", check(parse_log(SELFTEST_LOG), SELFTEST_CANONICAL,
                                                 moved["samples"], SELFTEST_FIXTURE)[0], False)
    unloaded = json.loads(json.dumps(SELFTEST_FIXTURE))
    unloaded["final_tolerance"] = 0.001
    failures += expect("final not at rest", check(parse_log(SELFTEST_LOG), SELFTEST_CANONICAL,
                                                  SELFTEST_TRACE["samples"], unloaded)[0], False)
    print("SELFTEST OK" if not failures else "SELFTEST FAIL")
    return 1 if failures else 0


def record(log_joints, canonical, samples):
    deviation = {}
    for joint in canonical.get("joints") or []:
        if joint.get("type") != "ConfigurableJoint":
            continue
        series = deviations(canonical, samples, joint["id"])
        if series is not None:
            deviation[joint["id"]] = [round(value, 9) for value in series]
    return {
        "source": "probe/game11 dataset case (Driving_EEngine_PWheel_Umbrella), "
                  "contact-free: the joint constants and the deviation from the rest pose",
        "joints": [log_joints[joint_id] for joint_id in sorted(log_joints)],
        "deviation": deviation,
        "final_tolerance": 0.05,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", required=False, help="pigprobe.log from the dumped case")
    parser.add_argument("--canonical", help="canonical.json of the same run")
    parser.add_argument("--trace", help="trace.json of the same run")
    parser.add_argument("--fixture", default=str(FIXTURE))
    parser.add_argument("--write", action="store_true", help="re-record the fixture")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if not args.log:
        parser.error("--log or --selftest is required")
    log_joints = parse_log(Path(args.log).read_text(encoding="utf-8", errors="replace"))
    canonical = json.loads(Path(args.canonical).read_text(encoding="utf-8")) if args.canonical else {}
    samples = json.loads(Path(args.trace).read_text(encoding="utf-8"))["samples"] if args.trace else []
    fixture_path = Path(args.fixture)
    if args.write:
        fixture_path.write_text(json.dumps(record(log_joints, canonical, samples), indent=1) + "\n",
                                encoding="utf-8")
        print(f"recorded {fixture_path}")
        return 0
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    problems, joints, series = check(log_joints, canonical, samples, fixture)
    if problems:
        print("FAIL")
        for problem in problems[:20]:
            print(f"  {problem}")
        return 1
    print(f"PASS ({joints} joint(s), {series} deviation series)")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())