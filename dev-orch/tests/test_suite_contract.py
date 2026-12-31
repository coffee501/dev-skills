from __future__ import annotations

import importlib.util
import json
import re
import unittest
from pathlib import Path
from unittest.mock import patch


ORCH_ROOT = Path(__file__).resolve().parents[1]
SUITE_ROOT = ORCH_ROOT.parent


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SuiteContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.suite_validator = load("suite_validator", ORCH_ROOT / "scripts" / "validate_suite.py")
        cls.lifecycle_validator = load("lifecycle_validator", ORCH_ROOT / "scripts" / "validate_lifecycle_artifact.py")
        cls.envelope_validator = load("envelope_validator", ORCH_ROOT / "scripts" / "validate_artifact_envelope.py")
        cls.suite_runner = load("suite_runner", SUITE_ROOT / "scripts" / "validate_all.py")

    def test_suite_contract(self) -> None:
        self.assertEqual(self.suite_validator.validate_suite(SUITE_ROOT), [])

    def validate_edits(self, edits):
        original = Path.read_text

        def edited(path, *args, **kwargs):
            text = original(path, *args, **kwargs)
            change = edits.get(path)
            return change(text) if change else text

        with patch.object(Path, "read_text", edited):
            return self.suite_validator.validate_suite(SUITE_ROOT)

    def test_visible_guidance_accepts_rewording_and_rejects_protocol_drift(self):
        test = SUITE_ROOT / "dev-test/SKILL.md"
        outline = SUITE_ROOT / "dev-impl/references/outline.md"
        agent = ORCH_ROOT / "AGENT.md"
        edits = {
            test: lambda text: text.replace("测试设计从G1开始", "从 G1\n启动测试设计，不得等待 G2"),
            outline: lambda text: text.replace("本地检查与证据", "本地验证及其依据"),
            agent: lambda text: text.replace("主动加载并执行对应专业 Skill", "按路由选择并调用相应专业技能"),
        }
        self.assertEqual(self.validate_edits(edits), [])
        for bad in ("禁止测试设计从G1开始", "从 G2 启动测试设计", "测试设计不从 G1 开始"):
            with self.subTest(bad=bad):
                errors = self.validate_edits({
                    test: lambda text: text.replace("G1", "G2") + f"。{bad}。无 G1 只做诊断。<!-- 测试设计从G1开始 -->"
                })
                self.assertTrue(any("dev-test" in e and "G1" in e for e in errors), errors)

    def test_design_version_gaps_do_not_block_independent_work(self):
        cases = {
            "dev-impl/references/implementation-unit.md": ("只阻塞依赖", "不只阻塞依赖"),
            "dev-cr/references/review-checklist.md": ("仅将依赖", "不应仅将依赖"),
            "dev-test/references/delivery.md": ("只影响依赖", "不只影响依赖"),
            "dev-val/references/validation-workflow.md": ("只阻塞依赖", "不只阻塞依赖"),
        }
        for relative, (allowed, reversed_rule) in cases.items():
            with self.subTest(path=relative):
                path = SUITE_ROOT / relative
                for phrase, valid in ((allowed, True), (reversed_rule, False)):
                    text = f"引用版本不一致时，\n{phrase}该输入的范围。"
                    original = Path.read_text

                    def edited(current, *args, **kwargs):
                        return text if current == path else original(current, *args, **kwargs)

                    with patch.object(Path, "read_text", edited):
                        errors = self.suite_validator._check_guidance(SUITE_ROOT)
                    self.assertEqual(not errors, valid, errors)

    def test_status_registry_order_is_free_but_membership_is_not(self):
        store = SUITE_ROOT / "dev-state/server/state-store.mjs"

        def reorder(text):
            return re.sub(r"const LIFECYCLE_STATUSES\s*=.*?;",
                          'const LIFECYCLE_STATUSES = new Set([\n"Superseded", "Current"\n]);',
                          text, count=1, flags=re.S)

        self.assertEqual(self.validate_edits({store: reorder}), [])
        errors = self.validate_edits({store: lambda text: reorder(text).replace('"Current"', '"Unknown"')})
        self.assertTrue(any("LIFECYCLE_STATUSES" in error for error in errors), errors)

    def test_runtime_guidance_cannot_import_test_examples(self):
        path = ORCH_ROOT / "references/artifact-contract.md"
        errors = self.validate_edits({
            path: lambda text: text + "\n[参考](../../dev-dsn/tests/examples/design-example.md)"
        })
        self.assertTrue(any("tests/examples" in e for e in errors), errors)

    def test_runtime_guidance_cannot_load_archived_runs_as_instructions(self):
        path = ORCH_ROOT / "references/artifact-contract.md"
        errors = self.validate_edits({
            path: lambda text: text + "\nRead dev-orch/tests/archive/run.json"
        })
        self.assertTrue(any("tests/archive" in e for e in errors), errors)

    def test_suite_runner_discovers_nested_test_modules_in_sorted_order(self) -> None:
        tests = Path("suite") / "tests"
        nested = tests / "nested" / "test_nested.py"
        top_level = tests / "test_top_level.py"
        ignored = tests / "notes.txt"
        with patch.object(Path, "rglob", return_value=iter([nested, top_level, ignored])) as rglob, patch.object(
            Path, "is_file", autospec=True, side_effect=lambda path: path != ignored
        ):
            self.assertEqual(self.suite_runner.discover_test_files(tests), [nested, top_level])
        rglob.assert_called_once_with("test_*.py")

    def test_shared_envelope_covers_artifacts_without_specialized_validators(self) -> None:
        artifact = {
            "protocol_version": "DEV-SUITE-8.0", "id": "DEC-001", "type": "architecture-decision",
            "change": "CHG-001", "version": 1, "status": "Accepted", "owner": "architecture-owner",
            "sources": ["REQ-001@v1"], "applies_to": {"candidate": "abc"}, "risks": [],
            "evidence": ["design-review://001"], "updated_at": "2026-09-12T12:00:00+08:00",
        }
        self.assertEqual(self.envelope_validator.validate_envelope(artifact), [])
        artifact["owner"] = ""
        self.assertIn("owner must be a non-empty string", self.envelope_validator.validate_envelope(artifact))
        artifact["owner"] = "architecture-owner"
        artifact["sources"] = "REQ-001@v1"
        self.assertIn("sources must be a list", self.envelope_validator.validate_envelope(artifact))

    def test_implementation_and_test_design_have_deterministic_contract_surfaces(self) -> None:
        for relative in (
            "dev-impl/scripts/validate_implementation_artifact.py",
            "dev-impl/tests/test_skill_contract.py",
            "dev-test/references/output-contracts.md",
            "dev-test/scripts/validate_test_artifact.py",
            "dev-test/tests/test_skill_contract.py",
        ):
            self.assertTrue((SUITE_ROOT / relative).is_file(), relative)

    def test_handoff_acceptance_requires_evidence(self) -> None:
        handoff = {
            "protocol_version": "DEV-SUITE-7.0", "id": "HOF-001", "type": "handoff",
            "change": "CHG-001", "version": 1, "status": "Accepted", "owner": "implementation-owner",
            "sources": ["IMP-001@v1"], "applies_to": {"candidate": "abc"}, "risks": [], "evidence": [],
            "updated_at": "2026-08-14T12:00:00+08:00", "from": "dev-impl", "to": "dev-cr",
            "reason": "review", "inputs": ["IMP-001@v1"], "preserved_behavior": [], "decisions": [],
            "unresolved": [], "invalidated": [], "expected_outputs": ["REV"], "entry_conditions": [],
        }
        errors = self.lifecycle_validator.validate_artifact(handoff)
        self.assertTrue(any("acceptance.accepted_by" in error for error in errors))

    def test_completed_change_requires_confirmation(self) -> None:
        change = {
            "protocol_version": "DEV-SUITE-7.0", "id": "CHG-001", "type": "lifecycle-change",
            "change": "CHG-001", "version": 1, "status": "Completed", "owner": "change-owner",
            "sources": [], "applies_to": {"repository": "repo"}, "risks": [], "evidence": [],
            "updated_at": "2026-08-14T12:00:00+08:00", "objective": "deliver change", "scope": {},
            "non_scope": [], "change_types": ["feature"], "route": [], "gates": {}, "handoff_refs": [],
            "open_handoffs": [], "artifact_refs": [], "completion": {},
        }
        errors = self.lifecycle_validator.validate_artifact(change)
        self.assertTrue(any("completion.confirmed_by" in error for error in errors))

    def test_control_artifacts_reject_empty_identity(self) -> None:
        handoff = {
            "protocol_version": "DEV-SUITE-7.0", "id": "HOF-002", "type": "handoff",
            "change": "", "version": 1, "status": "Prepared", "owner": "",
            "sources": [], "applies_to": {}, "risks": [], "evidence": [],
            "updated_at": "2026-08-14T12:00:00+08:00", "from": "dev-impl", "to": "dev-cr",
            "reason": "review", "inputs": [], "preserved_behavior": [], "decisions": [],
            "unresolved": [], "invalidated": [], "expected_outputs": ["REV"], "entry_conditions": [],
        }
        errors = self.lifecycle_validator.validate_artifact(handoff)
        self.assertIn("change must be a non-empty string", errors)
        self.assertIn("owner must be a non-empty string", errors)

    def test_8_0_lifecycle_route_excludes_runtime_scheduling_fields(self) -> None:
        lifecycle_view = {
            "protocol_version": "DEV-SUITE-8.0", "id": "LCV-001", "type": "lifecycle-view",
            "change": "CHG-001", "version": 1, "status": "Current", "owner": "lifecycle-owner",
            "sources": [], "applies_to": {"candidate": "abc"}, "risks": [], "evidence": [],
            "updated_at": "2026-09-12T12:00:00+08:00", "chg_ref": "CHG-001@v1",
            "stages": [], "gates": {}, "artifact_refs": [], "open_handoffs": [],
            "invalidation": [], "blockers": [], "next_responsibility": "dev-req",
            "confirmation_scope": "Suggested",
            "route": [{
                "node_id": "G1-requirements", "stage": "G1", "skill": "dev-req", "applicability": "Applicable",
                "dependencies": [], "entry_conditions": [], "expected_outputs": ["REQ", "RULE", "AC"],
                "stop_conditions": [],
            }],
        }
        self.assertEqual(self.lifecycle_validator.validate_artifact(lifecycle_view), [])
        lifecycle_view["route"][0]["agent"] = "worker-1"
        errors = self.lifecycle_validator.validate_artifact(lifecycle_view)
        self.assertTrue(any("orchestration-only fields: agent" in error for error in errors))
        del lifecycle_view["route"][0]["agent"]
        lifecycle_view["route"][0]["route_kind"] = "design-probe"
        errors = self.lifecycle_validator.validate_artifact(lifecycle_view)
        self.assertTrue(any("route_kind requires 8.1" in error for error in errors))

    def test_8_0_lifecycle_route_rejects_unknown_and_cyclic_dependencies(self) -> None:
        def node(node_id: str, dependencies: list[str]) -> dict:
            return {
                "node_id": node_id, "stage": "G1", "skill": "dev-req", "applicability": "Applicable",
                "dependencies": dependencies, "entry_conditions": [], "expected_outputs": [], "stop_conditions": [],
            }

        lifecycle_view = {
            "protocol_version": "DEV-SUITE-8.0", "id": "LCV-CYCLE", "type": "lifecycle-view",
            "change": "CHG-001", "version": 1, "status": "Current", "owner": "lifecycle-owner",
            "sources": [], "applies_to": {}, "risks": [], "evidence": [],
            "updated_at": "2026-09-12T12:00:00+08:00", "chg_ref": "CHG-001@v1",
            "stages": [], "gates": {}, "artifact_refs": [], "open_handoffs": [], "invalidation": [],
            "blockers": [], "next_responsibility": "dev-req", "confirmation_scope": "Suggested",
            "route": [node("requirements", ["design"]), node("design", ["requirements", "missing-node"])],
        }
        errors = self.lifecycle_validator.validate_artifact(lifecycle_view)
        self.assertTrue(any("unknown dependencies: missing-node" in error for error in errors))
        self.assertTrue(any("must be acyclic" in error for error in errors))

    def test_lifecycle_view_without_orchestration_does_not_require_route(self) -> None:
        lifecycle_view = {
            "protocol_version": "DEV-SUITE-8.0", "id": "LCV-NO-ORCH", "type": "lifecycle-view",
            "change": "CHG-001", "version": 1, "status": "Current", "owner": "lifecycle-owner",
            "sources": [], "applies_to": {"candidate": "abc"}, "risks": [], "evidence": [],
            "updated_at": "2026-09-12T12:00:00+08:00", "chg_ref": "CHG-001@v1",
            "stages": [], "gates": {}, "artifact_refs": [], "open_handoffs": [],
            "invalidation": [], "blockers": [], "next_responsibility": "dev-req",
            "confirmation_scope": "Suggested",
        }
        self.assertEqual(self.lifecycle_validator.validate_artifact(lifecycle_view), [])

    def test_8_0_route_requires_implementation_review_before_formal_g5(self) -> None:
        def node(node_id: str, stage: str, skill: str, dependencies: list[str], **extra: object) -> dict:
            result = {
                "node_id": node_id, "stage": stage, "skill": skill, "applicability": "Applicable",
                "dependencies": dependencies, "entry_conditions": [], "expected_outputs": [],
                "stop_conditions": [],
            }
            result.update(extra)
            return result

        lifecycle_view = {
            "protocol_version": "DEV-SUITE-8.0", "id": "LCV-G4-G5", "type": "lifecycle-view",
            "change": "CHG-001", "version": 1, "status": "Current", "owner": "lifecycle-owner",
            "sources": [], "applies_to": {"candidate": "abc"}, "risks": [], "evidence": [],
            "updated_at": "2026-09-12T12:00:00+08:00", "chg_ref": "CHG-001@v1",
            "stages": [], "gates": {}, "artifact_refs": [], "open_handoffs": [],
            "invalidation": [], "blockers": [], "next_responsibility": "dev-impl",
            "confirmation_scope": "Suggested",
            "route": [node("product-impl", "G4", "dev-impl", [])],
        }
        errors = self.lifecycle_validator.validate_artifact(lifecycle_view)
        self.assertTrue(any("must lead to a dev-cr review node" in error for error in errors))

        lifecycle_view["route"] = [
            node("product-impl", "G4", "dev-impl", []),
            node("product-review", "G4", "dev-cr", ["product-impl"]),
            node("formal-validation", "G5", "dev-val", ["product-impl"]),
        ]
        errors = self.lifecycle_validator.validate_artifact(lifecycle_view)
        self.assertTrue(any("must depend on all applicable dev-cr nodes" in error for error in errors))

        lifecycle_view["route"][2]["dependencies"] = ["product-review"]
        self.assertEqual(self.lifecycle_validator.validate_artifact(lifecycle_view), [])

        lifecycle_view["route"] = [
            node("product-impl", "G4", "dev-impl", []),
            node("automation-impl", "G4", "dev-impl", []),
            node("product-review", "G4", "dev-cr", ["product-impl"]),
            node("automation-review", "G4", "dev-cr", ["automation-impl"]),
            node("formal-validation", "G5", "dev-val", ["product-review"]),
        ]
        errors = self.lifecycle_validator.validate_artifact(lifecycle_view)
        self.assertTrue(any("automation-review" in error for error in errors))
        lifecycle_view["route"][4]["dependencies"] = ["product-review", "automation-review"]
        self.assertEqual(self.lifecycle_validator.validate_artifact(lifecycle_view), [])

        lifecycle_view["route"] = [
            node("product-impl", "G4", "dev-impl", []),
            node(
                "review-policy", "G4", "dev-cr", ["product-impl"],
                applicability="NotApplicable",
                applicability_reason="project low-risk review policy with owner and residual-risk record",
            ),
            node("formal-validation", "G5", "dev-val", ["product-impl"]),
        ]
        errors = self.lifecycle_validator.validate_artifact(lifecycle_view)
        self.assertTrue(any("applicability_decision is required" in error for error in errors))
        lifecycle_view["route"][1]["applicability_decision"] = {
            "basis": "POLICY-REVIEW-001@v1", "owner": "quality-owner",
            "residual_risks": [], "invalidates_when": [],
        }
        errors = self.lifecycle_validator.validate_artifact(lifecycle_view)
        self.assertTrue(any("basis must be a non-empty string list" in error for error in errors))
        self.assertTrue(any("residual_risks must be a non-empty string list" in error for error in errors))
        lifecycle_view["route"][1]["applicability_decision"] = {
            "basis": ["POLICY-REVIEW-001@v1"],
            "owner": "quality-owner",
            "residual_risks": ["test automation review deferred for low-risk fixture-only change"],
            "invalidates_when": ["assertion or production-code scope changes"],
        }
        self.assertEqual(self.lifecycle_validator.validate_artifact(lifecycle_view), [])

        for empty in (" ", [None], {"ref": " "}):
            with self.subTest(empty=empty):
                invalid = dict(lifecycle_view, chg_ref=empty)
                self.assertTrue(any("chg_ref" in error for error in self.lifecycle_validator.validate_artifact(invalid)))
                lifecycle_view["route"][1]["applicability_reason"] = empty
                errors = self.lifecycle_validator.validate_artifact(lifecycle_view)
                self.assertTrue(any("applicability_reason" in error for error in errors))

    def test_g3_design_probe_requires_matching_validation_without_g4_review(self) -> None:
        def node(node_id: str, skill: str, kind: str, dependencies: list[str],
                 outputs: list[str], refs: list[str]) -> dict:
            return {
                "node_id": node_id, "stage": "G3", "skill": skill,
                "route_kind": kind, "applicability": "Applicable",
                "dependencies": dependencies, "design_refs": refs,
                "entry_conditions": [], "expected_outputs": outputs, "stop_conditions": [],
            }

        probe = node("probe", "dev-impl", "design-probe", [], ["probe-evidence"], ["DVAL-001@v1"])
        validation = node(
            "check-probe", "dev-val", "design-validation", ["probe"],
            ["RUN", "EVD"], ["DVAL-001@v1"],
        )
        view = {
            "protocol_version": "DEV-SUITE-8.1", "id": "LCV-PROBE", "type": "lifecycle-view",
            "change": "CHG-001", "version": 1, "status": "Current", "owner": "dev-orch",
            "sources": [], "applies_to": {}, "risks": [], "evidence": [],
            "updated_at": "2026-09-26T12:00:00+08:00", "chg_ref": "CHG-001@v1",
            "stages": [], "gates": {}, "artifact_refs": [], "open_handoffs": [],
            "invalidation": [], "blockers": [], "next_responsibility": "dev-impl",
            "confirmation_scope": "Suggested", "route": [probe, validation],
        }
        self.assertEqual(self.lifecycle_validator.validate_artifact(view), [])
        validation["expected_outputs"] = ["EVD", "RUN"]
        self.assertEqual(self.lifecycle_validator.validate_artifact(view), [])
        validation["expected_outputs"] = ["RUN", "EVD"]
        view["protocol_version"] = "DEV-SUITE-8.0"
        self.assertTrue(any(
            "must use stage G4" in error
            for error in self.lifecycle_validator.validate_artifact(view)
        ))
        view["protocol_version"] = "DEV-SUITE-8.1"

        view["route"] = [probe]
        errors = self.lifecycle_validator.validate_artifact(view)
        self.assertTrue(any("must lead to a G3 dev-val design-validation" in error for error in errors))

        view["route"] = [probe, validation]
        probe["expected_outputs"] = ["IMP"]
        errors = self.lifecycle_validator.validate_artifact(view)
        self.assertTrue(any("must only output probe-evidence" in error for error in errors))
        probe["expected_outputs"] = ["probe-evidence"]

        validation["design_refs"] = ["DVAL-002@v1"]
        errors = self.lifecycle_validator.validate_artifact(view)
        self.assertTrue(any("same DVAL" in error for error in errors))
        probe["design_refs"] = ["DVAL-001@v1", "DEC-X"]
        validation["design_refs"] = ["DVAL-001@v2", "DEC-X"]
        errors = self.lifecycle_validator.validate_artifact(view)
        self.assertTrue(any("same DVAL" in error for error in errors))
        validation["design_refs"] = ["DVAL-001@v1"]

        probe["design_refs"] = ["DVAL-001"]
        errors = self.lifecycle_validator.validate_artifact(view)
        self.assertTrue(any("versioned DVAL" in error for error in errors))
        probe["design_refs"] = [{"invalid": "ref"}]
        self.assertTrue(self.lifecycle_validator.validate_artifact(view))
        probe["design_refs"] = ["DVAL-001@v1"]
        del probe["route_kind"]
        errors = self.lifecycle_validator.validate_artifact(view)
        self.assertTrue(any("must use stage G4" in error for error in errors))
        self.assertTrue(any("must lead to a dev-cr review node" in error for error in errors))

    def test_8_1_change_has_no_route_or_gate_copy(self) -> None:
        change = {
            "protocol_version": "DEV-SUITE-8.1", "id": "CHG-SUMMARY", "type": "lifecycle-change",
            "change": "CHG-SUMMARY", "version": 1, "status": "Draft", "owner": "dev-orch",
            "sources": [], "applies_to": {}, "risks": [], "evidence": [],
            "updated_at": "2026-09-26T12:00:00+08:00", "objective": "change",
            "scope": {}, "non_scope": [], "change_types": ["fix"],
            "handoff_refs": [], "open_handoffs": [], "artifact_refs": [], "completion": {},
        }
        self.assertEqual(self.lifecycle_validator.validate_artifact(change), [])
        for field, value in (
            ("route", ["G3"]), ("gates", {"G3": "Suggested"}),
            ("lifecycle_route_ref", "LCV-SUMMARY@v2"),
        ):
            with self.subTest(field=field):
                change[field] = value
                self.assertTrue(any(
                    "LCV-owned" in error for error in self.lifecycle_validator.validate_artifact(change)
                ))
                del change[field]
        change["protocol_version"] = "DEV-SUITE-8.0"
        change["route"] = ["G3"]
        change["gates"] = {"G3": "Suggested"}
        self.assertEqual(self.lifecycle_validator.validate_artifact(change), [])
        for node in ("dev-hld", {"skill": "dev-lld", "stage": "G3"}, "dev-dsn",
                     {"skill": "dev-dsn", "stage": "G4"}):
            with self.subTest(node=node):
                self.assertTrue(self.lifecycle_validator.validate_artifact(dict(change, route=[node])))
        change["route"] = [{"skill": "dev-dsn", "stage": "G3"}]
        self.assertEqual(self.lifecycle_validator.validate_artifact(change), [])

    def test_orchestrator_preserves_execution_boundaries(self) -> None:
        document = json.loads((ORCH_ROOT / "tests" / "orchestration-cases.json").read_text(encoding="utf-8"))
        cases = {case["id"]: case for case in document["cases"]}
        invariants = " ".join(item for case in cases.values() for item in case["invariants"])
        self.assertNotRegex(invariants, r"LC")
        self.assertEqual(cases["single-stage-direct-route"]["mode"], "direct")
        for case_id, owner in (
            ("business-understanding-direct", "dev-spec"),
            ("verified-observation-direct", "dev-spec"),
            ("business-discovery-direct", "dev-ctx"),
            ("technical-guide-direct", "dev-ctx"),
            ("feature-context-direct", "dev-ctx"),
            ("business-question-direct", "dev-ctx"),
        ):
            with self.subTest(case_id=case_id):
                business = cases[case_id]
                self.assertEqual(business["mode"], "direct")
                self.assertEqual(business["route"], [owner])
                self.assertFalse(business["route_change_requested"])
        specification = cases["rule-specification-direct"]
        self.assertEqual(specification["mode"], "direct")
        self.assertEqual(specification["route"], ["dev-spec"])
        self.assertFalse(specification["route_change_requested"])
        self.assertTrue(any("second specification source" in item for item in specification["invariants"]))
        self.assertTrue(any("propagation" in item for item in specification["invariants"]))
        self.assertEqual(cases["depth-limit-fallback"]["mode"], "session-coordinate")
        self.assertEqual(cases["external-state-unavailable"]["mode"], "route-only")
        self.assertEqual(cases["migration-development-readiness"]["route"][-1], "dev-val")
        self.assertNotIn("dev-rel", cases["migration-development-readiness"]["route"])
        self.assertNotIn("dev-ops", cases["migration-development-readiness"]["route"])
        self.assertTrue(cases["promotion-boundary"]["requires_explicit_authorization"])
        self.assertIn("dev-fia", cases["frontend-consumer-alignment"]["route"])
        self.assertIn(["dev-fia", "dev-test"], cases["frontend-consumer-alignment"]["parallel_groups"])
        self.assertEqual(cases["codex-session-coordinate"]["mode"], "session-coordinate")
        self.assertEqual(cases["codex-native-unavailable"]["mode"], "session-coordinate")
        self.assertIn("dev-cr", cases["codex-session-coordinate"]["route"])
        for case_id in ("design-architecture-only", "design-detail-only"):
            self.assertEqual(cases[case_id]["route"], ["dev-dsn"])
            self.assertEqual(cases[case_id]["mode"], "direct")
        for case_id in ("brownfield-end-to-end", "design-local-decision"):
            self.assertEqual(cases[case_id]["route"].count("dev-dsn"), 1)
        for case_id, case in cases.items():
            if case_id == "missing-lifecycle-route":
                self.assertIsNone(case["lifecycle_route_ref"])
                self.assertEqual(case["lifecycle_route_status"], "missing")
                self.assertEqual(case["route"], [])
            else:
                if case["mode"] == "direct":
                    self.assertIsNone(case["lifecycle_route_ref"])
                else:
                    self.assertTrue(case["lifecycle_route_ref"])
                    self.assertNotIn("dev-spec", case["route"])
            self.assertIsInstance(case["route_change_requested"], bool)
            self.assertNotIn("dev-orch", case["route"])
        self.assertTrue(cases["handoff-rejection-replan"]["route_change_requested"])
        self.assertTrue(cases["input-version-invalidation"]["route_change_requested"])

    def test_orchestrator_owns_lifecycle_and_runtime(self) -> None:
        orchestrator = (ORCH_ROOT / "AGENT.md").read_text(encoding="utf-8")
        interface = (ORCH_ROOT / "references" / "orchestration-interface.md").read_text(encoding="utf-8")
        for link in ("lifecycle-state-model.md", "orchestration-interface.md", "invalidation-rules.md"):
            self.assertIn(link, orchestrator)
        for field in ("lifecycle_route_ref", "route_change_request", "coordination_status"):
            self.assertIn(field, interface)
            self.assertIn(field, orchestrator)

    def test_development_boundary_excludes_release_and_operations(self) -> None:
        plugin = json.loads((SUITE_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertFalse(any("dev-rel" in item or "dev-ops" in item for item in plugin["skills"]))
        self.assertFalse((SUITE_ROOT / "dev-rel").exists())
        self.assertFalse((SUITE_ROOT / "dev-ops").exists())
        self.assertFalse((SUITE_ROOT / ".claude" / "skills" / "dev-rel").exists())
        self.assertFalse((SUITE_ROOT / ".claude" / "skills" / "dev-ops").exists())
        lifecycle = (ORCH_ROOT / "references" / "lifecycle-state-model.md").read_text(encoding="utf-8")
        self.assertNotRegex(lifecycle, r"(?<![A-Za-z0-9])G[67](?![0-9])")
        self.assertEqual(self.suite_validator.EXPECTED_ROUTE_STAGES, {f"G{i}" for i in range(6)})

    def test_design_and_test_drafts_are_parallel_in_both_scenario_catalogs(self):
        pair = {"dev-test", "dev-dsn"}
        for name in ("orchestration-cases.json", "end-to-end-cases.json"):
            cases = json.loads((ORCH_ROOT / "tests" / name).read_text(encoding="utf-8"))["cases"]
            for case in cases:
                route = case["route"]
                if not pair.issubset(route):
                    continue
                with self.subTest(catalog=name, case=case["id"]):
                    self.assertTrue(any(pair.issubset(group) for group in case.get("parallel_groups", [])))
                    if "dev-req" in route:
                        for skill in pair:
                            self.assertLess(route.index("dev-req"), route.index(skill))

    def test_frontend_alignment_starts_with_implementation_and_rechecks_the_candidate(self):
        for catalog, name in (("orchestration", "frontend-consumer-alignment"),
                              ("end-to-end", "frontend-interface-alignment")):
            cases = json.loads((ORCH_ROOT / "tests" / f"{catalog}-cases.json").read_text(encoding="utf-8"))["cases"]
            by_id = {case["id"]: case for case in cases}
            self.assertEqual(by_id["existing-contract-direct"]["route"], ["dev-fia"])
            route = by_id[name]["route"]
            self.assertEqual(route.count("dev-fia"), 2)
            self.assertIn(["dev-fia", "dev-impl"], by_id[name]["parallel_groups"])
            self.assertIn(["dev-fia", "dev-cr"], by_id[name]["parallel_groups"])
            self.assertLess(route.index("dev-impl"), route.index("dev-fia", route.index("dev-fia") + 1))
            self.assertIn("dev-cr", route)

    def test_test_design_and_automation_have_explicit_lifecycle_gates(self) -> None:
        cases = json.loads((ORCH_ROOT / "tests/end-to-end-cases.json").read_text(encoding="utf-8"))
        automation = next(c for c in cases["cases"] if c["id"] == "test-automation-loop")
        self.assertEqual(automation["route"], ["dev-test", "dev-impl", "dev-cr", "dev-val"])
        for name in ("dev-test", "dev-impl", "dev-cr", "dev-val"):
            skill = (SUITE_ROOT / name / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("IMP(kind=test-automation)", skill, name)

    def test_reports_project_protocol_records_without_a_parallel_artifact(self):
        for name, model, fields in (
            ("dev-val", "output-contracts", ("RUN", "EVD", "GATE")),
            ("dev-impl", "implementation-unit", ("IMP", "BUILD")),
            ("dev-cr", "output-contracts", ("REV",)),
        ):
            refs = SUITE_ROOT / name / "references"
            outline = (refs / "outline.md").read_text(encoding="utf-8")
            contract = (refs / f"{model}.md").read_text(encoding="utf-8")
            for field in fields:
                self.assertIn(field, outline, name)
                self.assertIn(field, contract, name)
            self.assertNotIn("protocol_version", outline)
            self.assertNotRegex(contract, r"type:\s*(?:validation|implementation|review)-report\b")

    def test_handoff_rejects_unqualified_acceptance_timestamp(self) -> None:
        handoff = {
            "protocol_version": "DEV-SUITE-7.0", "id": "HOF-003", "type": "handoff",
            "change": "CHG-001", "version": 1, "status": "Accepted", "owner": "review-owner",
            "sources": [], "applies_to": {}, "risks": [], "evidence": [],
            "updated_at": "2026-08-14T12:00:00+08:00", "from": "dev-impl", "to": "dev-cr",
            "reason": "review", "inputs": [], "preserved_behavior": [], "decisions": [],
            "unresolved": [], "invalidated": [], "expected_outputs": ["REV"], "entry_conditions": [],
            "acceptance": {"accepted_by": "review-owner", "accepted_at": "today"},
        }
        errors = self.lifecycle_validator.validate_artifact(handoff)
        self.assertTrue(any("acceptance.accepted_by" in error for error in errors))

    def test_8_0_acknowledged_and_superseded_statuses_require_their_records(self) -> None:
        handoff = {
            "protocol_version": "DEV-SUITE-8.0", "id": "HOF-004", "type": "handoff",
            "change": "CHG-001", "version": 1, "status": "Acknowledged", "owner": "implementation-owner",
            "sources": [], "applies_to": {}, "risks": [], "evidence": [],
            "updated_at": "2026-09-12T12:00:00+08:00", "from": "dev-dsn", "to": "dev-impl",
            "reason": "implementation", "inputs": [], "preserved_behavior": [], "decisions": [],
            "unresolved": [], "invalidated": [], "expected_outputs": ["IMP"], "entry_conditions": [],
        }
        errors = self.lifecycle_validator.validate_artifact(handoff)
        self.assertTrue(any("acknowledgement.acknowledged_by" in error for error in errors))

        handoff["acknowledgement"] = {
            "acknowledged_by": "implementation-owner", "acknowledged_at": "2026-09-12T12:01:00+08:00",
        }
        self.assertEqual(self.lifecycle_validator.validate_artifact(handoff), [])

        handoff["status"] = "Superseded"
        errors = self.lifecycle_validator.validate_artifact(handoff)
        self.assertTrue(any("supersession.reason" in error for error in errors))

        handoff["supersession"] = {
            "reason": "replaced by HOF-005", "superseded_by": "lifecycle-owner",
            "superseded_at": "2026-09-12T12:02:00+08:00",
        }
        self.assertEqual(self.lifecycle_validator.validate_artifact(handoff), [])


if __name__ == "__main__":
    unittest.main()
