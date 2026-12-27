#!/usr/bin/env python3
"""Run 1.1 level cases against a probe copy and collect canonical load-state dumps.

The player must be a probe copy with PigProbe.dll and a patched Assembly-CSharp.dll
(menu-controller build path + StartContraption exit hook).

For each case the script writes pigdrive.txt (`load=<buildIndex>` or `dataset=<name>`, `dump=1`,
`seed=<seed>`, optional `trace=<steps>`, `drive=<step>`, `impulse=<step,body,fx,fy,fz>`), restores a
clean Progress.dat, runs the player headless for a bounded time, and copies `canonical.json` to the
output directory.

A powered-part drive is only reproducible when the frame delta is pinned (`--fps`), the other
contraptions are removed (`--isolate`) and the build starts on a fixed frame (`--wait`); see F84.

Run:
  python tools/game/level_cases.py --exe probe/game11/BadPiggies.exe --indices 60,75,110
  python tools/game/level_cases.py --exe ... --indices 60 --clean-save probe/backup/.../Progress.dat
"""

import argparse
import os
import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def save_dir(name):
    return Path(os.environ["USERPROFILE"]) / "AppData" / "LocalLow" / "Rovio" / name


def restore(clean, name):
    if clean is None:
        return
    target = save_dir(name) / "Progress.dat"
    if not target.parent.exists():
        return
    shutil.copyfile(clean, target)
    for suffix in (".bak", ".bak2"):
        stale = target.parent / ("Progress.dat" + suffix)
        if stale.exists():
            stale.unlink()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True, help="probe BadPiggies.exe (probe/game11/...)")
    parser.add_argument("--indices", help="comma-separated 1.1 build indices (F78)")
    parser.add_argument("--dataset", default="", help="comma-separated Resources/MenuContraptions names")
    parser.add_argument("--out", default=str(REPO / "probe" / "out" / "cases"))
    parser.add_argument("--seconds", type=float, default=25.0)
    parser.add_argument("--seed", type=int, default=12345)
    parser.add_argument("--trace", type=int, default=0, help="fixed steps to record after the dump")
    parser.add_argument("--drive", type=int, default=0, help="turn powered parts on at this fixed step")
    parser.add_argument("--impulse", default="", help="step,body,fx,fy,fz applied at that fixed step")
    parser.add_argument("--rope-impulse", default="", help="step,rope,segment,fx,fy,fz applied to a rope segment")
    parser.add_argument("--touch", default="", help="comma-separated part indices to OnTouch at the drive step")
    parser.add_argument("--touch2", default="", help="<sample>,<idx|idx,...|all>: a second OnTouch later in the trace")
    parser.add_argument("--reload", type=int, default=0, help="reload the level at this fixed step (second dump)")
    parser.add_argument("--stop", type=int, default=0, help="StopContraption at this fixed step and log the mass")
    parser.add_argument("--fps", type=int, default=0, help="pin the frame delta with Time.captureFramerate")
    parser.add_argument("--target", type=int, default=0, help="Application.targetFrameRate (0 = follow --fps)")
    parser.add_argument("--isolate", action="store_true", help="destroy other contraptions before a dataset trace")
    parser.add_argument("--wait", type=int, default=0, help="start the dataset case only at this frame")
    parser.add_argument("--clean-save", help="Progress.dat to restore before each run")
    parser.add_argument("--save-name", default="Bad Piggies", help="LocalLow/Rovio/<save-name>")
    args = parser.parse_args()

    exe = Path(args.exe).resolve()
    if not exe.exists():
        print(f"missing exe {exe}")
        return 2
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    config = exe.parent / "pigdrive.txt"
    canonical = exe.parent / "canonical.json"
    canonical2 = exe.parent / "canonical2.json"
    trace = exe.parent / "trace.json"
    clean = Path(args.clean_save) if args.clean_save else None

    if not args.indices and not args.dataset:
        parser.error("--indices or --dataset is required")
    cases = []
    if args.dataset:
        for name in [item.strip() for item in args.dataset.split(",") if item.strip()]:
            cases.append((f"ds-{name}", {"dataset": name}))
    else:
        for index in [int(item) for item in args.indices.split(",")]:
            cases.append((f"lvl{index}", {"load": str(index)}))

    for tag, inputs in cases:
        restore(clean, args.save_name)
        lines = [f"{key}={value}" for key, value in inputs.items()] + ["dump=1", f"seed={args.seed}"]
        if args.trace > 0:
            lines.append(f"trace={args.trace}")
        if args.drive > 0:
            lines.append(f"drive={args.drive}")
        if args.impulse:
            lines.append(f"impulse={args.impulse}")
        if args.rope_impulse:
            lines.append(f"rope_impulse={args.rope_impulse}")
        if args.touch:
            lines.append(f"touch={args.touch}")
        if args.touch2:
            lines.append(f"touch2={args.touch2}")
        if args.reload > 0:
            lines.append(f"reload={args.reload}")
        if args.stop > 0:
            lines.append(f"stop={args.stop}")
        if args.fps > 0:
            lines.append(f"fps={args.fps}")
        if args.target > 0:
            lines.append(f"target={args.target}")
        if args.isolate:
            lines.append("isolate=1")
        if args.wait > 0:
            lines.append(f"wait={args.wait}")
        config.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        if canonical.exists():
            canonical.unlink()
        if trace.exists():
            trace.unlink()
        if canonical2.exists():
            canonical2.unlink()
        try:
            subprocess.run([str(exe), "-batchmode"], cwd=str(exe.parent), timeout=args.seconds)
        except subprocess.TimeoutExpired:
            pass
        if not canonical.exists():
            print(f"{tag} FAIL (no canonical.json)")
            return 1
        target = out / f"{tag}.json"
        shutil.copyfile(canonical, target)
        print(f"{tag} ok {target.stat().st_size} bytes")
        if canonical2.exists():
            rebuild = out / f"{tag}-2.json"
            shutil.copyfile(canonical2, rebuild)
            print(f"{tag} rebuild {rebuild.stat().st_size} bytes")
        if args.trace > 0 and trace.exists():
            trace_target = out / f"{tag}.trace.json"
            shutil.copyfile(trace, trace_target)
            print(f"{tag} trace {trace_target.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())