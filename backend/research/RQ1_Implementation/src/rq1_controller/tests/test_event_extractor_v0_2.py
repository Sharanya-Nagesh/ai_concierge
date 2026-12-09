import unittest
from rq1_controller.event_extractor import PreferenceEventExtractor, RULESET_VERSION


class EventExtractorTests(unittest.TestCase):
    def setUp(self):
        self.extractor = PreferenceEventExtractor()

    def test_extracts_explicit_global_length_preference(self):
        r = self.extractor.extract("I prefer concise answers.", source_turn=1)
        self.assertEqual(r["event_count"], 1)
        e = r["events"][0]
        self.assertEqual((e["dimension"], e["value"], e["scope_kind"], e["operation"]),
                         ("detail_level", "concise", "GLOBAL", "SET"))
        self.assertEqual(e["lifecycle_status"], "ACTIVE")

    def test_extracts_topic_scoped_preference(self):
        r = self.extractor.extract("For coding, use Python.", source_turn=2)
        e = r["events"][0]
        self.assertEqual(e["dimension"], "programming_language")
        self.assertEqual(e["value"], "Python")
        self.assertEqual((e["scope_kind"], e["scope_target"]), ("TOPIC", "coding"))

    def test_extracts_temporary_task_preference_with_id(self):
        r = self.extractor.extract("For this task, use simple language.", source_turn=3,
                                   lifecycle_context={"task_id": "task-9"})
        e = r["events"][0]
        self.assertEqual(e["operation"], "TEMPORARY_OVERRIDE")
        self.assertEqual(e["scope_kind"], "TASK")
        self.assertEqual(e["lifecycle_id"], "task-9")
        self.assertEqual(e["expires_after"], "TASK_END")
        self.assertEqual(e["lifecycle_status"], "ACTIVE")

    def test_unknown_temporary_boundary_abstains_via_unknown_status(self):
        r = self.extractor.extract("For this task, use simple language.", source_turn=3)
        self.assertEqual(r["events"][0]["lifecycle_status"], "UNKNOWN")
        self.assertIsNone(r["events"][0]["lifecycle_id"])

    def test_replace_operation(self):
        r = self.extractor.extract("Use Java instead of Python.", source_turn=4)
        self.assertEqual(r["event_count"], 1)
        self.assertEqual(r["events"][0]["value"], "Java")
        self.assertEqual(r["events"][0]["operation"], "REPLACE")

    def test_replace_cue_with_single_value(self):
        r = self.extractor.extract("Change that to Java.", source_turn=5)
        self.assertEqual(r["events"][0]["operation"], "REPLACE")
        self.assertEqual(r["events"][0]["value"], "Java")

    def test_clear_operation(self):
        r = self.extractor.extract("Forget my concise response preference.", source_turn=6)
        self.assertEqual(r["events"][0]["operation"], "CLEAR")
        self.assertIsNone(r["events"][0]["value"])

    def test_negative_boolean_preference_is_explicitly_extracted(self):
        r = self.extractor.extract("I don't want examples.", source_turn=7)
        self.assertEqual(r["event_count"], 1)
        self.assertEqual(r["events"][0]["dimension"], "include_example")
        self.assertEqual(r["events"][0]["value"], "no")

    def test_ambiguous_two_values_abstains(self):
        r = self.extractor.extract("I prefer concise and detailed answers.", source_turn=8)
        self.assertEqual(r["event_count"], 0)
        self.assertEqual(r["abstentions"][0]["reason"], "multiple_values_same_dimension")

    def test_value_without_preference_cue_abstains(self):
        r = self.extractor.extract("The answer should be concise.", source_turn=9)
        self.assertEqual(r["event_count"], 0)
        self.assertEqual(r["abstentions"][0]["reason"], "value_without_explicit_preference_cue")

    def test_event_has_evidence_and_deterministic_id(self):
        a = self.extractor.extract("I prefer concise answers.", source_turn=10)
        b = self.extractor.extract("I prefer concise answers.", source_turn=10)
        self.assertEqual(a["events"][0]["event_id"], b["events"][0]["event_id"])
        self.assertEqual(a["events"][0]["source_evidence"], "concise")
        self.assertEqual(a["ruleset_version"], RULESET_VERSION)

    def test_empty_input(self):
        r = self.extractor.extract("   ")
        self.assertEqual(r["event_count"], 0)
        self.assertEqual(r["status"], "empty_or_non_text_input")

    def test_multiple_dimensions_in_one_sentence(self):
        r = self.extractor.extract("I prefer concise answers in English.", source_turn=11)
        self.assertEqual(r["event_count"], 2)
        self.assertEqual({e["dimension"] for e in r["events"]}, {"detail_level", "response_language"})


    def test_replacement_inherits_topic_scope_from_named_antecedent(self):
        prior = [{
            "dimension": "programming_language", "value": "Python",
            "operation": "SET", "scope_kind": "TOPIC", "scope_target": "coding",
            "lifecycle_status": "ACTIVE", "source_turn": 2, "event_order": 1,
        }]
        r = self.extractor.extract("Use Java instead of Python.", source_turn=5, prior_events=prior)
        e = r["events"][0]
        self.assertEqual(e["operation"], "REPLACE")
        self.assertEqual((e["scope_kind"], e["scope_target"]), ("TOPIC", "coding"))
        self.assertEqual(e["value"], "Java")

    def test_anaphoric_replacement_inherits_unique_latest_scope(self):
        prior = [{
            "dimension": "programming_language", "value": "Python",
            "operation": "SET", "scope_kind": "TOPIC", "scope_target": "coding",
            "lifecycle_status": "ACTIVE", "source_turn": 2, "event_order": 1,
        }]
        r = self.extractor.extract("Change that to Java.", source_turn=5, prior_events=prior)
        e = r["events"][0]
        self.assertEqual((e["scope_kind"], e["scope_target"]), ("TOPIC", "coding"))

    def test_explicit_scope_in_replacement_takes_precedence(self):
        prior = [{
            "dimension": "programming_language", "value": "Python",
            "operation": "SET", "scope_kind": "GLOBAL", "scope_target": None,
            "lifecycle_status": "ACTIVE", "source_turn": 2, "event_order": 1,
        }]
        r = self.extractor.extract("For frontend, use Java instead of Python.", source_turn=5, prior_events=prior)
        e = r["events"][0]
        self.assertEqual((e["scope_kind"], e["scope_target"]), ("TOPIC", "frontend"))

    def test_unresolved_replacement_does_not_become_global(self):
        prior = [{
            "dimension": "response_length", "value": "brief",
            "operation": "SET", "scope_kind": "GLOBAL", "scope_target": None,
            "lifecycle_status": "ACTIVE", "source_turn": 2, "event_order": 1,
        }]
        r = self.extractor.extract("Use Java instead of Python.", source_turn=5, prior_events=prior)
        e = r["events"][0]
        self.assertEqual(e["scope_kind"], "UNKNOWN")
        self.assertEqual(e["lifecycle_status"], "UNKNOWN")
        self.assertEqual(r["abstentions"][0]["reason"], "replacement_scope_unresolved")

    def test_unrelated_prior_preferences_are_not_replaced(self):
        prior = [{
            "dimension": "response_length", "value": "brief",
            "operation": "SET", "scope_kind": "GLOBAL", "scope_target": None,
            "lifecycle_status": "ACTIVE", "source_turn": 2, "event_order": 1,
        }, {
            "dimension": "programming_language", "value": "Python",
            "operation": "SET", "scope_kind": "TOPIC", "scope_target": "coding",
            "lifecycle_status": "ACTIVE", "source_turn": 3, "event_order": 1,
        }]
        r = self.extractor.extract("Use Java instead of Python.", source_turn=5, prior_events=prior)
        e = r["events"][0]
        self.assertEqual(e["scope_target"], "coding")
        self.assertEqual(e["dimension"], "programming_language")


if __name__ == "__main__":
    unittest.main()
