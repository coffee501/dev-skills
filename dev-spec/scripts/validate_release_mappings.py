#!/usr/bin/env python3
"""Validate immutable release-to-rule mappings without inferring a live baseline."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


PROTOCOLS = {"DEV-SUITE-8.0", "DEV-SUITE-8.1"}
COMMIT = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
SNAPSHOT_DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")
SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$")
RULE_REF = re.compile(r"^RULE-[A-Za-z0-9][A-Za-z0-9._-]*@[A-Za-z0-9][A-Za-z0-9._+-]*$")
EVIDENCE_REF = re.compile(r"^[A-Za-z][A-Za-z0-9._:-]*-EVD-[A-Za-z0-9][A-Za-z0-9._-]*@[A-Za-z0-9][A-Za-z0-9._+-]*$")
REQUIRED = {
    "protocol_version", "id", "type", "version", "status", "release", "channel",
    "scope", "rule_scope", "release_evidence", "updated_at",
}


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _timestamp(value: Any) -> bool:
    if not isinstance(value, str) or not TIMESTAMP.fullmatch(value):
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def _refs(value: Any, pattern: re.Pattern[str]) -> bool:
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(item, str) and pattern.fullmatch(item) for item in value)
        and len(value) == len(set(value))
    )


def _scope(value: Any) -> bool:
    return (
        isinstance(value, list)
        and bool(value)
        and all(_text(item) for item in value)
        and len(value) == len(set(value))
    )


def _mapping_errors(document: Any) -> list[str]:
    if not isinstance(document, dict):
        return ["release mapping must be a JSON object"]
    errors: list[str] = []
    missing = sorted(REQUIRED - document.keys())
    if missing:
        errors.append("release mapping missing fields: " + ", ".join(missing))
    if document.get("protocol_version") not in PROTOCOLS:
        errors.append("unsupported release mapping protocol_version")
    if document.get("type") != "release-rule-mapping":
        errors.append("release mapping type must be release-rule-mapping")
    if not _text(document.get("id")) or not SAFE_ID.fullmatch(document.get("id", "")):
        errors.append("release mapping id must be path-safe and non-empty")
    version = document.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version <= 0:
        errors.append("release mapping version must be a positive integer")
    if not _text(document.get("release")):
        errors.append("release must be a non-empty release identity")
    if not _text(document.get("channel")):
        errors.append("channel must be a non-empty deployment channel")
    if not _scope(document.get("scope")):
        errors.append("scope must be a non-empty unique string list")
    has_commit = "rule_commit" in document
    has_snapshot = "external_snapshot" in document
    if has_commit == has_snapshot:
        errors.append("specify exactly one of rule_commit or external_snapshot")
    if has_commit and (not isinstance(document.get("rule_commit"), str) or not COMMIT.fullmatch(document["rule_commit"])):
        errors.append("rule_commit must be an immutable full Git commit SHA")
    if has_snapshot:
        snapshot = document.get("external_snapshot")
        if not isinstance(snapshot, dict) or set(snapshot) != {"system", "locator", "digest"}:
            errors.append("external_snapshot must contain exactly system, locator and digest")
        else:
            if not _text(snapshot.get("system")) or not _text(snapshot.get("locator")):
                errors.append("external_snapshot system and locator must be non-empty strings")
            if not isinstance(snapshot.get("digest"), str) or not SNAPSHOT_DIGEST.fullmatch(snapshot["digest"]):
                errors.append("external_snapshot digest must be sha256: followed by 64 lowercase hex characters")
    if not _refs(document.get("rule_scope"), RULE_REF):
        errors.append("rule_scope must be a non-empty unique list of exact RULE-id@version references")
    if _timestamp(document.get("updated_at")) is False:
        errors.append("updated_at must be an ISO-8601 timestamp with timezone")
    status = document.get("status")
    if status not in {"Confirmed", "Unconfirmed"}:
        errors.append("status must be Confirmed or Unconfirmed")
    if status == "Confirmed" and not _refs(document.get("release_evidence"), EVIDENCE_REF):
        errors.append("Confirmed release mapping requires release evidence")
    elif status == "Unconfirmed" and document.get("release_evidence") != []:
        errors.append("Unconfirmed release mapping requires an empty release_evidence list")
    return errors


def _key(document: dict[str, Any]) -> tuple[str, str, tuple[str, ...]]:
    return (
        str(document.get("release")),
        str(document.get("channel")),
        tuple(sorted(document.get("scope", []))),
    )


def _git_commit_exists(repository: Path, commit: str) -> tuple[bool, str | None]:
    try:
        result = subprocess.run(
            ["git", "-C", str(repository), "cat-file", "-e", f"{commit}^{{commit}}"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        return False, f"unable to execute git: {exc}"
    if result.returncode != 0:
        return False, (result.stderr or result.stdout).strip() or "commit does not exist"
    return True, None


def validate_mappings(
    mappings: list[Any],
    repository: Path,
    *,
    check_commits: bool = True,
) -> list[str]:
    errors: list[str] = []
    valid: list[dict[str, Any]] = []
    for index, mapping in enumerate(mappings):
        mapping_errors = _mapping_errors(mapping)
        errors.extend(f"mapping[{index}]: {error}" for error in mapping_errors)
        if isinstance(mapping, dict) and not mapping_errors:
            valid.append(mapping)
    by_key: dict[tuple[str, str, tuple[str, ...]], list[dict[str, Any]]] = {}
    for mapping in valid:
        by_key.setdefault(_key(mapping), []).append(mapping)
    for key, group in by_key.items():
        canonical: dict[str, Any] | None = None
        for mapping in group:
            if canonical is None:
                canonical = mapping
                continue
            if (
                mapping.get("rule_commit") != canonical.get("rule_commit")
                or mapping.get("external_snapshot") != canonical.get("external_snapshot")
                or set(mapping.get("rule_scope", [])) != set(canonical.get("rule_scope", []))
                or set(mapping.get("release_evidence", [])) != set(canonical.get("release_evidence", []))
                or mapping.get("status") != canonical.get("status")
            ):
                errors.append(
                    "release mapping conflicts for release/channel/scope "
                    + f"{key[0]}/{key[1]}/{','.join(key[2])}"
                )
    if check_commits:
        checked: set[str] = set()
        for mapping in valid:
            commit = mapping.get("rule_commit")
            if not isinstance(commit, str) or commit in checked:
                continue
            checked.add(commit)
            exists, detail = _git_commit_exists(repository, commit)
            if not exists:
                errors.append(f"rule_commit {commit} does not exist in {repository}: {detail}")
    return errors


def release_directory(repository: Path) -> Path:
    root = repository.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("repository must be a directory")
    if ".rules" in root.parts:
        raise ValueError("repository must be the project root, not a .rules subdirectory")
    directory = root / ".rules" / "releases"
    for path in (directory.parent, directory):
        if path.is_symlink() or path.resolve() != path:
            raise ValueError("redirected .rules/releases directory")
    return directory


def check_location(path: Path, directory: Path) -> None:
    if (path.absolute().parent != directory or path.suffix != ".json"
            or path.is_symlink() or path.resolve().parent != directory):
        raise ValueError(f"mapping must be directly under .rules/releases/: {path}")


def check_misplaced(directory: Path) -> None:
    for path in directory.parent.rglob("*.json"):
        if path.parent == directory or path.is_symlink():
            continue
        try:
            doc = json.loads(path.read_text(encoding="utf-8-sig"))
        except (UnicodeError, json.JSONDecodeError):
            continue  # Other artifact types have their own validators.
        if isinstance(doc, dict) and doc.get("type") == "release-rule-mapping":
            check_location(path, directory)


def write_mapping(repository: Path, release_id: str, mapping: Any) -> Path:
    directory = release_directory(repository)
    check_misplaced(directory)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", release_id):
        raise ValueError("invalid release file ID")
    dest = directory / (release_id + ".json")
    check_location(dest, directory)
    existing = {}
    for path in directory.glob("*.json"):
        check_location(path, directory)
        existing[path] = json.loads(path.read_text(encoding="utf-8-sig"))
    errors = validate_mappings([*existing.values(), mapping], repository)
    if errors:
        raise ValueError("; ".join(errors))
    if dest in existing:
        if existing[dest] != mapping:
            raise ValueError(f"immutable mapping already exists: {dest}")
        return dest
    directory.mkdir(parents=True, exist_ok=True)
    with dest.open("x", encoding="utf-8") as stream:
        json.dump(mapping, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    return dest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mappings", type=Path, nargs="*", help="release mapping JSON files")
    parser.add_argument("--write", metavar="RELEASE_ID", help="read JSON from stdin and store in .rules/releases/")
    parser.add_argument("--repository", type=Path, default=Path.cwd(), help="Git repository containing rule commits")
    parser.add_argument("--no-check-commits", action="store_true", help="skip Git object existence checks")
    args = parser.parse_args()
    mappings: list[Any] = []
    try:
        directory = release_directory(args.repository)
        if args.write is not None:
            if args.mappings or args.no_check_commits:
                parser.error("--write requires commit checks and no positional files")
            path = write_mapping(args.repository, args.write, json.loads(sys.stdin.buffer.read()))
            print(path)
            args.mappings = [path]
        if not args.mappings:
            check_misplaced(directory)
        paths = args.mappings or list(directory.glob("*.json"))
        if not paths:
            raise ValueError("no mappings in .rules/releases/")
        for path in paths:
            check_location(path, directory)
            mappings.append(json.loads(path.read_text(encoding="utf-8-sig")))
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"ERROR: unable to read mapping: {exc}", file=sys.stderr)
        return 2
    errors = validate_mappings(mappings, args.repository, check_commits=not args.no_check_commits)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print("valid release-rule mapping structure and bindings")
    if any(isinstance(mapping, dict) and "external_snapshot" in mapping for mapping in mappings):
        print("WARNING: external snapshot existence, content and digest were not verified", file=sys.stderr)
    if not args.no_check_commits:
        print("Git commit existence verified for Git mappings")
    else:
        print("WARNING: Git commit existence was not checked", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
