from __future__ import annotations

import importlib.util
import json
import unittest
from pathlib import Path
from unittest.mock import patch


SUITE_ROOT = Path(__file__).resolve().parents[2]


def load(name: str, relative: str):
    spec = importlib.util.spec_from_file_location(name, SUITE_ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RouteCapabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.lifecycle = load("route_lifecycle", "dev-orch/scripts/validate_lifecycle_artifact.py")
        cls.suite = load("route_suite", "dev-orch/scripts/validate_suite.py")

    def view(self, skill: object = "dev-req", stage: object = "G1", protocol: str = "DEV-SUITE-8.1") -> dict:
        return {
            "protocol_version": protocol, "id": "LCV-CAPABILITY", "type": "lifecycle-view",
            "change": "CHG-001", "version": 1, "status": "Current", "owner": "dev-orch",
            "sources": [], "applies_to": {}, "risks": [], "evidence": [],
            "updated_at": "2026-10-11T12:00:00+08:00", "chg_ref": "CHG-001@v1",
            "stages": [], "gates": {}, "artifact_refs": [], "open_handoffs": [],
            "invalidation": [], "blockers": [], "next_responsibility": "dev-req", "confirmation_scope": "Suggested",
            "route": [{
                "node_id": "requirements", "skill": skill, "stage": stage, "applicability": "Applicable",
                "dependencies": [], "entry_conditions": [], "expected_outputs": [], "stop_conditions": [],
            }],
        }

    def test_shared_route_cases(self):
        fixtures = json.loads(Path(__file__).with_name("route-cases.json").read_text(encoding="utf-8"))
        for case in fixtures["cases"]:
            with self.subTest(case=case["name"]):
                view = self.view(protocol=case.get("protocol", "DEV-SUITE-8.1"))
                view["route"] = [
                    {**view["route"][0], "node_id": key, **fixtures["nodes"][key],
                     **case.get("override", {}).get(key, {})}
                    for key in case["use"]
                ]
                errors = self.lifecycle.validate_artifact(view)
                self.assertEqual(not errors, case["valid"], errors)

    def test_current_routes_reject_retired_unknown_control_and_malformed_skills(self) -> None:
        for protocol in ("DEV-SUITE-8.0", "DEV-SUITE-8.1"):
            for skill in (
                "dev-lc", "dev-lifecycle", "dev-rel", "dev-ops", "dev-hld", "dev-lld", "dev-biz",
                "dev-orch", "dev-unknown", "", None, [], {}, 1,
            ):
                with self.subTest(protocol=protocol, skill=skill):
                    errors = self.lifecycle.validate_artifact(self.view(skill=skill, protocol=protocol))
                    self.assertTrue(any(".skill" in error for error in errors), errors)

    def test_current_routes_reject_removed_unknown_and_malformed_stages(self) -> None:
        for protocol in ("DEV-SUITE-8.0", "DEV-SUITE-8.1"):
            for stage in ("G6", "G7", "G8", "g1", "", None, [], {}, 1):
                with self.subTest(protocol=protocol, stage=stage):
                    errors = self.lifecycle.validate_artifact(self.view(stage=stage, protocol=protocol))
                    self.assertTrue(any(".stage" in error for error in errors), errors)

    def test_all_current_professionals_and_development_stages_remain_valid(self) -> None:
        stages = {
            "dev-ctx": "G0", "dev-fix": "G0", "dev-req": "G1", "dev-dsn": "G3", "dev-fia": "G3",
            "dev-test": "G1", "dev-impl": "G4", "dev-cr": "G4", "dev-val": "G5",
        }
        for skill, stage in stages.items():
            with self.subTest(skill=skill):
                view = self.view(skill=skill, stage=stage)
                if skill == "dev-impl":
                    view["route"].append(dict(view["route"][0], node_id="review", skill="dev-cr", dependencies=["requirements"]))
                self.assertEqual(self.lifecycle.validate_artifact(view), [])

    def test_design_allows_architecture_detail_or_both(self) -> None:
        for protocol in ("DEV-SUITE-8.0", "DEV-SUITE-8.1"):
            for stages in (("G2",), ("G3",), ("G2", "G3")):
                with self.subTest(protocol=protocol, stages=stages):
                    view = self.view("dev-dsn", stages[0], protocol)
                    view["route"] = [
                        dict(view["route"][0], node_id=stage, stage=stage, dependencies=list(stages[:index]))
                        for index, stage in enumerate(stages)
                    ]
                    self.assertEqual(self.lifecycle.validate_artifact(view), [])

    def test_design_and_initial_test_design_share_requirements_without_waiting_on_each_other(self):
        for protocol in ("DEV-SUITE-8.0", "DEV-SUITE-8.1"):
            for stage in ("G2", "G3"):
                with self.subTest(protocol=protocol, stage=stage):
                    view = self.view(protocol=protocol)
                    req = view["route"][0]
                    design = dict(req, node_id="design", skill="dev-dsn", stage=stage, dependencies=["requirements"])
                    draft = dict(req, node_id="draft", skill="dev-test", dependencies=["requirements"])
                    contract = dict(req, node_id="contract", skill="dev-fia", stage="G3", dependencies=["design"])
                    refine = dict(draft, node_id="refine", stage="G3", dependencies=["draft", "contract"])
                    view["route"] = [req, design, draft, contract, refine]
                    self.assertEqual(self.lifecycle.validate_artifact(view), [])
                    for node, dependency in ((draft, "design"), (draft, "contract"), (design, "draft")):
                        with self.subTest(node=node["node_id"], dependency=dependency):
                            node["dependencies"].append(dependency)
                            errors = self.lifecycle.validate_artifact(view)
                            node["dependencies"].pop()
                            self.assertTrue(any("G1 dev-test" in error and "dev-dsn" in error for error in errors), errors)

    def test_direct_detail_can_share_a_contract_without_architecture(self):
        view = self.view()
        req = view["route"][0]
        common = dict(req, node_id="common", skill="dev-dsn", stage="G3",
                      dependencies=["requirements"], expected_outputs=["API"])
        reader = dict(common, node_id="reader", dependencies=["common"], expected_outputs=["DET"])
        writer = dict(reader, node_id="writer")
        independent = dict(reader, node_id="local", dependencies=["requirements"])
        view["route"].extend([common, reader, writer, independent])
        self.assertEqual(self.lifecycle.validate_artifact(view), [])
        common["dependencies"] = ["writer"]
        errors = self.lifecycle.validate_artifact(view)
        self.assertTrue(any("acyclic" in error for error in errors), errors)

    def test_design_books_share_architecture_but_have_distinct_dependencies(self):
        view = self.view()
        req = view["route"][0]
        arch = dict(req, node_id="architecture", skill="dev-dsn", stage="G2",
                    dependencies=["requirements"], expected_outputs=["MOD", "FLOW", "DEC", "VAL"])
        ingest = dict(arch, node_id="ingest", stage="G3", dependencies=["architecture"],
                     expected_outputs=["DET", "DATA", "DVAL"])
        index = dict(ingest, node_id="index")
        draft = dict(req, node_id="test", skill="dev-test", dependencies=["requirements"])
        view["route"].extend([arch, ingest, index, draft])
        self.assertEqual(self.lifecycle.validate_artifact(view), [])
        for book in (ingest, index):
            book["dependencies"] = ["architecture", "test"]
            self.assertTrue(self.lifecycle.validate_artifact(view))
            book["dependencies"] = ["architecture"]
        index["node_id"] = "ingest"
        self.assertTrue(self.lifecycle.validate_artifact(view))

    def test_design_rejects_other_stages(self) -> None:
        for protocol in ("DEV-SUITE-8.0", "DEV-SUITE-8.1"):
            for stage in ("G0", "G1", "G4", "G5", None, [], {}):
                with self.subTest(protocol=protocol, stage=stage):
                    errors = self.lifecycle.validate_artifact(self.view("dev-dsn", stage, protocol))
                    self.assertTrue(any(".stage" in error for error in errors), errors)

    def test_fia_draft_and_implementation_are_independent_inputs_to_reconciliation(self):
        for protocol in ("DEV-SUITE-8.0", "DEV-SUITE-8.1"):
            view = self.view("dev-fia", "G3", protocol)
            draft = dict(view["route"][0], node_id="draft")
            impl = dict(draft, node_id="impl", stage="G4", skill="dev-impl", expected_outputs=["IMP"])
            review = dict(impl, node_id="review", skill="dev-cr", dependencies=["impl"])
            check = dict(draft, node_id="check", stage="G4", dependencies=["draft", "impl"])
            for route in ([draft], [impl, review], [draft, impl, check, review],
                          [draft, dict(impl, expected_outputs=["IMP(kind=test-automation)", "BUILD"]), review]):
                self.assertEqual(self.lifecycle.validate_artifact(dict(view, route=route)), [])
            for route in (
                [dict(draft, stage="G2")],
                [draft, impl, review],
                [draft, impl, review, dict(check, dependencies=["impl"])],
                [draft, impl, review, dict(check, dependencies=["draft"])],
                [draft, impl, review, dict(check, applicability="NotApplicable", applicability_reason="skip")],
                [dict(draft, dependencies=["review"]), impl, review, check],
                [draft, dict(impl, dependencies=["draft"]), review, check],
                [draft, impl, review, check, dict(draft, node_id="uncovered")],
                [draft, dict(impl, expected_outputs=["IMP(kind=test-automation)"]), review, check],
            ):
                with self.subTest(protocol=protocol, route=route):
                    errors = self.lifecycle.validate_artifact(dict(view, route=route))
                    self.assertTrue(any("dev-fia" in error for error in errors), errors)

    def test_fix_stage(self):
        for protocol in ("DEV-SUITE-8.0", "DEV-SUITE-8.1"):
            for stage in ("G0", "G1", "G2", "G3", "G4", "G5"):
                with self.subTest(protocol=protocol, stage=stage):
                    errors = self.lifecycle.validate_artifact(self.view("dev-fix", stage, protocol))
                    self.assertEqual(bool(errors), stage != "G0", errors)

    def test_historical_protocols_preserve_removed_route_interpretation(self) -> None:
        for protocol in ("DEV-SUITE-7.0", "DEV-SUITE-7.1"):
            for skill, stage in (("dev-rel", "G6"), ("dev-hld", "G2"), ("dev-lld", "G3")):
                with self.subTest(protocol=protocol, skill=skill):
                    self.assertEqual(self.lifecycle.validate_artifact(self.view(skill, stage, protocol)), [])

    def test_retired_design_responsibilities_are_historical_only(self) -> None:
        for protocol in ("DEV-SUITE-7.0", "DEV-SUITE-7.1", "DEV-SUITE-8.0", "DEV-SUITE-8.1"):
            for skill in ("dev-hld", "dev-lld"):
                for field in ("owner", "next_responsibility", "from", "to"):
                    with self.subTest(protocol=protocol, skill=skill, field=field):
                        document = self.view(protocol=protocol)
                        if field in ("from", "to"):
                            document.update({
                                "id": "HOF-DESIGN", "type": "handoff", "status": "Prepared",
                                "from": "dev-req", "to": "dev-impl", "reason": "design",
                                "inputs": [], "preserved_behavior": [], "decisions": [], "unresolved": [],
                                "invalidated": [], "expected_outputs": [], "entry_conditions": [],
                            })
                        document[field] = skill
                        errors = self.lifecycle.validate_artifact(document)
                        if protocol.startswith("DEV-SUITE-7."):
                            self.assertEqual(errors, [])
                        else:
                            self.assertTrue(any(field in error for error in errors), errors)

    def test_suite_rejects_retired_component_and_adapter_paths(self) -> None:
        exists = Path.exists
        relatives = [
            relative
            for name in ("dev-lc", "dev-lifecycle", "dev-rel", "dev-ops", "dev-hld", "dev-lld", "dev-biz")
            for relative in (
                name, f".claude/skills/{name}", f".agents/skills/{name}", f".codex/skills/{name}",
                f".claude/commands/{name}.md",
                f".claude/agents/{name}.md", f".codex/agents/{name}.toml",
            )
        ]
        retired = {SUITE_ROOT / relative for relative in relatives}
        with patch.object(Path, "exists", lambda path: path in retired or exists(path)):
            errors = self.suite.validate_suite(SUITE_ROOT)
        for relative in relatives:
            with self.subTest(relative=relative):
                self.assertTrue(any("retired component" in error and error.endswith(f": {relative}") for error in errors), relative)

    def test_suite_checks_runtime_and_artifact_route_registries(self) -> None:
        self.assertEqual(getattr(self.lifecycle, "ROUTE_SKILLS", set()), self.suite.EXPECTED_LIFECYCLE_SKILLS)
        self.assertEqual(getattr(self.lifecycle, "ROUTE_STAGES", set()), {f"G{index}" for index in range(6)})
        read_text = Path.read_text
        runtime = SUITE_ROOT / "dev-state/server/state-store.mjs"

        for registry, before, after in (("ROUTE_SKILLS", "dev-ctx", "dev-rel"), ("ROUTE_STAGES", "G0", "G6")):
            def changed_registry(path: Path, *args, **kwargs):
                text = read_text(path, *args, **kwargs)
                return text.replace(f'"{before}"', f'"{after}"').replace(f"'{before}'", f"'{after}'") if path == runtime else text

            with self.subTest(registry=registry), patch.object(Path, "read_text", changed_registry):
                errors = self.suite.validate_suite(SUITE_ROOT)
            self.assertTrue(any(registry in error for error in errors), errors)

    def test_context_retains_g0_and_only_specification_stays_direct_only(self) -> None:
        self.assertEqual(self.suite.EXPECTED_SKILLS - self.suite.EXPECTED_LIFECYCLE_SKILLS, {"dev-spec"})
        for protocol in ("DEV-SUITE-8.0", "DEV-SUITE-8.1"):
            with self.subTest(protocol=protocol):
                self.assertEqual(self.lifecycle.validate_artifact(self.view("dev-ctx", "G0", protocol)), [])
                errors = self.lifecycle.validate_artifact(self.view("dev-spec", "G0", protocol))
                self.assertTrue(any(".skill" in error for error in errors), errors)


if __name__ == "__main__":
    unittest.main()
