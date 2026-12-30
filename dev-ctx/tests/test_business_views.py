"""检查技能指引和前向用例，不约束用户文档的标题、顺序或数量。"""
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = (ROOT / "SKILL.md").read_text(encoding="utf8")


class BusinessContractTests(unittest.TestCase):
    def guide(self, name):
        path = f"references/{name}.md"
        self.assertIn(path, SKILL)
        return (ROOT / path).read_text(encoding="utf8")

    def test_guidance_reaches_analysis_evidence_and_handoffs(self):
        for name in ("outline", "business-analysis", "completeness"):
            self.assertTrue(self.guide(name).strip())
        for link in ("../dev-spec/SKILL.md", "references/evidence-model.md",
                     "../dev-orch/references/rule-reconciliation.md"):
            self.assertIn(link, SKILL)
            self.assertTrue((ROOT / link).is_file())
        for target in ("dev-spec", "dev-req", "dev-dsn", "dev-fix"):
            self.assertIn(target, SKILL)

    def test_platform_entries_use_the_same_core_and_invocation_policy(self):
        for host in (".agents", ".claude"):
            with self.subTest(host=host):
                entry = ROOT.parent / host / "skills" / ROOT.name
                adapter = (entry / "SKILL.md").read_text("utf8")
                self.assertIn("name: dev-ctx", adapter)
                self.assertIn("../../../dev-ctx/SKILL.md", adapter)
                self.assertEqual((entry / "../../../dev-ctx/SKILL.md").resolve(), ROOT / "SKILL.md")
                if host == ".agents":
                    policy = (entry / "agents/openai.yaml").read_text("utf8")
                    self.assertIn("allow_implicit_invocation: false", policy)
                else:
                    self.assertIn("disable-model-invocation: true", adapter)

    def test_no_sample_evidence_or_compulsory_diagram(self):
        live = "\n".join([SKILL, *(p.read_text("utf8") for p in (ROOT / "references").glob("*.md"))])
        self.assertNotRegex(live, r"tests[/\\]")
        sample = (ROOT / "tests/examples/evidence.md").read_text("utf8").strip()
        self.assertTrue(sample)
        self.assertNotIn(sample, live)
        self.assertNotRegex(live, r"(?:^|。)用一张总览图呈现|(?<!不)(?:必须|一律|强制)(?:输出|提供|附上)[^。]*总览图")
        self.assertNotRegex(live, r"(?<!不)(?:必须|一律|强制)按(?:全部|所有|各)?分析维度(?:逐项|分别)?(?:生成|设置|编写)章节")

    def test_forward_cases_include_contrasting_requests_on_identical_evidence(self):
        fixtures = json.loads((ROOT / "tests/business-cases.json").read_text(encoding="utf8"))
        groups = []
        features = set()
        for fixture in fixtures:
            self.assertTrue(fixture["evidence"].strip())
            groups.append({case["mode"] for case in fixture["requests"]})
            for case in fixture["requests"]:
                with self.subTest(prompt=case["prompt"]):
                    features.update(case.get("features", []))
                    for field in ("prompt", "expect", "avoid"):
                        self.assertTrue(case[field].strip())
                    self.assertNotEqual(case["expect"], case["avoid"])
        self.assertTrue({"text-only", "reversed", "unverified"} <= features)
        self.assertTrue(any({"feature", "domain", "question"} <= modes for modes in groups))
        self.assertTrue(any({"feature", "technical", "question"} <= modes for modes in groups))
        self.assertTrue({"same-step", "partial", "manual-only", "code-only"} <= features)
        self.assertTrue({"spec", "backfill"} <= set().union(*groups))


if __name__ == "__main__":
    unittest.main()
