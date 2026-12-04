#!/usr/bin/env python3
"""Parse the 1.0 GameData MonoBehaviour with the real Unity 3.5 GUIStyle layout.

Run:
  uv run --no-project --with UnityPy python tools/assets/gamedata.py --check
  ... --json
  ... --write-fixture
  ... --selftest

The field list mirrors Rovio's serialized layout: that part is Rovio's, not
MIT. See NOTICE.md.
"""
import argparse
import copy
import json
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEFAULT_ORACLE = "bp-1.0.0-pc"
ASSET = "sharedassets0.assets"
FIXTURE = REPO / "tools" / "fixtures" / "bp-1.0-gamedata.json"
PPTR_NAMES = [
    "m_particles",
    "m_ballonParticles",
    "m_dustParticles",
    "m_constructionParticles",
    "m_constructionUIPrefab",
    "m_contraptionPrefab",
    "m_blueprintPrefab",
    "m_hudPrefab",
    "m_krakSprite",
    "m_snapSprite",
    "m_font",
    "m_audioAmbience",
]
JOINTS = [
    "m_jointConnectionStrengthWeak",
    "m_jointConnectionStrengthNormal",
    "m_jointConnectionStrengthHigh",
    "m_jointConnectionStrengthExtreme",
]


def align4(value):
    return (value + 3) & ~3


class Reader:
    def __init__(self, raw):
        self.raw = raw
        self.off = 0

    def take(self, size):
        start = self.off
        self.off += size
        if self.off > len(self.raw):
            raise EOFError(f"read past end at {start:#x}")
        return self.raw[start:self.off]

    def u8(self):
        return self.take(1)[0]

    def i32(self):
        return struct.unpack("<i", self.take(4))[0]

    def f32(self):
        return struct.unpack("<f", self.take(4))[0]

    def pptr(self):
        return {"file_id": self.i32(), "path_id": self.i32()}

    def string(self):
        size = self.i32()
        data = self.take(size).decode("utf-8", "replace")
        self.off = align4(self.off)
        return data

    def bool4(self):
        value = bool(self.u8())
        self.off = align4(self.off)
        return value

    def vec2(self):
        return {"x": self.f32(), "y": self.f32()}


def find_gamedata(env):
    scripts = {}
    for obj in env.objects:
        if obj.type.name == "MonoScript":
            try:
                scripts[obj.path_id] = obj.read_typetree().get("m_ClassName", "")
            except Exception:
                pass
    for obj in env.objects:
        if obj.type.name != "MonoBehaviour":
            continue
        raw = obj.get_raw_data()
        file_id, path_id = struct.unpack("<ii", raw[12:20])
        if file_id == 0 and scripts.get(path_id) == "GameData":
            return obj
    raise SystemExit("GameData MonoBehaviour not found")


def parse(raw):
    r = Reader(raw)
    out = {}
    out["m_GameObject"] = r.pptr()
    out["m_Enabled"] = r.u8()
    r.off = align4(r.off)
    out["m_Script"] = r.pptr()
    out["m_Name"] = r.string()
    out["m_ghostFeatureEnabled"] = r.bool4()

    style = {}
    style["m_Name"] = r.string()
    style["states"] = [{"m_Background": r.pptr(), "m_TextColor": {"r": r.f32(), "g": r.f32(), "b": r.f32(), "a": r.f32()}} for _ in range(8)]
    style["m_Border"] = [r.i32() for _ in range(4)]
    style["m_Padding"] = [r.i32() for _ in range(4)]
    style["m_Margin"] = [r.i32() for _ in range(4)]
    style["m_Overflow"] = [r.i32() for _ in range(4)]
    style["m_Font"] = r.pptr()
    style["m_ImagePosition"] = r.i32()
    style["m_Alignment"] = r.i32()
    style["m_WordWrap"] = r.bool4()
    style["m_TextClipping"] = r.i32()
    style["m_ContentOffset"] = r.vec2()
    style["m_ClipOffset"] = r.vec2()
    style["m_FixedWidth"] = r.f32()
    style["m_FixedHeight"] = r.f32()
    style["m_FontSize"] = r.i32()
    style["m_FontStyle"] = r.i32()
    style["m_StretchWidth"] = r.bool4()
    style["m_StretchHeight"] = r.bool4()
    out["m_buttonStyle"] = style

    out["refs"] = {name: r.pptr() for name in PPTR_NAMES}
    out["joints"] = {name: r.f32() for name in JOINTS}
    out["_end_offset"] = r.off
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--oracle", default=DEFAULT_ORACLE)
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--write-fixture", action="store_true")
    args = parser.parse_args()

    import UnityPy

    data_dir = REPO / "oracle" / args.oracle / "BadPiggies_Data"
    env = UnityPy.load(str(data_dir / ASSET))
    obj = find_gamedata(env)
    actual = parse(obj.get_raw_data())

    if args.json:
        print(json.dumps(actual, ensure_ascii=False, indent=2))

    if args.write_fixture:
        args.fixture.parent.mkdir(parents=True, exist_ok=True)
        tmp = args.fixture.with_suffix(args.fixture.suffix + ".tmp")
        tmp.write_text(json.dumps(actual, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        tmp.replace(args.fixture)
        print(f"WROTE {args.fixture}")

    if args.check or args.selftest:
        expected = json.loads(args.fixture.read_text(encoding="utf-8"))
        if actual != expected:
            print("FAIL gamedata fixture mismatch")
            return 1
        print(f"PASS gamedata (end {actual['_end_offset']:#x})")

    if args.selftest:
        again = parse(find_gamedata(UnityPy.load(str(data_dir / ASSET))).get_raw_data())
        if again != actual:
            print("SELFTEST FAIL: two parses differ")
            return 1
        mutated = copy.deepcopy(expected)
        mutated["joints"]["m_jointConnectionStrengthWeak"] += 1
        if mutated == actual:
            print("SELFTEST FAIL: negative case did not diverge")
            return 1
        print("SELFTEST OK")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
