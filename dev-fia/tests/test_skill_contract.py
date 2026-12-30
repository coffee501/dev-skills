from __future__ import annotations

import importlib.util
import json
import re
import unittest
from pathlib import Path


FIA_ROOT = Path(__file__).resolve().parents[1]


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def valid_fia(status: str | None = None) -> dict:
    artifact = json.loads((FIA_ROOT / "tests/examples/ready.json").read_text(encoding="utf-8"))
    if status is not None:
        artifact["status"] = status
    return artifact


class FiaSkillContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.validator = load("fia_validator", FIA_ROOT / "scripts" / "validate_fia_artifact.py")
        cls.delivery = (FIA_ROOT / "references/delivery.md").read_text(encoding="utf-8")

    def test_ready_for_review_artifact_is_valid(self) -> None:
        self.assertEqual(self.validator.validate_artifact(valid_fia()), [])

    def test_external_contract_is_reviewable_before_integration_assessment(self) -> None:
        artifact = valid_fia()
        ref = "openapi.yaml@sha256:abc"
        artifact.update(sources=[ref], contract_refs=[ref])
        artifact["operations"][0]["contract_ref"] = ref
        artifact["readiness"]["assessment"] = "NotAssessed"
        for protocol in ("DEV-SUITE-7.1", "DEV-SUITE-8.0", "DEV-SUITE-8.1"):
            with self.subTest(protocol=protocol):
                artifact["protocol_version"] = protocol
                self.assertEqual(self.validator.validate_artifact(artifact), [])

    def test_code_only_draft_does_not_need_invented_contracts(self) -> None:
        artifact = valid_fia("Draft")
        artifact.update(
            sources=["jobs.py@abc123"], evidence=["jobs.py@abc123#submit"],
            contract_refs=[], contract_identity=[], operations=[],
            semantic_gaps=[{"severity": "P0", "status": "Open", "impact": "unconfirmed contract",
                            "owner": "api-owner", "release_criteria": "confirm submitJob contract"}],
        )
        artifact["readiness"]["assessment"] = "NotAssessed"
        self.assertEqual(self.validator.validate_artifact(artifact), [])
        artifact["status"] = "ReadyForReview"
        errors = self.validator.validate_artifact(artifact)
        self.assertTrue(any("contract_identity" in error for error in errors), errors)

    def test_scoped_drift_uses_existing_evidence_and_blocks_readiness(self) -> None:
        artifact = valid_fia("NeedsReview")
        artifact["sources"].extend(["FIA-001@v1", "IMP-004@v2", "BUILD-002@v3"])
        artifact["version"] = 2
        artifact["evidence"].append("diff@abc123..def456#submitJob")
        artifact["semantic_gaps"] = [{
            "severity": "P0", "status": "Open", "impact": "consumer-a cannot submit a job",
            "owner": "dev-impl", "release_criteria": "recheck submitJob against API-001@v2",
        }]
        artifact["readiness"].update(assessment="Blocked", blockers=["consumer-a/submitJob"])
        self.assertEqual(self.validator.validate_artifact(artifact), [])
        artifact["readiness"].update(assessment="Ready", blockers=[])
        errors = self.validator.validate_artifact(artifact)
        self.assertTrue(any("open P0" in error for error in errors), errors)

    def test_baselined_requires_confirmation(self) -> None:
        errors = self.validator.validate_artifact(valid_fia("Baselined"))
        self.assertTrue(any("alignment_confirmation.confirmed_by" in error for error in errors))

    def test_reviewable_artifact_requires_scenarios_and_operations(self) -> None:
        artifact = valid_fia()
        artifact["scenarios"] = []
        artifact["operations"] = []
        errors = self.validator.validate_artifact(artifact)
        self.assertTrue(any("at least one scenario" in error for error in errors))
        self.assertTrue(any("at least one operation" in error for error in errors))

    def test_contract_identity_is_versioned(self) -> None:
        artifact = valid_fia()
        del artifact["contract_identity"][0]["fingerprint"]
        errors = self.validator.validate_artifact(artifact)
        self.assertTrue(any("fingerprint" in error for error in errors))

    def test_reviewable_contract_references_require_version_or_bound_external_identity(self) -> None:
        for protocol in ("DEV-SUITE-7.1", "DEV-SUITE-8.0", "DEV-SUITE-8.1"):
            for status in ("ReadyForReview", "Baselined"):
                for ref in ("API-001", "API-001@v", "API-001@sha256:", "openapi.yaml", "openapi.yaml@unlisted", None):
                    with self.subTest(protocol=protocol, status=status, ref=ref):
                        artifact = valid_fia(status)
                        artifact["protocol_version"] = protocol
                        artifact["contract_refs"] = [ref]
                        artifact["operations"][0]["contract_ref"] = ref
                        artifact["alignment_confirmation"] = {
                            "confirmed_by": "api-owner", "confirmed_at": artifact["updated_at"],
                            "scope": ["consumer-a/job operations"], "basis": ["API-001@v2"],
                        }
                        errors = self.validator.validate_artifact(artifact)
                        self.assertTrue(any("versioned contract reference" in error for error in errors), errors)

        for ref in ("API-001@v2", "EVT-001@sha256:abc", "CONTRACT-001@2.0", "openapi.yaml@2.0", "openapi.yaml@sha256:abc"):
            with self.subTest(valid_reference=ref):
                artifact = valid_fia()
                artifact["contract_refs"] = [ref]
                artifact["operations"][0]["contract_ref"] = ref
                self.assertEqual(self.validator.validate_artifact(artifact), [])

    def test_draft_contract_references_remain_incomplete_without_reviewable_claim(self) -> None:
        artifact = valid_fia("Draft")
        artifact["contract_refs"] = ["API-001"]
        artifact["operations"][0]["contract_ref"] = "API-001"
        self.assertEqual(self.validator.validate_artifact(artifact), [])

    def test_draft_can_record_unknown_contract_identity(self) -> None:
        for identities in ([], [{"source_type": "OpenAPI", "locator": "openapi.yaml"}]):
            artifact = valid_fia("Draft")
            artifact["contract_identity"] = identities
            artifact["readiness"]["assessment"] = "NotAssessed"
            self.assertEqual(self.validator.validate_artifact(artifact), [])
            artifact["status"] = "ReadyForReview"
            self.assertTrue(any("contract_identity" in err for err in self.validator.validate_artifact(artifact)))

    def test_reviewable_operations_cover_declared_scenarios(self) -> None:
        for refs in (None, [], ["SCN-999"], ["SCN-001", "SCN-001"], [{}]):
            with self.subTest(refs=refs):
                artifact = valid_fia()
                artifact["operations"][0]["scenario_refs"] = refs
                self.assertTrue(any("scenario_refs" in err for err in self.validator.validate_artifact(artifact)))
        artifact = valid_fia()
        artifact["scenarios"].append({"id": "SCN-002", "name": "cancel"})
        self.assertTrue(any("every scenario" in err for err in self.validator.validate_artifact(artifact)))

    def test_semantic_gaps_require_recognized_structure(self) -> None:
        for gap in ("P0: unknown auth", {"severity": "p0", "status": "Open"},
                    {"severity": "P0", "status": "open"}):
            artifact = valid_fia()
            artifact["semantic_gaps"] = [gap]
            self.assertTrue(any("semantic_gaps" in err for err in self.validator.validate_artifact(artifact)))
        artifact = valid_fia()
        artifact["semantic_gaps"] = [{"severity": "P1", "status": "Accepted", "impact": "limited",
                                       "owner": "api-owner", "release_criteria": "contract confirmed"}]
        self.assertEqual(self.validator.validate_artifact(artifact), [])

    def test_invalid_calendar_timestamp_is_rejected(self) -> None:
        artifact = valid_fia()
        artifact["updated_at"] = "2026-02-30T12:00:00+08:00"
        artifact["readiness"]["assessed_at"] = "2026-99-99T12:00:00+08:00"
        errors = self.validator.validate_artifact(artifact)
        self.assertTrue(any("updated_at" in err for err in errors))
        self.assertTrue(any("assessed_at" in err for err in errors))

    def test_baseline_confirmation_requires_scope_and_basis_for_supported_protocols(self) -> None:
        valid_confirmation = {
            "confirmed_by": "api-owner", "confirmed_at": "2026-08-21T12:00:00+08:00",
            "scope": ["consumer-a/job operations"], "basis": ["API-001@v2"],
        }
        for protocol in ("DEV-SUITE-7.1", "DEV-SUITE-8.0", "DEV-SUITE-8.1"):
            for field in ("scope", "basis"):
                for value in (None, " ", [], {}, [None], [""]):
                    with self.subTest(protocol=protocol, field=field, value=value):
                        artifact = valid_fia("Baselined")
                        artifact["protocol_version"] = protocol
                        artifact["alignment_confirmation"] = dict(valid_confirmation, **{field: value})
                        errors = self.validator.validate_artifact(artifact)
                        self.assertTrue(any(f"alignment_confirmation.{field}" in error for error in errors), errors)
            artifact = valid_fia("Baselined")
            artifact["protocol_version"] = protocol
            artifact["alignment_confirmation"] = dict(valid_confirmation)
            self.assertEqual(self.validator.validate_artifact(artifact), [])
        for scope in (
            "consumer-a/job operations",
            {"consumers": ["consumer-a"], "operations": ["submitJob"]},
            {"consumers": ["web"], "excluded_operations": []},
            {"consumer": "web", "applies_to_mobile": False},
        ):
            artifact = valid_fia("Baselined")
            artifact["alignment_confirmation"] = dict(valid_confirmation, scope=scope)
            self.assertEqual(self.validator.validate_artifact(artifact), [])
        for scope in ({"excluded_operations": []}, {"applies_to_mobile": False}, {"count": 1}):
            artifact = valid_fia("Baselined")
            artifact["alignment_confirmation"] = dict(valid_confirmation, scope=scope)
            errors = self.validator.validate_artifact(artifact)
            self.assertTrue(any("alignment_confirmation.scope" in error for error in errors), errors)

    def test_reviewable_scenarios_have_identity_and_name(self) -> None:
        for scenario in (None, "SCN-001", {}, {"id": "SCN-001", "name": " "}):
            with self.subTest(scenario=scenario):
                artifact = valid_fia()
                artifact["scenarios"] = [scenario]
                errors = self.validator.validate_artifact(artifact)
                self.assertTrue(any("scenarios[0]" in error for error in errors), errors)
        artifact = valid_fia("Draft")
        artifact["scenarios"] = [{}]
        artifact["operations"][0].pop("scenario_refs")
        self.assertEqual(self.validator.validate_artifact(artifact), [])

    def test_operation_contract_reference_is_declared(self) -> None:
        artifact = valid_fia()
        artifact["operations"][0]["contract_ref"] = "API-UNKNOWN@v1"
        errors = self.validator.validate_artifact(artifact)
        self.assertTrue(any("must reference contract_refs" in error for error in errors), errors)

    def test_conditional_readiness_has_actionable_conditions(self) -> None:
        condition = {
            "condition": "Sandbox only until production approval",
            "scope": "job submission in the sandbox",
            "owner": "api-owner",
            "release_criteria": "Approved environment and matching contract are available",
        }
        artifact = valid_fia()
        artifact["readiness"]["assessment"] = "ConditionallyReady"
        for conditions in ([], ["sandbox only"], [None]):
            with self.subTest(conditions=conditions):
                artifact["readiness"]["conditions"] = conditions
                errors = self.validator.validate_artifact(artifact)
                self.assertTrue(any("conditions" in error for error in errors), errors)
        for field in condition:
            with self.subTest(field=field):
                artifact["readiness"]["conditions"] = [dict(condition, **{field: " "})]
                errors = self.validator.validate_artifact(artifact)
                self.assertTrue(any(f"conditions[0].{field}" in error for error in errors), errors)
        artifact["readiness"]["conditions"] = [condition]
        self.assertEqual(self.validator.validate_artifact(artifact), [])

    def test_ready_rejects_open_p0_semantic_gap(self) -> None:
        artifact = valid_fia()
        for status in ("Open", "Accepted"):
            artifact["semantic_gaps"] = [{"severity": "P0", "status": status, "impact": "auth unknown",
                                          "owner": "api-owner", "release_criteria": "auth confirmed"}]
            errors = self.validator.validate_artifact(artifact)
            self.assertTrue(any("open P0 semantic gaps" in error for error in errors), errors)

    def test_official_guides_keep_test_examples_out_of_the_reading_path(self) -> None:
        for path in (FIA_ROOT / "SKILL.md", *FIA_ROOT.glob("references/*.md")):
            for target in re.findall(r"\]\(([^)#]+)", path.read_text(encoding="utf-8")):
                self.assertFalse((path.parent / target).resolve().is_relative_to(FIA_ROOT / "tests"), path)

    def test_alignment_depends_on_explicit_links_not_list_order(self) -> None:
        artifact = valid_fia()
        artifact["scenarios"].append({"id": "SCN-002", "name": "cancel"})
        artifact["operations"].insert(0, {
            "operation_id": "cancelJob", "contract_ref": "API-001@v2", "scenario_refs": ["SCN-002"],
        })
        self.assertEqual(self.validator.validate_artifact(artifact), [])
        artifact["operations"][0]["scenario_refs"] = ["SCN-001"]
        errors = self.validator.validate_artifact(artifact)
        self.assertTrue(any("every scenario" in error for error in errors), errors)

    def test_reviewable_example_has_no_implicit_baseline_approval(self) -> None:
        example = valid_fia()
        self.assertEqual(example["status"], "ReadyForReview")
        self.assertEqual(example["readiness"]["assessment"], "Ready")
        self.assertFalse(example.get("alignment_confirmation"))
        example["status"] = "Baselined"
        errors = self.validator.validate_artifact(example)
        self.assertTrue(any("alignment_confirmation" in error for error in errors), errors)

    def test_behavior_cases_cover_high_risk_alignment(self) -> None:
        cases = json.loads((FIA_ROOT / "tests" / "behavior-cases.json").read_text(encoding="utf-8"))["cases"]
        ids = {case["id"] for case in cases}
        self.assertEqual(len(ids), len(cases))
        for mode, required in {
            "alignment-diagnosis": {"openapi-only-is-insufficient", "candidate-openapi-from-code"},
            "contract-draft": {"versioned-contract-before-implementation", "event-without-menu-evidence"},
            "new-alignment": {
                "menu-dialog-field-flow", "simple-menu-without-prototype",
                "conditional-action-with-hidden-context", "async-accepted-not-completed",
                "permission-redaction-and-absence", "no-frontend-code-generation",
                "equivalent-alignment-layouts", "open-p1-without-acceptance",
            },
            "incremental-update": {
                "shared-menu-contract-change", "new-required-request-field", "mixed-frontend-backend-versions",
            },
            "standalone-alignment": {"standalone-existing-contract", "standalone-existing-code"},
            "implementation-check": {
                "check-requires-matching-inputs", "unchanged-consumer-behavior",
                "confirmed-contract-change", "unconfirmed-implementation-drift",
                "revised-candidate-after-review",
            },
        }.items():
            with self.subTest(mode=mode):
                covered = {
                    case["id"] for case in cases
                    if case["expected_mode"] == mode and len(case["invariants"]) >= 2
                }
                self.assertLessEqual(required, covered)

    def test_workflow_links_to_specialist_guidance(self) -> None:
        skill = (FIA_ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("(references/delivery.md)", skill)
        for name in ("outline", "contract-sources", "consumer-semantics", "compatibility-and-versioning",
                     "readiness-checklist", "output-contract"):
            with self.subTest(reference=name):
                self.assertIn(f"({name}.md)", self.delivery)
                self.assertTrue((FIA_ROOT / "references" / f"{name}.md").is_file())

    def test_contract_sources_cover_provenance_and_protocols(self) -> None:
        sources = (FIA_ROOT / "references/contract-sources.md").read_text(encoding="utf-8")
        for term in ("ImplementationFact", "Inference", "Conflict", "Unknown", "candidate",
                     "OpenAPI", "GraphQL", "gRPC", "AsyncAPI", "SSE", "WebSocket", "脱敏"):
            self.assertIn(term, sources)

    def test_contract_example_is_an_unassessed_draft_without_claimed_evidence(self) -> None:
        contract = (FIA_ROOT / "references/output-contract.md").read_text(encoding="utf-8")
        self.assertIn("(readiness-checklist.md)", contract)
        examples = [json.loads(block) for block in re.findall(r"```json\s+(.*?)```", contract, re.DOTALL)]
        drafts = [doc for doc in examples if isinstance(doc, dict) and doc.get("type") == "frontend-interface-alignment"]
        self.assertTrue(drafts)
        for example in drafts:
            self.assertEqual(self.validator.validate_artifact(example), [])
            self.assertEqual(example["status"], "Draft")
            self.assertEqual(example["readiness"]["assessment"], "NotAssessed")
            self.assertFalse(example["sources"])
            self.assertFalse(example["contract_refs"])
            self.assertFalse(example["contract_identity"])
            self.assertFalse(example["evidence"])
            self.assertFalse(example.get("alignment_confirmation"))
            example["status"] = "ReadyForReview"
            self.assertTrue(self.validator.validate_artifact(example))

    def test_readiness_and_artifact_status_are_separate(self) -> None:
        checklist = (FIA_ROOT / "references/readiness-checklist.md").read_text(encoding="utf-8")
        for state in self.validator.READINESS:
            self.assertIn(state, checklist)
        artifact = valid_fia()
        artifact["readiness"]["assessment"] = "Blocked"
        artifact["readiness"]["blockers"] = ["candidate mismatch"]
        self.assertEqual(self.validator.validate_artifact(artifact), [])
        artifact["readiness"]["assessment"] = "Ready"
        self.assertTrue(any("blockers" in err for err in self.validator.validate_artifact(artifact)))

    def test_p1_applicability_and_acceptance_require_independent_review(self) -> None:
        # The envelope alone cannot decide whether a P1 applies to the requested integration.
        example = valid_fia()
        example["semantic_gaps"] = [{
            "severity": "P1", "status": "Open", "impact": "secondary error mapping",
            "owner": "api-owner", "release_criteria": "confirm the mapping",
        }]
        self.assertEqual(self.validator.validate_artifact(example), [])


if __name__ == "__main__":
    unittest.main()
