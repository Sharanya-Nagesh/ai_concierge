import unittest
from unittest.mock import patch
import json
import proposed_controller_v0_4_8 as c

class V048Tests(unittest.TestCase):
    def test_taxonomy_has_all_pilot_dimensions(self):
        expected = {
          "detail_level","response_length","include_example","programming_language",
          "step_format","language_complexity","comparison_format","code_explanation_order",
          "unit_preference","explanation_order","format","addressing_style","solution_style",
          "explanation_style","knowledge_level","example_domain","tone","response_language",
          "technical_detail"
        }
        self.assertEqual(set(c.DIMENSIONS), expected)

    def test_exact_evidence_is_required(self):
        fake = {"preferences":[{"dimension":"detail_level","value":"detailed","evidence":"concise"}]}
        with patch.object(c, "ollama_chat", return_value=json.dumps(fake)):
            events, _ = c.extract_line_llm("I prefer detailed explanations.", 1, set(), "mock")
        self.assertEqual(events, [])

    def test_valid_candidate_is_accepted(self):
        fake = {"preferences":[{"dimension":"detail_level","value":"detailed",
                                "evidence":"detailed explanations"}]}
        with patch.object(c, "ollama_chat", return_value=json.dumps(fake)):
            events, _ = c.extract_line_llm("I prefer detailed explanations.", 1, set(), "mock")
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["dimension"], "detail_level")
        self.assertEqual(events[0]["value"], "detailed")

    def test_explicit_update_resolves_latest(self):
        old = {"dimension":"programming_language","value":"Python","operation":"SET",
               "scope_kind":"GLOBAL","scope_target":"","temporal_status":"ACTIVE",
               "evidence":"Use Python","event_order":0,"event_id":"1"}
        new = {"dimension":"programming_language","value":"Java","operation":"REPLACE",
               "scope_kind":"GLOBAL","scope_target":"","temporal_status":"ACTIVE",
               "evidence":"use Java instead","event_order":1,"event_id":"2"}
        state=c.resolve([old,new])
        self.assertEqual(state["resolved_preferences"]["programming_language"]["value"],"Java")

    def test_unmarked_conflict_requires_clarification(self):
        events=[]
        for i,(v,evidence) in enumerate([("concise","concise answers"),("detailed","detailed answers")]):
            events.append({"dimension":"detail_level","value":v,"operation":"SET",
              "scope_kind":"GLOBAL","scope_target":"","temporal_status":"ACTIVE",
              "evidence":evidence,"event_order":i,"event_id":str(i)})
        state=c.resolve(events)
        self.assertTrue(state["clarification_required"])
        q=c.build_clarification(state)
        self.assertIn('"concise answers"',q)
        self.assertIn('"detailed answers"',q)

    def test_dimension_value_normalization(self):
        self.assertEqual(c.canonical_value("step_format","bullet points"),"bullet_points")
        self.assertEqual(c.canonical_value("programming_language","javascript"),"JavaScript")
        self.assertEqual(c.canonical_value("include_example","include a simple example"),"yes")

if __name__=="__main__":
    unittest.main(verbosity=2)
