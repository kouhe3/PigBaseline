#!/usr/bin/env python3
"""Verify green oracle trees against tracked manifests.

Run:
  python tools/oracle/verify.py --all
  python tools/oracle/verify.py --id bp-1.3.0-pc
  python tools/oracle/verify.py --write --all
  python tools/oracle/verify.py --path bp-1.5.1-pc
  python tools/oracle/verify.py --selftest --all
"""

import argparse
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    compare,
    load_manifest,
    load_registry,
    manifest_path,
    oracle_dir,
    scan,
    write_json_atomic,
)


def selected(args, registry):
    if args.all:
        return list(registry)
    if args.id:
        if args.id not in registry:
            raise SystemExit(f"unknown oracle id: {args.id}")
        return [args.id]
    raise SystemExit("need --all or --id")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--id")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--path")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()

    registry = load_registry()
    if args.path:
        if args.path not in registry:
            raise SystemExit(f"unknown oracle id: {args.path}")
        print(oracle_dir(args.path))
        return 0
    if args.list:
        for oid, entry in sorted(registry.items()):
            present = oracle_dir(oid).exists()
            has_manifest = manifest_path(oid).exists()
            print(f"{oid}\t{entry['version']}\t{entry['engine']}\tpresent={present}\tmanifest={has_manifest}")
        return 0

    ids = selected(args, registry)
    failures = 0
    for oid in ids:
        root = oracle_dir(oid)
        if not root.exists():
            print(f"MISSING {oid}: {root}")
            failures += 1
            continue
        actual = scan(root, registry[oid].get("skip", []))
        if args.write:
            write_json_atomic(manifest_path(oid), actual)
            print(f"WROTE {oid} ({len(actual)} files) -> {manifest_path(oid)}")
            continue
        expected = load_manifest(oid)
        if expected is None:
            print(f"MISSING manifest {oid}: {manifest_path(oid)}")
            failures += 1
            continue
        diffs = compare(actual, expected)
        if diffs:
            print(f"FAIL {oid}: {len(diffs)} drifted file(s)")
            for key in diffs[:20]:
                print(f"  {key}")
            failures += 1
        else:
            print(f"PASS {oid} ({len(actual)} files)")

        if args.selftest:
            again = scan(root, registry[oid].get("skip", []))
            if again != actual:
                print(f"SELFTEST FAIL {oid}: two scans differ")
                failures += 1
                continue
            mutated = copy.deepcopy(expected)
            key = next(iter(mutated))
            mutated[key]["size"] = mutated[key]["size"] + 1
            if not compare(actual, mutated):
                print(f"SELFTEST FAIL {oid}: negative case did not diverge")
                failures += 1

    if args.selftest and not failures:
        print("SELFTEST OK")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())

