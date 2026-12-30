"""Check decision and delivery guidance without prescribing document layout."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class DecisionBoundaries(unittest.TestCase):
    def check_terms(self, path, *terms):
        text = (ROOT / path).read_text(encoding="utf8")
        for term in terms:
            with self.subTest(path=path, term=term):
                self.assertIn(term, text)
        return text

    def test_scoped_design_and_evidence_reuse(self):
        for name, detail in (("dev-test", "AUT"), ("dev-fia", "ConditionallyReady")):
            with self.subTest(name=name):
                self.check_terms(f"{name}/SKILL.md", "references/delivery.md")
                self.check_terms(f"{name}/references/delivery.md", detail)
        self.check_terms("dev-ctx/SKILL.md", "rule-reconciliation.md", "dev-spec", "dev-req")

    def test_shared_skill_scope(self):
        target = "dev-orch/references/document-header.md"
        for path, prefix in (("README.md", ""), ("dev-req/SKILL.md", "../")):
            self.check_terms(path, f"]({prefix}{target})")
            self.assertEqual((ROOT / path).parent.joinpath(prefix, target).resolve(), ROOT / target)

    def test_run_context_uses_project_inputs(self):
        guide = (ROOT / "dev-spec/references/prepare-bundle.md").read_text(encoding="utf8")
        commands = [part for part in guide.split("`")[1::2] if "--run-context" in part]
        self.assertTrue(commands)
        for command in commands:
            args = command.split()
            self.assertIn("--path", args)
            for index, arg in enumerate(args):
                if arg == "--path":
                    self.assertRegex(args[index + 1], r'^"<[^>]+>"$')

    def test_shared_document_guidance(self):
        self.check_terms("README.md", "](dev-orch/references/document-header.md)")
        self.check_terms("dev-orch/references/document-header.md",
                         "REQ-Q-", "HLD-Q-", "LLD-Q-", "TEST-Q-", "YYYY-MM-DD")

    def test_change_history_has_one_shared_definition(self):
        target = "dev-orch/references/document-header.md"
        guide = (ROOT / target).read_text(encoding="utf8")
        columns = ["文档版本", "更改日期", "更改范围", "更改内容", "更改依据"]

        def count_headers(text):
            return sum([cell.strip() for cell in line.strip().strip("|").split("|")] == columns
                       for line in text.splitlines())

        self.assertEqual(count_headers(guide), 1)
        fields = {line.strip("| ").split("|")[0].strip() for line in guide.splitlines() if "|" in line}
        self.assertFalse({"需求编号", "需求类型", "文档版本", "文档状态", "适用范围", "编制依据", "更新日期"} - fields)
        for path in ("dev-req/SKILL.md", "dev-dsn/SKILL.md", "dev-test/SKILL.md",
                     "dev-req/references/outline.md", "dev-dsn/references/architecture-outline.md",
                     "dev-dsn/references/outline.md", "dev-test/references/outline.md"):
            with self.subTest(path=path):
                text = (ROOT / path).read_text(encoding="utf8")
                prefix = "../" if path.endswith("SKILL.md") else "../../"
                self.assertIn(f"]({prefix}{target})", text)
                self.assertEqual(count_headers(text), 0)

    def test_pre_coding_guidance_is_scoped_by_purpose(self):
        guide = (ROOT / "dev-orch/references/document-header.md").read_text(encoding="utf8")
        self.assertNotIn("所有面向用户的交付文档", guide)
        self.check_terms("dev-fix/SKILL.md", "report-contract.md")
        for name, records in (("impl", ("IMP", "BUILD")), ("cr", ("REV",)), ("val", ("RUN", "EVD", "GATE"))):
            self.check_terms(f"dev-{name}/references/outline.md", *records)

    def test_delivery_guides_keep_decisions_in_context(self):
        # Avoid prescribing a common report layout across different stages.
        for path, obsolete in (
            ("ctx/references/outline.md", "同一条业务逻辑在最相关的章节写一次"),
            ("req/references/outline.md", "未决结果只引用原问题号"),
            ("fix/references/report-contract.md", "保留全部章节"),
        ):
            with self.subTest(path=path):
                self.assertNotIn(obsolete, (ROOT / f"dev-{path}").read_text(encoding="utf8"))

    def test_requirement_trace(self):
        self.check_terms("dev-req/references/output-contracts.md", "REQ", "RULE", "AC", "P0", "outline.md")
        self.check_terms("dev-req/references/outline.md", "CHG", "REQ", "RULE", "AC")

    def test_project_variants_have_an_evidence_path(self):
        # Follow a non-Git source from diagnosis through evidence and rule binding.
        self.check_terms("dev-fix/SKILL.md", "root-cause-analysis.md")
        self.check_terms("dev-val/references/execution-model.md", "commands")
        for path in ("dev-orch/references/rule-impact.md", "dev-spec/references/rule-library.md",
                     "dev-val/references/output-contracts.md"):
            self.check_terms(path, "external_snapshot", "rule_library_version")

    def test_non_request_response_contracts(self):
        for name in ("delivery", "outline"):
            self.check_terms(f"dev-fia/references/{name}.md", "GraphQL", "RPC")
        self.check_terms("dev-fia/references/readiness-checklist.md", "Draft", "ReadyForReview", "P0")

    def test_change_report(self):
        self.check_terms("dev-spec/SKILL.md", "references/change-report.md")
        self.assertTrue((ROOT / "dev-spec/references/change-report.md").read_text("utf8").strip())


if __name__ == "__main__":
    unittest.main()
