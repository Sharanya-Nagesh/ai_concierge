import unittest
from rq1_controller.event_extractor import PreferenceEventExtractor

class EventExtractorV05Tests(unittest.TestCase):
    def setUp(self):
        self.x = PreferenceEventExtractor()

    def extract(self, text, **kw):
        return self.x.extract(text, source_turn=kw.pop("source_turn", 1), **kw)["events"]

    def test_steps_bullets_not_comparison_format(self):
        e=self.extract("Use bullet points when listing steps.")
        self.assertEqual([(x["dimension"],x["value"]) for x in e],[("step_format","bullet_points")])

    def test_intuition_first_not_conceptual_style(self):
        e=self.extract("For technical topics, explain the intuition first.")
        self.assertEqual([(x["dimension"],x["value"]) for x in e],[("explanation_order","intuition_first")])

    def test_conflicting_table_instructions_preserved(self):
        e=self.extract("Use tables for comparisons. Later: Avoid tables.")
        # Distinct clauses are separated; each explicit instruction remains visible.
        self.assertTrue(any(x["dimension"]=="comparison_format" and x["value"]=="table" for x in e))
        self.assertTrue(any(x["dimension"]=="comparison_format" and x["value"]=="no_table" for x in e))

    def test_later_turn_becomes_replace(self):
        first=self.extract("Use Python for code examples.", source_turn=1)
        second=self.extract("Please use Java for code examples from now on.", source_turn=2, prior_events=first)
        self.assertEqual(second[0]["operation"],"REPLACE")
        self.assertEqual(second[0]["value"],"Java")

    def test_same_turn_conflict_remains_two_sets(self):
        r=self.x.extract("Use Python or Java for code examples.", source_turn=1)
        self.assertEqual(r["event_count"],0)
        self.assertTrue(any(a.get("reason")=="multiple_values_same_dimension" for a in r["abstentions"]))

    def test_duplicate_overlap_removed(self):
        e=self.extract("Use bullet points when listing steps.")
        self.assertEqual(len(e),1)

    def test_technical_detail_not_duplicate_explanation_style(self):
        e=self.extract("I prefer detailed technical explanations.")
        dims=[x["dimension"] for x in e]
        self.assertNotIn("explanation_style",dims)
        self.assertIn("technical_detail",dims)

if __name__=="__main__":
    unittest.main()
