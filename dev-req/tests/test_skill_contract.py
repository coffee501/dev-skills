"""验证协议、引用和测试样本的一致性。开放式评审用 behavior-cases.json 走查。"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SUITE_ROOT = ROOT.parent
SKILL = (ROOT / "SKILL.md").read_text("utf8")
GUIDES = {file.stem: file.read_text("utf8") for file in (ROOT / "references").glob("*.md")}
EXAMPLES = ROOT / "tests/examples"


def trace_pairs(example):
    """只还原测试样本中的编号关联，表头、标题和字段顺序均不参与判断。"""
    pairs = set()
    for line in example.splitlines():
        ids = re.findall(r"(?:AC|REQ|RULE)-\d+(?:-\d+)?", line)
        targets = [key for key in ids if not key.startswith("AC-")]
        if "权限约束" in line:
            targets.append("权限约束")
        for ac in set(ids) - set(targets):
            pairs.update((ac, target) for target in targets)
    return pairs


def batch_outcomes(example):
    """仅提取测试数据中指定验收的最终赋值，不推测任意需求文本的对错。"""
    return sorted((item, value) for line in example.splitlines() if "AC-003-02" in line
                  for item, value in re.findall(r"([甲乙])\s*(?:=|→|为)\s*([AB]\d*)", line))


class DevReqContractTests(unittest.TestCase):
    def test_guides_and_shared_contracts_are_reachable(self):
        for guide in ("outline", "output-contracts", "implementation-to-requirements", "requirement-framework"):
            self.assertTrue(GUIDES[guide].strip())
            self.assertIn(f"references/{guide}.md", SKILL)
        for protocol in ("document-header", "rule-impact", "rule-reconciliation", "handoff-contract",
                         "artifact-contract", "invalidation-rules"):
            self.assertIn(f"../dev-orch/references/{protocol}.md", SKILL)
        self.assertIn("document-header.md", GUIDES["outline"])

    def test_identifiers_and_handoff_bindings(self):
        # 只锁定跨技能协议名。业务裁决、版本复用和例外由前向场景走查。
        tokens = {
            "entry": ("P0", "P1", "P2", "CAND-*", "Changed", "Unchanged", "Unknown", "Disabled",
                      "CHG", "RULEINC", "dev-ctx", "dev-spec", "dev-dsn", "dev-test"),
            "output-contracts": ("G1", "REQ", "RULE", "AC", "confirmation.rule_sources", "RULEINC",
                                 "dev-spec", "dev-dsn", "dev-test", "dev-fia", "dev-val"),
            "implementation-to-requirements": ("CAND-*", "REQ", "RULE", "AC", "dev-dsn", "dev-req"),
        }
        for guide, keys in tokens.items():
            content = SKILL if guide == "entry" else GUIDES[guide]
            for key in keys:
                with self.subTest(guide=guide, key=key):
                    self.assertRegex(content, rf"(?<![A-Za-z0-9_]){re.escape(key)}(?![A-Za-z0-9_])")

    def test_examples_do_not_supply_rules_or_layout(self):
        live = "\n".join([SKILL, *GUIDES.values()])
        self.assertNotRegex(live, r"tests[/\\]")
        self.assertNotRegex(live, r"(?:默认|必须|统一)按第\s*\d+(?:～\d+)?\s*章|只读\s*\d+\.\d+|第八章写法|8\.2 追踪表")
        for name in ("trace", "quantity", "scenarios"):
            sample = (EXAMPLES / f"{name}.md").read_text("utf8").strip()
            self.assertTrue(sample)
            for paragraph in re.split(r"\n\s*\n", sample):
                if paragraph.strip() and not paragraph.startswith("#"):
                    self.assertNotIn(paragraph, live)

    def test_review_scenarios_cover_equivalence_and_defects(self):
        cases = json.loads((ROOT / "tests/behavior-cases.json").read_text("utf8"))["cases"]
        reviews = [set(case.get("features", [])) for case in cases if case["mode"] == "requirement-review"]
        for scope, comparisons in (("batch", ("equivalent", "missing", "reversed")),
                                   ("quantity", ("equivalent", "reversed"))):
            for comparison in comparisons:
                with self.subTest(scope=scope, comparison=comparison):
                    self.assertTrue(any({scope, comparison} <= features for features in reviews))
        self.assertTrue(any(case["mode"] == "reverse-discovery" and "migration" in case.get("features", [])
                            for case in cases))

    def test_behavior_cases_have_distinct_ids_and_cover_different_scopes(self):
        cases = json.loads((ROOT / "tests/behavior-cases.json").read_text("utf8"))["cases"]
        self.assertEqual(len({case["id"] for case in cases}), len(cases))
        tagged = [case for case in cases if case.get("features")]
        self.assertEqual({case["mode"] for case in cases}, {"requirement-review", "requirement-diagnosis",
                         "complete-output", "negative-trigger", "reverse-discovery", "incremental-refinement"})
        for case in cases:
            with self.subTest(case=case["id"]):
                self.assertTrue(case["id"].strip())
                self.assertTrue(case["request"].strip())
                for key in ("expected_invariants", "forbidden_outcomes"):
                    self.assertIsInstance(case[key], list)
                    self.assertTrue(case[key] and all(item.strip() for item in case[key]))
                self.assertTrue(set(case["expected_invariants"]).isdisjoint(case["forbidden_outcomes"]))
        scopes = {tag for case in tagged for tag in case["features"]}
        self.assertTrue(any({"schedule", "event"} <= set(case["features"]) for case in tagged))
        self.assertTrue({"read-only", "state", "association", "history", "batch", "quantity",
                         "calculation", "schedule", "event", "migration"} <= scopes)

    def test_quantity_example_reconciles_each_stage(self):
        example = (EXAMPLES / "quantity.md").read_text("utf8")
        stages = [tuple(map(int, values)) for values in re.findall(r"(\d+)\s*=\s*(\d+)\s*\+\s*(\d+)", example)]
        self.assertGreaterEqual(len(stages), 2)
        remaining = stages[0][0]
        for initial, completed, pending in stages:
            self.assertEqual(initial, remaining)
            self.assertEqual(initial, completed + pending)
            remaining = pending
        self.assertEqual(sum(done for _, done, _ in stages) + remaining, stages[0][0])

    def test_trace_fixture_distinguishes_layout_from_misrouting(self):
        example = (EXAMPLES / "trace.md").read_text("utf8")
        expected = {
            ("AC-003-01", "REQ-002"), ("AC-003-02", "REQ-007"),
            ("AC-003-01", "RULE-001"), ("AC-003-02", "RULE-001"),
            ("AC-011-01", "REQ-002"), ("AC-011-02", "REQ-007"),
            ("AC-011-01", "权限约束"), ("AC-011-02", "权限约束"),
        }
        self.assertEqual(trace_pairs(example), expected)
        prose = "\n".join(f"- {source} 用 {ac} 验证。" for ac, source in expected)
        self.assertEqual(trace_pairs(prose), expected)
        self.assertNotEqual(trace_pairs(prose.replace("REQ-007", "REQ-002")), expected)
        self.assertNotEqual(trace_pairs(prose.replace("RULE-001", "")), expected)

    def test_batch_outcomes_detect_wrong_target_despite_matching_counts(self):
        expected = sorted([("甲", "A"), ("乙", "B1")])
        self.assertEqual(batch_outcomes((EXAMPLES / "trace.md").read_text("utf8")), expected)
        equivalent = "新版验收\n- AC-003-02 在批量处理后乙为 B1，甲为 A。"
        self.assertEqual(batch_outcomes(equivalent), expected)
        self.assertNotEqual(batch_outcomes("AC-003-02 甲→A1，乙→B"), expected)
        self.assertNotEqual(batch_outcomes("AC-003-02 仅说明乙→B1"), expected)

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
