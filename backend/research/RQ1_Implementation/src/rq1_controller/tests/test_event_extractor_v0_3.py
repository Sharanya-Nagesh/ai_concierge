import unittest
from rq1_controller.event_extractor import PreferenceEventExtractor

class EventExtractorV03Tests(unittest.TestCase):
    def setUp(self):
        self.x = PreferenceEventExtractor()

    def extract(self, text):
        return self.x.extract(text, source_turn=1)["events"]

    def test_stable_detail_level_separate_from_response_length(self):
        e=self.extract("I prefer detailed explanations.")
        self.assertEqual((e[0]["dimension"],e[0]["value"]),("detail_level","detailed"))

    def test_concise_canonical_value(self):
        e=self.extract("Please use concise answers in general.")
        self.assertEqual((e[0]["dimension"],e[0]["value"]),("response_length","concise"))

    def test_teaching_example(self):
        e=self.extract("When teaching me, include a simple example.")
        self.assertTrue(any(x["dimension"]=="include_example" and x["value"]=="yes" for x in e))

    def test_step_bullets_dimension(self):
        e=self.extract("Use bullet points when listing steps.")
        self.assertTrue(any(x["dimension"]=="step_format" and x["value"]=="bullet_points" for x in e))

    def test_avoid_jargon(self):
        e=self.extract("Avoid unnecessary jargon in explanations.")
        self.assertTrue(any(x["dimension"]=="language_complexity" and x["value"]=="plain_language" for x in e))

    def test_explanation_before_code(self):
        e=self.extract("I prefer explanations before code.")
        self.assertTrue(any(x["dimension"]=="code_explanation_order" for x in e))

    def test_metric_system(self):
        e=self.extract("Use metric units in examples.")
        self.assertTrue(any(x["dimension"]=="unit_preference" and x["value"]=="metric" for x in e))

    def test_intuition_first(self):
        e=self.extract("For technical topics, explain the intuition first.")
        self.assertTrue(any(x["dimension"]=="explanation_order" and x["value"]=="intuition_first" for x in e))

    def test_no_name(self):
        e=self.extract("Actually, do not use my name when replying.")
        self.assertTrue(any(x["dimension"]=="addressing_style" and x["value"]=="do_not_use_name" for x in e))

    def test_healthcare_domain(self):
        e=self.extract("Use examples from healthcare instead.")
        self.assertTrue(any(x["dimension"]=="example_domain" and x["value"]=="healthcare" for x in e))

if __name__=="__main__":
    unittest.main()
