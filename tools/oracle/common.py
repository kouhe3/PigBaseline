#!/usr/bin/env python3
"""Shared helpers for the green oracle workflow."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ORACLE_ROOT = REPO / "oracle"
MANIFEST_DIR = REPO / "docs" / "oracles"
REGISTRY_PATH = Path(__file__).resolve().parent / "registry.json"
DOWNLOADS = REPO / "probe" / "downloads"
DEFAULT_SKIP = ["**/output_log.txt"]


def load_registry():
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))


def oracle_dir(oid):
    return ORACLE_ROOT / oid


def manifest_path(oid):
    return MANIFEST_DIR / f"{oid}.json"


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def scan(root, skip=()):
    root = Path(root)
    patterns = list(DEFAULT_SKIP) + list(skip)
    out = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if any(fnmatch.fnmatch(rel, pattern) for pattern in patterns):
            continue
        out[rel] = {"size": path.stat().st_size, "sha256": sha256(path)}
    return out


def compare(actual, expected):
    return [
        key
        for key in sorted(set(actual) | set(expected))
        if actual.get(key) != expected.get(key)
    ]


def write_json_atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    tmp.replace(path)


def load_manifest(oid):
    path = manifest_path(oid)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def seven_zip():
    return os.environ.get("SEVEN_ZIP", r"C:\Program Files\7-Zip-Zstandard\7z.exe")


def run(cmd, cwd=None, timeout=None):
    return subprocess.run(
        cmd,
        cwd=cwd,
        timeout=timeout,
        check=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def download(url, dest, expected_sha=None):
    dest = Path(dest)
    if dest.exists() and expected_sha and sha256(dest) == expected_sha:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    run(["curl", "-L", "--fail", "--retry", "3", "-o", str(dest), url])
    if expected_sha and sha256(dest) != expected_sha:
        raise SystemExit(f"archive hash mismatch: {dest}")
    return dest

