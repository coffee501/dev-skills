from __future__ import annotations

import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SUITE_ROOT = ROOT.parent


class DevCtxContractTests(unittest.TestCase):
    def test_existing_rule_reconciliation_is_shared(self) -> None:
        contract = SUITE_ROOT / "dev-orch/references/rule-reconciliation.md"
        for skill in ("dev-ctx", "dev-req", "dev-impl", "dev-cr", "dev-fia"):
            with self.subTest(skill=skill):
                entry = SUITE_ROOT / skill / "SKILL.md"
                links = re.findall(r"\]\(([^)#]+)", entry.read_text(encoding="utf-8"))
                self.assertIn(contract, {(entry.parent / link).resolve() for link in links})

    def test_context_replay_boundaries(self) -> None:
        cases = json.loads((ROOT / "tests/behavior-cases.json").read_text(encoding="utf-8"))
        ids = {case["id"] for case in cases}
        self.assertEqual(len(ids), len(cases))
        self.assertLessEqual({
            "focused-view", "equivalent-views", "consumer-scope", "stale-path",
            "contract-authority", "rule-reconciliation", "resolved-gap",
        }, ids)
        for case in cases:
            with self.subTest(case=case["id"]):
                for key in ("scenario", "expect", "reject"):
                    self.assertTrue(case[key].strip())
                self.assertNotEqual(case["expect"], case["reject"])

    def test_consumer_protocol_references(self) -> None:
        views = (ROOT / "references/consumer-views.md").read_text(encoding="utf-8")
        for token in ("dev-fia", "dev-dsn", "CTXF", "CTXP", "CTXG", "HOF"):
            self.assertIn(token, views)
        refresh = (ROOT / "references/incremental-refresh.md").read_text(encoding="utf-8")
        for token in ("consumer_refs", "PotentiallyStale", "Stale", "CTXG", "HOF"):
            self.assertRegex(refresh, rf"(?<![a-zA-Z_]){token}(?![a-zA-Z_])")

    def test_context_artifact_family_and_eligibility_are_defined(self) -> None:
        package = (ROOT / "references/context-package.md").read_text(encoding="utf-8")
        artifacts = (ROOT / "references/context-artifacts.md").read_text(encoding="utf-8")
        for token in ("Eligible CTX", "applies_to", "Ready", "Current", "blocking_for"):
            self.assertIn(token, package)
        required = {
            "implementation-context": {"revision", "facts", "paths", "gaps", "invalidates_when"},
            "implementation-context-fact": {"parent_ctx", "truth_scope", "claim_status", "freshness"},
            "implementation-context-path": {"parent_ctx", "steps", "coverage_boundary", "freshness"},
            "implementation-context-gap": {"parent_ctx", "blocking_for", "resolution", "resolution_evidence"},
        }
        common = {"id", "version", "status", "sources", "applies_to", "evidence", "consumer_refs"}
        for block in re.findall(r"```ya?ml\s+(.*?)```", package + artifacts, re.DOTALL):
            kind = re.search(r"(?m)^\s*type\s*:\s*([a-z-]+)", block)
            if kind and kind[1] in required:
                with self.subTest(artifact=kind[1]):
                    fields = set(re.findall(r"(?m)^\s*([a-z_]+)\s*:", block))
                    self.assertLessEqual(common | required.pop(kind[1]), fields)
        self.assertFalse(required, f"Missing artifact contracts: {list(required)}")

    def test_markdown_links_resolve_inside_suite(self) -> None:
        for path in ROOT.rglob("*.md"):
            for target in re.findall(r"\[[^\]]+\]\(([^)#]+)(?:#[^)]+)?\)", path.read_text(encoding="utf-8")):
                if re.match(r"^[a-z][a-z0-9+.-]*:", target):
                    continue
                resolved = (path.parent / target).resolve()
                self.assertTrue(resolved.is_relative_to(SUITE_ROOT.resolve()), f"link escapes suite: {path} -> {target}")
                self.assertTrue(resolved.exists(), f"broken link: {path} -> {target}")


if __name__ == "__main__":
    unittest.main()
