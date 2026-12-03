#!/usr/bin/env python3
"""Hash the read-only oracle tree and verify it has not drifted.

Run:
  python tools/assets/manifest.py --write
  python tools/assets/manifest.py --check
  python tools/assets/manifest.py --selftest
"""

import argparse
import copy
import hashlib
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEFAULT_ROOT = str(REPO / "oracle" / "bp-1.0-pc")
MANIFEST = REPO / "docs" / "manifest-bp-1.0-pc.json"
SKIP = {"BadPiggies_Data/output_log.txt"}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def scan(root):
    root = Path(root)
    out = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if rel in SKIP:
            continue
        out[rel] = {"size": path.stat().st_size, "sha256": sha256(path)}
    return out


def compare(actual, expected):
    diffs = []
    for key in sorted(set(actual) | set(expected)):
        if actual.get(key) != expected.get(key):
            diffs.append(key)
    return diffs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=os.environ.get("BP_ROOT", DEFAULT_ROOT))
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()

    actual = scan(args.root)
    if not actual:
        print(f"FAIL empty tree: {args.root}")
        return 1

    if args.write:
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        tmp = args.manifest.with_suffix(args.manifest.suffix + ".tmp")
        tmp.write_text(
            json.dumps(actual, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        tmp.replace(args.manifest)
        print(f"WROTE {len(actual)} files -> {args.manifest}")

    expected = json.loads(args.manifest.read_text(encoding="utf-8"))
    diffs = compare(actual, expected)
    if args.check or args.selftest:
        if diffs:
            print(f"FAIL {len(diffs)} drifted file(s)")
            for key in diffs[:20]:
                print(f"  {key}")
            return 1
        print(f"PASS manifest ({len(actual)} files)")

    if args.selftest:
        again = scan(args.root)
        if again != actual:
            print("SELFTEST FAIL: two scans differ")
            return 1
        mutated = copy.deepcopy(expected)
        key = next(iter(mutated))
        mutated[key]["size"] = mutated[key]["size"] + 1
        if not compare(actual, mutated):
            print("SELFTEST FAIL: negative case did not diverge")
            return 1
        print("SELFTEST OK")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())

