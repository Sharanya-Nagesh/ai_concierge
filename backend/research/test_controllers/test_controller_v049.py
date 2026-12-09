import unittest, json
from unittest.mock import patch
import backend.research.Pilot_case_study_controller_and_outputs.proposed_controller_v0_4_9 as c

class V049Tests(unittest.TestCase):
    def test_llm_only_returns_exact_span(self):
        fake={"preference_spans":[{"span":"detailed explanations"},{"span":"concise answers"}]}
        with patch.object(c,"ollama_chat",return_value=json.dumps(fake)):
            spans,_,rejected=c.extract_spans_llm("I prefer detailed explanations.","mock")
        self.assertEqual(spans,["detailed explanations"]); self.assertEqual(rejected,["concise answers"])
    def test_dimension_and_value_are_python_classified(self):
        self.assertEqual(c.classify_span("give detailed explanations"),("detail_level","detailed",""))
        self.assertEqual(c.classify_span("Please use concise answers in general"),("response_length","concise",""))
    def test_ambiguous_dimension_fails_closed(self):
        dim,val,reason=c.classify_span("Use bullet points in answers")
        self.assertIn(reason,{"multiple_dimension_matches","no_dimension_match","unrecognized_value"})
    def test_update_replaces_old_value(self):
        old={"dimension":"detail_level","value":"concise","operation":"SET","scope_kind":"GLOBAL","scope_target":"","temporal_status":"ACTIVE","evidence":"short explanations","event_order":0,"event_id":"1"}
        new={"dimension":"detail_level","value":"detailed","operation":"REPLACE","scope_kind":"GLOBAL","scope_target":"","temporal_status":"ACTIVE","evidence":"detailed explanations","event_order":1,"event_id":"2"}
        s=c.resolve([old,new]); self.assertEqual(s["resolved_preferences"]["detail_level"]["value"],"detailed")
    def test_unmarked_conflict_requires_clarification(self):
        base={"dimension":"detail_level","operation":"SET","scope_kind":"GLOBAL","scope_target":"","temporal_status":"ACTIVE"}
        a={**base,"value":"concise","evidence":"concise answers","event_order":0,"event_id":"1"}
        b={**base,"value":"detailed","evidence":"detailed answers","event_order":1,"event_id":"2"}
        s=c.resolve([a,b]); self.assertTrue(s["clarification_required"]); self.assertIn('"concise answers"',c.build_clarification(s))
    def test_scope_and_operation(self):
        self.assertEqual(c.infer_scope("For this question, be concise."),("TURN","current_question"))
        self.assertEqual(c.classify_operation("From now on, give detailed explanations",True),"REPLACE")
    def test_unknown_value_not_silently_accepted(self):
        self.assertEqual(c.classify_span("Use a very nuanced rhetorical structure"),(None,None,"no_dimension_match"))

if __name__=="__main__": unittest.main(verbosity=2)
