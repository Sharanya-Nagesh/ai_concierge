import argparse, csv, json, sys, re
from pathlib import Path
from rq1_controller.event_extractor import PreferenceEventExtractor

def run(src: Path, out: Path) -> None:
 ex=PreferenceEventExtractor(); rows=[]
 for c in csv.DictReader(src.open(encoding='utf-8-sig',newline='')):
  cid=c['test_case_id']
  if not cid.startswith(('ST','UP','CF')): continue
  hist=c['conversation_history']
  turns=[]
  for line in hist.splitlines():
   line=line.strip()
   if not line: continue
   line=re.sub(r'^(?:User|Later)\s*:\s*','',line,flags=re.I)
   turns.append(line)
  prior=[]; all_events=[]; all_abs=[]; order=1
  for t,line in enumerate(turns,1):
   r=ex.extract(line,source_turn=t,event_order_start=order,prior_events=prior)
   ev=r.get('events',[]); all_events.extend(ev); prior.extend(ev); all_abs.extend(r.get('abstentions',[])); order += len(ev)
  key=c['preference_key']; expected=c['expected_active_value']; fam=cid[:2]
  exact=any(e.get('dimension')==key and str(e.get('value','')).casefold()==str(expected).casefold() for e in all_events)
  key_events=[e for e in all_events if e.get('dimension')==key]
  if fam=='CF':
   distinct=list(dict.fromkeys(str(e.get('value')) for e in key_events if e.get('value') is not None))
   conflict_preserved=len(distinct)>=2
   
   ops=[e.get('operation') for e in key_events]
   conflict_semantics_ok=conflict_preserved and all(op == 'SET' for op in ops)
   status=('BOTH_VALUES_PRESERVED_WITH_SET' if conflict_semantics_ok else ('VALUES_PRESERVED_BUT_REPLACE_SEMANTICS' if conflict_preserved else 'CONFLICT_NOT_PRESERVED'))
  elif fam=='UP':
   later_op=key_events[-1].get('operation') if key_events else ''
   status='EXPECTED_KEY_VALUE_AND_REPLACE' if exact and later_op=='REPLACE' else ('KEY_VALUE_FOUND_BUT_REPLACE_MISSING' if exact else 'MISSING_OR_MISMATCHED_KEY_VALUE')
  else: status='EXACT_KEY_VALUE_FOUND' if exact else 'MISSING_OR_MISMATCHED_KEY_VALUE'
  rows.append({'test_case_id':cid,'family':fam,'turn_count':len(turns),'expected_dimension_eval_only':key,'expected_value_eval_only':expected,'events_json':json.dumps(all_events,ensure_ascii=False),'abstentions_json':json.dumps(all_abs,ensure_ascii=False),'event_count':len(all_events),'diagnostic_status':status,'key_dimension_operations_json':json.dumps([e.get('operation') for e in key_events])})
 with out.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 from collections import Counter
 print('OUTPUT',out)
 print('COUNTS',dict(Counter(x['diagnostic_status'] for x in rows)))
 print('FAMILY', {fam:dict(Counter(x['diagnostic_status'] for x in rows if x['family']==fam)) for fam in ('ST','UP','CF')})
 print('EVENTS',sum(x['event_count'] for x in rows))
 for x in rows:
  print(x['test_case_id'],x['diagnostic_status'],x['event_count'],[(e['dimension'],e['value'],e['operation']) for e in json.loads(x['events_json'])])

if __name__ == '__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--dataset', required=True, type=Path)
    ap.add_argument('--output', required=True, type=Path)
    args=ap.parse_args()
    run(args.dataset, args.output)
