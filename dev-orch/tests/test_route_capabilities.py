from __future__ import annotations

import importlib.util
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

    def test_current_routes_reject_retired_unknown_control_and_malformed_skills(self) -> None:
        for protocol in ("DEV-SUITE-8.0", "DEV-SUITE-8.1"):
            for skill in ("dev-lc", "dev-lifecycle", "dev-rel", "dev-ops", "dev-orch", "dev-unknown", "", None, [], {}, 1):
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
            "dev-ctx": "G0", "dev-fix": "G0", "dev-req": "G1", "dev-hld": "G2", "dev-lld": "G3", "dev-fia": "G3",
            "dev-test": "G1", "dev-impl": "G4", "dev-cr": "G4", "dev-val": "G5",
        }
        for skill, stage in stages.items():
            with self.subTest(skill=skill):
                view = self.view(skill=skill, stage=stage)
                if skill == "dev-impl":
                    view["route"].append(dict(view["route"][0], node_id="review", skill="dev-cr", dependencies=["requirements"]))
                self.assertEqual(self.lifecycle.validate_artifact(view), [])

    def test_fix_stage(self):
        for protocol in ("DEV-SUITE-8.0", "DEV-SUITE-8.1"):
            for stage in ("G0", "G1", "G2", "G3", "G4", "G5"):
                with self.subTest(protocol=protocol, stage=stage):
                    errors = self.lifecycle.validate_artifact(self.view("dev-fix", stage, protocol))
                    self.assertEqual(bool(errors), stage != "G0", errors)

    def test_historical_protocols_preserve_removed_route_interpretation(self) -> None:
        for protocol in ("DEV-SUITE-7.0", "DEV-SUITE-7.1"):
            with self.subTest(protocol=protocol):
                self.assertEqual(self.lifecycle.validate_artifact(self.view("dev-rel", "G6", protocol)), [])

    def test_suite_rejects_retired_component_and_adapter_paths(self) -> None:
        exists = Path.exists
        for name in ("dev-lc", "dev-lifecycle", "dev-rel", "dev-ops"):
            for relative in (
                name, f".claude/skills/{name}", f".agents/skills/{name}", f".codex/skills/{name}",
                f".claude/commands/{name}.md",
                f".claude/agents/{name}.md", f".codex/agents/{name}.toml",
            ):
                retired = SUITE_ROOT / relative
                with self.subTest(relative=relative):
                    with patch.object(Path, "exists", lambda path: path == retired or exists(path)):
                        errors = self.suite.validate_suite(SUITE_ROOT)
                    self.assertTrue(any("retired component" in error and relative in error for error in errors), errors)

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

    def test_registered_direct_skills_are_rejected_as_formal_lifecycle_nodes(self) -> None:
        for skill in ("dev-biz", "dev-spec"):
            self.assertIn(skill, self.suite.EXPECTED_SKILLS)
            for protocol in ("DEV-SUITE-8.0", "DEV-SUITE-8.1"):
                with self.subTest(skill=skill, protocol=protocol):
                    errors = self.lifecycle.validate_artifact(self.view(skill=skill, stage="G0", protocol=protocol))
                    self.assertTrue(any(".skill" in error for error in errors), errors)


if __name__ == "__main__":
    unittest.main()
