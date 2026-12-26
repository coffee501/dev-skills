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

    def test_shared_document_guidance(self):
        for skill in ("req", "hld", "lld", "test"):
            self.check_terms(f"dev-{skill}/references/outline.md",
                             "../../dev-orch/references/document-header.md")
        self.check_terms("dev-orch/references/document-header.md",
                         "沿用原编号", "REQ-Q-", "HLD-Q-", "LLD-Q-", "TEST-Q-",
                         "证据缺口", "人工决策", "未确认")

if __name__ == "__main__":
    unittest.main()
