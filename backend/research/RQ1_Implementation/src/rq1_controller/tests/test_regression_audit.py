import csv, tempfile, unittest
from pathlib import Path
from scripts.run_st_up_cf_audit import run

class RegressionAuditTests(unittest.TestCase):
    def test_audits_only_st_up_cf_rows(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / 'pilot.csv'; out = Path(td) / 'out.csv'
            fields = ['test_case_id','conversation_history','preference_key','expected_active_value']
            with src.open('w', newline='', encoding='utf-8') as f:
                w=csv.DictWriter(f,fieldnames=fields); w.writeheader()
                w.writerow(dict(test_case_id='ST01_A',conversation_history='I prefer detailed explanations.',preference_key='response_length',expected_active_value='detailed'))
                w.writerow(dict(test_case_id='UP01_A',conversation_history='Use Python. Use Java instead of Python.',preference_key='programming_language',expected_active_value='Java'))
                w.writerow(dict(test_case_id='CF01_A',conversation_history='I prefer concise answers. Later: I prefer detailed answers.',preference_key='response_length',expected_active_value='ambiguous'))
                w.writerow(dict(test_case_id='TM01_A',conversation_history='For this task, use simple language.',preference_key='language_complexity',expected_active_value='simple'))
            result=run(src,out)
            self.assertEqual(result['case_count'],3)
            self.assertEqual(result['family_counts'],{'ST':1,'UP':1,'CF':1})
            with out.open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f))
            self.assertEqual([r['test_case_id'] for r in rows],['ST01_A','UP01_A','CF01_A'])
            self.assertEqual(rows[-1]['diagnostic_status'],'REVIEW_CONFLICT_HANDLING')

if __name__ == '__main__': unittest.main()
