import unittest
from proposed_controller_v0_4_6 import extract_line, resolve, run_case

class V046Tests(unittest.TestCase):
    def build(self, lines):
        events, prior = [], set()
        for i, line in enumerate(lines, 1):
            for event in extract_line(line, i, prior):
                event["event_order"] = len(events)
                events.append(event)
        return events

    def test_stable_concise_response_length(self):
        events = self.build(["Please use concise answers in general."])
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["dimension"], "response_length")
        self.assertEqual(events[0]["value"], "concise")
        self.assertEqual(resolve(events)["resolved_preferences"]["response_length"]["value"], "concise")

    def test_update_replaces_earlier_preference(self):
        events = self.build([
            "User: I prefer short explanations.",
            "User: From now on, give detailed explanations.",
        ])
        self.assertEqual([e["value"] for e in events], ["concise", "detailed"])
        self.assertEqual(events[1]["dimension"], "detail_level")
        self.assertEqual(events[1]["operation"], "REPLACE")
        self.assertEqual(resolve(events)["resolved_preferences"]["detail_level"]["value"], "detailed")

    def test_unmarked_conflict_requires_clarification(self):
        events = self.build([
            "I prefer concise answers.",
            "Later: I prefer detailed answers.",
        ])
        result = resolve(events)
        self.assertTrue(result["clarification_required"])
        self.assertEqual(result["conflicts"][0]["values"], ["concise", "detailed"])

    def test_evidence_is_exact_input_substring(self):
        line = "Please use concise answers in general."
        event = self.build([line])[0]
        self.assertIn(event["evidence"], line)

    def test_temporary_override_is_scoped(self):
        events = self.build([
            "I generally prefer concise answers.",
            "For this question, give a detailed answer.",
        ])
        # "detailed answer" is recognized as response_length=detailed.
        self.assertEqual(events[1]["operation"], "TEMPORARY_OVERRIDE")
        self.assertEqual(events[1]["scope_kind"], "TURN")
        self.assertEqual(events[1]["scope_target"], "current_question")

    def test_no_match_means_no_invented_event(self):
        self.assertEqual(self.build(["I like learning about machine learning."]), [])

    def test_same_dimension_convention_is_explicit(self):
        events = self.build([
            "I prefer short explanations.",
            "From now on, give detailed explanations.",
        ])
        self.assertEqual(events[0]["dimension"], "detail_level")
        self.assertEqual(events[1]["dimension"], "detail_level")

if __name__ == "__main__":
    unittest.main(verbosity=2)
