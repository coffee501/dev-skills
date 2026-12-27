#!/usr/bin/env python3
"""Atomically allocate a rule archive and distinguish equivalent replays."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any


SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
PENDING_CHANGE = re.compile(r"^CHG-PENDING-[A-Za-z0-9][A-Za-z0-9._-]*$")


def canonical_content(content: Any) -> bytes:
    return json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def derive_pending_archive_id(increment: Any) -> str:
    """Derive a stable archive identity for a temporary change from its immutable binding."""
    if not isinstance(increment, dict):
        raise ValueError("rule increment must be a JSON object")
    change = increment.get("change")
    if not isinstance(change, str) or not PENDING_CHANGE.fullmatch(change):
        raise ValueError("automatic archive identity requires a CHG-PENDING-* change")
    base = increment.get("base")
    candidate = increment.get("candidate")
    baseline = increment.get("work_kind") == "baseline"
    target = increment.get("baseline") if baseline else candidate
    if not isinstance(base, dict) or not isinstance(target, dict):
        raise ValueError("rule increment requires structured base and candidate or baseline identities")
    source_keys = ("external_snapshot",) if "external_snapshot" in base else ("repository", "commit")
    identity = {
        "base": {key: base.get(key) for key in (*source_keys, "rule_library_version")},
        "rule_increment": {key: increment.get(key) for key in ("id", "version")},
    }
    if baseline:
        if not isinstance(target.get("system_version"), str) or not target["system_version"].strip():
            raise ValueError("baseline requires an existing system_version")
        identity["baseline"] = target
    else:
        identity["candidate"] = {key: candidate.get(key) for key in ("id", "version")}
    digest = hashlib.sha256(canonical_content(identity)).hexdigest().upper()
    return f"ARCH-{digest[:24]}"


def allocate_archive(directory: Path, archive_id: str, content: Any) -> tuple[str, Path]:
    """Return allocated/replayed, path; raise ValueError on malformed or conflicting input."""
    if not SAFE_ID.fullmatch(archive_id):
        raise ValueError("archive identity must be path-safe and non-empty")
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{archive_id}.json"
    payload = canonical_content(content)
    try:
        descriptor, temporary_name = tempfile.mkstemp(prefix=f".{archive_id}.", suffix=".tmp", dir=directory)
    except OSError as exc:
        raise ValueError(f"unable to create temporary archive: {exc}") from exc
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.link(temporary_path, path)
    except FileExistsError:
        try:
            existing = path.read_bytes()
        except OSError as exc:
            raise ValueError(f"unable to read existing archive: {exc}") from exc
        if hashlib.sha256(existing).digest() != hashlib.sha256(payload).digest():
            raise ValueError("archive identity already exists with different content")
        return "replayed", path
    except OSError as exc:
        raise ValueError(f"unable to publish archive: {exc}") from exc
    finally:
        try:
            temporary_path.unlink()
        except OSError:
            pass
    return "allocated", path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("archive_id")
    parser.add_argument("content", type=Path, help="JSON archive content")
    parser.add_argument("--increment", type=Path, help="RULEINC JSON used by archive_id=auto")
    args = parser.parse_args()
    try:
        content = json.loads(args.content.read_text(encoding="utf-8"))
        archive_id = args.archive_id
        if archive_id == "auto":
            if args.increment is None:
                raise ValueError("archive_id=auto requires --increment")
            increment = json.loads(args.increment.read_text(encoding="utf-8"))
            archive_id = derive_pending_archive_id(increment)
        result, path = allocate_archive(args.directory, archive_id, content)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"{result}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
