from __future__ import annotations

import importlib.util
import json
import re
import unittest
from pathlib import Path


FIA_ROOT = Path(__file__).resolve().parents[1]
SUITE_ROOT = FIA_ROOT.parent


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def valid_fia(status: str = "ReadyForReview") -> dict:
    return {
        "protocol_version": "DEV-SUITE-8.0",
        "id": "FIA-001",
        "type": "frontend-interface-alignment",
        "change": "CHG-001",
        "version": 1,
        "status": status,
        "owner": "integration-owner",
        "sources": ["API-001@v2", "openapi.yaml@sha256:abc"],
        "applies_to": {"backend": "2.0", "frontend": "consumer-a"},
        "risks": [],
        "evidence": ["openapi.yaml#/paths/~1orders"],
        "updated_at": "2026-08-21T12:00:00+08:00",
        "service": "order-service",
        "consumers": ["consumer-a"],
        "contract_refs": ["API-001@v2"],
        "contract_identity": [{
            "source_type": "OpenAPI",
            "locator": "openapi.yaml",
            "version": "2.0",
            "fingerprint": "sha256:abc",
            "authority": "api-owner",
            "scope": "order operations",
        }],
        "scenarios": [{"id": "SCN-001", "name": "submit order"}],
        "operations": [{"operation_id": "submitOrder", "contract_ref": "API-001@v2", "scenario_refs": ["SCN-001"]}],
        "semantic_gaps": [],
        "compatibility": {"supported_combinations": ["frontend-current/backend-2.0"]},
        "readiness": {
            "assessment": "Ready",
            "blockers": [],
            "conditions": [],
            "assessed_at": "2026-08-21T12:00:00+08:00",
        },
        "handoff_refs": [],
    }


class FiaSkillContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.validator = load("fia_validator", FIA_ROOT / "scripts" / "validate_fia_artifact.py")
        cls.delivery = (FIA_ROOT / "references/delivery.md").read_text(encoding="utf-8")
        cls.outline = (FIA_ROOT / "references/outline.md").read_text(encoding="utf-8")
        cls.menu_template = cls.outline.partition("```markdown\n")[2].partition("```")[0]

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
            sources=["orders.py@abc123"], evidence=["orders.py@abc123#submit"],
            contract_refs=[], contract_identity=[], operations=[],
            semantic_gaps=[{"severity": "P0", "status": "Open", "impact": "unconfirmed contract",
                            "owner": "api-owner", "release_criteria": "confirm submitOrder contract"}],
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
        artifact["evidence"].append("diff@abc123..def456#submitOrder")
        artifact["semantic_gaps"] = [{
            "severity": "P0", "status": "Open", "impact": "consumer-a cannot submit an order",
            "owner": "dev-impl", "release_criteria": "recheck submitOrder against API-001@v2",
        }]
        artifact["readiness"].update(assessment="Blocked", blockers=["consumer-a/submitOrder"])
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
                            "scope": ["consumer-a/order operations"], "basis": ["API-001@v2"],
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
            "scope": ["consumer-a/order operations"], "basis": ["API-001@v2"],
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
            "consumer-a/order operations",
            {"consumers": ["consumer-a"], "operations": ["submitOrder"]},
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
            "scope": "order submission in the sandbox",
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

    def test_menu_template_follows_the_page_workflow(self) -> None:
        template = self.menu_template
        self.assertRegex(template, r"^# .+（前端代码：.+）\n\n> .+")
        self.assertEqual(re.findall(r"^## (.+)$", template, re.MULTILINE), [
            "1. 页面职责与入口", "2. 状态与枚举", "3. 接口清单", "4. UI 控件 ↔ 字段对照表",
            "5. 数据流", "6. 错误处理与前端校验", "7. 契约缺口与待办",
        ])
        self.assertIn("| 方法 | 路径 | 说明 | 请求 DTO | 响应 DTO | 触发时机 |", template)
        self.assertIn("| 弹框 | 初始化用哪个端点 | 取哪些字段 | 备注 |", template)
        for index, group in enumerate(("筛选器", "列表列", "弹窗", "操作按钮"), 1):
            with self.subTest(group=group):
                heading = f"### 4.{index} {group}"
                self.assertIn(heading, template)
                section = template.split(heading, 1)[1].split("\n##", 1)[0]
                self.assertIn("| UI 控件 | 字段 | 类型 | 来自接口 | 前端处理 | 原型锚点 |", section)
        self.assertIn("| 场景 | 表现 | 前端处理 |", template)

    def test_menu_format_handles_missing_page_evidence(self) -> None:
        self.assertRegex(self.outline, r"保留.*七章.*不适用.*不留空表")
        self.assertRegex(self.outline, r"无菜单.*消费场景")
        self.assertRegex(self.outline, r"整页.*原型.*省略.*原型锚点")
        self.assertRegex(self.outline, r"部分.*保留.*待确认")
        self.assertRegex(self.outline, r"单向.*不.*应答")

    def test_menu_supplements_stay_with_the_relevant_action(self) -> None:
        chapters = re.split(r"^## \d+\. ", self.menu_template, flags=re.MULTILINE)
        for chapter, topics in {
            2: ("2.3 状态转换与操作资格", "判定依据", "目标状态"),
            4: ("4.5 非展示字段与上下文参数", "来源", "传递", "失效"),
            5: ("时序图", "分支条件", "跨对象联动", "部分失败"),
            6: ("重复提交", "超时", "重试"),
        }.items():
            with self.subTest(chapter=chapter):
                self.assertIn("按需", chapters[chapter])
                for topic in topics:
                    self.assertIn(topic, chapters[chapter])
        appendix = self.outline.partition("## 附录（按需）")[2]
        for topic in ("版本组合矩阵", "公共契约", "脱敏样例"):
            self.assertIn(topic, appendix)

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
        for term in ("契约初稿", "实现核对", "存量独立生成", "局部诊断", "不生成任何前端代码", "共享协议不可用"):
            self.assertIn(term, skill)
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

    def test_draft_and_candidate_checks_remain_independent(self) -> None:
        self.assertRegex(self.delivery, r"G1.*dev-test.*dev-dsn.*并行")
        self.assertRegex(self.delivery, r"G3.*初稿.*已授权.*G4.*dev-impl.*并行")
        self.assertRegex(self.delivery, r"G4.*实现核对.*依赖.*初稿.*实现候选.*dev-cr.*并行")
        self.assertIn("不新增独立阶段门", self.delivery)
        self.assertRegex(self.delivery, r"清单.*不能替代.*DET")
        self.assertRegex(self.delivery, r"版本不一致.*只阻塞.*依赖")

    def test_candidate_outcomes_stay_scoped(self) -> None:
        self.assertRegex(self.delivery, r"证据不足.*不.*判定无变化")
        self.assertRegex(self.delivery, r"无变化.*证据.*复用原文")
        self.assertRegex(self.delivery, r"已确认.*增量更新.*同一份")
        self.assertRegex(self.delivery, r"未确认.*漂移.*不反写.*NeedsReview.*阻塞.*范围")
        self.assertRegex(self.delivery, r"修订.*候选.*重核")

    def test_ready_review_is_stricter_than_the_machine_envelope(self) -> None:
        checklist = (FIA_ROOT / "references/readiness-checklist.md").read_text(encoding="utf-8")
        self.assertRegex(checklist, r"\| `Ready` \|.*P0.*P1.*解决.*接受")
        contract = (FIA_ROOT / "references/output-contract.md").read_text(encoding="utf-8")
        self.assertIn("(readiness-checklist.md)", contract)
        examples = [json.loads(block) for block in re.findall(r"```json\n(.*?)```", contract, re.DOTALL)]
        example, = [doc for doc in examples if doc.get("type") == "frontend-interface-alignment"]
        self.assertEqual(example["readiness"]["assessment"], "Ready")
        self.assertEqual(self.validator.validate_artifact(example), [])
        example["semantic_gaps"] = [{
            "severity": "P1", "status": "Open", "impact": "secondary error mapping",
            "owner": "api-owner", "release_criteria": "confirm the mapping",
        }]
        self.assertEqual(self.validator.validate_artifact(example), [])


if __name__ == "__main__":
    unittest.main()
