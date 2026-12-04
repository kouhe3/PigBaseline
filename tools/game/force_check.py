#!/usr/bin/env python3
"""Check the MotorWheel per-step force law against the values the game hands to PhysX.

PigProbe logs `FORCE p<i> MotorWheel t=... fv=..,..,.. v=..,..,.. right=..,..,.. dir=..,..,.. thrust=.. maxF=.. maxV=.. timer=..`
at the argument of `Rigidbody::AddForceAtPosition` in MotorWheel::FixedUpdate. This tool
recomputes the force from the same step's inputs with `tools/il/forces.py`:

  speed   = dot(v, right)
  force   = motor_force(thrust, maxF, speed, maxV)   along `dir`

and also checks the ramp (`timer` advances by the fixed step, `thrust == timer ** 0.4`).

The engine writes float32, so the comparison uses a relative tolerance, not bit equality.

Run:
  python tools/game/force_check.py probe/game11/pigprobe.log
  python tools/game/force_check.py probe/game11/pigprobe.log --mutant force   # must be DETECTED
  python tools/game/force_check.py --selftest
"""

import argparse
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "il"))

import forces  # noqa: E402

REL = 1e-4
RAMP_REL = 1e-4


def numbers(text):
    return [float(item) for item in text.split(",")]


def parse(text):
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("FORCE p"):
            continue
        fields = line.split()
        row = {"part": fields[1], "class": fields[2]}
        for field in fields[3:]:
            key, _, raw = field.partition("=")
            if key in ("fv", "v", "right", "dir"):
                if "," in raw:
                    row[key] = numbers(raw)
                continue
            try:
                row[key] = float(raw)
            except ValueError:
                continue
        if all(key in row for key in ("fv", "v", "right", "dir", "thrust", "maxF", "maxV", "timer")):
            rows.append(row)
    return rows


def law(row, exponent=0.4, force_scale=1.0):
    """Return (expected force along dir, expected thrust) for one logged step."""
    thrust = math.pow(row["timer"], exponent)
    speed = sum(a * b for a, b in zip(row["v"], row["right"]))
    magnitude = forces.motor_force(thrust * force_scale, row["maxF"], speed, row["maxV"])
    return magnitude, thrust


def check(rows, exponent=0.4, force_scale=1.0):
    problems = []
    for index, row in enumerate(rows):
        direction = row["dir"]
        length = math.sqrt(sum(value * value for value in direction))
        if length == 0:
            continue
        applied = sum(a * b for a, b in zip(row["fv"], direction)) / length
        expected, thrust = law(row, exponent, force_scale)
        if not math.isclose(applied, expected, rel_tol=REL, abs_tol=1e-4):
            problems.append(f"line {index} {row['part']}: force {applied:.6g} != {expected:.6g}")
        if not math.isclose(row["thrust"], thrust, rel_tol=RAMP_REL, abs_tol=1e-6):
            problems.append(f"line {index} {row['part']}: thrust {row['thrust']:.6g} != {thrust:.6g}")
    return problems


def ramp_gaps(rows, step=0.02):
    problems = []
    for previous, current in zip(rows, rows[1:]):
        if previous["part"] != current["part"]:
            continue
        delta = current["t"] - previous["t"]
        if delta <= 0 or delta > step * 1.5:
            continue
        expected = min(1.0, previous["timer"] + delta)
        if not math.isclose(current["timer"], expected, rel_tol=1e-3, abs_tol=1e-4):
            problems.append(
                f"{current['part']} t={current['t']:.3f}: timer {current['timer']:.6g} != {expected:.6g}"
            )
    return problems


SELFTEST_ROWS = [
    {
        "part": "1", "class": "MotorWheel", "fv": [43.4874878, 0.0, 0.0],
        "v": [2.42244959, -0.004224759, 0.0], "right": [0.9989675, 0.0454298966, 0.0],
        "dir": [1.0, 0.0, 0.0], "thrust": 0.679068267, "maxF": 68.19972, "maxV": 20.4599171,
        "timer": 0.380000025, "t": 4.88,
    },
    {
        "part": "1", "class": "MotorWheel", "fv": [44.2253456, 0.0, 0.0],
        "v": [2.55875421, -0.005832471, 0.0], "right": [0.9977076, 0.06767254, 0.0],
        "dir": [1.0, 0.0, 0.0], "thrust": 0.693144858, "maxF": 68.19972, "maxV": 20.4599171,
        "timer": 0.400000036, "t": 4.9,
    },
]


def selftest():
    failures = 0

    def expect(label, problems, want):
        nonlocal failures
        ok = bool(problems) == bool(want)
        print(f"SELFTEST {label}: {'ok' if ok else 'MISMATCH'} ({len(problems)} problem(s))")
        failures += 0 if ok else 1

    expect("logged lines", check(SELFTEST_ROWS), False)
    expect("ramp gaps", ramp_gaps(SELFTEST_ROWS), False)
    expect("ramp exponent mutant", check(SELFTEST_ROWS, exponent=0.45), True)
    expect("force scale mutant", check(SELFTEST_ROWS, force_scale=1.05), True)
    broken = [dict(SELFTEST_ROWS[1], timer=0.6)]
    expect("timer mutant", ramp_gaps(SELFTEST_ROWS[:1] + broken), True)
    print("SELFTEST OK" if not failures else "SELFTEST FAIL")
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("log", nargs="?")
    parser.add_argument("--mutant", choices=("ramp", "force"), help="run a deliberately wrong law (must be DETECTED)")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if not args.log:
        parser.error("log or --selftest is required")
    rows = parse(Path(args.log).read_text(encoding="utf-8", errors="replace"))
    if len(rows) < 2:
        print(f"FAIL no FORCE lines ({len(rows)})")
        return 1
    exponent = 0.45 if args.mutant == "ramp" else 0.4
    scale = 1.05 if args.mutant == "force" else 1.0
    problems = check(rows, exponent, scale) + ramp_gaps(rows)
    if args.mutant:
        if problems:
            print(f"DETECTED {args.mutant} mutant ({len(problems)} problem(s))")
            for problem in problems[:5]:
                print(f"  {problem}")
            return 0
        print(f"MUTANT NOT DETECTED ({args.mutant})")
        return 1
    if problems:
        print(f"FAIL ({len(problems)} problem(s))")
        for problem in problems[:10]:
            print(f"  {problem}")
        return 1
    parts = sorted({row["part"] for row in rows})
    print(f"PASS lines={len(rows)} parts={','.join(parts)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())