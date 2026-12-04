#!/usr/bin/env python3
"""Lock the 1.0 time-step claims: nothing in the assembly writes fixedDeltaTime.

F07: `Time.timeScale` is only touched by `GameTime::Pause`, switching 0/1.
Asserted on IL instructions (L2). The asserted bytecode is Rovio's, not MIT.
See NOTICE.md.

Run:
  python tools/il/time_step.py --check
  python tools/il/time_step.py --selftest
  python tools/il/time_step.py --json
  python tools/il/time_step.py --json --oracle bp-1.1.0-pc
"""

import argparse
import copy
import json
import sys
from pathlib import Path

import ilcode

REPO = Path(__file__).resolve().parents[2]
DLL = REPO / "oracle" / "bp-1.0.0-pc" / "BadPiggies_Data" / "Managed" / "Assembly-CSharp.dll"
FIXTURE = REPO / "tools" / "fixtures" / "bp-1.0-time-step.json"

FIXED = "Time::set_fixedDeltaTime("
SCALE = "Time::set_timeScale("
ALLOWED_SCALE = {0.0, 1.0}


def scan(assembly):
    fixed_calls = 0
    scale_sites = {}
    for name in sorted(assembly.methods):
        insns = assembly.method(name)
        for op, arg in insns:
            if op in ("call", "callvirt") and FIXED in arg:
                fixed_calls += 1
        calls = sum(1 for op, arg in insns if op in ("call", "callvirt") and SCALE in arg)
        if calls:
            values = [value for value, _ in ilcode.constants_before(insns, SCALE)]
            scale_sites[name] = {"calls": calls, "values": values}
    return {
        "methods_scanned": len(assembly.methods),
        "fixed_delta_time_writes": fixed_calls,
        "time_scale_writes": scale_sites,
    }


def problems(actual):
    found = []
    if actual["fixed_delta_time_writes"]:
        found.append(f"fixedDeltaTime written {actual['fixed_delta_time_writes']} time(s)")
    for name, site in actual["time_scale_writes"].items():
        if site["calls"] != len(site["values"]):
            found.append(f"{name}: {site['calls']} timeScale writes, {len(site['values'])} constants")
        extra = [value for value in site["values"] if value not in ALLOWED_SCALE]
        if extra:
            found.append(f"{name}: timeScale set to {extra}")
    return found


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
    actual = scan(ilcode.Assembly.load(str(dll)))
    found = problems(actual)

    if args.json:
        print(json.dumps(actual, ensure_ascii=False, indent=2, sort_keys=True))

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
            print("FAIL time-step fixture mismatch")
            print(json.dumps({"actual": actual, "expected": expected}, ensure_ascii=False, indent=2))
            return 1
        if found:
            print("FAIL time-step invariant:")
            for item in found:
                print(" ", item)
            return 1
        print(f"PASS time step ({actual['methods_scanned']} methods, no fixedDeltaTime write)")

    if args.selftest:
        again = scan(ilcode.Assembly.load(str(dll)))
        if again != actual:
            print("SELFTEST FAIL: two scans differ")
            return 1
        mutated = copy.deepcopy(expected)
        mutated["fixed_delta_time_writes"] = 1
        if mutated == actual:
            print("SELFTEST FAIL: fixture mutation invisible")
            return 1
        bad = copy.deepcopy(actual)
        bad["time_scale_writes"]["GameTime::Pause"]["values"] = [0.5, 1.0]
        if not problems(bad):
            print("SELFTEST FAIL: timeScale 0.5 accepted")
            return 1
        bad = copy.deepcopy(actual)
        bad["fixed_delta_time_writes"] = 2
        if not problems(bad):
            print("SELFTEST FAIL: fixedDeltaTime write accepted")
            return 1
        print("SELFTEST OK")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())