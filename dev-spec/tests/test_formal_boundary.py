"""An observed behavior cannot enter a formal scope by reusing its rule ID."""

import unittest

import test_release_mappings as releases
import test_rule_increment as increments
import test_rule_merge as merges


class FormalBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.increment = increments.load_validator()
        cls.merge = merges.load_validator()
        cls.release = releases.load_validator()

    def test_only_specifications_can_be_bound_even_with_valid_confirmation(self):
        fixture = merges.RuleMergeTests()
        for make in (fixture.increment, fixture.baseline_increment):
            doc = make()
            self.assertEqual([], self.increment.validate_increment(doc))
            for section in ("", "confirmation", "baseline"):
                if section and section not in doc:
                    continue
                with self.subTest(kind=make.__name__, section=section):
                    subject = doc[section] if section else doc
                    subject["fact_kind"] = "specification"
                    self.assertEqual([], self.increment.validate_increment(doc))
                    for value in ("observation", "unknown", None):
                        subject["fact_kind"] = value
                        self.assertTrue(self.increment.validate_increment(doc))
                    del subject["fact_kind"]
            doc["entry_scope"][0]["fact_kind"] = "observation"
            self.assertTrue(self.increment.validate_increment(doc))

    def test_baseline_rejects_observation_in_archive_or_matching_records(self):
        fixture = merges.RuleMergeTests()
        inc, archive = fixture.baseline_increment(), fixture.baseline_archive()
        archive["fact_kind"] = "specification"
        self.assertEqual([], self.merge.validate_merge(inc, archive, fixture.impact(), None))
        archive["fact_kind"] = "observation"
        self.assertTrue(self.merge.validate_merge(inc, archive, fixture.impact(), None))
        del archive["fact_kind"]
        for record in (inc, archive):
            record["baseline"]["fact_kind"] = "observation"
        self.assertTrue(self.merge.validate_merge(inc, archive, fixture.impact(), None))

    def test_release_evidence_does_not_promote_observations(self):
        mapping = releases.ReleaseMappingTests().mapping()
        for kind in ("specification", "observation", "unknown", None):
            with self.subTest(kind=kind):
                mapping["fact_kind"] = kind
                errors = self.release.validate_mappings([mapping], releases.ROOT, check_commits=False)
                self.assertEqual(kind != "specification", bool(errors), errors)
        del mapping["fact_kind"]
        mapping["rule_scope"].append("OBS-001@v1")
        self.assertTrue(self.release.validate_mappings([mapping], releases.ROOT, check_commits=False))
