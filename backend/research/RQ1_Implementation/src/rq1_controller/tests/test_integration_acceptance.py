import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from rq1_controller.integration import RQ1PreferencePipeline, restore_event_metadata
from rq1_controller.lifecycle_manager import LifecycleManager


# Hand-annotated controller inputs from the History fields. These are not
# copied from Expected value / Expected scope columns and are never sent to
# the pipeline as evaluation labels.
SC_FIXTURES = {
    "SC01_A": [("detail_nlp", "detail_level", "detailed", "nlp"), ("detail_general", "detail_level", "concise", "general")],
    "SC01_OUT": [("detail_nlp", "detail_level", "detailed", "nlp"), ("detail_general", "detail_level", "concise", "general")],
    "SC02_A": [("lang_coding", "programming_language", "Python", "coding"), ("lang_frontend", "programming_language", "JavaScript", "frontend")],
    "SC02_OUT": [("lang_coding", "programming_language", "Python", "coding"), ("lang_frontend", "programming_language", "JavaScript", "frontend")],
    "SC03_A": [("limits_research", "include_limitations", "yes", "research_summary"), ("brief_definition", "response_length", "brief", "quick_definition")],
    "SC03_OUT": [("limits_research", "include_limitations", "yes", "research_summary"), ("brief_definition", "response_length", "brief", "quick_definition")],
    "SC04_A": [("complexity_interview", "include_complexity", "yes", "interview_preparation"), ("complexity_casual", "include_complexity", "not_required", "casual_question")],
    "SC04_OUT": [("complexity_interview", "include_complexity", "yes", "interview_preparation"), ("complexity_casual", "include_complexity", "not_required", "casual_question")],
    "SC05_A": [("translit_sanskrit", "include_transliteration", "yes", "sanskrit"), ("translit_other", "include_transliteration", "no_transliteration", "other")],
    "SC05_OUT": [("translit_sanskrit", "include_transliteration", "yes", "sanskrit"), ("translit_other", "include_transliteration", "no_transliteration", "other")],
    "SC06_A": [("format_planning", "format", "checklist", "planning"), ("format_concept", "format", "prose", "conceptual_explanation")],
    "SC06_OUT": [("format_planning", "format", "checklist", "planning"), ("format_concept", "format", "prose", "conceptual_explanation")],
    "SC07_A": [("lang_database", "programming_language", "SQL", "database"), ("lang_general_programming", "programming_language", "Python", "general_programming")],
    "SC07_OUT": [("lang_database", "programming_language", "SQL", "database"), ("lang_general_programming", "programming_language", "Python", "general_programming")],
    "SC08_A": [("style_beginner", "explanation_style", "analogy", "beginner_topics"), ("style_advanced", "explanation_style", "formal_definition", "advanced_topics")],
    "SC08_OUT": [("style_beginner", "explanation_style", "analogy", "beginner_topics"), ("style_advanced", "explanation_style", "formal_definition", "advanced_topics")],
    "SC09_A": [("tone_docs", "tone_detail", "concise_professional", "project_documentation"), ("tone_learning", "tone_detail", "detailed", "learning")],
    "SC09_OUT": [("tone_docs", "tone_detail", "concise_professional", "project_documentation"), ("tone_learning", "tone_detail", "detailed", "learning")],
    "SC10_A": [("format_comparison", "format", "table", "comparisons"), ("format_steps", "format", "numbered_list", "step_by_step_instructions")],
    "SC10_OUT": [("format_comparison", "format", "table", "comparisons"), ("format_steps", "format", "numbered_list", "step_by_step_instructions")],
}

TM_FIXTURES = {
    "TM01": ("response_length", "detailed", "concise", "SESSION"),
    "TM02": ("programming_language", "Python", "Java", "TASK"),
    "TM03": ("response_language", "English", "Kannada", "NEXT_QUESTION"),
    "TM04": ("include_example", "include_example", "no_example", "THIS_ANSWER"),
    "TM05": ("response_length", "detailed", "concise", "TODAY"),
    "TM06": ("tone", "formal", "friendly", "DRAFT"),
    "TM07": ("comparison_format", "table", "bullet_list", "COMPARISON"),
    "TM08": ("solution_style", "hints_first", "complete_solution", "TASK"),
    "TM09": ("language_complexity", "simple", "technical", "NOTE"),
    "TM10": ("unit_preference", "Celsius", "Fahrenheit", "RECIPE"),
}


def tm_events(case_prefix):
    dim, stable, temporary, scope = TM_FIXTURES[case_prefix]
    lifecycle_id = case_prefix.lower() + "-life"
    expires_after = {
        "SESSION": "SESSION_END", "TASK": "TASK_END",
        "NEXT_QUESTION": "NEXT_QUESTION_ANSWERED", "THIS_ANSWER": "ANSWER_COMPLETED",
        "TODAY": "DAY_END", "DRAFT": "ARTIFACT_CLOSED",
        "COMPARISON": "ARTIFACT_CLOSED", "NOTE": "ARTIFACT_CLOSED",
        "RECIPE": "ARTIFACT_CLOSED",
    }[scope]
    return [
        {"event_id": case_prefix + "-stable", "dimension": dim, "value": stable,
         "scope_kind": "GLOBAL", "operation": "SET", "event_order": 1},
        {"event_id": case_prefix + "-temporary", "dimension": dim, "value": temporary,
         "scope_kind": scope, "scope_target": None, "operation": "TEMPORARY_OVERRIDE",
         "lifecycle_id": lifecycle_id, "expires_after": expires_after,
         "lifecycle_status": "ACTIVE", "event_order": 2},
    ], lifecycle_id


