import unittest
from rq1_controller.event_extractor import PreferenceEventExtractor, RULESET_VERSION

class EventExtractorV07Tests(unittest.TestCase):
    def setUp(self):
        self.x = PreferenceEventExtractor()

    def test_concise_answers_emit_one_detail_level_event(self):
        r = self.x.extract("I prefer concise answers.", source_turn=1)
        self.assertEqual(r["event_count"], 1)
        self.assertEqual((r["events"][0]["dimension"], r["events"][0]["value"]),
                         ("detail_level", "concise"))
        self.assertEqual(r["events"][0]["source_evidence"], "concise")

    def test_ambiguous_concise_and_detailed_answers_abstains(self):
        r = self.x.extract("I prefer concise and detailed answers.", source_turn=1)
        self.assertEqual(r["event_count"], 0)
        self.assertTrue(any(a.get("reason") == "multiple_values_same_dimension"
                            for a in r["abstentions"]))

    def test_dont_want_examples_is_negative_boolean(self):
        r = self.x.extract("I don't want examples.", source_turn=1)
        self.assertEqual(r["event_count"], 1)
        self.assertEqual((r["events"][0]["dimension"], r["events"][0]["value"]),
                         ("include_example", "no"))

    def test_detailed_technical_explanations_one_dimension(self):
        r = self.x.extract("I prefer detailed technical explanations.", source_turn=1)
        self.assertEqual([(e["dimension"], e["value"]) for e in r["events"]],
                         [("technical_detail", "detailed")])

    def test_separate_detailed_explanations_remain_detail_level(self):
        r = self.x.extract("I prefer detailed explanations.", source_turn=1)
        self.assertEqual([(e["dimension"], e["value"]) for e in r["events"]],
                         [("detail_level", "detailed")])

    def test_ruleset_version(self):
        self.assertEqual(RULESET_VERSION, "rq1-event-extractor-v0.8")

if __name__ == "__main__":
    unittest.main()
