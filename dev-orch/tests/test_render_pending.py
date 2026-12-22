import copy
import re
import runpy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from render_pending import render


class PendingTests(unittest.TestCase):
    def setUp(self):
        self.business = dict(key="CHG-001/question-1", question="隐藏时允许查询吗？",
                             proposal="仅关闭实时展示", impact="LOG-23 查询", owner="业务负责人",
                             blocking=True, stages=["REQ", "HLD", "LLD"])
        self.design = dict(self.business, key="design-1", question="写入失败如何告警？",
                           owner="架构师", blocking=False, stages=["HLD", "LLD"])

    def test_inherit_once_and_close(self):
        items = [self.business, self.design, self.business]
        original = copy.deepcopy(items)
        for stage, count in (("REQ", 1), ("HLD", 2), ("LLD", 2)):
            view = render(stage, items)
            self.assertIn(f"当前共 {count} 项待确认，其中 1 项阻塞后续工作。", view)
            self.assertEqual(view.count("隐藏时允许查询吗？"), 1)
            self.assertNotIn("CHG", view)
            self.assertIn("LOG-23", view)
        self.assertEqual(items, original)
        self.assertEqual(render("REQ", [self.design]), "## 待确认事项\n\n当前无待确认事项。")
        self.assertIn("其中 0 项阻塞", render("LLD", [self.design]))

    def test_artifact_prefixes_stay_internal(self):
        contract = Path(__file__).resolve().parents[1] / "references/artifact-contract.md"
        rows = [line for line in contract.read_text("utf8").splitlines()
                if line.startswith("| `dev-") and line.count("|") == 3]
        prefixes = set(re.findall(r"`([A-Z]+)`", " ".join(rows)))
        self.assertTrue({"REQ", "DEC", "REV", "EVD"} <= prefixes)
        validator = contract.parents[2] / "dev-spec/scripts/validate_rule_increment.py"
        check_sources = runpy.run_path(str(validator))["_source_errors"]
        for prefix in prefixes:
            with self.subTest(prefix=prefix), self.assertRaises(ValueError):
                render("REQ", [dict(self.business, proposal=f"{prefix}-001@v1")])

            if prefix != "REQ":
                ref = f"{prefix}-001@v1"
                record = {"entry_scope": [{"rule_id": "RULE-017", "version": 2}],
                          "sources": ["RULE-017@v2", ref]}
                self.assertTrue(check_sources(record, {"RULE-017@v2": [ref]}), prefix)

    def test_blockers_first(self):
        view = render("HLD", [self.design, self.business])
        self.assertIn("| 1 | 隐藏时允许查询吗？", view)

    def test_fail_closed(self):
        for override in (dict(owner=" "), dict(question="见 WIT-001"), dict(blocking="否"),
                         dict(question="见 DEC-001@v1"), dict(impact="CTXF-001"),
                         dict(stages=["LLD", "bad"]), dict(stages="REQ"), dict(key="")):
            with self.subTest(override=override), self.assertRaises(ValueError):
                render("REQ", [dict(self.business, **override)])
        with self.assertRaises(ValueError):
            render("REQ", [self.business, dict(self.business, blocking=False)])

    def test_table_and_hidden_metadata(self):
        text = render("HLD", [dict(self.business, impact="查询|保存\n重试", sources=["HOF-1"])])
        self.assertIn("| 序号 | 待确认问题 | 建议方案 | 影响范围 | 确认人 | 是否阻塞 |", text)
        self.assertIn(r"查询\|保存 重试", text)
        self.assertNotIn("HOF", text)
        self.assertEqual(len(text.splitlines()), 7)


if __name__ == "__main__":
    unittest.main()
