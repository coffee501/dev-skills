from __future__ import annotations

import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SUITE_ROOT = ROOT.parent
EXAMPLES = ROOT / "tests" / "examples"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class DevSpecContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.skill = read(ROOT / "SKILL.md")
        cls.library = read(ROOT / "references" / "rule-library.md")

    def test_runtime_guides_do_not_import_test_cases(self) -> None:
        examples = list(EXAMPLES.glob("*.md"))
        for path in [ROOT / "SKILL.md", *(ROOT / "references").rglob("*.md")]:
            with self.subTest(path=path):
                text = read(path)
                self.assertNotRegex(text, r"tests[/\\]examples")
                for example in examples:
                    self.assertNotIn(read(example).strip(), text)

    def test_rule_storage_contract(self) -> None:
        for document in (self.skill, self.library):
            self.assertIn(".rules/README.md", document)
            self.assertIn(".rules/changes/", document)
        for path in ("capabilities/<能力>/rules.md", "changes/<archive-id>.md", "releases/<release-id>.json"):
            self.assertIn(".rules/" + path, self.library)
        self.assertNotIn(".rules/changes/<CHG>.md", self.library)

    def test_runtime_guides_connect_to_machine_contracts(self) -> None:
        self.assertIn("references/rule-library.md", self.skill)
        self.assertIn("references/merge-workflow.md", self.skill)
        for name, identifiers in {
            "prepare-bundle.md": (
                "prepare_rule_bundle.py", "--run-context", "--path", "--ready", "Changed", "ReadyForMerge",
                "rule_acceptance", "rule_coverage", "rule_ref", "ac_ref", "test_ref", "target_ref",
            ),
            "merge-workflow.md": (
                "validate_rule_merge.py", "--gate", "impact_assessment", "result_locations",
                "guard_results.index", "validate_release_mappings.py", "--repository", "--write",
            ),
            "rule-library.md": (
                "validate_rule_increment.py", "--evidence", "--preview", "entry_scope", "rule_sources",
                "archive_identity", "CHG-PENDING-", "rule_increment_ref", "rule_entry_scope", "candidate",
                "gate_ref", "evidence_refs", "release-rule-mapping", "rule_commit", "external_snapshot",
                "release_evidence", "Confirmed", "Unconfirmed",
            ),
        }.items():
            guide = read(ROOT / "references" / name)
            for token in identifiers:
                with self.subTest(guide=name, token=token):
                    self.assertIn(token, guide)
                    if token.endswith(".py"):
                        self.assertTrue((ROOT / "scripts" / token).is_file())

    def test_backfill_links_to_context_and_requirements(self) -> None:
        for skill in ("dev-ctx", "dev-req"):
            reference = f"../{skill}/SKILL.md"
            self.assertIn(f"]({reference})", self.skill)
            self.assertTrue((ROOT / reference).is_file())

    def test_adapters_use_the_canonical_contract(self) -> None:
        description = next(line for line in self.skill.splitlines() if line.startswith("description:"))
        for platform in (".agents", ".claude"):
            entry = read(SUITE_ROOT / platform / "skills" / "dev-spec" / "SKILL.md")
            self.assertIn(description, entry.splitlines())
            self.assertIn("../../../dev-spec/SKILL.md", entry)


class RuleLibraryExampleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.example = read(EXAMPLES / "library-example.md")
        self.increment = json.loads(read(EXAMPLES / "increment.json"))

    def test_internal_links_resolve_after_section_renames(self) -> None:
        for path in EXAMPLES.glob("*.md"):
            with self.subTest(path=path):
                text = read(path)
                anchors = set(re.findall(r"\]\(#([^)]+)\)", text))
                headings = set(re.findall(r"^#+\s+(.+?)\s*$", text, re.M))
                self.assertFalse(anchors - headings)
                for target in re.findall(r"\]\(([^)#]+)\)", text):
                    if not re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I):
                        self.assertTrue((path.parent / target).is_file(), target)

    def test_review_traces_confirmed_scope_and_increment(self) -> None:
        review = read(EXAMPLES / "change-review.md")
        confirmation = self.increment["confirmation"]
        references = set(re.findall(r"(?:RULE|AC)-\d+", review))
        self.assertFalse(set(confirmation["scope"]) - references)
        self.assertIn(f'{self.increment["id"]}@v{self.increment["version"]}', review)

    def test_proposal_uses_current_requirement_versions(self) -> None:
        # Cross-check stable references only. The review scenarios cover the actual business meaning.
        references = set(re.findall(r"REQ-[\w-]+@v\d+|(?:RULE|AC)-\d+", self.example))
        confirmation = self.increment["confirmation"]
        for rule, requirements in confirmation["rule_sources"].items():
            self.assertIn(rule.split("@")[0], references)
            self.assertFalse(set(requirements) - references)
        self.assertFalse(set(confirmation["scope"]) - references)


if __name__ == "__main__":
    unittest.main()
