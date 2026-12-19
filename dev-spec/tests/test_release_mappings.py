from __future__ import annotations

import copy
import importlib.util
import json
import shutil
import subprocess
import unittest
import uuid
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_validator():
    path = ROOT / "scripts" / "validate_release_mappings.py"
    spec = importlib.util.spec_from_file_location("release_mapping_validator", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReleaseMappingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.validator = load_validator()

    def mapping(self, commit=None):
        return {
            "protocol_version": "DEV-SUITE-8.1",
            "id": "RELMAP-001",
            "type": "release-rule-mapping",
            "version": 1,
            "status": "Confirmed",
            "release": "release-v1",
            "channel": "stable",
            "scope": ["all-customers"],
            "rule_commit": commit or "a" * 40,
            "rule_scope": ["RULE-017@v1"],
            "release_evidence": ["REL-EVD-001@v1"],
            "updated_at": "2026-01-01T00:00:00+08:00",
        }

    def test_valid_mapping_accepted_without_git_verification(self):
        self.assertEqual(
            self.validator.validate_mappings([self.mapping()], ROOT, check_commits=False),
            [],
        )

    def test_default_branch_and_symbolic_refs_cannot_stand_in_for_commit(self):
        for commit in ("HEAD", "main", "refs/heads/main", "release-v1", "a" * 39, "A" * 40):
            with self.subTest(commit=commit):
                errors = self.validator.validate_mappings(
                    [self.mapping(commit)], ROOT, check_commits=False
                )
                self.assertTrue(any("rule_commit" in error for error in errors), errors)

    def test_external_snapshot_requires_unambiguous_immutable_identity(self):
        mapping = self.mapping()
        mapping.pop("rule_commit")
        mapping["external_snapshot"] = {
            "system": "rules-registry", "locator": "exports/rules-v1.json", "digest": "sha256:" + "a" * 64,
        }
        self.assertEqual(self.validator.validate_mappings([mapping], ROOT), [])
        for mutation in (
            lambda item: item.update(rule_commit="a" * 40),
            lambda item: item["external_snapshot"].pop("system"),
            lambda item: item["external_snapshot"].update(locator=""),
            lambda item: item["external_snapshot"].update(digest="sha256:" + "a" * 63),
        ):
            with self.subTest(mutation=mutation):
                bad = copy.deepcopy(mapping)
                mutation(bad)
                self.assertTrue(self.validator.validate_mappings([bad], ROOT, check_commits=False))
        missing = self.mapping()
        missing.pop("rule_commit")
        self.assertTrue(self.validator.validate_mappings([missing], ROOT, check_commits=False))

    def test_external_snapshot_conflicts_are_not_silently_merged(self):
        first = self.mapping()
        first.pop("rule_commit")
        first["external_snapshot"] = {"system": "registry", "locator": "snapshot", "digest": "sha256:" + "a" * 64}
        second = copy.deepcopy(first)
        second["external_snapshot"]["digest"] = "sha256:" + "b" * 64
        errors = self.validator.validate_mappings([first, second], ROOT, check_commits=False)
        self.assertTrue(any("conflicts" in error for error in errors), errors)

    def test_cli_reports_external_snapshot_is_not_verified(self):
        directory = ROOT / ".tmp-release-mapping-tests" / uuid.uuid4().hex
        directory.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, directory, ignore_errors=True)
        mapping = self.mapping()
        mapping.pop("rule_commit")
        mapping["external_snapshot"] = {"system": "registry", "locator": "snapshot", "digest": "sha256:" + "a" * 64}
        path = directory / ".rules/releases/mapping.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(mapping), encoding="utf-8")
        result = subprocess.run(
            [__import__("sys").executable, str(ROOT / "scripts" / "validate_release_mappings.py"), str(path), "--repository", str(directory)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("external snapshot existence, content and digest were not verified", result.stderr)

    def test_exact_duplicate_is_idempotent_but_conflicts_are_rejected(self):
        mapping = self.mapping()
        self.assertEqual(
            self.validator.validate_mappings([mapping, copy.deepcopy(mapping)], ROOT, check_commits=False),
            [],
        )
        conflicts = (
            ("rule_commit", lambda item: item.update(rule_commit="b" * 40)),
            ("rule_scope", lambda item: item.update(rule_scope=["RULE-018@v1"])),
            ("release_evidence", lambda item: item.update(release_evidence=["REL-EVD-002@v1"])),
            ("status", lambda item: item.update(status="Unconfirmed", release_evidence=[])),
        )
        for field, mutate in conflicts:
            with self.subTest(field=field):
                conflicting = copy.deepcopy(mapping)
                mutate(conflicting)
                errors = self.validator.validate_mappings(
                    [mapping, conflicting], ROOT, check_commits=False
                )
                self.assertTrue(any("conflicts" in error for error in errors), errors)

    def test_conflicts_checked_per_scope_member(self):
        first = dict(self.mapping(), scope=["east", "west"])
        overlap = dict(first, scope=["east", "south"])
        validate = self.validator.validate_mappings
        self.assertEqual(validate([first, overlap], ROOT, check_commits=False), [])
        conflict = dict(overlap, rule_scope=["RULE-017@v2"])
        for other in (dict(conflict, scope=["south"]), dict(conflict, channel="beta"),
                      dict(conflict, release="release-v2")):
            self.assertEqual(validate([first, other], ROOT, check_commits=False), [])
        for pair in ([first, conflict], [conflict, first]):
            errors = validate(pair, ROOT, check_commits=False)
            self.assertTrue(any("conflicts" in e and "stable/east" in e for e in errors), errors)

    def test_confirmed_mapping_requires_evidence_and_unconfirmed_allows_empty(self):
        confirmed = self.mapping()
        confirmed["release_evidence"] = []
        errors = self.validator.validate_mappings([confirmed], ROOT, check_commits=False)
        self.assertTrue(any("requires release evidence" in error for error in errors), errors)

        unconfirmed = self.mapping()
        unconfirmed["status"] = "Unconfirmed"
        unconfirmed["release_evidence"] = []
        self.assertEqual(self.validator.validate_mappings([unconfirmed], ROOT, check_commits=False), [])

        unconfirmed["release_evidence"] = ["REL-EVD-PENDING@v1"]
        errors = self.validator.validate_mappings([unconfirmed], ROOT, check_commits=False)
        self.assertTrue(any("empty release_evidence" in error for error in errors), errors)

        duplicate = self.mapping()
        duplicate["rule_scope"] = ["RULE-017@v1", "RULE-017@v1"]
        errors = self.validator.validate_mappings([duplicate], ROOT, check_commits=False)
        self.assertTrue(any("unique" in error for error in errors), errors)

    def test_wrong_directory_rejected_even_without_git_checks(self):
        directory = ROOT / ".tmp-release-mapping-tests" / uuid.uuid4().hex
        directory.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, directory, ignore_errors=True)
        for relative in ("mapping.json", ".rules/changes/CHG-1/mapping.json", ".rules/releases/nested/a.json"):
            path = directory / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(self.mapping()), encoding="utf-8")
            result = subprocess.run([
                __import__("sys").executable, str(ROOT / "scripts" / "validate_release_mappings.py"),
                str(path), "--repository", str(directory), "--no-check-commits",
            ], capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn(".rules/releases/", result.stderr)

        with self.assertRaisesRegex(ValueError, "releases"):
            self.validator.write_mapping(directory, "new", self.mapping())
        self.assertFalse((directory / ".rules/releases/new.json").exists())

    def test_rule_commit_must_exist_in_repository(self):
        repository = ROOT / ".tmp-release-mapping-tests" / uuid.uuid4().hex
        repository.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, repository, ignore_errors=True)
        subprocess.run(["git", "init"], cwd=repository, check=True, capture_output=True, text=True)
        subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=repository, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=repository, check=True)
        (repository / "rule.md").write_text("rule", encoding="utf-8")
        subprocess.run(["git", "add", "rule.md"], cwd=repository, check=True)
        subprocess.run(["git", "commit", "-m", "rule"], cwd=repository, check=True, capture_output=True, text=True)
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repository, text=True).strip()
        self.assertEqual(
            self.validator.validate_mappings([self.mapping(commit)], repository),
            [],
        )
        subprocess.run(["git", "tag", "-a", "release", "-m", "test"], cwd=repository, check=True)
        tag = subprocess.check_output(["git", "rev-parse", "refs/tags/release"], cwd=repository, text=True).strip()
        errors = self.validator.validate_mappings([self.mapping(tag)], repository)
        self.assertTrue(any("tag" in error for error in errors), errors)
        mapping = self.mapping(commit)
        write = self.validator.write_mapping
        dest = write(repository, "release-v1", mapping)
        self.assertEqual(dest, repository.resolve() / ".rules/releases/release-v1.json")
        self.assertEqual(write(repository, "release-v1", mapping), dest)
        for bad in ("../changes/other", "dir/child", "C:other", ".."):
            with self.assertRaises(ValueError):
                write(repository, bad, mapping)
        with self.assertRaisesRegex(ValueError, "immutable"):
            write(repository, "release-v1", dict(mapping, version=2))
        with self.assertRaisesRegex(ValueError, "conflicts"):
            write(repository, "second", dict(mapping, rule_scope=["RULE-018@v2"]))
        self.assertEqual(json.loads(dest.read_text(encoding="utf-8")), mapping)
        self.assertFalse(dest.with_name("second.json").exists())
        missing = self.mapping("b" * 40)
        errors = self.validator.validate_mappings([missing], repository)
        self.assertTrue(any("does not exist" in error for error in errors), errors)

    def test_cli_rejects_conflicting_mappings(self):
        directory = ROOT / ".tmp-release-mapping-tests" / uuid.uuid4().hex
        directory.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, directory, ignore_errors=True)
        first = self.mapping()
        second = copy.deepcopy(first)
        second["rule_scope"] = ["RULE-018@v1"]
        first_path = directory / ".rules/releases/one.json"
        first_path.parent.mkdir(parents=True)
        second_path = first_path.with_name("two.json")
        first_path.write_text(json.dumps(first), encoding="utf-8")
        second_path.write_text(json.dumps(second), encoding="utf-8")
        command = [
            __import__("sys").executable, str(ROOT / "scripts" / "validate_release_mappings.py"),
            str(first_path), str(second_path), "--repository", str(directory), "--no-check-commits",
        ]
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("conflicts", result.stderr)


if __name__ == "__main__":
    unittest.main()
