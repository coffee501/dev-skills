"""Check the behavior of the fixed review inputs, independently of reviewer output."""

import json
import runpy
import subprocess
import unittest
from pathlib import Path


EXAMPLES = Path(__file__).resolve().parent / "examples"


class ReviewExamples(unittest.TestCase):
    def test_entry_results_and_history_are_independent(self):
        candidate = runpy.run_path(str(EXAMPLES / "readings.py"))
        candidate["test_record"]()
        for entry, result, remaining in (("record", False, [7, 2]), ("replay", True, [7, 2, 11])):
            with self.subTest(entry=entry):
                history = [7]
                self.assertIs(candidate[entry]([2, 11], history), result)
                self.assertEqual(history, remaining)

    def test_same_candidate_against_two_confirmed_scopes(self):
        script = """
          import { summarize } from './totals.mjs'
          const rows = Object.freeze([
            { group: '2', active: false, units: 9 },
            { group: '__proto__', active: true, units: 3 },
            { group: '2', active: true, units: 4 },
            { group: '__proto__', active: true, units: -3 }
          ].map(Object.freeze))
          console.log(JSON.stringify(summarize(rows)))
        """
        result = subprocess.run(
            ["node", "--input-type=module"], input=script, cwd=EXAMPLES, text=True,
            capture_output=True, check=True, timeout=10,
        )
        actual = json.loads(result.stdout)
        self.assertEqual(actual, [{"group": "__proto__", "total": 3}, {"group": "2", "total": 4}])
        self.assertNotEqual(actual[0]["total"], 3 - 3)


if __name__ == "__main__":
    unittest.main()
