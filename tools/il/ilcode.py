#!/usr/bin/env python3
"""Slice method bodies out of ILSpy IL dumps, for L2 formula evidence.

`ilspycmd -il` ignores -t for type filtering (10.1.1), so the whole assembly is
dumped once and cached under probe/out/il/; assertions then address single
methods by `Class::Method`.

Run:
  python tools/il/ilcode.py --show Contraption::GetEnginePowerFactor
  python tools/il/ilcode.py --methods Contraption
  python tools/il/ilcode.py --selftest

The dump and the identifiers in it are Rovio's, not MIT. See NOTICE.md.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CACHE = REPO / "probe" / "out" / "il"
ILSPY = os.environ.get("ILSPY", "ilspycmd")

DEFAULT_DLL = REPO / "oracle" / "bp-1.0.0-pc" / "BadPiggies_Data" / "Managed" / "Assembly-CSharp.dll"


def oracle_data(oracle):
    """Return the BadPiggies_Data directory of an oracle id (e.g. bp-1.1.0-pc)."""
    return REPO / "oracle" / oracle / "BadPiggies_Data"


def oracle_dll(oracle):
    """Return the Assembly-CSharp.dll path of an oracle id."""
    return oracle_data(oracle) / "Managed" / "Assembly-CSharp.dll"


METHOD_START = re.compile(r"^\s*\.method\b")
METHOD_END = re.compile(r"^\t\} // end of method (?P<name>.+)$")
INSN = re.compile(r"^\s*IL_[0-9a-fA-F]{4}: (?P<op>[A-Za-z0-9_.]+)(?: (?P<arg>.*))?$")
FLOAT = ("ldc.r4", "ldc.r8")
SMALL_INT = {
    "ldc.i4.0": 0,
    "ldc.i4.1": 1,
    "ldc.i4.2": 2,
    "ldc.i4.3": 3,
    "ldc.i4.4": 4,
    "ldc.i4.5": 5,
    "ldc.i4.6": 6,
    "ldc.i4.7": 7,
    "ldc.i4.8": 8,
}


class DumpMissing(KeyError):
    pass


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ilspy_version():
    result = subprocess.run(
        [ILSPY, "--version"], capture_output=True, text=True, encoding="utf-8"
    )
    return result.stdout.strip().splitlines()[0]


def ensure_dump(dll=DEFAULT_DLL, force=False):
    """Return the cached `ilspycmd -il` dump of `dll`, regenerating on drift."""
    dll = Path(dll)
    digest = sha256(dll)
    # One dump per assembly build: --oracle switches between oracles freely.
    path = CACHE / f"{dll.stem}-{digest[:8]}.il"
    stamp_path = path.with_suffix(".il.stamp.json")
    stamp = {"dll_sha256": digest, "ilspy": ilspy_version(), "mode": "-il"}
    if not force and path.exists() and stamp_path.exists():
        if json.loads(stamp_path.read_text(encoding="utf-8")) == stamp:
            return path
    CACHE.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [ILSPY, "-il", str(dll)], capture_output=True, text=True, encoding="utf-8"
    )
    if result.returncode != 0 or not result.stdout.strip():
        raise SystemExit(f"ilspycmd -il failed rc={result.returncode}\n{result.stderr[-2000:]}")
    tmp = path.with_suffix(".il.tmp")
    tmp.write_text(result.stdout, encoding="utf-8", newline="\n")
    tmp.replace(path)
    stamp_path.write_text(json.dumps(stamp, indent=2) + "\n", encoding="utf-8", newline="\n")
    return path


def parse_methods(text):
    """Map `Class::Method` (nested types as `Outer/Inner::Method`) to instructions."""
    out = {}
    current = None
    for line in text.splitlines():
        if current is None:
            if METHOD_START.match(line):
                current = []
            continue
        end = METHOD_END.match(line)
        if end:
            out[end.group("name")] = current
            current = None
            continue
        insn = INSN.match(line)
        if insn:
            current.append((insn.group("op"), (insn.group("arg") or "").strip()))
    return out


class Assembly:
    def __init__(self, methods, name):
        self.methods = methods
        self.name = name

    @classmethod
    def load(cls, dll=DEFAULT_DLL, force=False):
        path = ensure_dump(dll, force=force)
        return cls(parse_methods(path.read_text(encoding="utf-8")), Path(dll).stem)

    def method(self, name):
        try:
            return self.methods[name]
        except KeyError:
            near = [key for key in self.methods if name.split("::")[-1] in key]
            hint = f"; candidates: {near[:6]}" if near else ""
            raise DumpMissing(f"{self.name}: no method {name}{hint}") from None

    def methods_of(self, type_name):
        prefix = f"{type_name}::"
        return sorted(key for key in self.methods if key.startswith(prefix))


def constant_of(op, arg):
    """Numeric value of a constant-load instruction, else None."""
    if op in FLOAT:
        return float(arg)
    if op == "ldc.i4.s":
        return int(arg)
    if op == "ldc.i4":
        return int(arg)
    if op in SMALL_INT:
        return SMALL_INT[op]
    return None


def constants_before(insns, setter):
    """[(value, index)] for `ldc` immediately preceding a call containing `setter`."""
    out = []
    for index, (op, arg) in enumerate(insns):
        if op not in ("call", "callvirt") or setter not in arg:
            continue
        if index == 0:
            continue
        prev_op, prev_arg = insns[index - 1]
        value = constant_of(prev_op, prev_arg)
        if value is not None:
            out.append((value, index))
    return out


def arg_matches(want, arg):
    """Numeric operands compare exactly (`0.5` must not match `0.585`); text as substring."""
    if want is None:
        return True
    if want[:1].isdigit() or want.startswith("-"):
        return arg == want
    return want in arg


def first_missing(insns, sequence):
    """Index of the first `(op, operand-substring)` never reached in order, else None."""
    cursor = 0
    for want_op, want_arg in sequence:
        for index in range(cursor, len(insns)):
            op, arg = insns[index]
            if op != want_op:
                continue
            if not arg_matches(want_arg, arg):
                continue
            cursor = index + 1
            break
        else:
            return (want_op, want_arg)
    return None


def require(insns, name, sequence):
    """Return a human-readable failure for the first unmatched token, else None."""
    gap = first_missing(insns, sequence)
    if gap is None:
        return None
    op, arg = gap
    return f"{name}: missing {op} {arg or ''}".rstrip()


def format_insn(index, insn):
    op, arg = insn
    return f"{index:04d}  {op}{' ' + arg if arg else ''}"


def selftest():
    text = """
