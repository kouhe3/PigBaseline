#!/usr/bin/env python3
"""Rebuild PigProbe.dll with the Unity 3.5 compiler and install it into a probe player.

The assembly is compiled against the player's own UnityEngine/System with the net 2.0
mscorlib that ships inside the 3.5.6 install; its assembly name is the name the patched
Assembly-CSharp.dll references, so it must be written as PigProbe.dll.

Run:
  python tools/game/build_probe.py --player probe/game11
  python tools/game/build_probe.py --player probe/mix --unity probe/unity/3.5.6
"""

import argparse
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SOURCE = REPO / "tools" / "game" / "PigProbe.cs"
DEFAULT_UNITY = REPO / "probe" / "unity" / "3.5.6"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--player", required=True, help="probe player directory (contains BadPiggies_Data)")
    parser.add_argument("--unity", default=str(DEFAULT_UNITY), help="Unity 3.5.6 install root")
    args = parser.parse_args()

    player = Path(args.player).resolve()
    managed = player / "BadPiggies_Data" / "Managed"
    unity = Path(args.unity).resolve()
    mono = unity / "Data" / "Mono" / "bin" / "mono.exe"
    gmcs = unity / "Data" / "Mono" / "lib" / "mono" / "2.0" / "gmcs.exe"
    for path in (managed, mono, gmcs, SOURCE):
        if not path.exists():
            print(f"missing {path}")
            return 2

    out = managed / "PigProbe.dll"
    command = [
        str(mono),
        str(gmcs),
        "-target:library",
        "-nologo",
        f"-out:{out}",
        f"-r:{managed / 'UnityEngine.dll'}",
        f"-r:{managed / 'System.dll'}",
        str(SOURCE),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    text = (result.stdout + result.stderr).strip()
    if text:
        print(text)
    if result.returncode != 0 or not out.exists():
        print(f"compile failed rc={result.returncode}")
        return 1
    print(f"wrote {out} {out.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())