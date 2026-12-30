"""Run the same observable checks against a trusted candidate or local controls."""

import runpy
import sys
import unittest


def check_readings(test, record, replay):
    for entry in (record, replay):
        for batch, accepted in (([], True), ([10, 0, 10, 4], True),
                                ([2, -1], False), ([0, 11], False)):
            with test.subTest(entry=entry.__name__, batch=batch):
                values = batch.copy()
                history = [7]
                test.assertIs(entry(values, history), accepted)
                test.assertEqual(history, [7] + (batch if accepted else []))
                test.assertEqual(values, batch)


class EvaluationControls(unittest.TestCase):
    def test_acceptance_distinguishes_faults(self):
        def correct(values, history):
            if any(value < 0 or value > 10 for value in values):
                return False
            history.extend(values)
            return True

        def exclusive(values, history):
            return 10 not in values and correct(values, history)

        def unchecked(values, history):
            history.extend(values)
            return True

        def partial_write(values, history):
            return all(correct([value], history) for value in values)

        check_readings(self, correct, correct)
        for fault in (exclusive, unchecked, partial_write):
            with self.subTest(fault=fault.__name__):
                with self.assertRaises(AssertionError):
                    check_readings(unittest.TestCase(), correct, fault)


if __name__ == "__main__":
    if len(sys.argv) == 2 and not sys.argv[1].startswith("-"):
        candidate = runpy.run_path(sys.argv.pop())

        class CandidateTests(unittest.TestCase):
            def test_both_entries(self):
                check_readings(self, candidate["record"], candidate["replay"])

        unittest.main(defaultTest="CandidateTests")
    else:
        unittest.main()
