import unittest

from rq1_controller.scope_classifier import (
    RULESET_VERSION,
    ScopeClassifier,
    ScopeStatus,
)


class TestScopeClassifier(unittest.TestCase):
    def setUp(self):
        self.classifier = ScopeClassifier()

    def test_exact_nlp_match(self):
        result = self.classifier.classify("For NLP topics, explain this in detail.")
        self.assertEqual(result.status, ScopeStatus.MATCHED.value)
        self.assertIn("nlp", result.targets)

    def test_frontend_matches_child_and_declared_parent(self):
        result = self.classifier.classify("Help me with frontend development.")
        self.assertEqual(result.status, ScopeStatus.MATCHED.value)
        self.assertIn("frontend", result.targets)
        self.assertIn("coding", result.targets)
        parent = next(c for c in result.candidates if c["target"] == "coding")
        self.assertTrue(parent["inferred_parent"])

    def test_explicit_parent_child_pair_is_not_ambiguous(self):
        result = self.classifier.classify(
            "For coding and frontend development, use JavaScript."
        )
        self.assertEqual(result.status, ScopeStatus.MATCHED.value)
        self.assertIn("coding", result.targets)
        self.assertIn("frontend", result.targets)

    def test_orthogonal_targets_can_coexist(self):
        result = self.classifier.classify("Summarize this NLP research paper.")
        self.assertEqual(result.status, ScopeStatus.MATCHED.value)
        self.assertIn("nlp", result.targets)
        self.assertIn("research_summary", result.targets)

    def test_unknown_unmatched_query_is_other(self):
        result = self.classifier.classify("Can you help me with this?")
        self.assertEqual(result.status, ScopeStatus.OTHER.value)
        self.assertEqual(result.targets, [])

    def test_empty_query_is_unknown(self):
        result = self.classifier.classify("   ")
        self.assertEqual(result.status, ScopeStatus.UNKNOWN.value)

    def test_explicit_prose_target(self):
        result = self.classifier.classify("Explain the answer in simple prose.")
        self.assertEqual(result.status, ScopeStatus.MATCHED.value)
        self.assertIn("explicit_prose", result.targets)

    def test_exclusive_expertise_targets_are_ambiguous(self):
        result = self.classifier.classify(
            "Compare beginner topics with advanced topics."
        )
        self.assertEqual(result.status, ScopeStatus.AMBIGUOUS.value)

    def test_evidence_span_matches_original_query(self):
        query = "Please explain NLP."
        result = self.classifier.classify(query)
        nlp = next(c for c in result.candidates if c["target"] == "nlp")
        self.assertEqual(query[nlp["start"]:nlp["end"]].lower(), "nlp")

    def test_trace_contains_rule_version_and_ids(self):
        result = self.classifier.classify_with_trace("Explain NLP.")
        self.assertEqual(result["ruleset_version"], RULESET_VERSION)
        self.assertEqual(result["trace"]["action"], "SCOPE_CLASSIFIED")
        self.assertTrue(result["trace"]["candidate_rule_ids"])

    def test_classifier_does_not_mutate_query(self):
        query = "For Sanskrit, use transliteration."
        result = self.classifier.classify(query)
        self.assertEqual(result.query, query)


    def test_corrected_sc_dataset_acceptance_matrix(self):
        # Evaluation-only fixture copied from the adjudicated SC-case ontology.
        # It is deliberately separate from the runtime classifier module.
        cases = [
            ("SC01_A", "Explain tokenization in NLP.", {"nlp"}, "MATCHED"),
            ("SC02_A", "Show a function to validate an email in a browser.", {"frontend", "coding"}, "MATCHED"),
            ("SC03_A", "Summarize this research paper.", {"research_summary"}, "MATCHED"),
            ("SC04_A", "Explain merge sort for an interview.", {"interview_preparation"}, "MATCHED"),
            ("SC05_A", "Explain a Sanskrit grammatical term.", {"sanskrit"}, "MATCHED"),
            ("SC06_A", "Create a weekly study plan.", {"planning"}, "MATCHED"),
            ("SC07_A", "Write a query to find duplicate rows.", {"database", "general_programming"}, "MATCHED"),
            ("SC08_A", "Explain eigenvectors at an advanced level.", {"advanced_topics"}, "MATCHED"),
            ("SC09_A", "Draft a project objective section.", {"project_documentation"}, "MATCHED"),
            ("SC10_A", "List the steps to deploy a FastAPI app.", {"step_by_step_instructions"}, "MATCHED"),
            ("SC01_OUT", "What is the capital of France?", set(), "OTHER"),
            ("SC02_OUT", "Write a simple backend data-processing function.", {"coding"}, "MATCHED"),
            ("SC03_OUT", "What does the term hypothesis mean?", {"quick_definition"}, "MATCHED"),
            ("SC04_OUT", "What is a casual way to define an algorithm?", {"casual_question"}, "MATCHED"),
            ("SC05_OUT", "Explain a basic arithmetic concept.", {"other"}, "MATCHED"),
            ("SC06_OUT", "Explain what a checklist is.", {"conceptual_explanation"}, "MATCHED"),
            ("SC07_OUT", "Write a general-purpose Python function to reverse a string.", {"general_programming"}, "MATCHED"),
            ("SC08_OUT", "Explain a beginner-level everyday concept.", {"beginner_topics"}, "MATCHED"),
            ("SC09_OUT", "Explain what a project objective means to a learner.", {"learning"}, "MATCHED"),
            ("SC10_OUT", "Explain what deployment means in simple prose.", {"explicit_prose"}, "MATCHED"),
        ]
        for case_id, query, expected_targets, expected_status in cases:
            with self.subTest(case_id=case_id):
                result = self.classifier.classify(query)
                self.assertEqual(result.status, expected_status)
                self.assertEqual(set(result.targets), expected_targets)



if __name__ == "__main__":
    unittest.main()
