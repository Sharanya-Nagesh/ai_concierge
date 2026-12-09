import unittest
from response_contract_v0_1 import build_contract, validate_response

class ContractTests(unittest.TestCase):
    def test_bullet_list_pass(self):
        c, u = build_contract('T1', [{'dimension':'format','value':'bullet_points'}])
        self.assertFalse(u)
        self.assertEqual(validate_response(c, '- one\n- two')['overall'], 'STRUCTURAL_PASS')

    def test_bullet_list_fail(self):
        c, _ = build_contract('T2', [{'dimension':'format','value':'bullet_points'}])
        self.assertEqual(validate_response(c, 'First paragraph. Second paragraph.')['overall'], 'STRUCTURAL_FAIL')

    def test_table_pass(self):
        c, _ = build_contract('T3', [{'dimension':'comparison_format','value':'table'}])
        answer = '| A | B |\n|---|---|\n| 1 | 2 |'
        self.assertEqual(validate_response(c, answer)['overall'], 'STRUCTURAL_PASS')

    def test_explanation_before_code(self):
        c, _ = build_contract('T4', [{'dimension':'code_explanation_order','value':'explanation_before_code'}])
        answer = 'Here is the idea.\n```python\nprint(1)\n```'
        self.assertEqual(validate_response(c, answer)['overall'], 'STRUCTURAL_PASS')

    def test_semantic_requirement_not_falsely_scored(self):
        c, _ = build_contract('T5', [{'dimension':'explanation_order','value':'intuition_first'}])
        result = validate_response(c, 'An answer.')
        self.assertEqual(result['overall'], 'REVIEW_REQUIRED')
        self.assertEqual(result['semantic_reviews_required'], 1)

    def test_unsupported_preference_reported(self):
        c, unsupported = build_contract('T6', [{'dimension':'tone','value':'formal'}])
        self.assertEqual(len(unsupported), 1)
        self.assertEqual(len(c.requirements), 0)


    def test_detail_level_maps_to_semantic_requirement(self):
        c, unsupported = build_contract('T7', [{'dimension':'detail_level','value':'detailed'}])
        self.assertFalse(unsupported)
        self.assertEqual(c.requirements[0].check, 'detailed_explanation')
        self.assertIn('thorough explanation', c.requirements[0].instruction)
        self.assertEqual(validate_response(c, 'A short answer.')['overall'], 'REVIEW_REQUIRED')

    def test_response_length_maps_to_semantic_requirement(self):
        c, unsupported = build_contract('T8', [{'dimension':'response_length','value':'concise'}])
        self.assertFalse(unsupported)
        self.assertEqual(c.requirements[0].check, 'concise_answer')
        self.assertEqual(validate_response(c, 'A short answer.')['semantic_reviews_required'], 1)

    def test_pilot_preference_dimensions_are_supported(self):
        import csv, json
        from pathlib import Path
        path = Path(__file__).with_name('pilot_v050_30_actual.csv')
        if not path.exists():
            self.skipTest('pilot_v050_30_actual.csv not alongside tests')
        with path.open(encoding='utf-8-sig', newline='') as f:
            rows = list(csv.DictReader(f))
        for row in rows:
            if row['test_case_id'].startswith(('ST', 'UP')):
                prefs = json.loads(row['resolved_state'])['resolved_preferences']
                pref_list = [{'dimension': k, 'value': v.get('value', '')} for k, v in prefs.items()]
                contract, unsupported = build_contract(row['test_case_id'], pref_list)
                self.assertTrue(contract.requirements, row['test_case_id'])
                self.assertFalse(unsupported, (row['test_case_id'], unsupported))

if __name__ == '__main__':
    unittest.main(verbosity=2)
