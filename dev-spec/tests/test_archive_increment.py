from __future__ import annotations

import importlib.util
import json
import shutil
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
import copy


ROOT = Path(__file__).resolve().parents[1]


def load_archive():
    path = ROOT / "scripts" / "archive_rule_increment.py"
    spec = importlib.util.spec_from_file_location("archive_rule_increment", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ArchiveRuleIncrementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = load_archive()

    def test_same_identity_and_content_is_an_equivalent_replay(self):
        directory = self._directory()
        first, path = self.archive.allocate_archive(directory, "ARCH-001", {"rule": "v1"})
        second, replay_path = self.archive.allocate_archive(directory, "ARCH-001", {"rule": "v1"})
        self.assertEqual(first, "allocated")
        self.assertEqual(second, "replayed")
        self.assertEqual(path, replay_path)

    def test_same_identity_with_different_content_is_a_conflict(self):
        directory = self._directory()
        self.archive.allocate_archive(directory, "ARCH-001", {"rule": "v1"})
        with self.assertRaisesRegex(ValueError, "different content"):
            self.archive.allocate_archive(directory, "ARCH-001", {"rule": "v2"})

    def test_archive_identity_cannot_escape_directory(self):
        directory = self._directory()
        for identity in ("../outside", "..\\outside", "bad/name", ""):
            with self.subTest(identity=identity):
                with self.assertRaises(ValueError):
                    self.archive.allocate_archive(directory, identity, {})

    def test_pending_archive_identity_is_deterministic_and_binding_specific(self):
        increment = {
            "id": "RULEINC-PENDING-001",
            "version": 1,
            "change": "CHG-PENDING-001",
            "base": {"repository": "example/project", "commit": "a" * 40, "rule_library_version": "rules-v3"},
            "candidate": {"id": "build-001", "version": "candidate-v1"},
        }
        first = self.archive.derive_pending_archive_id(increment)
        self.assertEqual(first, self.archive.derive_pending_archive_id(copy.deepcopy(increment)))
        self.assertRegex(first, r"^ARCH-[A-F0-9]{24}$")
        for path, value in (
            (("candidate", "version"), "candidate-v2"),
            (("base", "commit"), "b" * 40),
            (("version",), 2),
        ):
            with self.subTest(path=path):
                changed = copy.deepcopy(increment)
                target = changed
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value
                self.assertNotEqual(first, self.archive.derive_pending_archive_id(changed))

    def test_automatic_archive_identity_requires_a_pending_change(self):
        increment = {
            "id": "RULEINC-001", "version": 1, "change": "CHG-001",
            "base": {"repository": "example/project", "commit": "a" * 40, "rule_library_version": "rules-v3"},
            "candidate": {"id": "build-001", "version": "candidate-v1"},
        }
        with self.assertRaisesRegex(ValueError, "CHG-PENDING"):
            self.archive.derive_pending_archive_id(increment)

    def test_pending_baseline_identity_uses_existing_system_binding(self):
        increment = {
            "id": "RULEINC-PENDING-001", "version": 1, "change": "CHG-PENDING-001",
            "base": {"repository": "example/project", "commit": "a" * 40, "rule_library_version": "rules-v3"},
            "work_kind": "baseline",
            "baseline": {"system_version": "release-v1", "authority_ref": "POLICY-1@v1", "evidence_refs": ["HIST-1@v1"]},
        }
        first = self.archive.derive_pending_archive_id(increment)
        self.assertEqual(first, self.archive.derive_pending_archive_id(copy.deepcopy(increment)))
        increment["baseline"]["system_version"] = "release-v2"
        self.assertNotEqual(first, self.archive.derive_pending_archive_id(increment))
        increment["baseline"]["system_version"] = ""
        with self.assertRaisesRegex(ValueError, "system_version"):
            self.archive.derive_pending_archive_id(increment)

    def test_pending_archive_id_does_not_escape_directory(self):
        directory = self._directory()
        increment = {
            "id": "RULEINC-PENDING-001",
            "version": 1,
            "change": "CHG-PENDING-001",
            "base": {"repository": "example/project", "commit": "a" * 40, "rule_library_version": "rules-v3"},
            "candidate": {"id": "build-001", "version": "candidate-v1"},
        }
        archive_id = self.archive.derive_pending_archive_id(increment)
        result, path = self.archive.allocate_archive(directory, archive_id, {"archive": "pending"})
        self.assertEqual(result, "allocated")
        self.assertEqual(path.parent, directory)

    def test_concurrent_equivalent_writes_publish_one_complete_file(self):
        directory = self._directory()

        def allocate():
            return self.archive.allocate_archive(directory, "ARCH-CONCURRENT", {"rule": "stable"})

        with ThreadPoolExecutor(max_workers=8) as executor:
            results = list(executor.map(lambda _: allocate(), range(24)))
        self.assertEqual(sum(result == "allocated" for result, _ in results), 1)
        self.assertEqual(sum(result == "replayed" for result, _ in results), 23)
        path = directory / "ARCH-CONCURRENT.json"
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"rule": "stable"})
        self.assertEqual(list(directory.glob(".*.tmp")), [])

    def test_concurrent_conflicts_leave_only_the_winning_document(self):
        directory = self._directory()

        def allocate(index):
            try:
                return self.archive.allocate_archive(
                    directory, "ARCH-CONFLICT", {"rule": f"v{index}"}
                )[0]
            except ValueError as exc:
                self.assertIn("different content", str(exc))
                return "conflict"

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(allocate, (1, 2)))
        self.assertEqual(sorted(results), ["allocated", "conflict"])
        winner = json.loads((directory / "ARCH-CONFLICT.json").read_text(encoding="utf-8"))
        self.assertIn(winner, ({"rule": "v1"}, {"rule": "v2"}))
        self.assertEqual(list(directory.glob(".*.tmp")), [])

    def test_write_failure_leaves_no_final_or_temporary_file(self):
        directory = self._directory()
        with patch.object(self.archive.os, "fsync", side_effect=OSError("disk full")):
            with self.assertRaisesRegex(ValueError, "unable to publish archive"):
                self.archive.allocate_archive(directory, "ARCH-FAILED", {"rule": "v1"})
        self.assertEqual(list(directory.iterdir()), [])

    def _directory(self) -> Path:
        base = ROOT / ".tmp-archive-tests"
        base.mkdir(parents=True, exist_ok=True)
        directory = base / uuid.uuid4().hex
        directory.mkdir()
        self.addCleanup(self._cleanup, directory)
        return directory

    @staticmethod
    def _cleanup(directory: Path):
        shutil.rmtree(directory, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
