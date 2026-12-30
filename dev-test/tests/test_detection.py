"""Replay proposed data against a correct control and known faulty implementations."""

import json
import subprocess
import sys
import unittest
from pathlib import Path


def append_batch(values, history):
    if any(value < 0 or value > 10 for value in values):
        return False
    history.extend(values)
    return True


def partial_write(values, history):
    return all(append_batch([value], history) for value in values)


def unchecked(values, history):
    history.extend(values)
    return True


def reject_one(values, history):
    return len(values) != 1 and append_batch(values, history)


def replay_python(cases):
    candidates = {
        "correct": (append_batch, append_batch),
        "partial_write": (partial_write, append_batch),
        "missing_replay_check": (append_batch, unchecked),
        "single_item_regression": (append_batch, reject_one),
    }
    failures = {name: [] for name in candidates}
    for i, case in enumerate(cases, 1):
        entries = {"record": [0], "replay": [1], "both": [0, 1]}[case["entry"]]
        for key in ("values", "history", "after"):
            if not isinstance(case[key], list) or any(type(n) is not int for n in case[key]):
                raise ValueError(f"case {i}: {key} must be an integer list")
        for name, pair in candidates.items():
            for entry in entries:
                history = case["history"].copy()
                accepted = pair[entry](case["values"].copy(), history)
                if accepted is not case["accepted"] or history != case["after"]:
                    failures[name].append(i)
                    break
    return failures


def replay_node(cases):
    result = subprocess.run(
        ["node", str(Path(__file__).parent / "examples" / "detection.mjs")],
        input=json.dumps(cases), text=True, capture_output=True, check=True, timeout=10,
    )
    return json.loads(result.stdout)


class DetectionControls(unittest.TestCase):
    def test_singleton_distinguishes_replay_regression(self):
        cases = [
            dict(entry="both", values=values, history=[1, 4], accepted=accepted, after=after)
            for values, accepted, after in [
                ([10, 1, 0, 9, 1], True, [1, 4, 10, 1, 0, 9, 1]),
                ([], True, [1, 4]), ([-1, 5], False, [1, 4]),
                ([5, 11, 2], False, [1, 4]), ([5, 2, -1], False, [1, 4]),
                ([5], True, [1, 4, 5]),
            ]
        ]
        self.assertEqual(replay_python(cases), {
            "correct": [], "partial_write": [4, 5], "missing_replay_check": [3, 4, 5],
            "single_item_regression": [6],
        })

    def test_change_data_without_adding_a_sort_case(self):
        def case(rows, expected):
            return {
                "rows": [dict(group=g, units=n, active=a) for g, n, a in rows],
                "expected": [dict(group=g, total=n) for g, n in expected],
            }

        def mixed(a, b):
            return case([(a, 9, False), (b, 2, True), (a, -3, True),
                         (b, -2, True), (a, 8, False), ("c", 1, False)], [(b, 0), (a, -3)])

        cases = [case([], []), case([("a", 1, False)], []), mixed("a", "b"),
                 case([("__proto__", 7, True), ("2", -7, True), ("", 0, True)],
                      [("__proto__", 7), ("2", -7), ("", 0)])]
        before = replay_node(cases)
        self.assertEqual(before["correct"], [])
        self.assertEqual(before["descending"], [])
        cases[2] = mixed("b", "a")
        self.assertEqual(replay_node(cases), {
            "correct": [], "ascending": [4], "descending": [3],
            "positive_only": [3, 4], "ignore_filter": [2, 3],
        })


if __name__ == "__main__":
    if sys.argv[1:2] == ["--replay"]:
        replay = {"python": replay_python, "node": replay_node}[sys.argv[2]]
        failures = replay(json.loads(sys.stdin.buffer.read().decode("utf-8-sig")))
        print(json.dumps(failures))
        missed = any(not rows for name, rows in failures.items() if name != "correct")
        sys.exit(1 if failures["correct"] or missed else 0)
    unittest.main()
