#!/usr/bin/env python3
"""Check the extracted propulsion formulas against a real run's probe log.

PigProbe logs the runtime power state (`COMPONENT c<i> enginePower/powerConsumption`,
`POWER p<i> <Class> ... m_enginePower m_powerConsumption m_maximumSpeed m_maximumForce cc`).
This tool reads the first block of that log and asserts:

  1. a component's enginePower/powerConsumption equal the sum over its parts;
  2. every part with m_maximumSpeed has m_maximumSpeed == 15 * powerFactor;
  3. every part with m_maximumForce has m_maximumForce == m_force * powerFactor;

where powerFactor is `tools/il/forces.py`'s `power_factor(enginePower, powerConsumption)`,
i.e. the formula extracted from Contraption::GetEnginePowerFactor.

Only the first block is checked: after activation MotorWheel::FixedUpdate calls
ReinitializeEngine, which discounts the consumption of wheels that lost contact.

Run:
  python tools/game/power_check.py probe/game11/pigprobe.log
  python tools/game/power_check.py --selftest
"""

import argparse
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "il"))

import forces  # noqa: E402

REL = 1e-4


def pairs(fields):
    out = {}
    for field in fields:
        key, _, raw = field.partition("=")
        try:
            out[key] = float(raw)
        except ValueError:
            continue
    return out


def parse(text):
    """Return (components, parts, inits).

    components/parts come from the first COMPONENT/POWER block (the dump); inits are the
    `INIT` snapshots taken inside each part's InitializeEngine, where the power factor is
    computed before every component value is final.
    """
    components = {}
    parts = []
    inits = []
    block = 0
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("INIT p"):
            fields = line.split()
            item = {"index": int(fields[1][len("p"):]), "class": fields[2], "name": fields[3]}
            item.update(pairs(fields[4:]))
            inits.append(item)
        elif line.startswith("COMPONENT c"):
            fields = line.split()
            if parts:
                block += 1
            if block == 0:
                components[int(fields[1][len("c"):])] = pairs(fields[2:])
        elif line.startswith("POWER p") and block == 0:
            fields = line.split()
            part = {"index": int(fields[1][len("p"):]), "class": fields[2], "name": fields[3]}
            part.update(pairs(fields[4:]))
            parts.append(part)
    return components, parts, inits


def close(expected, actual):
    return math.isclose(expected, actual, rel_tol=REL, abs_tol=1e-6)


def expected_fields(part, factor):
    """Runtime values per InitializeEngine: MotorWheel/FanPropeller use the power factor,
    the umbrella family uses a fixed 0.25 or an extra pow(0.75) when powered."""
    kind = part["class"]
    out = {}
    if kind == "MotorWheel":
        out["m_maximumSpeed"] = 15.0 * factor
        out["m_maximumForce"] = part.get("m_force", 0.0) * factor
    elif kind in ("FanPropeller", "JetEngine"):
        refined = math.pow(factor, 0.75) if factor > 1 else factor
        if refined > 0:
            out["m_maximumSpeed"] = refined * part.get("m_defaultSpeed", 0.0)
        out["m_maximumForce"] = part.get("m_force", 0.0) * refined
    elif kind == "PoweredUmbrella":
        num = math.pow(factor, 0.75) if factor > 1 else factor
        out["m_maximumForce"] = part.get("m_force", 0.0) * num
    elif kind == "Umbrella":
        out["m_maximumForce"] = part.get("m_force", 0.0) * 0.25
    return out


def check(components, parts, inits):
    problems = []
    for index, values in components.items():
        mine = [part for part in parts if part.get("cc") == index]
        engine_power = sum(part.get("m_enginePower", 0.0) for part in mine)
        consumption = sum(part.get("m_powerConsumption", 0.0) for part in mine)
        if not close(engine_power, values.get("enginePower", 0.0)):
            problems.append(f"c{index}: enginePower {values.get('enginePower')} != sum {engine_power}")
        if not close(consumption, values.get("powerConsumption", 0.0)):
            problems.append(f"c{index}: powerConsumption {values.get('powerConsumption')} != sum {consumption}")
    for part in parts:
        index = part.get("cc")
        if index is None or index not in components:
            continue
        values = components[index]
        first = None
        if part.get("id") is not None:
            matching = [item for item in inits if item.get("id") == part["id"]]
            first = matching[0] if matching else None
        if first is not None and "enginePower" in first:
            if not close(first.get("enginePower", 0.0), values.get("enginePower", 0.0)) or not close(
                first.get("powerConsumption", 0.0), values.get("powerConsumption", 0.0)
            ):
                problems.append(
                    f"p{part['index']} {part['class']}: first INIT "
                    f"{first.get('enginePower')}/{first.get('powerConsumption')} != dump "
                    f"{values.get('enginePower')}/{values.get('powerConsumption')}"
                )
                continue
        engine_power = values.get("enginePower", 0.0)
        consumption = values.get("powerConsumption", 0.0)
        factor = forces.power_factor(engine_power, consumption)
        label = f"p{part['index']} {part['class']}"
        for field, expected in expected_fields(part, factor).items():
            actual = part.get(field)
            if actual is None:
                continue
            if actual == 0 and expected == 0:
                continue
            if not close(expected, actual):
                problems.append(f"{label}: {field} {actual} != {expected}")
    return problems


