#!/usr/bin/env python3
"""Build and run the Unity 3.5.6 calibration player.

Requires a licensed Unity 3.5.6 editor (the login is outside the repo) at
`probe/unity/3.5.6/Unity.exe`. The project and player stay in `probe/`.

Run:
  python tools/unity/build_calibration.py            # create project, build, run, print CSV path
  python tools/unity/build_calibration.py --build-only
  python tools/unity/build_calibration.py --run-only
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
EDITOR = REPO / "probe" / "unity" / "3.5.6" / "Unity.exe"
PROJECT = REPO / "probe" / "unity" / "cal1"
SOURCE = REPO / "tools" / "unity" / "calibration"
PLAYER = PROJECT / "Build" / "calibration.exe"
CSV = PROJECT / "Build" / "calibration.csv"
CFG = PROJECT / "Build" / "calibration.cfg"


def create_project():
    if (PROJECT / "ProjectSettings").exists():
        return
    subprocess.run(
        [str(EDITOR), "-batchmode", "-quit", "-createProject", str(PROJECT),
         "-logFile", str(REPO / "probe" / "unity" / "create.log")],
        check=True,
    )


def copy_assets():
    target = PROJECT / "Assets"
    target.mkdir(parents=True, exist_ok=True)
    for item in (SOURCE / "Assets").rglob("*"):
        if item.is_file():
            rel = item.relative_to(SOURCE / "Assets")
            dest = target / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, dest)


def build():
    create_project()
    copy_assets()
    result = subprocess.run(
        [str(EDITOR), "-batchmode", "-quit", "-projectPath", str(PROJECT),
         "-executeMethod", "BuildCal.Run",
         "-logFile", str(REPO / "probe" / "unity" / "build.log")],
    )
    if result.returncode != 0 or not PLAYER.exists():
        raise SystemExit("build failed; see probe/unity/build.log")
    print(f"built {PLAYER}")


def write_cfg(pairs):
    lines = [f"{key}={value}" for key, value in pairs]
    CFG.write_text("\n".join(lines) + "\n", encoding="ascii", newline="\n")


def run(pairs):
    if not PLAYER.exists():
        raise SystemExit(f"missing {PLAYER}; build first")
    if pairs:
        write_cfg(pairs)
    if CSV.exists():
        CSV.unlink()
    subprocess.run([str(PLAYER)], cwd=str(PLAYER.parent))
    if not CSV.exists():
        raise SystemExit("player produced no calibration.csv (resolution dialog?)")
    print(f"wrote {CSV}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--build-only", action="store_true")
    parser.add_argument("--run-only", action="store_true")
    parser.add_argument("--cfg", action="append", default=[], metavar="KEY=VALUE")
    args = parser.parse_args()
    pairs = [item.split("=", 1) for item in args.cfg]
    if not args.run_only:
        build()
    if not args.build_only:
        run(pairs)
    return 0


if __name__ == "__main__":
    sys.exit(main())