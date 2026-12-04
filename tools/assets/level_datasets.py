#!/usr/bin/env python3
"""Map level scenes to their contraption datasets, without the LevelManager typetree.

`LevelManager.m_prebuiltContraption` / `m_oneStarContraption` are TextAsset PPtrs;
the generated TypeTree does not match the 1.0 layout, so this tool reads the raw
MonoBehaviour and looks for (fileID, pathID) pairs that resolve to a
`ContraptionDataset` TextAsset in one of the level's external files.

Run:
  uv run --no-project --with UnityPy python tools/assets/level_datasets.py
  ... --contain Sandbag --json

The dataset XML and enum names are Rovio's, not MIT. See NOTICE.md.
"""

import argparse
import json
import struct
import sys
from pathlib import Path

import UnityPy

sys.path.insert(0, str(Path(__file__).parent))
import datasets  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
DEFAULT_ORACLE = "bp-1.0.0-pc"


def data_dir(oracle):
    return REPO / "oracle" / oracle / "BadPiggies_Data"


def dataset_files(root):
    out = {}
    for path in sorted(root.iterdir()):
        if not path.is_file() or not (path.name.startswith("sharedassets") or path.name == "resources.assets"):
            continue
        try:
            env = UnityPy.load(str(path))
        except Exception:
            continue
        found = {}
        for obj in env.objects:
            if obj.type.name != "TextAsset":
                continue
            try:
                text = getattr(obj.read(), "m_Script", "") or ""
            except Exception:
                continue
            if "ContraptionDataset" in text[:400]:
                found[obj.path_id] = text
        if found:
            out[path.name] = found
    return out


def manager_raws(root, level_path, shared_scripts):
    env = UnityPy.load(str(level_path))
    local = {}
    for obj in env.objects:
        if obj.type.name == "MonoScript":
            try:
                local[obj.path_id] = obj.read_typetree().get("m_ClassName", "")
            except Exception:
                pass
    externals = [item.name for item in list(env.files.values())[0].externals]
    for obj in env.objects:
        if obj.type.name != "MonoBehaviour":
            continue
        raw = obj.get_raw_data()
        file_id, path_id = struct.unpack("<ii", raw[12:20])
        if file_id == 0:
            cls = local.get(path_id)
        elif 0 < file_id <= len(externals) and any("sharedassets0" in name for name in externals):
            cls = shared_scripts.get(path_id)
        else:
            cls = None
        if cls == "LevelManager":
            yield raw, externals


def dataset_refs(raw, externals, known):
    hits = []
    for offset in range(20, len(raw) - 8, 4):
        file_id, path_id = struct.unpack_from("<ii", raw, offset)
        if file_id <= 0 or file_id > len(externals):
            continue
        found = known.get(externals[file_id - 1], {})
        if path_id in found:
            hits.append({"offset": offset, "file": externals[file_id - 1], "path_id": path_id})
    return hits


def scan(oracle, contain):
    root = data_dir(oracle)
    names = datasets.part_types(oracle)
    known = dataset_files(root)

    shared0 = UnityPy.load(str(root / "sharedassets0.assets"))
    shared_scripts = {
        obj.path_id: obj.read_typetree().get("m_ClassName", "")
        for obj in shared0.objects
        if obj.type.name == "MonoScript"
    }

    env = UnityPy.load(str(root / "mainData"))
    for obj in env.objects:
        if obj.type.name == "BuildSettings":
            scenes = obj.read_typetree()["levels"]
            break

    levels = []
    for index, scene in enumerate(scenes):
        path = root / f"level{index}"
        if not path.exists():
            continue
        refs = {}
        for raw, externals in manager_raws(root, path, shared_scripts):
            for hit in dataset_refs(raw, externals, known):
                refs[(hit["file"], hit["path_id"])] = hit["offset"]
        entry = {"index": index, "scene": scene, "datasets": []}
        for (file_name, path_id), offset in sorted(refs.items()):
            units = datasets.parse_units(known[file_name][path_id])
            kinds = {}
            for unit in units:
                name = names.get(unit["partType"], f"#{unit['partType']}")
                kinds[name] = kinds.get(name, 0) + 1
            entry["datasets"].append(
                {
                    "file": file_name,
                    "path_id": path_id,
                    "offset": offset,
                    "parts": len(units),
                    "kinds": kinds,
                    "contain": {name: kinds[name] for name in contain if kinds.get(name)},
                }
            )
        levels.append(entry)

    matched = [entry for entry in levels if entry["datasets"]]
    return {
        "oracle": oracle,
        "levels": len(levels),
        "levels_with_datasets": len(matched),
        "contain": contain,
        "hits": [
            {
                "index": entry["index"],
                "scene": entry["scene"],
                "datasets": [d for d in entry["datasets"] if d["contain"]],
            }
            for entry in matched
            if any(d["contain"] for d in entry["datasets"])
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--oracle", default=DEFAULT_ORACLE)
    parser.add_argument("--contain", default="Sandbag,Rope")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    contain = [item.strip() for item in args.contain.split(",") if item.strip()]
    result = scan(args.oracle, contain)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    print(f"{result['oracle']}: {result['levels']} levels, {result['levels_with_datasets']} reference a dataset")
    for name in contain:
        count = sum(1 for hit in result["hits"] for d in hit["datasets"] if d["contain"].get(name))
        print(f"  {name}: in {count} level(s)")
    for hit in result["hits"][:10]:
        print(f"  level{hit['index']} {hit['scene']}: {[d['contain'] for d in hit['datasets']]}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())