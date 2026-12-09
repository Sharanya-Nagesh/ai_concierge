import unittest
from proposed_controller_v0_4_7 import extract_line, resolve, build_clarification, generate_answer

class V047Tests(unittest.TestCase):
    def build(self, lines):
        events, prior = [], set()
        for i, line in enumerate(lines, 1):
            for event in extract_line(line, i, prior):
                event["event_order"] = len(events)
                events.append(event)
        return events

    def test_stable_preference_is_unchanged(self):
        state = resolve(self.build(["Please use concise answers in general."]))
        self.assertFalse(state["clarification_required"])
        self.assertEqual(state["resolved_preferences"]["response_length"]["value"], "concise")

    def test_explicit_update_is_unchanged(self):
        state = resolve(self.build([
            "User: I prefer short explanations.",
            "User: From now on, give detailed explanations.",
        ]))
        self.assertFalse(state["clarification_required"])
        self.assertEqual(state["resolved_preferences"]["detail_level"]["value"], "detailed")

    def test_conflict_is_still_detected(self):
        state = resolve(self.build([
            "I prefer concise answers.",
            "Later: I prefer detailed answers.",
        ]))
        self.assertTrue(state["clarification_required"])
        self.assertEqual(state["conflicts"][0]["values"], ["concise", "detailed"])

    def test_clarification_uses_actual_evidence(self):
        state = resolve(self.build([
            "I prefer concise answers.",
            "Later: I prefer detailed answers.",
        ]))
        question = build_clarification(state)
        self.assertIn('"concise answers"', question)
        self.assertIn('"detailed answers"', question)
        self.assertIn("Which preference should I follow?", question)

    def test_clarification_bypasses_model(self):
        state = resolve(self.build([
            "I prefer concise answers.",
            "Later: I prefer detailed answers.",
        ]))
        question = generate_answer("no-such-model", "Explain normalization", state)
        self.assertIn('"concise answers"', question)
        self.assertIn('"detailed answers"', question)

    def test_no_match_creates_no_event(self):
        self.assertEqual(self.build(["I enjoy studying machine learning."]), [])

if __name__ == "__main__":
    unittest.main(verbosity=2)
