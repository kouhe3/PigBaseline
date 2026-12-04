#!/usr/bin/env python3
"""Count script-class instances per level scene (content presence, L2).

Resolves MonoBehaviour script references through sharedassets / level externals,
then maps build-index -> scene name from mainData BuildSettings.

Run:
  uv run --no-project --with UnityPy python tools/assets/levels.py --classes Sandbag,Rope
  uv run --no-project --with UnityPy python tools/assets/levels.py --oracle bp-1.1.0-pc --classes Rope --json
"""

import argparse
import json
import struct
import sys
from collections import Counter
from pathlib import Path

import UnityPy

REPO = Path(__file__).resolve().parents[2]
DEFAULT_ORACLE = "bp-1.0.0-pc"
DEFAULT_CLASSES = "Sandbag,Rope"


def oracle_data(oracle):
    return REPO / "oracle" / oracle / "BadPiggies_Data"


def scene_names(data_dir):
    env = UnityPy.load(str(data_dir / "mainData"))
    for obj in env.objects:
        if obj.type.name == "BuildSettings":
            return obj.read_typetree().get("levels", [])
    return []


def script_map(env):
    out = {}
    for obj in env.objects:
        if obj.type.name != "MonoScript":
            continue
        try:
            out[obj.path_id] = obj.read_typetree().get("m_ClassName", "")
        except Exception:
            continue
    return out


def externals_of(env):
    if not env.files:
        return []
    first = list(env.files.values())[0]
    return [getattr(item, "name", "") for item in getattr(first, "externals", [])]


def class_counts(path, shared_maps):
    env = UnityPy.load(str(path))
    local = script_map(env)
    externals = externals_of(env)
    counts = Counter()
    for obj in env.objects:
        if obj.type.name != "MonoBehaviour":
            continue
        raw = obj.get_raw_data()
        file_id, path_id = struct.unpack("<ii", raw[12:20])
        if file_id == 0:
            name = local.get(path_id)
        elif 0 < file_id <= len(externals):
            name = shared_maps.get(externals[file_id - 1], {}).get(path_id)
        else:
            name = None
        if name:
            counts[name] += 1
    return counts


def scan(oracle, wanted):
    data_dir = oracle_data(oracle)
    names = scene_names(data_dir)
    shared_maps = {}
    for path in sorted(data_dir.glob("sharedassets*.assets")):
        shared_maps[path.name] = script_map(UnityPy.load(str(path)))
    hits = []
    scanned = 0
    for index, scene in enumerate(names):
        path = data_dir / f"level{index}"
        if not path.exists():
            continue
        scanned += 1
        counts = class_counts(path, shared_maps)
        found = {name: counts[name] for name in wanted if counts.get(name)}
        if found:
            hits.append({"index": index, "scene": scene, "counts": found})
    return {
        "oracle": oracle,
        "scenes": len(names),
        "files_scanned": scanned,
        "classes": list(wanted),
        "hits": hits,
        "totals": {name: sum(hit["counts"].get(name, 0) for hit in hits) for name in wanted},
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--oracle", default=DEFAULT_ORACLE)
    parser.add_argument("--classes", default=DEFAULT_CLASSES)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    wanted = [item.strip() for item in args.classes.split(",") if item.strip()]
    result = scan(args.oracle, wanted)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    print(f"{result['oracle']}: {result['scenes']} scenes, {result['files_scanned']} level files scanned")
    for name, total in result["totals"].items():
        print(f"  {name}: {total} instance(s) in {sum(1 for h in result['hits'] if h['counts'].get(name))} level(s)")
    for hit in result["hits"][:10]:
        print(f"  level{hit['index']} {hit['scene']} {hit['counts']}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())