import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ORCH = ROOT / "dev-orch"
INFO = ORCH / "references/document-info.md"
sys.path.insert(0, str(ORCH / "scripts"))
from validate_artifact_envelope import COMMON_FIELDS, validate_envelope


class DocumentInfoTests(unittest.TestCase):
    def test_delivery_routes(self):
        for name in "biz cr ctx fia hld impl lld orch req spec test val".split():
            with self.subTest(skill=name):
                base = ROOT / ("dev-" + name)
                route = base / ("SKILL.md" if name == "spec" else "references/outline.md")
                body = route.read_text("utf8")
                link = re.search(r"\[文档信息\]\(([^)]+document-info.md|document-info.md)\)", body)
                self.assertIsNotNone(link)
                self.assertEqual((route.parent / link[1]).resolve(), INFO)
                self.assertNotIn("正式产物先记录 `CHG`", body)

    def test_combined_delivery(self):
        body = (ORCH / "references/outline.md").read_text("utf8")
        self.assertEqual(re.findall(r"^## [0-9]+[.] (.+)$", body, re.M),
                         "交付结论 功能完成情况 交付产物清单 验证与质量情况 待确认及阻塞事项 剩余风险与后续行动".split())
        self.assertIn("[待确认事项](pending-items.md)", body)
        self.assertIn("去重", body)
        self.assertIn("只展示适用阶段", body)
        self.assertIn("未验证", body)
        self.assertIn("无独立编号或批准权威", body)
        header = next(line for line in body.splitlines() if line.startswith("| 功能"))
        self.assertEqual([c.strip() for c in header.strip("|").split("|")],
                         "功能 需求 设计 实现 评审 验证 当前结论".split())

    def test_public_table(self):
        body = INFO.read_text("utf8")
        table = body.split("## 文档信息\n", 1)[1].strip().split("\n\n")[0]
        rows = [line.split("|") for line in table.splitlines()]
        self.assertTrue(all(len(row) == 4 for row in rows))
        self.assertEqual([row[1].strip() for row in rows],
                         "字段 --- 文档名称 文档版本 文档状态 创建时间 更新时间 文档来源 适用范围 责任人 基线结论 判定依据".split())
        self.assertNotRegex(table, r"协议|编号|门禁|追踪|流程|[A-Z]{2,}")
        for rule in ("局部结果", "待确认", "不适用", "审计", "链接", "内部记录", "业务编号", "双向关联", "缺失关联"):
            self.assertIn(rule, body)

    def test_reader_example_hides_internal_references(self):
        example = (ORCH / "tests/fixtures/document-info.md").read_text("utf8")
        expected = re.findall(r"^\| ([^|]+) \|", INFO.read_text("utf8"), re.M)
        self.assertEqual(re.findall(r"^\| ([^|]+) \|", example, re.M), expected)
        self.assertEqual(example.count("## 文档信息"), 1)
        self.assertIn("工单 LOG-23", example)
        self.assertNotIn("需求文档可以引用 `CHG`", (
            ROOT / "dev-req/references/output-contracts.md").read_text("utf8"))

        def leaks(text):
            return re.search(r"DEV-SUITE|(?:CHG|REQ|RULE|AC|DET|IMP|TC|RUN|HOF|LCV|WIT|SWI|GATE|EVD)-|protocol_version", text)

        self.assertFalse(leaks(example))
        for injected in ("[依据](WIT-001)", "<!-- CHG-PENDING-001 -->", "## REQ-001"):
            self.assertTrue(leaks(example + injected))

    def test_trace_is_still_required(self):
        record = dict(protocol_version="DEV-SUITE-8.1", id="REQ-001", type="REQ",
                      change="CHG-PENDING-001", version="v1.0", status="draft",
                      owner="待确认", sources=["CTX-001"], applies_to=["日志"],
                      risks=[], evidence=["WIT-001"], updated_at="2026-09-30T10:00:00+08:00")
        self.assertEqual(validate_envelope(record), [])
        for field in record:
            with self.subTest(field=field):
                self.assertIn(field, COMMON_FIELDS)
                self.assertTrue(validate_envelope({k: v for k, v in record.items() if k != field}))


if __name__ == "__main__":
    unittest.main()
