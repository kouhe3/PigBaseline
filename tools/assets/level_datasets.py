#!/usr/bin/env python3
"""Level -> contraption dataset mapping (authoritative, via AssetRipper export).

The generated TypeTree does not match the 1.0 `LevelManager` layout, so reading
`m_prebuiltContraption` / `m_oneStarContraption` straight from the assets is
unreliable (a raw PPtr scan matched the neighbouring level's dataset). The
values therefore come from an AssetRipper export of the same oracle:

  AssetRipper.GUI.Free --headless --port 5599
  curl -X POST :5599/LoadFolder -d path=<oracle/bp-1.1.0-pc>
  curl -X POST :5599/Export/UnityProject -d path=<probe/ar11/export>

The export stays in `probe/` (gitignored); the resulting table is the fixture.

Run:
  python tools/assets/level_datasets.py --export probe/ar/export/ExportedProject/Assets --write-fixture
  python tools/assets/level_datasets.py --oracle bp-1.1.0-pc --export probe/ar11/export/ExportedProject/Assets --write-fixture
  python tools/assets/level_datasets.py --check
  python tools/assets/level_datasets.py --json
"""

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FIXTURE_DIR = REPO / "tools" / "fixtures"
REGISTRY = REPO / "tools" / "oracle" / "registry.json"
DEFAULT_ORACLE = "bp-1.0.0-pc"
GUID = re.compile(r"guid:\s*([0-9a-f]{32})")


def oracle_main(oracle):
    return REPO / "oracle" / oracle / "BadPiggies_Data" / "mainData"


def fixture_for(oracle):
    """bp-1.0.0-pc -> bp-1.0-level-datasets.json, bp-1.1.0-pc -> bp-1.1-..."""
    version = json.loads(REGISTRY.read_text(encoding="utf-8"))[oracle]["version"]
    short = version[:-2] if version.endswith(".0") else version
    return FIXTURE_DIR / f"bp-{short}-level-datasets.json"


def scene_names(main_data):
    import UnityPy

    env = UnityPy.load(str(main_data))
    for obj in env.objects:
        if obj.type.name == "BuildSettings":
            return obj.read_typetree().get("levels", [])
    return []


def guid_map(text_asset_dir):
    out = {}
    for meta in sorted(text_asset_dir.glob("*.txt.meta")):
        match = GUID.search(meta.read_text(encoding="utf-8", errors="replace"))
        if match:
            out[match.group(1)] = meta.name[: -len(".meta")]
    return out


def field(text, name):
    match = re.search(name + r":\s*\{([^}]*)\}", text)
    if not match:
        return None
    guid = GUID.search(match.group(1))
    return guid.group(1) if guid else None


def parts_of(path):
    text = path.read_text(encoding="utf-8", errors="replace")
    total = len(re.findall(r"<ContraptionDatasetUnit ", text))
    sandbag = len(re.findall(r'partType="(9|11|12)"', text))
    return total, sandbag


def build(export_assets, oracle):
    assets = Path(export_assets)
    text_assets = assets / "TextAsset"
    names = guid_map(text_assets)
    index_of = {Path(scene).stem: index for index, scene in enumerate(scene_names(oracle_main(oracle)))}

    levels = []
    for scene in sorted(assets.glob("Scenes/**/*.unity")):
        text = scene.read_text(encoding="utf-8", errors="replace")
        prebuilt = field(text, "m_prebuiltContraption")
        one_star = field(text, "m_oneStarContraption")
        if not prebuilt and not one_star:
            continue
        entry = {
            "index": index_of.get(scene.stem),
            "scene": scene.stem,
            "prebuilt": names.get(prebuilt) if prebuilt else None,
            "one_star": names.get(one_star) if one_star else None,
            "parts": 0,
            "sandbag": 0,
        }
        for guid in (prebuilt, one_star):
            if guid and names.get(guid):
                total, sandbag = parts_of(text_assets / names[guid])
                entry["parts"] += total
                entry["sandbag"] += sandbag
        levels.append(entry)
    levels.sort(key=lambda item: (item["index"] is None, item["index"]))
    return {
        "source": f"AssetRipper 2.0.0 export of oracle/{oracle} (ExportedProject/Assets/Scenes + TextAsset)",
        "levels": levels,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--export", help="ExportedProject/Assets from an AssetRipper export")
    parser.add_argument("--oracle", default=DEFAULT_ORACLE, help="oracle id under oracle/")
    parser.add_argument("--fixture", type=Path, help="fixture path (default: bp-<version>-level-datasets.json)")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--write-fixture", action="store_true")
    args = parser.parse_args()

    fixture = args.fixture or fixture_for(args.oracle)

    if args.export:
        actual = build(args.export, args.oracle)
        if args.write_fixture:
            fixture.write_text(
                json.dumps(actual, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
            )
            print(f"WROTE {fixture}")
        if args.json:
            print(json.dumps(actual, ensure_ascii=False, indent=2))
        if args.check:
            expected = json.loads(fixture.read_text(encoding="utf-8"))
            if actual != expected:
                print("FAIL level dataset mismatch")
                return 1
            print(f"PASS level datasets ({len(actual['levels'])} levels)")
        return 0

    expected = json.loads(fixture.read_text(encoding="utf-8"))
    if args.json:
        print(json.dumps(expected, ensure_ascii=False, indent=2))
    if args.check:
        sandbag = [item for item in expected["levels"] if item["sandbag"]]
        print(f"PASS level datasets ({len(expected['levels'])} levels, {len(sandbag)} with sandbag)")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())