#!/usr/bin/env python3
"""Run the PigBaseline suite: the static instruments, then the 1.1 game cases.

Static gates are the documented checks (docs/agents/face-spaghetti.md). Game cases
launch the patched probe player (probe/game11), so they kill a leftover player first
and restore a clean Progress.dat before every run; the newest probe/backup/*/Progress.dat
is used unless --clean-save is given.

Run:
  python tools/suite.py                    # static + game
  python tools/suite.py --only static      # gates only, no game launch
  python tools/suite.py --only game --case drive-pinned
  python tools/suite.py --write            # re-record the load-case counts
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PROBE = REPO / "probe"
PLAYER = PROBE / "game11" / "BadPiggies.exe"
PROBE_LOG = PROBE / "game11" / "pigprobe.log"
OUT = PROBE / "out" / "suite"
EXPECTATIONS = REPO / "tools" / "fixtures" / "suite-expectations.json"
APPEND_ONLY = Path.home() / ".omp" / "agent" / "skills" / "face-spaghetti" / "scripts" / "append-only-check.sh"
MANAGED = PROBE / "game11" / "BadPiggies_Data" / "Managed"
GAME_DLL = MANAGED / "Assembly-CSharp.dll"
DLL_BACKUP = MANAGED / "Assembly-CSharp.dll.suite-backup"
MUTANT_MARKER = MANAGED / "Assembly-CSharp.dll.mutant"
PIGPATCH = REPO / "tools" / "game" / "patch" / "bin" / "Release" / "net10.0" / "pigpatch.exe"

PY = sys.executable
UNITYPY = ["uv", "run", "--no-project", "--with", "UnityPy"]

STATIC = [
    ("suite-selftest", [PY, "tools/suite.py", "--selftest"]),
    ("assets-levels", [PY, "tools/assets/level_datasets.py", "--check"]),
    ("assets-levels-1.1", UNITYPY + ["python", "tools/assets/level_datasets.py", "--oracle", "bp-1.1.0-pc", "--check"]),
    ("oracle-verify", [PY, "tools/oracle/verify.py", "--all"]),
    ("il-dump", [PY, "tools/il/ilcode.py", "--selftest"]),
    ("il-time-step", [PY, "tools/il/time_step.py", "--check", "--selftest"]),
    ("il-lifecycle", [PY, "tools/il/lifecycle.py", "--check", "--selftest"]),
    ("il-body-defaults", [PY, "tools/il/body_defaults.py", "--check", "--selftest"]),
    ("il-forces", [PY, "tools/il/forces.py", "--check", "--selftest"]),
    ("il-forces-1.1", [PY, "tools/il/forces.py", "--oracle", "bp-1.1.0-pc", "--check", "--selftest"]),
    ("il-rope-spring", UNITYPY + ["python", "tools/il/rope_spring.py", "--check", "--selftest"]),
    ("assets-globals", UNITYPY + ["python", "tools/assets/globals.py", "--check"]),
    ("assets-gamedata", UNITYPY + ["python", "tools/assets/gamedata.py", "--check"]),
    ("assets-gamedata-1.3", UNITYPY + ["--with", "TypeTreeGeneratorAPI", "python", "tools/assets/gamedata.py",
                                       "--oracle", "bp-1.3.0-pc", "--fixture", "tools/fixtures/bp-1.3-gamedata.json",
                                       "--check", "--selftest"]),
    ("assets-gamedata-1.5.1", UNITYPY + ["--with", "TypeTreeGeneratorAPI", "python", "tools/assets/gamedata.py",
                                         "--oracle", "bp-1.5.1-pc", "--fixture", "tools/fixtures/bp-1.5-gamedata.json",
                                         "--check"]),
    ("assets-parts", UNITYPY + ["--with", "TypeTreeGeneratorAPI", "python", "tools/assets/parts.py", "--check"]),
    ("assets-datasets", UNITYPY + ["python", "tools/assets/datasets.py"]),
    ("bench-compare", [PY, "tools/bench/compare.py", "--selftest"]),
    ("bench-compare-trace", [PY, "tools/bench/compare_trace.py", "--selftest"]),
    ("bench-validate", [PY, "tools/bench/validate.py", "--selftest"]),
    ("game-power-check", [PY, "tools/game/power_check.py", "--selftest"]),
    ("game-force-check", [PY, "tools/game/force_check.py", "--selftest"]),
    ("game-spring-check", [PY, "tools/game/spring_check.py", "--selftest"]),
    ("game-rope-check", [PY, "tools/game/rope_check.py", "--selftest"]),
]

GAME = [
    {"name": "load-lvl60", "kind": "load", "args": ["--indices", "60"], "tag": "lvl60"},
    {
        "name": "load-ds-driving",
        "kind": "load",
        "args": ["--dataset", "Driving_2xEEngine_Umbrella"],
        "tag": "ds-Driving_2xEEngine_Umbrella",
    },
    {
        "name": "load-ds-balloon",
        "kind": "load",
        "args": ["--dataset", "Flying_Balloon_Float_King"],
        "tag": "ds-Flying_Balloon_Float_King",
        "seconds": 15,
    },
    {
        "name": "load-lvl91",
        "kind": "load",
        "args": ["--indices", "91"],
        "tag": "lvl91",
    },
    {
        "name": "load-ds-cartwheel",
        "kind": "load",
        "args": ["--dataset", "Driving_2xV8_Umbrella"],
        "tag": "ds-Driving_2xV8_Umbrella",
        "seconds": 15,
    },
    {
        "name": "load-lvl110",
        "kind": "load",
        "args": ["--indices", "110"],
        "tag": "lvl110",
    },
    {
        "name": "load-mutant",
        "kind": "load-mutant",
        "args": ["--indices", "60"],
        "tag": "lvl60",
    },
    {
        "name": "drive-pinned",
        "kind": "determinism",
        "expect": "PASS",
        "args": [
            "--dataset", "Driving_2xEEngine_Umbrella",
            "--trace", "150", "--drive", "10", "--isolate", "--wait", "400",
            "--fps", "50", "--target", "200",
        ],
        "tag": "ds-Driving_2xEEngine_Umbrella",
    },
    {
        "name": "drive-unpinned",
        "kind": "determinism",
        "expect": "FAIL",
        "args": [
            "--dataset", "Driving_2xEEngine_Umbrella",
            "--trace", "150", "--drive", "10", "--isolate", "--wait", "400",
        ],
        "tag": "ds-Driving_2xEEngine_Umbrella",
    },
    {
        "name": "force-law",
        "kind": "force",
        "runs": [
            {
                "tag": "motor",
                "args": ["--dataset", "Driving_2xEEngine_Umbrella", "--trace", "60", "--drive", "10",
                         "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
            },
            {
                "tag": "fan",
                "args": ["--dataset", "Flying _Plane_TNT", "--trace", "60", "--drive", "10",
                         "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
            },
            {
                "tag": "bellows",
                "args": ["--indices", "15", "--trace", "60", "--drive", "10", "--touch", "all",
                         "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
            },
            {
                "tag": "rocket",
                "args": ["--dataset", "C6", "--trace", "60", "--drive", "10", "--touch", "all",
                         "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
            },
            {
                "tag": "fan-left",
                "args": ["--dataset", "Flying_V8s_Fans_Umbrella", "--trace", "60", "--drive", "10",
                         "--touch", "all", "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
            },
            {
                "tag": "rotor",
                "args": ["--dataset", "Flying_2xRotor_Umbrella_TNT_King", "--trace", "60", "--drive", "10",
                         "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
            },
            {
                "tag": "balloon",
                "args": ["--dataset", "Flying_Balloon_Float_King", "--trace", "60", "--drive", "10",
                         "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
                "seconds": 15,
            },
            {
                "tag": "sandbag",
                "args": ["--indices", "110", "--trace", "30", "--drive", "10", "--touch", "all",
                         "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
                "seconds": 20,
            },
            {
                "tag": "tnt",
                "args": ["--dataset", "Flying_Propeller_Balloons_TNT", "--trace", "30", "--drive", "10",
                         "--touch", "9", "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
                "seconds": 20,
                "require": "TNT",
            },
            {
                "tag": "umbrella",
                "args": ["--dataset", "Driving_2xEEngine_Umbrella", "--trace", "60", "--drive", "10",
                         "--touch", "13", "--touch2", "30,13", "--isolate", "--wait", "400",
                         "--fps", "50", "--target", "200"],
                "require": "Umbrella,PoweredUmbrella",
            },
            {
                "tag": "wings",
                "args": ["--dataset", "Flying_Wings_TNT", "--trace", "60", "--drive", "10",
                         "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
                "require": "Tail,Wings",
            },
        ],
    },
    {
        "name": "mutant-detected",
        "kind": "mutant",
        "mutants": [
            {
                "name": "thrust-exponent",
                "tag": "motor",
                "args": ["--dataset", "Driving_2xEEngine_Umbrella", "--trace", "60", "--drive", "10",
                         "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
            },
            {
                "name": "speed-exponent",
                "tag": "motor",
                "args": ["--dataset", "Driving_2xEEngine_Umbrella", "--trace", "60", "--drive", "10",
                         "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
            },
            {
                "name": "bellows-window",
                "tag": "bellows",
                "args": ["--indices", "15", "--trace", "60", "--drive", "10", "--touch", "all",
                         "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
            },
            {
                "name": "fan-left-exponent",
                "tag": "fan-left",
                "args": ["--dataset", "Flying_V8s_Fans_Umbrella", "--trace", "60", "--drive", "10",
                         "--touch", "all", "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
            },
            {
                "name": "fan-rotor-blend",
                "tag": "rotor",
                "args": ["--dataset", "Flying_2xRotor_Umbrella_TNT_King", "--trace", "60", "--drive", "10",
                         "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
            },
            {
                "name": "tnt-exponent",
                "tag": "tnt",
                "args": ["--dataset", "Flying_Propeller_Balloons_TNT", "--trace", "30", "--drive", "10",
                         "--touch", "9", "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
                "seconds": 20,
            },
            {
                "name": "umbrella-drag",
                "tag": "umbrella",
                "args": ["--dataset", "Driving_2xEEngine_Umbrella", "--trace", "60", "--drive", "10",
                         "--touch", "13", "--touch2", "30,13", "--isolate", "--wait", "400",
                         "--fps", "50", "--target", "200"],
            },
            {
                "name": "wings-lift-curve",
                "tag": "wings",
                "args": ["--dataset", "Flying_Wings_TNT", "--trace", "60", "--drive", "10",
                         "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
            },
            {
                "name": "tail-angle-offset",
                "tag": "wings",
                "args": ["--dataset", "Flying_Wings_TNT", "--trace", "60", "--drive", "10",
                         "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
            },
        ],
    },
    {
        "name": "lifecycle",
        "kind": "lifecycle",
        "reset": {
            "tag": "reset",
            "args": ["--indices", "60", "--trace", "60", "--reload", "10",
                     "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
        },
        "stop": {
            "tag": "stop",
            "args": ["--indices", "60", "--trace", "60", "--stop", "40",
                     "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
        },
    },
    {
        "name": "spring",
        "kind": "spring",
        "tag": "ds-Driving_EEngine_PWheel_Umbrella",
        "args": ["--dataset", "Driving_EEngine_PWheel_Umbrella", "--trace", "150",
                 "--isolate", "--wait", "400", "--fps", "50", "--target", "200"],
    },
]

COUNTS = ("bodies", "colliders", "joints")
GOLDENS = {
    "load-lvl60": REPO / "tools" / "fixtures" / "bp-1.1-lvl60-canonical.json",
    "load-ds-driving": REPO / "tools" / "fixtures" / "bp-1.1-ds-driving-canonical.json",
    "load-ds-balloon": REPO / "tools" / "fixtures" / "bp-1.1-ds-balloon-canonical.json",
    "load-lvl91": REPO / "tools" / "fixtures" / "bp-1.1-lvl91-canonical.json",
    "load-ds-cartwheel": REPO / "tools" / "fixtures" / "bp-1.1-ds-cartwheel-canonical.json",
    "load-lvl110": REPO / "tools" / "fixtures" / "bp-1.1-lvl110-canonical.json",
}

SELFTEST_DOC = {
    "meta": {"unity": "3.5.6f4"},
    "globals": {
        "fixed_dt": 0.02, "max_dt": 0.05, "time_scale": 1.0, "gravity": [0, -9.81, 0],
        "solver_iterations": 6, "sleep_velocity": 0.01, "sleep_angular_velocity": 0.01,
        "max_angular_velocity": 7.0, "min_penetration": 0.001, "bounce_threshold": 2.0,
    },
    "bodies": [{
        "id": "p0", "name": "Part_Frame", "type": "Frame", "part_type": "WoodenFrame", "layer": 0,
        "rb": True, "mass": 0.5, "drag": 0.2, "angular_drag": 0.05, "constraints": 56,
        "kinematic": False, "interpolation": 0,
        "pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0, 1.0], "scale": [1.0, 1.0, 1.0],
    }],
    "colliders": [],
    "materials": {},
    "joints": [],
    "contraption": {"parts": ["p0"], "connections": []},
    "events": [],
    "trace": [],
}


def selftest():
    """Prove the suite's verdict plumbing: a valid document passes, a broken one fails."""
    import tempfile

    failures = 0

    def expect(label, code, want):
        nonlocal failures
        ok = (code == 0) == (want == 0)
        print(f"SELFTEST {label}: {'ok' if ok else 'MISMATCH'} (rc={code})")
        failures += 0 if ok else 1

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        doc = root / "canonical.json"
        doc.write_text(json.dumps(SELFTEST_DOC), encoding="utf-8")
        expect("valid canonical", run([PY, "tools/bench/validate.py", str(doc)], 60)[0], 0)
        broken = json.loads(json.dumps(SELFTEST_DOC))
        del broken["globals"]["fixed_dt"]
        doc.write_text(json.dumps(broken), encoding="utf-8")
        expect("canonical without fixed_dt", run([PY, "tools/bench/validate.py", str(doc)], 60)[0], 1)

        sample = {"t": 0.02, "frame": 1, "bodies": [{"id": "p0", "alive": True, "pos": [0.0, 0.0, 0.0],
                                                    "rot": [0.0, 0.0, 0.0, 1.0], "vel": [0.0, 0.0, 0.0],
                                                    "ang": [0.0, 0.0, 0.0]}]}
        left, right = root / "left.trace.json", root / "right.trace.json"
        left.write_text(json.dumps({"meta": {}, "samples": [sample]}), encoding="utf-8")
        right.write_text(json.dumps({"meta": {}, "samples": [sample]}), encoding="utf-8")
        expect("identical traces", run([PY, "tools/bench/compare_trace.py", str(left), str(right)], 60)[0], 0)
        moved = json.loads(json.dumps(sample))
        moved["bodies"][0]["pos"] = [0.5, 0.0, 0.0]
        right.write_text(json.dumps({"meta": {}, "samples": [moved]}), encoding="utf-8")
        expect("moved trace", run([PY, "tools/bench/compare_trace.py", str(left), str(right)], 60)[0], 1)

    print("SELFTEST OK" if not failures else "SELFTEST FAIL")
    return 1 if failures else 0