SELFTEST_GOOD = """\
INIT p3 MotorWheel Part_MotorWheel_01_SET(Clone) id=1 m_force=50 m_powerConsumption=100 cc=0 enginePower=120 powerConsumption=300
INIT p4 PoweredUmbrella Part_PoweredUmbrella_01_SET(Clone) m_force=80 m_powerConsumption=100 cc=0 enginePower=120 powerConsumption=300
INIT p5 Umbrella Part_Umbrella_01_SET(Clone) m_force=80 cc=0 enginePower=120 powerConsumption=300
COMPONENT c0 enginePower=120 powerConsumption=300
POWER p0 Engine Part_Engine_01_SET(Clone) m=0.25 m_powerConsumption=0 m_enginePower=50 cc=0
POWER p1 Engine Part_Engine_01_SET(Clone) m=0.25 m_powerConsumption=0 m_enginePower=50 cc=0
POWER p2 Pig Part_Pig_01_SET(Clone) m=1 m_powerConsumption=0 m_enginePower=20 cc=0
POWER p3 MotorWheel Part_MotorWheel_01_SET(Clone) id=1 m=1 m_force=50 m_maximumSpeed=7.54460049 m_powerConsumption=100 m_maximumForce=25.1486683 cc=0
POWER p4 PoweredUmbrella Part_PoweredUmbrella_01_SET(Clone) m=0.2 m_force=80 m_powerConsumption=100 m_maximumForce=40.23786974985393 cc=0
POWER p5 Umbrella Part_Umbrella_01_SET(Clone) m=0.2 m_force=80 m_maximumForce=20 cc=0
POWER p6 MotorWheel Part_MotorWheel_01_SET(Clone) m=1 m_force=50 m_maximumSpeed=7.54460049 m_powerConsumption=100 m_maximumForce=25.1486683 cc=0
"""

SELFTEST_BAD_SUM = SELFTEST_GOOD.replace("enginePower=120", "enginePower=100")

SELFTEST_BAD_FORCE = SELFTEST_GOOD.replace("m_maximumForce=25.1486683", "m_maximumForce=50")

SELFTEST_BAD_INIT = SELFTEST_GOOD.replace(
    "m_force=50 m_powerConsumption=100 cc=0 enginePower=120", "m_force=50 m_powerConsumption=100 cc=0 enginePower=100"
)


def selftest():
    cases = [
        ("good", SELFTEST_GOOD, 0),
        ("bad sum", SELFTEST_BAD_SUM, 1),
        ("bad force", SELFTEST_BAD_FORCE, 1),
        ("bad init", SELFTEST_BAD_INIT, 1),
    ]
    failures = 0
    for name, text, expected in cases:
        problems = check(*parse(text))
        got = 1 if problems else 0
        status = "ok" if got == expected else "MISMATCH"
        print(f"SELFTEST {name}: {status} ({len(problems)} problem(s))")
        failures += status != "ok"
    print("SELFTEST OK" if not failures else "SELFTEST FAIL")
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("log", nargs="?", help="pigprobe.log from a driven dataset/level run")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if not args.log:
        parser.error("log or --selftest is required")
    components, parts, inits = parse(Path(args.log).read_text(encoding="utf-8", errors="replace"))
    if not components:
        print("no COMPONENT lines found")
        return 1
    problems = check(components, parts, inits)
    if problems:
        print(f"FAIL ({len(problems)} problem(s))")
        for problem in problems:
            print(f"  {problem}")
        return 1
    print(f"PASS components={len(components)} parts={len(parts)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())