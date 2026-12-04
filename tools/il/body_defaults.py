#!/usr/bin/env python3
"""Extract rigidbody defaults from the original Assembly-CSharp.dll.

Run:
  python tools/il/body_defaults.py --check
  python tools/il/body_defaults.py --selftest

The patterns and type list match decompiled Rovio code: that part is Rovio's,
not MIT. See NOTICE.md.
"""

import argparse
import copy
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEFAULT_DLL = str(REPO / "oracle" / "bp-1.0.0-pc" / "BadPiggies_Data" / "Managed" / "Assembly-CSharp.dll")
FIXTURE = REPO / "tools" / "fixtures" / "bp-1.0-body-defaults.json"
CACHE = REPO / "probe" / "out" / "il"
ILSPY = os.environ.get("ILSPY", "ilspycmd")
TYPES = [
    "BasePart",
    "Balloon",
    "KingPig",
    "Pig",
    "Sandbag",
    "Tail",
    "Wings",
    "FanPropeller",
]

DRAG = re.compile(r"\.drag\s*=\s*([0-9]+(?:\.[0-9]+)?)f")
ANGULAR_DRAG = re.compile(r"\.angularDrag\s*=\s*([0-9]+(?:\.[0-9]+)?)f")
CONSTRAINTS = re.compile(r"\(RigidbodyConstraints\)(-?\d+)")


def dll_hash(dll):
    digest = hashlib.sha256()
    with Path(dll).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ilspy_version():
    try:
        out = subprocess.run(
            [ILSPY, "--version"], capture_output=True, text=True, encoding="utf-8"
        )
        return out.stdout.strip().splitlines()[0]
    except OSError as exc:
        raise SystemExit(f"ilspycmd not runnable: {exc}")


def ensure_sources(dll, force=False):
    stamp = {
        "dll_sha256": dll_hash(dll),
        "ilspy": ilspy_version(),
        "types": TYPES,
    }
    stamp_path = CACHE / ".stamp.json"
    if not force and stamp_path.exists() and (CACHE / "BasePart.cs").exists():
        if json.loads(stamp_path.read_text(encoding="utf-8")) == stamp:
            return CACHE
    CACHE.mkdir(parents=True, exist_ok=True)
    for old in CACHE.glob("*.cs"):
        old.unlink()
    result = subprocess.run(
        [ILSPY, dll, "-o", str(CACHE), "-p", "--disable-updatecheck"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        raise SystemExit(f"ilspycmd failed rc={result.returncode}\n{result.stderr[-2000:]}")
    stamp_path.write_text(
        json.dumps(stamp, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return CACHE


def numbers(pattern, text):
    return sorted({float(value) for value in pattern.findall(text)})


def parse(src):
    out = {}
    for name in TYPES:
        path = src / f"{name}.cs"
        if not path.exists():
            out[name] = {"missing": True}
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        out[name] = {
            "drag": numbers(DRAG, text),
            "angularDrag": numbers(ANGULAR_DRAG, text),
            "constraints": [int(value) for value in sorted({int(v) for v in CONSTRAINTS.findall(text)})],
        }
    return out


def compare(actual, expected):
    diffs = []
    for key in sorted(set(actual) | set(expected)):
        if actual.get(key) != expected.get(key):
            diffs.append((key, actual.get(key), expected.get(key)))
    return diffs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--assembly", default=os.environ.get("BP_ASSEMBLY", DEFAULT_DLL))
    parser.add_argument("--oracle", help="oracle id under oracle/ (e.g. bp-1.3.0-pc)")
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--write-fixture", action="store_true")
    args = parser.parse_args()

    assembly = (
        str(REPO / "oracle" / args.oracle / "BadPiggies_Data" / "Managed" / "Assembly-CSharp.dll")
        if args.oracle
        else args.assembly
    )
    src = ensure_sources(assembly, force=args.force)
    actual = parse(src)

    if args.json:
        print(json.dumps(actual, indent=2, ensure_ascii=False, sort_keys=True))

    if args.write_fixture:
        args.fixture.parent.mkdir(parents=True, exist_ok=True)
        tmp = args.fixture.with_suffix(args.fixture.suffix + ".tmp")
        tmp.write_text(
            json.dumps(actual, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        tmp.replace(args.fixture)
        print(f"WROTE {args.fixture}")

    if args.check or args.selftest:
        expected = json.loads(args.fixture.read_text(encoding="utf-8"))
        diffs = compare(actual, expected)
        if diffs:
            for key, got, want in diffs:
                print(f"DIFF {key}: actual={got!r} expected={want!r}")
            print(f"FAIL {len(diffs)} difference(s)")
            return 1
        print("PASS body defaults")

    if args.selftest:
        again = parse(src)
        if again != actual:
            print("SELFTEST FAIL: two parses differ")
            return 1
        expected = json.loads(args.fixture.read_text(encoding="utf-8"))
        mutated = copy.deepcopy(expected)
        mutated["BasePart"]["drag"] = [0.3]
        if not compare(actual, mutated):
            print("SELFTEST FAIL: negative case did not diverge")
            return 1
        print("SELFTEST OK")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())

