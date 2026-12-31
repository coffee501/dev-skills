"""Verify the independent evidence and navigation used for the blind evaluation."""
import re
import unittest
from pathlib import Path

from fixtures.lending import v1, v2


PROJECT = Path(__file__).resolve().parent / "fixtures" / "lending"


class BusinessKnowledgeFixtureTests(unittest.TestCase):
    def test_navigation_from_overview_and_reverse_lookup(self):
        root = PROJECT / ".rules"
        pending = [root / "README.md"]
        seen = set()
        incoming = {}
        while pending:
            path = pending.pop()
            if path in seen:
                continue
            seen.add(path)
            for target in re.findall(r"\]\(([^)#]+)", path.read_text(encoding="utf-8")):
                link = (path.parent / target).resolve()
                self.assertTrue(link.is_relative_to(PROJECT) and link.is_file(), link)
                incoming.setdefault(link, set()).add(path)
                if link.is_relative_to(root):
                    pending.append(link)
        self.assertEqual(seen, set(root.rglob("*.md")))
        self.assertTrue(set((root / "processes").glob("*.md")) <=
                        incoming[root / "capabilities" / "eligibility" / "rules.md"])

    def test_change_is_scoped_to_one_channel_and_boundary(self):
        for channel in ("counter", "kiosk"):
            for balance in (99, 100, 101):
                with self.subTest(channel=channel, balance=balance):
                    expected = balance >= 100
                    self.assertEqual(v1.eligible(channel, balance), expected)
                    changed = channel == "counter" and balance == 100
                    self.assertEqual(v2.eligible(channel, balance), expected and not changed)

    def test_both_callers_use_their_version_of_the_shared_decision(self):
        for version in (v1, v2):
            for channel in ("counter", "kiosk"):
                with self.subTest(version=version.__name__, channel=channel):
                    rejected = version is v2 and channel == "counter"
                    self.assertEqual(version.first_loan(channel, 100),
                                     "cancel_reservation" if rejected else "issue")
                    self.assertEqual(version.extension(channel, 100),
                                     "keep_due_date" if rejected else "extend")

    def test_rejection_and_wait_have_distinct_outcomes(self):
        for version in (v1, v2):
            self.assertEqual(version.borrow(None), "hold_reservation")
            self.assertEqual(version.renew(None), "wait_keep_due_date")
            self.assertEqual(version.borrow(False), "cancel_reservation")
            self.assertEqual(version.renew(False), "keep_due_date")
