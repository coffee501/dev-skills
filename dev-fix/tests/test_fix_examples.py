"""Check the observable distinctions used in the independent diagnosis exercise."""
import unittest

from examples.batch import ingest


def observe(version, keys, entry="submit"):
    history = ["x"]
    accepted = ingest(entry, keys, history, version)
    return accepted, history


class FixExamples(unittest.TestCase):
    def test_reduction_must_preserve_the_original_trigger_and_effect(self):
        self.assertEqual(observe("A", ["a", " a "]), (False, ["x", "a"]))
        self.assertEqual(observe("A", ["a", "a"]), (False, ["x", "a"]))
        self.assertEqual(observe("A", [" a "]), (True, ["x", "a"]))
        # Same rejection, but no partial write.
        self.assertEqual(observe("A", ["x"]), (False, ["x"]))
        # Same symptom without duplicates: blank input also exposes early writes.
        self.assertEqual(observe("A", ["a", " "]), (False, ["x", "a"]))

    def test_original_case_alone_cannot_distinguish_candidates(self):
        for version in ("B", "C", "D"):
            self.assertEqual(observe(version, ["a", " a "]), (False, ["x"]))
        self.assertEqual(observe("B", ["a", " a "], "replay"), (False, ["x", "a"]))
        self.assertEqual(observe("A", ["a"]), (True, ["x", "a"]))
        self.assertEqual(observe("C", ["a"]), (False, ["x"]))

    def test_complete_control_preserves_valid_inputs_and_rejects_atomically(self):
        for entry in ("submit", "replay"):
            for keys in (["a", " a "], ["a", " x"], ["a", " "]):
                self.assertEqual(observe("D", keys, entry), (False, ["x"]))
            self.assertEqual(observe("D", [" a "], entry), (True, ["x", "a"]))
            self.assertEqual(observe("D", ["b", "a"], entry), (True, ["x", "b", "a"]))


if __name__ == "__main__":
    unittest.main()
