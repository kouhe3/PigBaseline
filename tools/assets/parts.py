#!/usr/bin/env python3
"""Extract Part_* prefabs from the 1.0 sharedassets0 file.
Run:
  uv run --no-project --with UnityPy --with TypeTreeGeneratorAPI python tools/assets/parts.py --check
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
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEFAULT_ORACLE = "bp-1.0.0-pc"
DEFAULT_ASSET = "BadPiggies_Data/sharedassets0.assets"
FIXTURE = REPO / "tools" / "fixtures" / "bp-1.0-parts.json"
FIELDS = [
    "m_coordX",
    "m_coordY",
    "m_mass",
    "m_interactiveRadius",
    "m_breakVelocity",
    "m_powerConsumption",
    "m_enginePower",
    "m_ZOffset",
    "audioMaterial",
    "m_partType",
    "m_autoAlign",
    "m_jointConnectionStrength",
    "m_jointConnectionType",
    "m_jointConnectionDirection",
    "m_customJointConnectionDirection",
    "m_static",
]
COLLIDER_TYPES = {"BoxCollider", "SphereCollider", "CapsuleCollider", "MeshCollider"}
CLASS_FIELDS = {
    "FanPropeller": ["m_force", "m_defaultSpeed", "m_forceDirection", "m_isRotor"],
    "MotorWheel": ["m_force"],
    "Rocket": ["m_boostForce", "m_ignitionTime", "m_boostDuration", "m_boostEndDuration", "m_maximumSpeed", "m_direction"],
    "Bellows": ["m_boostForce", "m_direction"],
    "TNT": ["m_explosionImpulse", "m_explosionRadius", "m_triggerSpeed"],
    "Spring": ["m_endPointPrefab"],
    "Balloon": ["m_force", "m_maximumSpeed", "m_inWorldCoordinates", "m_direction", "m_numberOfBalloons"],
}


def read_scripts(env):
    scripts = {}
    for obj in env.objects:
        if obj.type.name != "MonoScript":
            continue
        try:
            scripts[obj.path_id] = obj.read_typetree().get("m_ClassName", "")
        except Exception:
            pass
    return scripts


def script_name(obj, scripts):
    raw = obj.get_raw_data()
    file_id, path_id = struct.unpack("<ii", raw[12:20])
    if file_id != 0:
        return None
    return scripts.get(path_id)


def collect(env, tg):
    objs = {obj.path_id: obj for obj in env.objects}
    scripts = read_scripts(env)
    trees = {}

    def tree(cls):
        if cls not in trees:
            trees[cls] = tg.get_nodes_up("Assembly-CSharp", cls)
        return trees[cls]

    def components(go):
        data = go.read_typetree()
        out = []
        for _, pptr in data.get("m_Component", []):
            obj = objs.get(pptr.get("m_PathID"))
            if obj is not None:
                out.append(obj)
        return out

    def children(transform):
        data = transform.read_typetree()
        out = []
        for pptr in data.get("m_Children", []):
            obj = objs.get(pptr.get("m_PathID"))
            if obj is not None:
                out.append(obj)
        return out

    materials = {}
    for obj in env.objects:
        if obj.type.name != "PhysicMaterial":
            continue
        data = obj.read_typetree()
        materials[obj.path_id] = {
            "name": data.get("m_Name", ""),
            "dynamicFriction": data.get("dynamicFriction"),
            "staticFriction": data.get("staticFriction"),
            "bounciness": data.get("bounciness"),
            "frictionCombine": data.get("frictionCombine"),
            "bounceCombine": data.get("bounceCombine"),
        }

    def material_of(pptr):
        return materials.get((pptr or {}).get("m_PathID"))

    def collider(obj):
        data = obj.read_typetree()
        out = {"type": obj.type.name, "path_id": obj.path_id, "material": material_of(data.get("m_Material"))}
        if obj.type.name == "BoxCollider":
            out.update(size=data.get("m_Size"), center=data.get("m_Center"))
        elif obj.type.name == "SphereCollider":
            out.update(radius=data.get("m_Radius"), center=data.get("m_Center"))
        elif obj.type.name == "CapsuleCollider":
            out.update(
                radius=data.get("m_Radius"),
                height=data.get("m_Height"),
                direction=data.get("m_Direction"),
                center=data.get("m_Center"),
            )
        elif obj.type.name == "MeshCollider":
            out.update(convex=data.get("m_Convex"), mesh=(data.get("m_Mesh") or {}).get("m_PathID"))
        return out

    parts = []
    for go in env.objects:
        if go.type.name != "GameObject":
            continue
        try:
            name = go.read_typetree().get("m_Name", "")
        except Exception:
            continue
        if not name.startswith("Part_"):
            continue
        stack = [go]
        seen = set()
        part = {"name": name, "path_id": go.path_id, "class": None, "fields": None, "colliders": [], "rigidbody": False}
        while stack:
            current = stack.pop()
            if current.path_id in seen:
                continue
            seen.add(current.path_id)
            for comp in components(current):
                if comp.type.name == "MonoBehaviour":
                    cls = script_name(comp, scripts)
                    if cls is None:
                        continue
                    try:
                        data = comp.read_typetree(nodes=tree(cls))
                    except Exception:
                        continue
                    if "m_partType" in data:
                        part["class"] = cls
                        part["fields"] = {field: data.get(field) for field in FIELDS}
                        part["class_fields"] = {field: data.get(field) for field in CLASS_FIELDS.get(cls, [])}
                elif comp.type.name == "Rigidbody":
                    part["rigidbody"] = True
                elif comp.type.name in COLLIDER_TYPES:
                    entry = collider(comp)
                    entry["gameobject"] = current.read_typetree().get("m_Name", "")
                    part["colliders"].append(entry)
                elif comp.type.name == "Transform":
                    stack.extend(children(comp))
        if part["class"] is None:
            continue
        part["colliders"].sort(key=lambda c: (c["type"], c["gameobject"], c["path_id"]))
        parts.append(part)

    parts.sort(key=lambda p: p["name"])
    return {
        "parts": parts,
        "materials": {str(k): v for k, v in sorted(materials.items())},
        "counts": {
            "parts": len(parts),
            "classes": dict(sorted(Counter(p["class"] for p in parts).items())),
            "colliders": dict(sorted(Counter(c["type"] for p in parts for c in p["colliders"]).items())),
            "rigidbody_prefabs": sum(1 for p in parts if p["rigidbody"]),
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--oracle", default=DEFAULT_ORACLE)
    parser.add_argument("--asset", default=DEFAULT_ASSET)
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--write-fixture", action="store_true")
    args = parser.parse_args()

    import UnityPy
    from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator

    data_dir = REPO / "oracle" / args.oracle / "BadPiggies_Data"
    env = UnityPy.load(str(data_dir / Path(args.asset).relative_to("BadPiggies_Data")))
    tg = TypeTreeGenerator("3.5.6f2")
    tg.load_local_dll_folder(str(data_dir / "Managed"))
    actual = collect(env, tg)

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
            print("FAIL parts fixture mismatch")
            return 1
        print(f"PASS parts ({actual['counts']['parts']} prefabs)")

    if args.selftest:
        again = collect(UnityPy.load(str(data_dir / Path(args.asset).relative_to("BadPiggies_Data"))), tg)
        if again != actual:
            print("SELFTEST FAIL: two parses differ")
            return 1
        mutated = copy.deepcopy(expected)
        mutated["counts"]["parts"] += 1
        if mutated == actual:
            print("SELFTEST FAIL: negative case did not diverge")
            return 1
        print("SELFTEST OK")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
