#!/usr/bin/env python3
"""Download and extract green oracles into oracle/<id>/.

Run:
  python tools/oracle/fetch.py --list
  python tools/oracle/fetch.py --id bp-1.5.1-pc
  python tools/oracle/fetch.py --id bp-1.3.0-pc --allow-exec
  python tools/oracle/fetch.py --id bp-1.5.1-pc --dry-run
"""

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    DOWNLOADS,
    ORACLE_ROOT,
    download,
    load_registry,
    oracle_dir,
    run,
    seven_zip,
)


def find_one(root, name):
    matches = sorted(Path(root).rglob(name))
    if not matches:
        raise SystemExit(f"missing {name} under {root}")
    return matches[0]


def prepare_dest(oid, force):
    dest = oracle_dir(oid)
    if dest.exists() and any(dest.iterdir()):
        if not force:
            raise SystemExit(f"{dest} is not empty; use --force")
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    return dest


def copy_game(src, dest, drop):
    src = Path(src)
    for child in src.iterdir():
        if child.name in {"$PLUGINSDIR", *drop}:
            continue
        target = dest / child.name
        if child.is_dir():
            shutil.copytree(child, target)
        else:
            shutil.copy2(child, target)


def fetch_nsis_rar(oid, entry, force):
    archive = download(
        entry["url"], DOWNLOADS / oid / entry["archive_file"], entry.get("archive_sha256")
    )
    rar_dir = DOWNLOADS / oid / "rar"
    if rar_dir.exists():
        shutil.rmtree(rar_dir)
    run([seven_zip(), "x", "-y", f"-o{rar_dir}", str(archive)])
    setup = find_one(rar_dir, "Setup.exe")
    nsis_dir = DOWNLOADS / oid / "nsis"
    if nsis_dir.exists():
        shutil.rmtree(nsis_dir)
    run([seven_zip(), "x", "-y", f"-o{nsis_dir}", str(setup)])
    game = find_one(nsis_dir, "BadPiggies.exe").parent
    dest = prepare_dest(oid, force)
    copy_game(game, dest, entry.get("drop", []))
    return dest


def fetch_advanced_installer(oid, entry, force, allow_exec):
    if not allow_exec:
        raise SystemExit("refusing to execute the installer; pass --allow-exec")
    archive = download(
        entry["url"], DOWNLOADS / oid / entry["archive_file"], entry.get("archive_sha256")
    )
    extract_dir = DOWNLOADS / oid / "extract"
    if extract_dir.exists():
        shutil.rmtree(extract_dir)
    extract_dir.mkdir(parents=True)
    run([str(archive), "/extract"], cwd=extract_dir)
    game = find_one(extract_dir, "BadPiggies.exe").parent
    dest = prepare_dest(oid, force)
    copy_game(game, dest, entry.get("drop", []))
    return dest


def fetch_rar_advanced_installer(oid, entry, force, allow_exec):
    """RAR wrapping an Advanced Installer exe; /extract writes next to the exe."""
    if not allow_exec:
        raise SystemExit("refusing to execute the installer; pass --allow-exec")
    archive = download(
        entry["url"], DOWNLOADS / oid / entry["archive_file"], entry.get("archive_sha256")
    )
    rar_dir = DOWNLOADS / oid / "rar"
    if rar_dir.exists():
        shutil.rmtree(rar_dir)
    run([seven_zip(), "x", "-y", f"-o{rar_dir}", str(archive)])
    installers = [p for p in rar_dir.rglob("*.exe") if "crack" not in str(p.parent).lower()]
    if not installers:
        raise SystemExit(f"no installer exe under {rar_dir}")
    exe = sorted(installers)[0]
    run([str(exe), "/extract"], cwd=exe.parent)
    game = find_one(exe.parent, "BadPiggies.exe").parent
    dest = prepare_dest(oid, force)
    copy_game(game, dest, entry.get("drop", []))
    return dest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--id")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--allow-exec", action="store_true")
    args = parser.parse_args()

    registry = load_registry()
    if args.list:
        for oid, entry in sorted(registry.items()):
            print(f"{oid}\t{entry['version']}\t{entry['engine']}\t{entry['acquire']}")
        return 0
    if not args.id or args.id not in registry:
        raise SystemExit(f"unknown oracle id: {args.id}")

    entry = registry[args.id]
    if args.dry_run:
        print(f"{args.id}: {entry['acquire']}")
        print(f"  url: {entry['url']}")
        print(f"  archive: {entry['archive_file']} sha256={entry.get('archive_sha256')}")
        print(f"  dest: {oracle_dir(args.id)}")
        print(f"  drop: {entry.get('drop', [])}")
        if entry["acquire"] in ("advanced-installer", "rar-advanced-installer"):
            print("  exec: <archive> /extract")
        else:
            print("  extract: 7z rar -> 7z Setup.exe")
        return 0

    if entry["acquire"] == "nsis-rar":
        dest = fetch_nsis_rar(args.id, entry, args.force)
    elif entry["acquire"] == "advanced-installer":
        dest = fetch_advanced_installer(args.id, entry, args.force, args.allow_exec)
    elif entry["acquire"] == "rar-advanced-installer":
        dest = fetch_rar_advanced_installer(args.id, entry, args.force, args.allow_exec)
    else:
        raise SystemExit(f"unknown acquire method: {entry['acquire']}")
    print(f"OK {args.id} -> {dest}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())

