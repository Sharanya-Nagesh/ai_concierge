import unittest
from rq1_controller.event_extractor import PreferenceEventExtractor

class EventExtractorV06Tests(unittest.TestCase):
    def setUp(self): self.ex = PreferenceEventExtractor()
    def run_turns(self, *turns):
        prior=[]; events=[]; order=1
        for i, text in enumerate(turns, 1):
            result=self.ex.extract(text, source_turn=i, event_order_start=order, prior_events=prior)
            events.extend(result['events']); prior.extend(result['events']); order += len(result['events'])
        return events
    def test_name_preference_replacement(self):
        e=self.run_turns('Call me by my first name.', 'Actually, do not use my name when replying.')
        self.assertEqual([(x['value'],x['operation']) for x in e], [('use_first_name','SET'),('do_not_use_name','REPLACE')])
    def test_hints_then_complete_solution(self):
        e=self.run_turns('Give hints before revealing solutions.', 'For future coding questions, show the complete solution directly.')
        self.assertEqual([x['operation'] for x in e], ['SET','REPLACE'])
        self.assertEqual(e[-1]['scope_target'], 'coding')
    def test_analogies_then_technical_explanations(self):
        e=self.run_turns('Use simple analogies.', 'Avoid analogies; use precise technical explanations.')
        self.assertTrue(any(x['dimension']=='explanation_style' and x['value']=='precise_technical' and x['operation']=='REPLACE' for x in e))
    def test_word_limit_then_remove_limit(self):
        e=self.run_turns('Keep answers under 100 words.', 'I no longer need a strict word limit; explain fully.')
        self.assertEqual([(x['value'],x['operation']) for x in e], [('under_100_words','SET'),('full_explanation','REPLACE')])
    def test_concise_vs_detailed_answer_preserved_in_detail_level(self):
        e=self.run_turns('I prefer concise answers.', 'Later: I prefer detailed answers.')
        vals=[(x['dimension'],x['value']) for x in e]
        self.assertIn(('detail_level','concise'), vals)
        self.assertIn(('detail_level','detailed'), vals)
    def test_st02_response_length_still_supported(self):
        e=self.ex.extract('Please keep it concise.')['events']
        self.assertTrue(any(x['dimension']=='response_length' and x['value']=='concise' for x in e))

if __name__ == '__main__': unittest.main()
