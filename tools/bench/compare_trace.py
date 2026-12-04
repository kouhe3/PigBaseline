#!/usr/bin/env python3
"""Compare two settle/drive traces by fixed-step time.

Samples are aligned on `t` (Time.fixedTime) with a small epsilon; body states are
compared with class D tolerance (relative 2% + absolute 1e-3 by default).

Run:
  python tools/bench/compare_trace.py a.trace.json b.trace.json
  python tools/bench/compare_trace.py --selftest
"""

import argparse
import copy
import json
import math
import sys

T_EPS = 1e-4
REL = 0.02
ABS = 1e-3


def close(left, right, rel, abs_tol):
    if left is None or right is None:
        return left is None and right is None
    if not isinstance(left, (int, float)) or not isinstance(right, (int, float)):
        return left == right
    return math.isclose(left, right, rel_tol=rel, abs_tol=abs_tol)


def index_samples(samples):
    out = {}
    for sample in samples:
        out.setdefault(round(sample.get("t", 0.0), 4), sample)
    return out


def diff_bodies(left, right, rel, abs_tol):
    diffs = []
    left_bodies = {body["id"]: body for body in left.get("bodies", [])}
    right_bodies = {body["id"]: body for body in right.get("bodies", [])}
    for key in sorted(set(left_bodies) | set(right_bodies)):
        if key not in left_bodies or key not in right_bodies:
            diffs.append({"path": f"/bodies/{key}", "reason": "missing"})
            continue
        a, b = left_bodies[key], right_bodies[key]
        if a.get("alive") != b.get("alive"):
            diffs.append({"path": f"/bodies/{key}/alive", "expected": a.get("alive"), "actual": b.get("alive")})
            continue
        if not a.get("alive"):
            continue
        for field in ("pos", "rot", "vel", "ang"):
            av, bv = a.get(field), b.get(field)
            if av is None or bv is None:
                if av is not bv:
                    diffs.append({"path": f"/bodies/{key}/{field}", "reason": "missing"})
                continue
            if len(av) != len(bv):
                diffs.append({"path": f"/bodies/{key}/{field}", "reason": "length"})
                continue
            for i, (x, y) in enumerate(zip(av, bv)):
                if not close(x, y, rel, abs_tol):
                    diffs.append({"path": f"/bodies/{key}/{field}/{i}", "expected": x, "actual": y})
    return diffs


def compare(left, right, rel=REL, abs_tol=ABS):
    a = index_samples(left.get("samples", []))
    b = index_samples(right.get("samples", []))
    diffs = []
    missing = 0
    for t in sorted(set(a) | set(b)):
        if t not in a or t not in b:
            missing += 1
            continue
        diffs.extend(diff_bodies(a[t], b[t], rel, abs_tol))
    total = max(len(a), len(b))
    matched = total - missing
    coverage = matched / total if total else 0.0
    if diffs:
        verdict = "FAIL"
    elif matched == 0 or coverage < 0.98:
        verdict = "UNMEASURED"
    else:
        verdict = "PASS"
    return {
        "verdict": verdict,
        "samples_a": len(a),
        "samples_b": len(b),
        "matched": matched,
        "coverage": round(coverage, 4),
        "missing": missing,
        "diffs": diffs[:50],
        "diff_count": len(diffs),
    }


def selftest():
    doc = {
        "meta": {"unity": "3.5.6f4", "seed": 12345},
        "samples": [
            {"t": 10.0, "frame": 1, "bodies": [{"id": "p0", "alive": True, "pos": [0, 0, 0], "rot": [0, 0, 0, 1], "vel": [0, 0, 0], "ang": [0, 0, 0]}]},
            {"t": 10.02, "frame": 2, "bodies": [{"id": "p0", "alive": True, "pos": [0, -0.01, 0], "rot": [0, 0, 0, 1], "vel": [0, -0.5, 0], "ang": [0, 0, 0]}]},
        ],
    }
    if compare(doc, copy.deepcopy(doc))["verdict"] != "PASS":
        print("SELFTEST FAIL: identical traces")
        return 1
    bad = copy.deepcopy(doc)
    bad["samples"][1]["bodies"][0]["vel"][1] = -0.9
    if compare(doc, bad)["verdict"] != "FAIL":
        print("SELFTEST FAIL: velocity mutation invisible")
        return 1
    shifted = copy.deepcopy(doc)
    shifted["samples"][1]["t"] = 10.03
    if compare(doc, shifted)["verdict"] != "UNMEASURED":
        print("SELFTEST FAIL: time shift accepted")
        return 1
    print("SELFTEST OK")
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("base", nargs="?")
    parser.add_argument("head", nargs="?")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--rel", type=float, default=REL)
    parser.add_argument("--abs", dest="abs_tol", type=float, default=ABS)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if not args.base or not args.head:
        parser.error("base and head are required")
    with open(args.base, encoding="utf-8") as handle:
        left = json.load(handle)
    with open(args.head, encoding="utf-8") as handle:
        right = json.load(handle)
    result = compare(left, right, args.rel, args.abs_tol)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(result["verdict"], f"({result['diff_count']} diffs, {result['missing']} missing)")
        for item in result["diffs"][:20]:
            print(f"  {item['path']} expected={item.get('expected')} actual={item.get('actual')} {item.get('reason','')}")
    return 0 if result["verdict"] == "PASS" else (2 if result["verdict"] == "UNMEASURED" else 1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())