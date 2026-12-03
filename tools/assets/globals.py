#!/usr/bin/env python3
"""Read Unity 3.5 global physics/time settings from mainData (read-only).

Run:
  uv run --no-project --with UnityPy python tools/assets/globals.py --check
  uv run --no-project --with UnityPy python tools/assets/globals.py --selftest
"""

import argparse
import copy
import json
import os
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEFAULT_MAIN = str(REPO / "oracle" / "bp-1.0.0-pc" / "BadPiggies_Data" / "mainData")
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "bp-1.0-globals.json"


def load_trees(path):
    import UnityPy

    env = UnityPy.load(str(path))
    wanted = {"TimeManager", "PhysicsManager", "PlayerSettings", "BuildSettings"}
    trees = {}
    for obj in env.objects:
        name = obj.type.name
        if name in wanted:
            trees[name] = obj.read_typetree()
    missing = wanted - set(trees)
    if missing:
        raise SystemExit(f"missing global managers: {sorted(missing)}")
    return trees


def engine_version(path):
    head = Path(path).read_bytes()[:64]
    match = re.search(rb"(\d+\.\d+\.\d+[a-z]\d+)", head)
    return match.group(1).decode("ascii") if match else "unknown"


def dump(path):
    trees = load_trees(path)
    tm = trees["TimeManager"]
    ph = trees["PhysicsManager"]
    ps = trees["PlayerSettings"]
    levels = trees["BuildSettings"].get("levels", [])
    return {
        "engine": engine_version(path),
        "company": ps.get("companyName", ""),
        "product": ps.get("productName", ""),
        "time": {
            "fixed": tm.get("Fixed Timestep"),
            "max": tm.get("Maximum Allowed Timestep"),
            "scale": tm.get("m_TimeScale"),
        },
        "physics": {
            "gravityY": (ph.get("m_Gravity") or {}).get("y"),
            "bounceThreshold": ph.get("m_BounceThreshold"),
            "sleepVelocity": ph.get("m_SleepVelocity"),
            "sleepAngularVelocity": ph.get("m_SleepAngularVelocity"),
            "maxAngularVelocity": ph.get("m_MaxAngularVelocity"),
            "minPenetrationForPenalty": ph.get("m_MinPenetrationForPenalty"),
            "solverIterationCount": ph.get("m_SolverIterationCount"),
        },
        "scenes": {
            "total": len(levels),
            "levels": sum("Scenes/Levels/" in s for s in levels),
            "episode_1": sum("Scenes/Levels/Episode_1/" in s for s in levels),
            "episode_2": sum("Scenes/Levels/Episode_2/" in s for s in levels),
            "episode_1_2_cave": sum("Scenes/Levels/Episode_1_2_Cave/" in s for s in levels),
            "test": sum("Scenes/Levels/" in s and "test" in s.lower() for s in levels),
            "sandbox": sum("Scenes/Levels/" in s and "Sandbox" in s for s in levels),
            "named_level": sum("Scenes/Levels/" in s and "/Level_" in s for s in levels),
        },
    }


def flatten(value, prefix=""):
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            out.update(flatten(item, f"{prefix}.{key}" if prefix else key))
        return out
    return {prefix: value}


def compare(actual, expected):
    flat_actual = flatten(actual)
    flat_expected = flatten(expected)
    diffs = []
    for key in sorted(set(flat_actual) | set(flat_expected)):
        if flat_actual.get(key) != flat_expected.get(key):
            diffs.append((key, flat_actual.get(key), flat_expected.get(key)))
    return diffs


def print_diffs(diffs):
    for key, actual, expected in diffs:
        print(f"DIFF {key}: actual={actual!r} expected={expected!r}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--main-data", default=os.environ.get("BP_MAIN_DATA", DEFAULT_MAIN))
    parser.add_argument("--oracle", help="oracle id under oracle/ (e.g. bp-1.3.0-pc)")
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--write-fixture", action="store_true")
    args = parser.parse_args()

    main_data = (
        str(REPO / "oracle" / args.oracle / "BadPiggies_Data" / "mainData")
        if args.oracle
        else args.main_data
    )
    actual = dump(main_data)

    if args.json:
        print(json.dumps(actual, indent=2, ensure_ascii=False))

    if args.write_fixture:
        args.fixture.parent.mkdir(parents=True, exist_ok=True)
        tmp = args.fixture.with_suffix(args.fixture.suffix + ".tmp")
        tmp.write_text(
            json.dumps(actual, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        tmp.replace(args.fixture)
        print(f"WROTE {args.fixture}")

    if args.check or args.selftest:
        expected = json.loads(args.fixture.read_text(encoding="utf-8"))
        diffs = compare(actual, expected)
        if diffs:
            print_diffs(diffs)
            print(f"FAIL {len(diffs)} difference(s)")
            return 1
        print("PASS globals")

    if args.selftest:
        again = dump(args.main_data)
        if flatten(again) != flatten(actual):
            print("SELFTEST FAIL: two reads differ")
            return 1
        if not re.fullmatch(r"\d+\.\d+\.\d+[a-z]\d+", actual["engine"]):
            print(f"SELFTEST FAIL: engine version {actual['engine']!r}")
            return 1
        expected = json.loads(args.fixture.read_text(encoding="utf-8"))
        mutated = copy.deepcopy(expected)
        mutated["time"]["fixed"] = (mutated["time"]["fixed"] or 0) + 0.001
        if not compare(actual, mutated):
            print("SELFTEST FAIL: negative case did not diverge")
            return 1
        print("SELFTEST OK")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())