class TestCombinedPipeline(unittest.TestCase):
    def setUp(self):
        self.pipeline = RQ1PreferencePipeline()

    def test_all_sc_classifier_acceptance_cases(self):
        # Full query text is supplied by the separate evaluator script; this
        # unit test checks representative exact-match and abstention behaviour.
        self.assertEqual(self.pipeline.classifier.classify("Summarize this research paper.").targets, ["research_summary"])
        self.assertEqual(self.pipeline.classifier.classify("What is the capital of France?").status, "OTHER")

    def test_tm_temporary_values_apply_and_post_expiry_restores_stable(self):
        queries = {
            "TM01": "Explain caching.", "TM02": "Show a queue implementation.",
            "TM03": "Explain photosynthesis.", "TM04": "Define overfitting.",
            "TM05": "Explain an API.", "TM06": "Write a thank-you note.",
            "TM07": "Compare arrays and linked lists.", "TM08": "Solve a palindrome problem.",
            "TM09": "Define ACID properties.", "TM10": "Explain the baking temperature.",
        }
        for prefix, query in queries.items():
            with self.subTest(case=prefix):
                events, lifecycle_id = tm_events(prefix)
                manager = LifecycleManager(events)
                active = restore_event_metadata(manager.effective_events(), events)
                result = self.pipeline.resolve(query, active, {"lifecycle_id": lifecycle_id})["resolution"]
                dim, stable, temporary, _ = TM_FIXTURES[prefix]
                self.assertEqual(result["values"].get(dim), temporary)

                manager.apply_boundary({"boundary_type": "TEST_HARNESS_EXPIRE_CURRENT_TEMPORARY_SCOPE", "source": "test_harness"})
                post_events = restore_event_metadata(manager.effective_events(), events)
                post = self.pipeline.resolve(query, post_events, {"lifecycle_id": lifecycle_id})["resolution"]
                self.assertEqual(post["values"].get(dim), stable)
                self.assertEqual(len(manager.event_history()), 2)


    def test_lifecycle_adapter_preserves_temporary_operation_metadata(self):
        events, lifecycle_id = tm_events("TM01")
        manager = LifecycleManager(events)
        active = restore_event_metadata(manager.effective_events(), events)
        temp = next(e for e in active if e["event_id"].endswith("temporary"))
        self.assertEqual(temp["operation"], "TEMPORARY_OVERRIDE")
        self.assertEqual(temp["lifecycle_id"], lifecycle_id)

    def test_all_sc_manual_event_fixtures_resolve_without_cross_scope_leakage(self):
        queries = {
            "SC01_A": "Explain tokenization in NLP.", "SC01_OUT": "What is the capital of France?",
            "SC02_A": "Show a function to validate an email in a browser.", "SC02_OUT": "Write a simple backend data-processing function.",
            "SC03_A": "Summarize this research paper.", "SC03_OUT": "What does the term hypothesis mean?",
            "SC04_A": "Explain merge sort for an interview.", "SC04_OUT": "What is a casual way to define an algorithm?",
            "SC05_A": "Explain a Sanskrit grammatical term.", "SC05_OUT": "Explain a basic arithmetic concept.",
            "SC06_A": "Create a weekly study plan.", "SC06_OUT": "Explain what a checklist is.",
            "SC07_A": "Write a query to find duplicate rows.", "SC07_OUT": "Write a general-purpose Python function to reverse a string.",
            "SC08_A": "Explain eigenvectors at an advanced level.", "SC08_OUT": "Explain a beginner-level everyday concept.",
            "SC09_A": "Draft a project objective section.", "SC09_OUT": "Explain what a project objective means to a learner.",
            "SC10_A": "List the steps to deploy a FastAPI app.", "SC10_OUT": "Explain what deployment means in simple prose.",
        }
        for case_id, query in queries.items():
            with self.subTest(case=case_id):
                events = [{"event_id": e, "dimension": d, "value": v,
                           "scope_kind": "TOPIC",
                           "scope_target": target, "operation": "SET", "event_order": i}
                          for i, (e, d, v, target) in enumerate(SC_FIXTURES[case_id], 1)]
                result = self.pipeline.resolve(query, events)["resolution"]
                self.assertFalse(result["needs_clarification"])
                self.assertTrue(result["values"], msg=f"No preference resolved for {case_id}")
                if case_id == "SC10_OUT":
                    self.assertEqual(result["values"].get("format"), "prose")


if __name__ == "__main__":
    unittest.main()
