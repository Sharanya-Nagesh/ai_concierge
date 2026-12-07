import unittest
from proposed_controller_v0_4_4 import validate_candidates, resolve_events

def candidate(cid, dimension, value, evidence, **kwargs):
    base = {
        "candidate_id": cid, "raw_dimension": dimension, "value": value,
        "proposed_operation": kwargs.get("proposed_operation", "SET"),
        "scope_kind": kwargs.get("scope_kind", "GLOBAL"),
        "scope_target": kwargs.get("scope_target", ""),
        "temporal_status": kwargs.get("temporal_status", "ACTIVE"),
        "evidence": evidence
    }
    return base

class Controller044Tests(unittest.TestCase):
    def test_canonical_dimension_alias(self):
        history = "I prefer concise answers."
        events = validate_candidates({"candidates":[candidate("C1","verbosity","concise",history)]}, history)
        self.assertEqual(events[0]["dimension"], "detail_level")

    def test_evidence_must_be_exact_substring(self):
        history = "I prefer concise answers."
        bad = candidate("C1","detail_level","concise","I prefer short answers.")
        with self.assertRaises(ValueError):
            validate_candidates({"candidates":[bad]}, history)

    def test_later_conflicting_set_does_not_silently_replace(self):
        history = "I prefer concise answers. I prefer detailed answers."
        raw = {"candidates":[
            candidate("C1","detail_level","concise","I prefer concise answers."),
            candidate("C2","detail_level","detailed","I prefer detailed answers.")
        ]}
        events = validate_candidates(raw, history)
        result = resolve_events(events)
        self.assertTrue(result["clarification_required"])

    def test_explicit_replacement_cue_replaces(self):
        history = "I prefer concise answers. From now on, I prefer detailed answers."
        raw = {"candidates":[
            candidate("C1","detail_level","concise","I prefer concise answers."),
            candidate("C2","detail_level","detailed","From now on, I prefer detailed answers.")
        ]}
        events = validate_candidates(raw, history)
        self.assertEqual(events[1]["operation"], "REPLACE")
        result = resolve_events(events)
        self.assertFalse(result["clarification_required"])
        self.assertEqual(result["resolved_preferences"]["detail_level"]["value"], "detailed")

    def test_temporary_override_is_scoped(self):
        history = "I generally prefer concise answers. For this question, give a detailed answer."
        raw = {"candidates":[
            candidate("C1","detail_level","concise","I generally prefer concise answers."),
            candidate("C2","detail_level","detailed","For this question, give a detailed answer.",
                      scope_kind="TURN", scope_target="current_question")
        ]}
        events = validate_candidates(raw, history)
        self.assertEqual(events[1]["operation"], "TEMPORARY_OVERRIDE")
        result = resolve_events(events)
        self.assertEqual(result["resolved_preferences"]["detail_level"]["value"], "detailed")

    def test_expired_override_restores_baseline(self):
        events = [
            {"event_id":"C1","dimension":"detail_level","value":"concise","operation":"SET",
             "scope_kind":"GLOBAL","scope_target":"","temporal_status":"ACTIVE",
             "evidence":"I generally prefer concise answers.","event_order":0},
            {"event_id":"C2","dimension":"detail_level","value":"detailed","operation":"TEMPORARY_OVERRIDE",
             "scope_kind":"TURN","scope_target":"previous_question","temporal_status":"EXPIRED",
             "evidence":"For that question, give a detailed answer.","event_order":1}
        ]
        result = resolve_events(events)
        self.assertEqual(result["resolved_preferences"]["detail_level"]["value"], "concise")

    def test_scope_mismatch_does_not_conflict(self):
        events = [
            {"event_id":"C1","dimension":"detail_level","value":"concise","operation":"SET",
             "scope_kind":"TOPIC","scope_target":"NLP","temporal_status":"ACTIVE",
             "evidence":"Prefer concise for NLP.","event_order":0},
            {"event_id":"C2","dimension":"detail_level","value":"detailed","operation":"SET",
             "scope_kind":"TOPIC","scope_target":"frontend","temporal_status":"ACTIVE",
             "evidence":"Prefer detailed for frontend.","event_order":1}
        ]
        result = resolve_events(events)
        self.assertFalse(result["clarification_required"])

if __name__ == "__main__":
    unittest.main(verbosity=2)
