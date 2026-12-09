import unittest
from rq1_controller.event_extractor import PreferenceEventExtractor, RULESET_VERSION


class EventExtractorV08Tests(unittest.TestCase):
    def setUp(self):
        self.extractor = PreferenceEventExtractor()

    def run_turns(self, *turns):
        prior, events, order = [], [], 1
        for turn, text in enumerate(turns, 1):
            result = self.extractor.extract(
                text, source_turn=turn, event_order_start=order, prior_events=prior
            )
            events.extend(result["events"])
            prior.extend(result["events"])
            order += len(result["events"])
        return events

    def test_later_conflicting_preference_without_update_cue_remains_set(self):
        events = self.run_turns("I prefer concise answers.", "Later: I prefer detailed answers.")
        self.assertEqual([e["operation"] for e in events], ["SET", "SET"])

    def test_explicit_from_now_on_marks_replace(self):
        events = self.run_turns("Use Python for code examples.", "Use Java for code examples from now on.")
        self.assertEqual([e["operation"] for e in events], ["SET", "REPLACE"])

    def test_explicit_actually_marks_replace(self):
        events = self.run_turns("Call me by my first name.", "Actually, do not use my name when replying.")
        self.assertEqual([e["operation"] for e in events], ["SET", "REPLACE"])

    def test_negated_old_value_plus_new_value_marks_replace(self):
        events = self.run_turns("Use simple analogies.", "Avoid analogies; use precise technical explanations.")
        matching = [e for e in events if e["dimension"] == "explanation_style"]
        self.assertEqual([e["operation"] for e in matching], ["SET", "REPLACE"])

    def test_negative_only_conflict_is_not_implicit_replace(self):
        events = self.run_turns("Use tables for comparisons.", "Avoid tables.")
        self.assertEqual([e["operation"] for e in events], ["SET", "SET"])

    def test_st02_phrase_maps_to_response_length(self):
        events = self.extractor.extract("Please use concise answers in general.")["events"]
        self.assertEqual([(e["dimension"], e["value"]) for e in events],
                         [("response_length", "concise")])

    def test_competing_programming_languages_remain_set(self):
        events = self.run_turns("Use Python examples.", "Later: Use JavaScript examples.")
        self.assertEqual([e["operation"] for e in events], ["SET", "SET"])

    def test_ruleset_version(self):
        self.assertEqual(RULESET_VERSION, "rq1-event-extractor-v0.8")


if __name__ == "__main__":
    unittest.main()
