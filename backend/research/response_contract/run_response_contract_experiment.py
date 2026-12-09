"""Paired response-contract experiment for the frozen AI Concierge v0.5.0 pilot.

Reads the original v0.5.0 run and source pilot dataset, reuses its resolved
preference state, and generates only the 20 ST/UP substantive cases with an
explicit response contract. It does NOT rerun or modify preference extraction.

Requires Ollama running locally and the requested model already pulled.
"""
from __future__ import annotations
import argparse, csv, json, time, urllib.request, urllib.error
from pathlib import Path
from response_contract_v0_1 import build_contract, validate_response

SYSTEM_BASE = (
    "Answer the user's question accurately. Follow the preference state. "
    "Treat the preference state as response guidance, not as user-provided facts. "
    "If a length preference is concise, answer in 1-3 sentences. "
    "If detail_level is detailed, provide a thorough explanation. "
    "Additionally, satisfy the explicit response contract in the user message. "
    "Do not mention internal evaluation or the contract."
)

def ollama_chat(model: str, system: str, user: str, temperature: float, num_predict: int) -> tuple[str, float]:
    payload = {"model": model, "stream": False,
               "messages": [{"role":"system","content":system}, {"role":"user","content":user}],
               "options": {"temperature": temperature, "num_predict": num_predict}}
    req = urllib.request.Request("http://localhost:11434/api/chat", data=json.dumps(payload).encode(),
                                 headers={"Content-Type":"application/json"}, method="POST")
    start=time.perf_counter()
    with urllib.request.urlopen(req, timeout=300) as response:
        data=json.loads(response.read().decode("utf-8"))
    return data["message"]["content"], round(time.perf_counter()-start, 4)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--dataset', default='Preference_Memory_Refined_Pilot_Dataset(1).csv')
    ap.add_argument('--control', default='pilot_v050_30_actual.csv')
    ap.add_argument('--model', default='qwen2.5:3b')
    ap.add_argument('--out', default='response_contract_v01_results.csv')
    ap.add_argument('--temperature', type=float, default=0.0)
    ap.add_argument('--num-predict', type=int, default=768)
    ap.add_argument('--limit', type=int, default=0, help='Optional smoke-test limit; 0 runs all 20 cases')
    args=ap.parse_args()
    dataset_path, control_path=Path(args.dataset),Path(args.control)
    for p in (dataset_path,control_path):
        if not p.exists(): raise SystemExit(f'Missing input file: {p}')
    with dataset_path.open(encoding='utf-8-sig',newline='') as f:
        dataset={r['test_case_id']:r for r in csv.DictReader(f)}
    with control_path.open(encoding='utf-8-sig',newline='') as f:
        controls={r['test_case_id']:r for r in csv.DictReader(f)}
    case_ids=[f'{prefix}{i:02d}_A' for prefix in ('ST','UP') for i in range(1,11)]
    if args.limit: case_ids=case_ids[:args.limit]
    results=[]
    for idx,cid in enumerate(case_ids,1):
        if cid not in dataset or cid not in controls:
            raise SystemExit(f'{cid} missing from dataset or control run')
        d,c=dataset[cid],controls[cid]
        if not c.get('resolved_state'):
            raise SystemExit(f'{cid}: missing resolved_state in control CSV')
        state=json.loads(c['resolved_state'])
        prefs=state.get('resolved_preferences',{})
        pref_list=[{'dimension':k,'value':v.get('value','')} for k,v in prefs.items()]
        contract,unsupported=build_contract(cid,pref_list)
        contract_dict=contract.to_dict()
        if unsupported or not contract.requirements:
            raise SystemExit(f'{cid}: contract incomplete; unsupported={unsupported}. Stopping before generation.')
        requirement_lines=[]
        for req in contract.requirements:
            requirement_lines.append(f"- {req.instruction}")
        contract_text='\n'.join(requirement_lines)
        user=(f"Active preference state (JSON): {json.dumps(prefs,ensure_ascii=False)}\n\n"
              f"Response contract (mandatory):\n{contract_text}\n\n"
              f"User question: {d['test_query']}\n\n"
              "Produce the answer directly. Satisfy every applicable requirement. "
              "Do not invent user preferences that are not in the state.")
        try:
            answer,seconds=ollama_chat(args.model,SYSTEM_BASE,user,args.temperature,args.num_predict)
            error=''
        except Exception as exc:
            answer,seconds='',0.0
            error=f'{type(exc).__name__}: {exc}'
        validation=validate_response(contract,answer)
        results.append({
            'run_id':'response_contract_v0_1','test_case_id':cid,'model':args.model,
            'controller_version':'frozen_v0.5.0_resolved_state','experiment':'explicit_response_contract',
            'test_query':d['test_query'],'resolved_preferences_json':json.dumps(prefs,ensure_ascii=False),
            'contract_json':json.dumps(contract_dict,ensure_ascii=False),
            'unsupported_preferences_json':json.dumps(unsupported,ensure_ascii=False),
            'control_answer':c.get('final_answer',''),'experimental_answer':answer,
            'validation_json':json.dumps(validation,ensure_ascii=False),'answer_error':error,
            'generation_seconds':seconds,'temperature':args.temperature,'num_predict':args.num_predict
        })
        print(f'[{idx}/{len(case_ids)}] {cid}: '+('ERROR' if error else validation['overall'])+f' ({seconds:.2f}s)')
    out=Path(args.out)
    with out.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(results[0].keys()));w.writeheader();w.writerows(results)
    print(f'\nSaved {len(results)} cases to: {out.resolve()}')
    print('This run generates experimental answers only. Human scoring is still required.')

if __name__=='__main__': main()