.class public auto ansi beforefieldinit Demo
{
	.method public hidebysig 
		instance float32 Calc (
			float32 x
		) cil managed 
	{
		// Method begins at RVA 0x100
		IL_0000: ldarg.0
		IL_0001: ldc.r4 0.5
		IL_0006: mul
		IL_000b: call float32 [UnityEngine]UnityEngine.Mathf::Pow(float32, float32)
		IL_0010: ldc.r4 0.585
		IL_0015: ret
	} // end of method Demo::Calc

	.method public hidebysig 
		instance void SetDefaults () cil managed 
	{
		IL_0000: ldarg.0
		IL_0001: ldc.r4 0.2
		IL_0006: callvirt instance void [UnityEngine]UnityEngine.Rigidbody::set_drag(float32)
		IL_000b: ldc.i4.s 56
		IL_0010: callvirt instance void [UnityEngine]UnityEngine.Rigidbody::set_constraints(valuetype [UnityEngine]UnityEngine.RigidbodyConstraints)
		IL_0015: ret
	} // end of method Demo::SetDefaults
}
"""
    methods = parse_methods(text)
    problems = []
    if sorted(methods) != ["Demo::Calc", "Demo::SetDefaults"]:
        problems.append(f"parse: got {sorted(methods)}")
    calc = methods["Demo::Calc"]
    if len(calc) != 6:
        problems.append(f"Calc instructions: {len(calc)}")
    if require(calc, "Calc", [("ldc.r4", "0.5"), ("mul", None), ("call", "Mathf::Pow")]):
        problems.append("positive sequence failed")
    if not require(calc, "Calc", [("ldc.r4", "0.585"), ("ldc.r4", "0.75")]):
        problems.append("negative sequence passed")
    if not require(calc, "Calc", [("ret", None), ("ldc.r4", "0.585")]):
        problems.append("out-of-order sequence passed")
    pairs = constants_before(methods["Demo::SetDefaults"], "Rigidbody::set_drag(")
    if pairs != [(0.2, 2)]:
        problems.append(f"constants_before: {pairs}")
    if constants_before(methods["Demo::SetDefaults"], "Rigidbody::set_constraints(") != [(56, 4)]:
        problems.append("int constant_before failed")
    if problems:
        for item in problems:
            print(f"SELFTEST FAIL {item}")
        return 1
    print("SELFTEST OK")
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dll", default=str(DEFAULT_DLL))
    parser.add_argument("--show", help="Method to print, e.g. Contraption::GetEnginePowerFactor")
    parser.add_argument("--methods", help="List methods of a type")
    parser.add_argument("--force", action="store_true", help="Regenerate the IL dump")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()

    if args.selftest:
        return selftest()

    assembly = Assembly.load(args.dll, force=args.force)

    if args.methods:
        for name in assembly.methods_of(args.methods):
            print(name)
        return 0

    if args.show:
        for index, insn in enumerate(assembly.method(args.show)):
            print(format_insn(index, insn))
        return 0

    print(f"{len(assembly.methods)} methods from {assembly.name}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())