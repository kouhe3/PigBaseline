#!/usr/bin/env python3
"""Parse the shipped contraption datasets (prebuilt level vehicles).

The game stores them as `TextAsset` XML inside `sharedassets*.assets`, one
`<ContraptionDatasetUnit x y partType rot flipped />` per placed part; the
integer `partType` is `BasePart/PartType` from that build's enum.

Run:
  uv run --no-project --with UnityPy python tools/assets/datasets.py
  ... --contain Sandbag,Rope --json
  ... --oracle bp-1.1.0-pc --contain Rope
  ... --oracle bp-1.1.0-pc --pool

The XML and enum names are Rovio's, not MIT. See NOTICE.md.
"""

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import UnityPy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "il"))
import ilcode  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
DEFAULT_ORACLE = "bp-1.0.0-pc"
ENUM_FIELD = re.compile(
    r"^\s*\.field\s+public\s+static\s+literal\s+valuetype\s+(?P<type>[\w/]+)\s+(?P<name>\w+)\s+=\s+int32\((?P<value>0x[0-9a-fA-F]+|\d+)\)\s*$"
)


def part_types(oracle):
    data_dir = REPO / "oracle" / oracle / "BadPiggies_Data"
    dump = ilcode.ensure_dump(data_dir / "Managed" / "Assembly-CSharp.dll")
    out = {}
    for line in dump.read_text(encoding="utf-8", errors="replace").splitlines():
        match = ENUM_FIELD.match(line)
        if match and match.group("type") == "BasePart/PartType":
            raw = match.group("value")
            out[int(raw, 16) if raw.startswith("0x") else int(raw)] = match.group("name")
    return out


def dataset_assets(data_dir):
    for path in sorted(data_dir.iterdir()):
        if not path.is_file():
            continue
        if not (path.name.startswith("sharedassets") or path.name == "resources.assets"):
            continue
        try:
            env = UnityPy.load(str(path))
        except Exception:
            continue
        for obj in env.objects:
            if obj.type.name != "TextAsset":
                continue
            try:
                text = getattr(obj.read(), "m_Script", "") or ""
            except Exception:
                continue
            if "ContraptionDataset" not in text[:400]:
                continue
            yield path.name, obj.path_id, text


def parse_units(text):
    root = ET.fromstring(text.lstrip("\ufeff"))
    units = []
    for unit in root.iter("ContraptionDatasetUnit"):
        units.append(
            {
                "x": int(unit.get("x", 0)),
                "y": int(unit.get("y", 0)),
                "partType": int(unit.get("partType", 0)),
                "rot": int(unit.get("rot", 0)),
                "flipped": unit.get("flipped", "false") == "true",
            }
        )
    return units


def resource_pool(oracle):
    """`resources.assets` entries `Resources.LoadAll("MenuContraptions")` can return.

    The container lives in `mainData`'s `ResourceManager`, not next to the TextAssets:
    most datasets (level carts) are reachable only through a level index.
    """
    main_data = REPO / "oracle" / oracle / "BadPiggies_Data" / "mainData"
    if not main_data.exists():
        return []
    env = UnityPy.load(str(main_data))
    for obj in env.objects:
        if obj.type.name != "ResourceManager":
            continue
        try:
            tree = obj.read_typetree()
        except Exception:
            continue
        return sorted(
            name for name, _ in tree.get("m_Container", []) if name.lower().startswith("menucontraptions/")
        )
    return []


def scan(oracle, contain):
    data_dir = REPO / "oracle" / oracle / "BadPiggies_Data"
    names = part_types(oracle)
    datasets = []
    for file_name, path_id, text in dataset_assets(data_dir):
        units = parse_units(text)
        kinds = Counter(names.get(unit["partType"], f"#{unit['partType']}") for unit in units)
        datasets.append(
            {
                "file": file_name,
                "path_id": path_id,
                "parts": len(units),
                "kinds": dict(sorted(kinds.items())),
            }
        )
    totals = Counter()
    for entry in datasets:
        totals.update(entry["kinds"])
    hits = [
        {"file": entry["file"], "path_id": entry["path_id"], "counts": {k: entry["kinds"][k] for k in contain if k in entry["kinds"]}}
        for entry in datasets
        if any(name in entry["kinds"] for name in contain)
    ]
    return {
        "oracle": oracle,
        "datasets": len(datasets),
        "parts_total": sum(entry["parts"] for entry in datasets),
        "kinds": dict(sorted(totals.items())),
        "contain": {name: sum(1 for entry in datasets if name in entry["kinds"]) for name in contain},
        "resource_pool": resource_pool(oracle),
        "hits": hits,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--oracle", default=DEFAULT_ORACLE)
    parser.add_argument("--contain", default="Sandbag,Rope")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--pool", action="store_true", help="print the Resources/MenuContraptions names and exit")
    args = parser.parse_args()

    if args.pool:
        pool = resource_pool(args.oracle)
        print(f"{args.oracle}: {len(pool)} Resources/MenuContraptions entries")
        for name in pool:
            print("  " + name)
        return 0

    contain = [item.strip() for item in args.contain.split(",") if item.strip()]
    result = scan(args.oracle, contain)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    print(f"{result['oracle']}: {result['datasets']} datasets, {result['parts_total']} placed parts")
    print(f"  Resources/MenuContraptions: {len(result['resource_pool'])} loadable by name")
    for name in contain:
        print(f"  {name}: in {result['contain'][name]} dataset(s)")
    print("  kinds:", json.dumps(result["kinds"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())