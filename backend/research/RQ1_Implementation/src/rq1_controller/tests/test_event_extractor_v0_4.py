import unittest
from rq1_controller.event_extractor import PreferenceEventExtractor

class EventExtractorV04Tests(unittest.TestCase):
    def setUp(self): self.x=PreferenceEventExtractor()
    def get(self,text): return self.x.extract(text,source_turn=1)["events"]
    def pair(self,text,dim): return [(e["value"],e["operation"]) for e in self.get(text) if e["dimension"]==dim]
    def test_up03_short_paragraphs(self): self.assertEqual(self.pair("Stop using bullet points; use short paragraphs instead.","format"),[("short_paragraphs","REPLACE")])
    def test_up05_complete_solution(self): self.assertEqual(self.pair("For future coding questions, show the complete solution directly.","solution_style"),[("complete_solution","SET")])
    def test_up07_bullet_list_comparison(self): self.assertEqual(self.pair("Please use bullet lists for comparisons instead.","comparison_format"),[("bullet_list","REPLACE")])
    def test_up08_full_explanation(self): self.assertEqual(self.pair("I no longer need a strict word limit; explain fully.","response_length"),[("full_explanation","SET")])
    def test_up09_intermediate(self): self.assertEqual(self.pair("You can assume I know the fundamentals now.","knowledge_level"),[("intermediate","SET")])
    def test_cf04_keep_both_values(self): self.assertEqual([x[0] for x in self.pair("Keep answers short. Later: Include all relevant details.","response_length")],["brief","full_explanation"])
    def test_cf05_negative_table_only(self): self.assertEqual(self.pair("Later: Avoid tables.","comparison_format"),[("no_table","SET")])
    def test_cf07_both_solution_values(self): self.assertEqual([x[0] for x in self.pair("Give hints first. Later: Show complete answers.","solution_style")],["hints_first","complete_solution"])
    def test_cf08_tone_both(self): self.assertEqual([x[0] for x in self.pair("Address me informally. Later: Use formal language.","tone")],["informal","formal"])
    def test_cf10_technical_detail_both(self): self.assertEqual([x[0] for x in self.pair("Prefer detailed technical explanations. Later: Prefer concise technical explanations.","technical_detail")],["detailed","concise"])
    def test_no_incidental_example_event_for_code_examples(self): self.assertFalse(any(x["dimension"]=="include_example" for x in self.get("I prefer Python code examples.")))
    def test_no_incidental_example_event_for_metric_examples(self): self.assertFalse(any(x["dimension"]=="include_example" for x in self.get("Use metric units in examples.")))
    def test_conflict_events_remain_set_not_replaced(self): self.assertEqual([x["operation"] for x in self.get("Keep answers short. Later: Include all relevant details.") if x["dimension"]=="response_length"],["SET","SET"])

if __name__=="__main__": unittest.main()
