import re
import unittest
from pathlib import Path

OUTLINE = (Path(__file__).resolve().parents[1] / "references/outline.md").read_text("utf8")


class OutlineTests(unittest.TestCase):
    def test_feature_design_leads_to_method_level_guidance(self):
        root = Path(__file__).resolve().parents[1]
        skill = (root / "SKILL.md").read_text("utf8")
        self.assertLess(skill.index("implementation-unit.md"), skill.index("document-info.md"))
        core = OUTLINE.split("## 4. ")[1].split("## 5. ")[0]
        for term in ("按功能", "核心方法", "调用顺序", "读写条件", "失败结果"):
            self.assertIn(term, core)
        unit = (root / "references/implementation-unit.md").read_text("utf8")
        self.assertNotIn("只写读写目的和时机", unit)
        self.assertIn("逻辑签名", unit)

    def test_order_and_navigation(self):
        names = ("设计概述 实现变更清单 程序结构与依赖关系 详细实现设计 跨单元流程与状态设计 "
                 "数据库与持久化设计 接口、事件、任务与配置 事务、并发、安全与可靠性 "
                 "兼容、迁移与实施顺序 设计验证与风险").split()
        titles = [f"{i}. {name}" for i, name in enumerate(names, 1)]
        self.assertEqual(re.findall(r"^## ([0-9]+[.].+)$", OUTLINE, re.M), titles)
        for title in titles:
            anchor = title.replace(".", "").replace("、", "").replace(" ", "-")
            self.assertIn(f"[{title}](#{anchor})", OUTLINE)

    def test_trace_and_dependencies(self):
        sections = re.split(r"^## [0-9]+[.] ", OUTLINE, flags=re.M)
        for i, terms in [(2, ["功能", "模块", "变更对象", "变更类型", "拟新增"]),
                         (4, ["关联业务规则", "异常", "验证要点", "输入输出"]),
                         (9, ["并行", "完成条件", "恢复条件"]),
                         (10, ["反查", "实现位置", "验证要点", "缺口"])]:
            for term in terms:
                self.assertIn(term, sections[i])


if __name__ == "__main__":
    unittest.main()
