#!/usr/bin/env python3
"""Diff IL method bodies between two builds of Assembly-CSharp.

Compares instruction streams of methods under the given type prefixes, so a
version delta is a list of methods instead of a full re-measurement.

Run:
  python tools/il/method_diff.py --base oracle/bp-1.0.0-pc --head oracle/bp-1.1.0-pc
  python tools/il/method_diff.py --base ... --head ... --types Contraption,Rope --json

The compared bytecode is Rovio's, not MIT. See NOTICE.md.
"""

import argparse
import json
import sys
from pathlib import Path

import ilcode

REPO = Path(__file__).resolve().parents[2]
DEFAULT_TYPES = "BasePart,Contraption,Balloon,Sandbag,Pig,FanPropeller,MotorWheel,Rocket,Bellows,TNT,Spring,Rope"


def dll_of(oracle):
    return REPO / "oracle" / oracle / "BadPiggies_Data" / "Managed" / "Assembly-CSharp.dll"


def selected(methods, prefixes):
    out = {}
    for name, insns in methods.items():
        for prefix in prefixes:
            if name.startswith(prefix + "::") or name.startswith(prefix + "/"):
                out[name] = insns
                break
    return out


def first_divergence(left, right):
    for index, (a, b) in enumerate(zip(left, right)):
        if a != b:
            return index, a, b
    if len(left) != len(right):
        return min(len(left), len(right)), None, None
    return None


def diff(base, head, prefixes):
    base_methods = selected(base.methods, prefixes)
    head_methods = selected(head.methods, prefixes)
    changed = []
    for name in sorted(set(base_methods) & set(head_methods)):
        left, right = base_methods[name], head_methods[name]
        divergence = first_divergence(left, right)
        if divergence is None:
            continue
        index, a, b = divergence
        changed.append(
            {
                "method": name,
                "base_len": len(left),
                "head_len": len(right),
                "at": index,
                "base": f"{a[0]} {a[1]}".strip() if a else "<end>",
                "head": f"{b[0]} {b[1]}".strip() if b else "<end>",
            }
        )
    return {
        "base": base.name,
        "head": head.name,
        "types": prefixes,
        "changed": changed,
        "added": sorted(set(head_methods) - set(base_methods)),
        "removed": sorted(set(base_methods) - set(head_methods)),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True, help="oracle id or path to Assembly-CSharp.dll")
    parser.add_argument("--head", required=True)
    parser.add_argument("--types", default=DEFAULT_TYPES)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--limit", type=int, default=0, help="print at most N changed methods")
    args = parser.parse_args()

    def load(spec):
        path = Path(spec)
        if not path.exists():
            path = dll_of(spec)
        return ilcode.Assembly.load(path)

    prefixes = [item.strip() for item in args.types.split(",") if item.strip()]
    result = diff(load(args.base), load(args.head), prefixes)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    print(f"{result['base']} -> {result['head']}: {len(result['changed'])} changed, "
          f"{len(result['added'])} added, {len(result['removed'])} removed")
    shown = result["changed"] if not args.limit else result["changed"][: args.limit]
    for entry in shown:
        print(f"  {entry['method']} ({entry['base_len']}->{entry['head_len']}) at {entry['at']}: "
              f"{entry['base']} | {entry['head']}")
    if args.limit and len(result["changed"]) > args.limit:
        print(f"  ... {len(result['changed']) - args.limit} more")
    if result["added"]:
        print("  added:", ", ".join(result["added"][:12]))
    if result["removed"]:
        print("  removed:", ", ".join(result["removed"][:12]))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())