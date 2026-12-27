#!/usr/bin/env python3
"""Check the per-step propulsion laws against the force the game hands to PhysX.

PigProbe logs one `FORCE` line per application: the force vector it passed to
`Rigidbody::AddForceAtPosition` plus the inputs of that same step. This tool recomputes
the force from those inputs with `tools/il/forces.py` and compares:

  MotorWheel    |F| = thrust * maxF * sqrt(1 - v.right / maxV),  thrust = timer ** 0.4
  Bellows       |F| = bellows_factor(since) * m_boostForce
  Rocket        |F| = rocket_factor(since, ignition, duration, end) * m_boostForce, speed-limited
  FanPropeller  F = limit_force(maxF, v.fdir, maxV) * fdir, with the rotor direction blend
                fdir = 0.5 * (fdir + rotorTarget) when dot(fdir, rotorTarget) > 0 and the
                Left raycast boost 1 + (2 + clamp(dot(v, -fdir), -2, 2)) * (1 - hit)^1.5
  Balloon       F = limit_force(m_force, |v| * dot(v_hat, fdir), maxV) * fdir
                (Balloon::LimitForceForSpeed: no limit below maxV, f / (1 + speed - maxV) above)
  Sandbag       Drop() is a one-shot pair of impulses: +5*up on the spring's connectedBody
                (site 0) and -4*up on the sandbag (site 1); only OnTouch calls it
  TNT           F = factor * m_explosionImpulse / max(|delta|, 1)^1.5 * k(mass) * delta_hat
                (delta = target.pos - tnt.pos; k = mass below 0.1, mass/0.4 below 0.4, else 1;
                one AddForce per hit collider, factor is the AddExplosionForce argument, 1.1.0;
                Vector3.Normalize returns zero for |delta| <= 1e-5, so coincident bodies get 0)

The engine computes in float32, so the comparison is relative, not bit equality.

Run:
  python tools/game/force_check.py probe/game11/pigprobe.log
  python tools/game/force_check.py a.log b.log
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
# Tail/Wings angles come from float32 acos near dot=1 times the ResponseCurve slope;
# measured residuals against the logs reach 1.5e-3 relative, so the lift rows use 5e-3.
LIFT_REL = 5e-3
LIFT_ABS = 1e-2
VECTORS = ("fv", "v", "right", "dir", "fdir", "rotor", "cv", "delta", "up", "forward", "at", "pos", "wdir", "wind")
SKIP = object()


def numbers(text):
    return [float(item) for item in text.split(",")]


def dot(left, right):
    return sum(a * b for a, b in zip(left, right))


def length(vector):
    return math.sqrt(dot(vector, vector))


def unit(vector):
    size = length(vector)
    return [value / size for value in vector] if size else None


def fan_speed(velocity, direction):
    """|v| * dot(v_hat, dir): the projection the limit compares against m_maximumSpeed."""
    heading = unit(velocity)
    if heading is None:
        return 0.0
    return length(velocity) * dot(heading, direction)


def parse(paths):
    rows = []
    pending = {}
    for path in paths:
        winds = {}
        for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line.startswith("MOTORSPEED p"):
                fields = line.split()
                entry = {"part": fields[1]}
                for field in fields[2:]:
                    key, _, raw = field.partition("=")
                    if key in ("v", "cv"):
                        if "," in raw:
                            entry[key] = numbers(raw)
                        continue
                    try:
                        entry[key] = float(raw)
                    except ValueError:
                        entry[key] = raw
                if "t" in entry and "speed" in entry:
                    # MotorWheel::Update also calls SpeedInDirection later in the same
                    # fixed step; only the call before the FORCE line belongs to the law.
                    pending[entry["part"]] = (round(entry["t"], 3), entry["speed"])
                continue
            if line.startswith("FORCEIN p"):
                fields = line.split()
                wind = None
                stamp = None
                for field in fields[3:]:
                    key, _, raw = field.partition("=")
                    if key == "t":
                        try:
                            stamp = round(float(raw), 3)
                        except ValueError:
                            pass
                    elif key == "wind" and "," in raw:
                        wind = numbers(raw)
                if wind is not None and stamp is not None:
                    winds[(fields[1], stamp)] = wind
                continue
            if not line.startswith("FORCE p"):
                continue
            fields = line.split()
            row = {"part": fields[1], "class": fields[2]}
            for field in fields[3:]:
                key, _, raw = field.partition("=")
                if key in VECTORS:
                    if "," in raw:
                        row[key] = numbers(raw)
                    continue
                try:
                    row[key] = float(raw)
                except ValueError:
                    row[key] = raw
            last = pending.get(row["part"])
            if last is not None and abs(last[0] - round(row.get("t", -1.0), 3)) < 1e-3:
                row["speed"] = last[1]
            if "t" in row:
                wind = winds.get((row["part"], round(row["t"], 3)))
                if wind is not None:
                    row["wind"] = wind
            rows.append(row)
    return rows


def expected(row, exponent=0.4):
    """Return (force vector, expected thrust) for one logged application, or SKIP."""
    kind = row["class"]
    thrust = None
    if kind == "MotorWheel":
        if "dir" not in row or "right" not in row:
            return SKIP
        thrust = math.pow(row["timer"], exponent)
        if "speed" in row:
            speed = row["speed"]
        else:
            velocity = row["v"]
            if "cv" in row:
                velocity = [a - b for a, b in zip(velocity, row["cv"])]
            speed = dot(velocity, row["right"])
        magnitude = forces.motor_force(thrust, row["maxF"], speed, row["maxV"])
        direction = unit(row["dir"])
    elif kind == "Bellows":
        if "fdir" not in row or "since" not in row:
            return SKIP
        factor = forces.bellows_factor(row["since"])
        magnitude = factor * row["m_boostForce"] * length(row["fdir"])
        direction = unit(row["fdir"])
    elif kind == "Rocket":
        if "fdir" not in row or "since" not in row:
            return SKIP
        factor = forces.rocket_factor(
            row["since"], row["m_ignitionTime"], row["m_boostDuration"], row["m_boostEndDuration"]
        )
        magnitude = forces.limit_force(factor * row["m_boostForce"], dot(row["v"], row["fdir"]), row["maxV"])
        direction = unit(row["fdir"])
    elif kind == "FanPropeller":
        if "fdir" not in row:
            return SKIP
        direction = row["fdir"]
        if row.get("m_isRotor", 0) != 0:
            target = row.get("rotor")
            if not target:
                return SKIP
            if dot(direction, target) > 0:
                direction = [0.5 * (a + b) for a, b in zip(direction, target)]
        magnitude = forces.limit_force(row["maxF"], fan_speed(row["v"], direction), row["maxV"])
        factor = 1.0
        if row.get("m_forceDirection") == "Left":
            hit = row.get("cast")
            if hit is None:
                return SKIP
            if hit >= 0:
                speed = min(2.0, max(-2.0, dot(row["v"], [-value for value in direction])))
                factor = 1.0 + (2.0 + speed) * math.pow(1.0 - hit, 1.5)
        return [magnitude * factor * value for value in direction], None
    elif kind == "Balloon":
        if "fdir" not in row:
            return SKIP
        direction = row["fdir"]
        magnitude = forces.limit_force(row["m_force"], fan_speed(row["v"], direction), row["maxV"])
        return [magnitude * value for value in direction], None
    elif kind == "Sandbag":
        site = row.get("site")
        if site is None:
            return SKIP
        return ([0.0, 5.0, 0.0] if int(site) == 0 else [0.0, -4.0, 0.0]), None
    elif kind in ("TNT", "TNTBox"):
        if "delta" not in row or "factor" not in row or "mass" not in row or "m_explosionImpulse" not in row:
            return SKIP
        distance = length(row["delta"])
        if distance <= 1e-5:
            return [0.0, 0.0, 0.0], None
        value = forces.tnt_impulse(
            row["m_explosionImpulse"], distance, row["factor"], row["mass"], tiny_mass=True
        )
        direction = unit(row["delta"])
        return [value * component for component in direction], None
    elif kind in ("Umbrella", "PoweredUmbrella"):
        if "site" not in row or "wind" not in row or "up" not in row or "right" not in row:
            return SKIP
        site = int(row["site"])
        velocity = [a - b for a, b in zip(row["v"], row["wind"])]
        if site == 0:
            return forces.umbrella_drag(velocity, row["up"], 1.0, velocity, row["right"]), None
        if site == 1:
            return forces.umbrella_drag(velocity, row["right"], 0.5, row["up"], velocity), None
        if site == 2:
            if "maxF" not in row:
                return SKIP
            return [row["maxF"] * value for value in row["up"]], None
        if site == 3:
            if "maxF" not in row:
                return SKIP
            return [-0.2 * row["maxF"] * value for value in row["up"]], None
        return SKIP
    elif kind in ("Tail", "Wings"):
        if "wind" not in row or "right" not in row or "forward" not in row or "liftConstant" not in row:
            return SKIP
        velocity = [a - b for a, b in zip(row["v"], row["wind"])]
        flipped = row.get("flipped", 0) != 0
        if kind == "Tail":
            return forces.tail_lift(velocity, row["right"], row["forward"], flipped, row["liftConstant"]), None
        return forces.lift_force(
            velocity, row["right"], row["forward"], flipped, row["liftConstant"], forces.WINGS_LIFT_CURVE
        ), None
    elif kind == "WindArea":
        if "wdir" not in row or "pos" not in row or "m_windPowerFactor" not in row:
            return SKIP
        return forces.wind_force(row["wdir"], row["pos"], row["m_windPowerFactor"]), None
    elif kind == "Frame":
        if "dt" not in row or not row.get("isInWater"):
            return SKIP
        return forces.frame_buoyancy(row["dt"]), None
    else:
        return SKIP
    if direction is None:
        return SKIP
    return [magnitude * value for value in direction], thrust


def check(rows, force_scale=1.0, exponent=0.4):
    problems = []
    used = 0
    for index, row in enumerate(rows):
        result = expected(row, exponent)
        if result is SKIP:
            continue
        predicted, thrust = result
        used += 1
        wanted = [value * force_scale for value in predicted]
        rel = LIFT_REL if row["class"] in ("Tail", "Wings") else REL
        absolute = LIFT_ABS if row["class"] in ("Tail", "Wings") else 1e-4
        if not all(math.isclose(a, b, rel_tol=rel, abs_tol=absolute) for a, b in zip(row["fv"], wanted)):
            problems.append(
                f"line {index} {row['part']} {row['class']}: force "
                f"({row['fv'][0]:.6g},{row['fv'][1]:.6g},{row['fv'][2]:.6g}) != "
                f"({wanted[0]:.6g},{wanted[1]:.6g},{wanted[2]:.6g})"
            )
        if thrust is not None and not math.isclose(row["thrust"], thrust, rel_tol=RAMP_REL, abs_tol=1e-6):
            problems.append(f"line {index} {row['part']}: thrust {row['thrust']:.6g} != {thrust:.6g}")
    return problems, used


def ramp_gaps(rows, step=0.02):
    problems = []
    for previous, current in zip(rows, rows[1:]):
        if previous["part"] != current["part"] or "timer" not in previous or "timer" not in current:
            continue
        delta = current["t"] - previous["t"]
        if delta <= 0 or delta > step * 1.5:
            continue
        wanted = min(1.0, previous["timer"] + delta)
        if not math.isclose(current["timer"], wanted, rel_tol=1e-3, abs_tol=1e-4):
            problems.append(f"{current['part']} t={current['t']:.3f}: timer {current['timer']:.6g} != {wanted:.6g}")
    return problems


def synth(kind, **fields):
    """Build a FORCE row whose force vector satisfies the law, for the self-test."""
    row = {"part": "1", "class": kind, "t": 1.0, **fields}
    predicted, thrust = expected(row)
    row["fv"] = predicted
    if thrust is not None:
        row["thrust"] = thrust
    return row


SELFTEST_ROWS = [
    {
        "part": "1", "class": "MotorWheel", "t": 4.88,
        "fv": [43.4874878, 0.0, 0.0],
        "v": [2.42244959, -0.004224759, 0.0], "right": [0.9989675, 0.0454298966, 0.0],
        "dir": [1.0, 0.0, 0.0], "thrust": 0.679068267, "maxF": 68.19972, "maxV": 20.4599171,
        "timer": 0.380000025,
    },
    {
        "part": "1", "class": "MotorWheel", "t": 4.9,
        "fv": [44.2253456, 0.0, 0.0],
        "v": [2.55875421, -0.005832471, 0.0], "right": [0.9977076, 0.06767254, 0.0],
        "dir": [1.0, 0.0, 0.0], "thrust": 0.693144858, "maxF": 68.19972, "maxV": 20.4599171,
        "timer": 0.400000036,
    },
    synth("Bellows", since=0.25, m_boostForce=30.0, fdir=[0.0, 1.0, 0.0], v=[0.0, 0.0, 0.0]),
    synth("Rocket", since=3.4, m_boostForce=50.0, m_ignitionTime=1.0, m_boostDuration=3.0,
          m_boostEndDuration=1.0, maxV=18.0, fdir=[1.0, 0.0, 0.0], v=[2.0, 0.0, 0.0]),
    synth("FanPropeller", maxF=41.62158, maxV=17.99852, fdir=[1.0, 0.0, 0.0], v=[3.0, 0.0, 0.0]),
    synth("FanPropeller", m_isRotor=1, m_forceDirection="Up", maxF=120.0, maxV=7.36,
          fdir=[0.8, -0.6, 0.0], rotor=[0.8, 1.0, 0.0], v=[0.0, 0.0, 0.0]),
    synth("FanPropeller", m_forceDirection="Left", maxF=7.0, maxV=3.0,
          fdir=[1.0, 0.0, 0.0], rotor=[1.0, 0.0, 0.0], v=[0.5, -1.0, 0.0], cast=0.25),
    synth("FanPropeller", m_forceDirection="Left", maxF=7.0, maxV=3.0,
          fdir=[1.0, 0.0, 0.0], rotor=[1.0, 0.0, 0.0], v=[0.5, -1.0, 0.0], cast=-1.0),
    synth("Balloon", m_force=11.5, maxV=10.0, fdir=[0.0, 1.0, 0.0], v=[0.0, 2.0, 0.0]),
    synth("Balloon", m_force=11.5, maxV=10.0, fdir=[0.0, 1.0, 0.0], v=[0.0, 12.0, 0.0]),
    synth("Sandbag", site=0),
    synth("Sandbag", site=1),
    synth("TNT", delta=[0.0, 2.0, 0.0], mass=1.0, factor=1.0, m_explosionImpulse=25.0),
    synth("TNT", delta=[1.5, 0.0, 0.0], mass=0.2, factor=0.5, m_explosionImpulse=25.0),
    synth("TNT", delta=[0.0, 0.0, 3.0], mass=0.1, factor=0.25, m_explosionImpulse=25.0),
    synth("TNT", delta=[0.0, 4.0, 0.0], mass=0.05, factor=1.0, m_explosionImpulse=25.0),
    synth("TNT", delta=[0.0, 0.0, 0.0], mass=1.0, factor=1.0, m_explosionImpulse=25.0),
    synth("TNT", delta=[3.8e-6, 3.3e-6, 0.0], mass=1.0, factor=1.0, m_explosionImpulse=25.0),
    synth("TNTBox", delta=[0.0, 2.0, 0.0], mass=1.0, factor=1.0, m_explosionImpulse=25.0),
    synth("Umbrella", site=0, v=[2.0, -0.5, 0.0], wind=[0.0, 0.0, 0.0], up=[0.0, 1.0, 0.0],
          right=[1.0, 0.0, 0.0], m_open=1, m_enabled=0),
    synth("Umbrella", site=1, v=[2.0, -0.5, 0.0], wind=[0.0, 0.0, 0.0], up=[0.0, 1.0, 0.0],
          right=[1.0, 0.0, 0.0], m_open=1, m_enabled=0),
    synth("Umbrella", site=2, v=[0.0, 0.0, 0.0], wind=[0.0, 0.0, 0.0], up=[0.0, 1.0, 0.0],
          right=[1.0, 0.0, 0.0], maxF=20.0, m_open=1, m_enabled=1),
    synth("Umbrella", site=3, v=[0.0, 0.0, 0.0], wind=[0.0, 0.0, 0.0], up=[0.0, 1.0, 0.0],
          right=[1.0, 0.0, 0.0], maxF=20.0, m_open=0, m_enabled=1),
    synth("Tail", v=[0.5, -3.0, 0.0], wind=[0.0, 0.0, 0.0], right=[1.0, 0.0, 0.0],
          forward=[0.0, 0.0, 1.0], flipped=0, liftConstant=0.2),
    synth("Wings", v=[4.0, 1.5, 0.0], wind=[0.0, 0.0, 0.0], right=[1.0, 0.0, 0.0],
          forward=[0.0, 0.0, 1.0], flipped=0, liftConstant=0.8),
    synth("WindArea", wdir=[1.0, 2.0, 0.0], pos=[0.0, 0.0, 0.0], m_windPowerFactor=2.0),
    synth("Frame", dt=0.02, isInWater=1),
]


def selftest():
    failures = 0

    def expect(label, problems, want):
        nonlocal failures
        ok = bool(problems) == bool(want)
        print(f"SELFTEST {label}: {'ok' if ok else 'MISMATCH'} ({len(problems)} problem(s))")
        failures += 0 if ok else 1

    problems, used = check(SELFTEST_ROWS)
    print(f"SELFTEST coverage: {used} of {len(SELFTEST_ROWS)} rows checked")
    expect("logged lines", problems, False)
    expect("ramp gaps", ramp_gaps(SELFTEST_ROWS), False)
    expect("force scale mutant", check(SELFTEST_ROWS, force_scale=1.05)[0], True)
    expect(
        "ramp exponent mutant",
        check([dict(row, thrust=row["thrust"] * 1.05) for row in SELFTEST_ROWS if "thrust" in row])[0],
        True,
    )
    expect("timer mutant", ramp_gaps([SELFTEST_ROWS[0], dict(SELFTEST_ROWS[1], timer=0.6)]), True)
    expect("moved force", check([dict(row, fv=[value * 1.05 for value in row["fv"]]) for row in SELFTEST_ROWS])[0], True)
    boosted = next(row for row in SELFTEST_ROWS if row["class"] == "FanPropeller" and row.get("cast", -1) >= 0)
    expect("left boost mutant", check([dict(boosted, cast=0.5)])[0], True)
    rotor = next(row for row in SELFTEST_ROWS if row.get("m_isRotor", 0) != 0)
    expect("rotor target mutant", check([dict(rotor, rotor=[0.6, 1.0, 0.0])])[0], True)
    tnt = next(row for row in SELFTEST_ROWS if row["class"] == "TNT" and row.get("mass") == 0.1)
    expect("tnt balloon mass mutant", check([dict(tnt, mass=0.5)])[0], True)
    expect("tnt delta mutant", check([dict(tnt, delta=[0.0, 0.0, 2.0])])[0], True)
    tiny = next(row for row in SELFTEST_ROWS if row["class"] == "TNT" and row.get("mass") == 0.05)
    expect("tnt tiny branch mutant", check([dict(tiny, mass=0.2)])[0], True)
    coincident = next(row for row in SELFTEST_ROWS if row["class"] == "TNT" and row.get("delta") == [3.8e-6, 3.3e-6, 0.0])
    expect("tnt normalize epsilon mutant", check([dict(coincident, delta=[3.0e-5, 0.0, 0.0])])[0], True)
    tntbox = next(row for row in SELFTEST_ROWS if row["class"] == "TNTBox")
    expect("tntbox mass mutant", check([dict(tntbox, mass=0.2)])[0], True)
    umbrella = next(row for row in SELFTEST_ROWS if row["class"] == "Umbrella" and row.get("site") == 2)
    expect("umbrella maxF mutant", check([dict(umbrella, maxF=25.0)])[0], True)
    drag = next(row for row in SELFTEST_ROWS if row["class"] == "Umbrella" and row.get("site") == 0)
    expect("umbrella drag velocity mutant", check([dict(drag, v=[2.0, -1.0, 0.0])])[0], True)
    wings = next(row for row in SELFTEST_ROWS if row["class"] == "Wings")
    expect("wings lift constant mutant", check([dict(wings, liftConstant=0.9)])[0], True)
    tail = next(row for row in SELFTEST_ROWS if row["class"] == "Tail")
    expect("tail flip mutant", check([dict(tail, flipped=1)])[0], True)
    wind = next(row for row in SELFTEST_ROWS if row["class"] == "WindArea")
    expect("wind power mutant", check([dict(wind, m_windPowerFactor=1.0)])[0], True)
    frame = next(row for row in SELFTEST_ROWS if row["class"] == "Frame")
    expect("frame dt mutant", check([dict(frame, dt=0.01)])[0], True)
    print("SELFTEST OK" if not failures else "SELFTEST FAIL")
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("logs", nargs="*")
    parser.add_argument("--mutant", choices=("ramp", "force"), help="run a deliberately wrong law (must be DETECTED)")
    parser.add_argument("--require-class", default="", help="comma list of classes that must have checkable rows")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if not args.logs:
        parser.error("log or --selftest is required")
    rows = parse(args.logs)
    if len(rows) < 2:
        print(f"FAIL no FORCE lines ({len(rows)})")
        return 1
    scale = 1.05 if args.mutant == "force" else 1.0
    exponent = 0.45 if args.mutant == "ramp" else 0.4
    problems, used = check(rows, scale, exponent)
    problems += ramp_gaps(rows)
    classes = sorted({row["class"] for row in rows if expected(row, exponent) is not SKIP})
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
    if used == 0:
        print(f"FAIL no checkable FORCE lines ({len(rows)} rows)")
        return 1
    required = [item.strip() for item in args.require_class.split(",") if item.strip()]
    missing = [name for name in required if name not in classes]
    if missing:
        print(f"FAIL missing checkable FORCE rows for {','.join(missing)}")
        return 1
    rotor = sum(
        1 for row in rows
        if row["class"] == "FanPropeller" and row.get("m_isRotor", 0) != 0
        and dot(row.get("fdir", [0.0, 0.0, 0.0]), row.get("rotor", [0.0, 0.0, 0.0])) > 0
    )
    hits = sum(
        1 for row in rows
        if row["class"] == "FanPropeller" and row.get("m_forceDirection") == "Left"
        and row.get("cast", -1) >= 0
    )
    tnt = sum(1 for row in rows if row["class"] == "TNT" and expected(row, exponent) is not SKIP)
    print(f"PASS lines={used}/{len(rows)} classes={','.join(classes)} rotor={rotor} left_hits={hits} tnt={tnt}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())