"""Exercise evidence behind the two knowledge entry points in the lending fixture."""
import re
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fixtures.lending import v1, v2


ROOT = Path(__file__).parent / "fixtures" / "lending"


class KnowledgeReuseTests(unittest.TestCase):
    def test_guide_links_to_existing_sources_and_shared_rule(self):
        guide = ROOT / ".context" / "README.md"
        links = re.findall(r"\]\(([^)#]+)", guide.read_text(encoding="utf-8"))
        targets = {(guide.parent / link).resolve() for link in links}
        for path in (v1.__file__, v2.__file__, ROOT / ".rules/capabilities/eligibility/rules.md"):
            self.assertIn(Path(path).resolve(), targets)

    def test_callers_share_the_decision_but_not_the_result_handling(self):
        with patch.object(v2, "eligible", return_value=False) as decision:
            self.assertEqual(v2.first_loan("counter", 101), "cancel_reservation")
            self.assertEqual(v2.extension("counter", 101), "keep_due_date")
            self.assertEqual(decision.call_count, 2)
        for caller in (v2.first_loan, v2.extension):
            with self.assertRaises(ValueError):
                caller("unknown", 101)

    def test_new_import_is_not_covered_by_the_local_decision(self):
        service = Mock()
        rows = [{"channel": "counter", "balance": 100}]
        with patch.object(v2, "eligible") as decision:
            self.assertIs(v2.batch_import(rows, service), service.submit.return_value)
            service.submit.assert_called_once_with(rows)
            decision.assert_not_called()


if __name__ == "__main__":
    unittest.main()
