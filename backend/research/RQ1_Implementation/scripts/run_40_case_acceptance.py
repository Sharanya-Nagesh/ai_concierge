"""Gold-isolated 40-case TM/SC acceptance evaluator.

Controller calls receive only query text and manually annotated event fixtures.
Expected labels are read after each controller output is produced and are used
only for scoring/reporting.
"""
from __future__ import annotations
import json
from pathlib import Path
import sys
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from rq1_controller.integration import RQ1PreferencePipeline, restore_event_metadata
from rq1_controller.lifecycle_manager import LifecycleManager
from rq1_controller.tests.test_integration_acceptance import SC_FIXTURES, TM_FIXTURES, tm_events

WORKBOOK = ROOT / 'data' / 'gold' / 'RQ1_Implementation_Readiness_and_Corrected_Gold_v0_2.xlsx'
OUT = ROOT / 'outputs' / 'acceptance_tests' / 'rq1_tm_sc_40_case_acceptance_v0_1.csv'
pipeline = RQ1PreferencePipeline()
results = []

# TM: controller first; evaluator labels accessed only after controller result.
workbook = load_workbook(WORKBOOK, read_only=True, data_only=True)
def sheet_records(sheet_name):
    ws = workbook[sheet_name]
    rows = ws.iter_rows(values_only=True)
    headers = [str(value) if value is not None else '' for value in next(rows)]
    for values in rows:
        yield {headers[i]: values[i] for i in range(len(headers))}

for row in sheet_records('TM Cases'):
    case_id = str(row['Case ID'])
    prefix = case_id.replace('_A', '').replace('_POST', '')
    events, lifecycle_id = tm_events(prefix)
    manager = LifecycleManager(events)
    if case_id.endswith('_POST'):
        manager.apply_boundary({
            'boundary_type': 'TEST_HARNESS_EXPIRE_CURRENT_TEMPORARY_SCOPE',
            'source': 'test_harness',
        })
    # Query is passed to the pipeline; no gold columns are included.
    active_events = restore_event_metadata(manager.effective_events(), events)
    output = pipeline.resolve(str(row['Query']), active_events, {'lifecycle_id': lifecycle_id})
    actual = output['resolution']['values'].get(str(row['Preference key']))
    expected = str(row['Expected value'])  # evaluator-only read, after inference
    results.append({
        'case_id': case_id, 'family': 'TM', 'dimension': str(row['Preference key']),
        'expected': expected, 'actual': actual, 'pass': str(actual) == expected,
        'scope_status': output['classification']['status'],
        'targets': '|'.join(output['classification']['targets']),
        'source': output['resolution']['sources'].get(str(row['Preference key'])),
        'gold_sent_to_controller': False,
    })

# SC: manually annotated event fixtures are controller inputs. Gold is evaluator-only.
for row in sheet_records('All SC Cases'):
    case_id = str(row['Case ID'])
    query = str(row['Query'])
    events = [
        {'event_id': event_id, 'dimension': dimension, 'value': value,
         'scope_kind': 'TOPIC', 'scope_target': target,
         'operation': 'SET', 'event_order': index}
        for index, (event_id, dimension, value, target)
        in enumerate(SC_FIXTURES[case_id], start=1)
    ]
    output = pipeline.resolve(query, events)
    dimension = str(row['Preference key (corrected overlay)'])
    actual = output['resolution']['values'].get(dimension)
    expected = str(row['Expected value (corrected overlay)'])
    results.append({
        'case_id': case_id, 'family': 'SC', 'dimension': dimension,
        'expected': expected, 'actual': actual, 'pass': str(actual) == expected,
        'scope_status': output['classification']['status'],
        'targets': '|'.join(output['classification']['targets']),
        'source': output['resolution']['sources'].get(dimension),
        'gold_sent_to_controller': False,
    })

import csv
OUT.parent.mkdir(parents=True, exist_ok=True)
fieldnames = list(results[0].keys()) if results else []
with OUT.open('w', newline='', encoding='utf-8-sig') as handle:
    writer = csv.DictWriter(handle, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(results)
passed = sum(bool(row['pass']) for row in results)
failed_rows = [row for row in results if not row['pass']]
print(json.dumps({
    'total_cases': len(results),
    'passed': passed,
    'failed': len(failed_rows),
    'pass_rate': (passed / len(results)) if results else 0.0,
    'failures': [{key: row[key] for key in ('case_id','dimension','expected','actual','scope_status','targets')} for row in failed_rows],
    'report': str(OUT),
}, indent=2))
workbook.close()
