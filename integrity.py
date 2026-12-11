#!/usr/bin/env python3
"""Record SHA-256 hashes for a folder and later check whether anything changed.

Two commands:

    python3 integrity.py baseline <folder> -o baseline.json
    python3 integrity.py verify   <folder> -f baseline.json

`verify` exits 0 when every file still matches, 1 when files were modified,
added or removed, and 2 on a usage or input error. Everything is local: no
network calls, no external packages, no writes outside the baseline file.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_EXCLUDES = ("__pycache__/*", "*.pyc", ".git/*")
CHUNK_SIZE = 1 << 20
BASELINE_VERSION = 1


def hash_file(path: Path) -> str:
    """Return the SHA-256 hex digest of a file, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_excluded(relative: str, patterns: tuple[str, ...]) -> bool:
    """True when a relative path matches any exclude pattern."""
    parts = relative.split("/")
    for pattern in patterns:
        if fnmatch.fnmatch(relative, pattern):
            return True
        if fnmatch.fnmatch(parts[-1], pattern):
            return True
        if any(fnmatch.fnmatch(part, pattern) for part in parts):
            return True
    return False


def scan(folder: Path, excludes: tuple[str, ...], skip: Path | None = None) -> dict[str, dict]:
    """Hash every file under `folder` and return {relative path: details}."""
    if not folder.is_dir():
        raise ValueError(f"{folder} is not a folder")

    skip_resolved = skip.resolve() if skip else None
    files: dict[str, dict] = {}
    for path in sorted(folder.rglob("*")):
        if not path.is_file():
            continue
        if skip_resolved and path.resolve() == skip_resolved:
            continue
        relative = path.relative_to(folder).as_posix()
        if is_excluded(relative, excludes):
            continue
        files[relative] = {"sha256": hash_file(path), "size": path.stat().st_size}
    return files


def write_baseline(folder: Path, files: dict[str, dict], destination: Path) -> None:
    payload = {
        "version": BASELINE_VERSION,
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "root": str(folder),
        "file_count": len(files),
        "files": files,
    }
    destination.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_baseline(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "files" not in data:
        raise ValueError(f"{path} is not a baseline file made by this tool")
    if data.get("version") != BASELINE_VERSION:
        raise ValueError(f"{path} uses baseline version {data.get('version')}, expected {BASELINE_VERSION}")
    return data


def compare(baseline: dict, current: dict[str, dict]) -> dict:
    """Compare the recorded hashes against the current ones."""
    old = baseline["files"]
    modified = sorted(path for path in old.keys() & current.keys() if old[path]["sha256"] != current[path]["sha256"])
    added = sorted(current.keys() - old.keys())
    missing = sorted(old.keys() - current.keys())
    return {
        "unchanged": len(old.keys() & current.keys()) - len(modified),
        "modified": modified,
        "added": added,
        "missing": missing,
        "ok": not (modified or added or missing),
    }


def format_result(baseline_path: Path, baseline: dict, result: dict) -> str:
    lines = [
        f"Baseline: {baseline_path} ({baseline.get('file_count', 0)} files, created {baseline.get('created_at', 'unknown')})",
        f"Unchanged: {result['unchanged']}",
        f"Modified:  {len(result['modified'])}",
    ]
    lines += [f"  {path}" for path in result["modified"]]
    lines.append(f"Missing:   {len(result['missing'])}")
    lines += [f"  {path}" for path in result["missing"]]
    lines.append(f"Added:     {len(result['added'])}")
    lines += [f"  {path}" for path in result["added"]]
    lines.append("")
    lines.append("RESULT: OK - every file matches the baseline" if result["ok"]
                 else "RESULT: CHANGED - the folder no longer matches the baseline")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Local SHA-256 file integrity checker.")
    sub = parser.add_subparsers(dest="command", required=True)

    baseline_cmd = sub.add_parser("baseline", help="record hashes for a folder")
    baseline_cmd.add_argument("folder", type=Path)
    baseline_cmd.add_argument("-o", "--output", type=Path, default=Path("baseline.json"),
                              help="where to write the baseline (default baseline.json)")
    baseline_cmd.add_argument("--exclude", action="append", default=None,
                              help="glob to skip; repeatable (default: __pycache__/*, *.pyc, .git/*)")

    verify_cmd = sub.add_parser("verify", help="check a folder against a baseline")
    verify_cmd.add_argument("folder", type=Path)
    verify_cmd.add_argument("-f", "--file", type=Path, default=Path("baseline.json"),
                            help="baseline file to check against (default baseline.json)")
    verify_cmd.add_argument("--exclude", action="append", default=None,
                            help="glob to skip; repeatable (default: __pycache__/*, *.pyc, .git/*)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    excludes = tuple(args.exclude) if args.exclude else DEFAULT_EXCLUDES

    if args.command == "baseline":
        try:
            files = scan(args.folder, excludes, skip=args.output)
            write_baseline(args.folder, files, args.output)
        except (OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        print(f"Baseline written to {args.output} with {len(files)} file(s).")
        return 0

    try:
        baseline = read_baseline(args.file)
        current = scan(args.folder, excludes, skip=args.file)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    result = compare(baseline, current)
    print(format_result(args.file, baseline, result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