def run(command, timeout, cwd=REPO):
    try:
        result = subprocess.run(
            [str(part) for part in command],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return 124, "timeout"
    output = (result.stdout + result.stderr).strip()
    return result.returncode, output


def clean_save(explicit):
    if explicit:
        return Path(explicit)
    candidates = sorted((PROBE / "backup").glob("*/Progress.dat"), key=lambda path: path.stat().st_mtime)
    return candidates[-1] if candidates else None


def kill_player():
    subprocess.run(["taskkill", "/F", "/IM", "BadPiggies.exe"], capture_output=True)


def bash_exe():
    for root in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if not root:
            continue
        candidate = Path(root) / "Git" / "bin" / "bash.exe"
        if candidate.exists():
            return candidate
    found = shutil.which("bash")
    return Path(found) if found else None


def case_command(run, out_dir, save):
    command = [
        PY, "tools/game/level_cases.py",
        "--exe", str(PLAYER),
        "--out", str(out_dir),
        "--seconds", str(run.get("seconds", 25)),
    ]
    if save is not None:
        command += ["--clean-save", str(save)]
    return command + run["args"]


def counts(doc_path):
    document = json.loads(Path(doc_path).read_text(encoding="utf-8"))
    return {key: len(document.get(key) or []) for key in COUNTS}


def game_load(spec, save, expected, write):
    out_dir = OUT / spec["name"]
    code, output = run(case_command(spec, out_dir, save), 180)
    if code != 0:
        return False, f"runner rc={code}: {output.splitlines()[-1] if output else ''}"
    doc = out_dir / f"{spec['tag']}.json"
    if not doc.exists():
        return False, "no canonical.json"
    code, output = run([PY, "tools/bench/validate.py", str(doc)], 60)
    if code != 0:
        return False, "validate: " + output.splitlines()[0]
    actual = counts(doc)
    detail = " ".join(f"{key}={actual[key]}" for key in COUNTS)
    golden = GOLDENS.get(spec["name"])
    if write:
        expected[spec["name"]] = actual
        if golden is not None:
            golden.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(doc, golden)
        return True, detail + " (recorded)"
    if golden is None or not golden.exists():
        return False, "no golden canonical (run --write)"
    code, output = run([PY, "tools/bench/compare.py", str(golden), str(doc)], 120)
    if code != 0:
        return False, "golden diff: " + (output.splitlines()[0] if output else "")
    want = expected.get(spec["name"])
    if not want:
        return False, "no expectation (run --write)"
    drift = [f"{key} {actual[key]}!={want[key]}" for key in COUNTS if key in want and actual[key] != want[key]]
    if drift:
        return False, "; ".join(drift)
    return True, detail


def game_determinism(spec, save):
    traces = []
    for run_name in ("a", "b"):
        out_dir = OUT / spec["name"] / run_name
        code, output = run(case_command(spec, out_dir, save), 180)
        if code != 0:
            return False, f"runner rc={code}: {output.splitlines()[-1] if output else ''}"
        trace = out_dir / f"{spec['tag']}.trace.json"
        if not trace.exists():
            return False, "no trace.json"
        traces.append(trace)
    code, output = run([PY, "tools/bench/compare_trace.py", traces[0], traces[1]], 120)
    verdict = {0: "PASS", 2: "UNMEASURED"}.get(code, "FAIL")
    detail = output.splitlines()[0] if output else verdict
    if verdict != spec["expect"]:
        return False, f"expected {spec['expect']}, got {verdict} ({detail})"
    return True, verdict


def game_power():
    if not PROBE_LOG.exists():
        return False, "no pigprobe.log (run drive-pinned first)"
    code, output = run([PY, "tools/game/power_check.py", str(PROBE_LOG)], 60)
    return code == 0, output.splitlines()[0] if output else ""


def game_spring(spec, save):
    out_dir = OUT / spec["name"]
    code, output = run(case_command(spec, out_dir, save), 180)
    if code != 0:
        return False, f"runner rc={code}: {output.splitlines()[-1] if output else ''}"
    canonical = out_dir / f"{spec['tag']}.json"
    trace = out_dir / f"{spec['tag']}.trace.json"
    if not canonical.exists() or not trace.exists():
        return False, "no canonical/trace"
    shutil.copyfile(PROBE_LOG, out_dir / "pigprobe.log")
    code, output = run(
        [PY, "tools/game/spring_check.py", "--log", str(out_dir / "pigprobe.log"),
         "--canonical", str(canonical), "--trace", str(trace)],
        60,
    )
    return code == 0, output.splitlines()[0] if output else ""


def game_force(spec, save):
    logs = []
    for run_spec in spec["runs"]:
        out_dir = OUT / spec["name"] / run_spec["tag"]
        code, output = run(case_command(run_spec, out_dir, save), 180)
        if code != 0:
            return False, f"{run_spec['tag']} rc={code}: {output.splitlines()[-1] if output else ''}"
        log = out_dir / "pigprobe.log"
        shutil.copyfile(PROBE_LOG, log)
        logs.append(str(log))
    required = sorted({run_spec["require"] for run_spec in spec["runs"] if run_spec.get("require")})
    check_command = [PY, "tools/game/force_check.py", *logs]
    if required:
        check_command += ["--require-class", ",".join(required)]
    code, output = run(check_command, 60)
    if code != 0:
        return False, "native: " + (output.splitlines()[0] if output else "no output")
    native = output.splitlines()[0]
    for kind in ("ramp", "force"):
        code, output = run([PY, "tools/game/force_check.py", *logs, "--mutant", kind], 60)
        if code != 0:
            return False, f"mutant {kind} not detected: {output.splitlines()[0] if output else ''}"
    return True, native + "; ramp+force mutants DETECTED"


def file_hash(path):
    import hashlib

    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def restore_player():
    """Undo a mutant left behind by an interrupted run (marker present), never a stale backup."""
    if not MUTANT_MARKER.exists() or not DLL_BACKUP.exists() or not GAME_DLL.exists():
        return
    shutil.copyfile(DLL_BACKUP, GAME_DLL)
    MUTANT_MARKER.unlink()
    print("restored Assembly-CSharp.dll after an interrupted mutant run")



def game_load_mutant(spec, save):
    if not PIGPATCH.exists():
        return False, f"missing {PIGPATCH}"
    golden = GOLDENS.get("load-lvl60")
    if golden is None or not golden.exists():
        return False, "no golden canonical (run --write)"
    shutil.copyfile(GAME_DLL, DLL_BACKUP)
    MUTANT_MARKER.write_text("mutant run in progress\n", encoding="utf-8", newline="\n")
    try:
        code, output = run([PIGPATCH, "mutate", GAME_DLL, "body-drag"], 120)
        if code != 0:
            return False, "mutate body-drag rc=" + str(code)
        out_dir = OUT / spec["name"]
        code, output = run(case_command(spec, out_dir, save), 240)
        if code != 0:
            return False, f"runner rc={code} after body-drag"
        code, output = run([PY, "tools/bench/compare.py", str(golden), str(out_dir / "lvl60.json")], 120)
        if code == 0:
            return False, "body-drag mutant not caught by the golden compare"
    finally:
        shutil.copyfile(DLL_BACKUP, GAME_DLL)
        if MUTANT_MARKER.exists():
            MUTANT_MARKER.unlink()
    if file_hash(GAME_DLL) != file_hash(DLL_BACKUP):
        return False, "restore failed"
    return True, "body-drag DETECTED"

def game_mutant(spec, save):
    if not PIGPATCH.exists():
        return False, f"missing {PIGPATCH}"
    shutil.copyfile(GAME_DLL, DLL_BACKUP)
    MUTANT_MARKER.write_text("mutant run in progress\n", encoding="utf-8", newline="\n")
    try:
        for entry in spec["mutants"]:
            mutant = entry["name"]
            code, output = run([PIGPATCH, "mutate", GAME_DLL, mutant], 120)
            if code != 0:
                return False, f"mutate {mutant} rc={code}: {output.splitlines()[-1] if output else ''}"
            out_dir = OUT / spec["name"] / entry["tag"]
            code, output = run(case_command(entry, out_dir, save), 180)
            if code != 0:
                return False, f"runner rc={code} after {mutant}"
            log = out_dir / "pigprobe.log"
            shutil.copyfile(PROBE_LOG, log)
            code, output = run([PY, "tools/game/force_check.py", str(log)], 60)
            first = output.splitlines()[0] if output else ""
            if code == 0 or not first.startswith("FAIL ("):
                return False, f"mutant {mutant} NOT detected ({first})"
            shutil.copyfile(DLL_BACKUP, GAME_DLL)
    finally:
        shutil.copyfile(DLL_BACKUP, GAME_DLL)
        if MUTANT_MARKER.exists():
            MUTANT_MARKER.unlink()
    if file_hash(GAME_DLL) != file_hash(DLL_BACKUP):
        return False, "restore failed"
    return True, " ".join(entry["name"] for entry in spec["mutants"]) + " DETECTED"



def game_lifecycle(spec, save, expected, write):
    reset = spec["reset"]
    reset_dir = OUT / spec["name"] / reset["tag"]
    code, output = run(case_command(reset, reset_dir, save), 240)
    if code != 0:
        return False, f"reset run rc={code}: {output.splitlines()[-1] if output else ''}"
    shutil.copyfile(PROBE_LOG, reset_dir / "pigprobe.log")
    first, rebuilt = reset_dir / "lvl60.json", reset_dir / "lvl60-2.json"
    if not rebuilt.exists():
        return False, "no rebuilt canonical (reload did not re-start the contraption)"
    code, output = run([PY, "tools/bench/compare.py", str(first), str(rebuilt)], 60)
    if code != 0:
        return False, "reset rebuild differs: " + (output.splitlines()[0] if output else "")
    verdict = output.splitlines()[0]

    stop = spec["stop"]
    stop_dir = OUT / spec["name"] / stop["tag"]
    code, output = run(case_command(stop, stop_dir, save), 240)
    if code != 0:
        return False, f"stop run rc={code}: {output.splitlines()[-1] if output else ''}"
    shutil.copyfile(PROBE_LOG, stop_dir / "pigprobe.log")
    doc = json.loads((stop_dir / "lvl60.json").read_text(encoding="utf-8"))
    want_mass = sum(body.get("mass") or 0.0 for body in doc["bodies"])
    masses = {}
    for line in (stop_dir / "pigprobe.log").read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("MASS stop-"):
            fields = dict(field.partition("=")[::2] for field in line.split()[2:])
            masses[line.split()[1]] = (int(fields["parts"]), float(fields["mass"]))
    if "stop-before" not in masses or "stop-after" not in masses:
        return False, "no MASS lines"
    before_parts, before_mass = masses["stop-before"]
    after_parts, after_mass = masses["stop-after"]
    snapshot = {"bodies": len(doc["bodies"]), "mass": round(want_mass, 4)}
    if write:
        expected[spec["name"]] = snapshot
    else:
        pinned = expected.get(spec["name"])
        if not pinned:
            return False, "no expectation (run --write)"
        drift = [f"{key} {snapshot[key]}!={pinned[key]}" for key in ("bodies", "mass")
                 if key in pinned and abs(snapshot[key] - pinned[key]) > 1e-3]
        if drift:
            return False, "; ".join(drift)
    if abs(before_mass - want_mass) > 1e-3:
        return False, f"mass before stop {before_mass} != canonical {want_mass}"
    if after_parts != 0 or after_mass != 0.0:
        return False, f"parts left after stop: {after_parts} ({after_mass})"
    return True, f"reset {verdict}, mass {before_mass:g}={want_mass:g}, stop residual 0"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=("static", "game"), help="run one half only")
    parser.add_argument("--case", help="run a single case by name")
    parser.add_argument("--clean-save", help="Progress.dat to restore before each game run")
    parser.add_argument("--write", action="store_true", help="re-record the load-case counts")
    parser.add_argument("--selftest", action="store_true", help="prove the verdict plumbing without the game")
    parser.add_argument("--json", help="write the report here")
    args = parser.parse_args()

    if args.selftest:
        return selftest()

    expected = {}
    if EXPECTATIONS.exists():
        expected = json.loads(EXPECTATIONS.read_text(encoding="utf-8")).get("counts", {})

    results = []
    if args.only != "game":
        for name, command in STATIC:
            if args.case and args.case != name:
                continue
            start = time.time()
            code, output = run(command, 300)
            results.append((name, "PASS" if code == 0 else "FAIL", output.splitlines()[-1] if output else "", time.time() - start))
        if not args.case or args.case == "append-only":
            shell = bash_exe()
            if shell is None or not APPEND_ONLY.exists():
                results.append(("append-only", "SKIP", "Git Bash or append-only-check.sh not found", 0.0))
            else:
                start = time.time()
                code, output = run([shell, APPEND_ONLY, "--worktree"], 60)
                results.append(("append-only", "PASS" if code == 0 else "FAIL", output.splitlines()[-1] if output else "", time.time() - start))

    if args.only != "static" and (args.case is None or args.case in {spec["name"] for spec in GAME} or args.case == "power-chain"):
        restore_player()
        if not PLAYER.exists():
            results.append(("game", "SKIP", f"missing {PLAYER}", 0.0))
        else:
            save = clean_save(args.clean_save)
            for spec in GAME:
                if args.case and args.case != spec["name"]:
                    continue
                start = time.time()
                kill_player()
                if spec["kind"] == "load":
                    ok, detail = game_load(spec, save, expected, args.write)
                elif spec["kind"] == "force":
                    ok, detail = game_force(spec, save)
                elif spec["kind"] == "mutant":
                    ok, detail = game_mutant(spec, save)
                elif spec["kind"] == "lifecycle":
                    ok, detail = game_lifecycle(spec, save, expected, args.write)
                elif spec["kind"] == "load-mutant":
                    ok, detail = game_load_mutant(spec, save)
                elif spec["kind"] == "spring":
                    ok, detail = game_spring(spec, save)
                else:
                    ok, detail = game_determinism(spec, save)
                results.append((spec["name"], "PASS" if ok else "FAIL", detail, time.time() - start))
            if args.case in (None, "power-chain"):
                start = time.time()
                ok, detail = game_power()
                results.append(("power-chain", "PASS" if ok else "FAIL", detail, time.time() - start))

    if args.write:
        payload = {
            "note": "Counts recorded by `python tools/suite.py --write` from the 1.1.0 probe player; "
                    "the same numbers are quoted by F80/F83. Regenerate after a deliberate content change.",
            "counts": dict(sorted(expected.items())),
        }
        EXPECTATIONS.parent.mkdir(parents=True, exist_ok=True)
        EXPECTATIONS.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(f"wrote {EXPECTATIONS}")

    failed = [row for row in results if row[1] == "FAIL"]
    skipped = [row for row in results if row[1] == "SKIP"]
    for name, status, detail, seconds in results:
        print(f"{status}  {name:<24} {seconds:6.1f}s  {detail}")
    print(f"\n{len(results) - len(failed) - len(skipped)} passed, {len(failed)} failed, {len(skipped)} skipped")
    if args.json:
        report = Path(args.json)
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(
            json.dumps([{"name": n, "status": s, "detail": d, "seconds": round(t, 2)} for n, s, d, t in results],
                       ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8", newline="\n",
        )
    if failed:
        return 1
    return 3 if skipped else 0


if __name__ == "__main__":
    sys.exit(main())