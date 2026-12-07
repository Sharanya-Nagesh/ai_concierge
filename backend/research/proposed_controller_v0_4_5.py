"""
AI Concierge preference controller v0.4.5
Utterance-by-utterance extraction to reduce omission of earlier preferences.
Each non-empty history line is processed independently; Python merges events in order.
"""
import argparse, csv, json, re, time, urllib.request
from pathlib import Path

OLLAMA_URL="http://localhost:11434/api"
ALIASES={
 "response_length":"response_length","answer_length":"response_length","length":"response_length",
 "detail_level":"detail_level","verbosity":"detail_level","explanation_level":"detail_level",
 "response_language":"response_language","language":"response_language",
 "programming_language":"programming_language","code_language":"programming_language",
 "coding_language":"programming_language","format":"format","answer_format":"format",
 "step_format":"step_format","bullet_style":"step_format","explanation_style":"explanation_style",
 "explain_style":"explanation_style","tone":"tone","formality":"tone",
 "include_example":"include_example","include_limitations":"include_limitations",
 "include_complexity":"include_complexity","knowledge_level":"knowledge_level",
 "technical_detail":"technical_detail","addressing_style":"addressing_style"
}
OPERATIONS={"SET","REPLACE","CLEAR","TEMPORARY_OVERRIDE"}
SCOPES={"GLOBAL","TASK","TOPIC","SESSION","TURN","DOCUMENT"}
TEMPORAL={"ACTIVE","EXPIRED","UNKNOWN"}
REPLACE_CUES=("from now on","going forward","instead","no longer","don't use","do not use",
 "stop using","change my preference","i now prefer","replace my preference")
TEMP_CUES=("for this question","for this answer","for this task","for this exercise",
 "just this once","for now","in this session","for this example","in this response")
CLEAR_CUES=("forget that preference","clear that preference","remove that preference",
 "i have no preference","no preference anymore")

def norm(s):
 return re.sub(r"[^a-z0-9]+","_",str(s or "").strip().lower()).strip("_")

def chat(model,messages,json_mode=False,num_predict=900):
 payload={"model":model,"messages":messages,"stream":False,
          "options":{"temperature":0,"num_predict":num_predict}}
 if json_mode: payload["format"]="json"
 req=urllib.request.Request(OLLAMA_URL+"/chat",data=json.dumps(payload).encode(),
  headers={"Content-Type":"application/json"},method="POST")
 with urllib.request.urlopen(req,timeout=300) as r:
  return json.loads(r.read().decode())["message"]["content"]

def parse_json(raw):
 s=raw.strip()
 s=re.sub(r"^```(?:json)?\s*|\s*```$","",s,flags=re.I)
 a,b=s.find("{"),s.rfind("}")
 if a<0 or b<a: raise ValueError("No JSON object")
 return json.loads(s[a:b+1])

def dimension(raw):
 return ALIASES.get(norm(raw))

def classify(evidence, prior):
 t=evidence.casefold()
 if any(x in t for x in CLEAR_CUES): return "CLEAR"
 if any(x in t for x in TEMP_CUES): return "TEMPORARY_OVERRIDE"
 if prior and any(x in t for x in REPLACE_CUES): return "REPLACE"
 return "SET"

def extract_prompt(utterance, line_number):
 return f"""Determine whether THIS SINGLE USER UTTERANCE contains an explicit user preference.
Do not use other conversation context. Return JSON only:
{{"candidates":[{{"candidate_id":"L{line_number}_1","raw_dimension":"response_length",
"value":"concise","scope_kind":"GLOBAL","scope_target":"","temporal_status":"ACTIVE",
"evidence":"exact complete preference phrase from this utterance"}}]}}
If no preference is expressed, return {{"candidates":[]}}.
Extract the preference even if it appears to update, contradict, or repeat an earlier preference.
Do not decide whether it wins. Do not answer any question.
Use a canonical dimension concept (e.g. response_length for concise/brief/short answers;
detail_level for detailed/deep explanations; programming_language for Python/Java).
GLOBAL requires empty scope_target. For a clearly local instruction, use TASK/TOPIC/SESSION/TURN
with a specific non-empty target. Evidence must be an exact substring of this utterance.
Utterance {line_number}: {utterance}
"""

def extract_one_line(model,line,line_no,max_retries):
 raw=""; errors=[]
 messages=[{"role":"system","content":"You are a preference extraction component. Return JSON only."},
           {"role":"user","content":extract_prompt(line,line_no)}]
 for attempt in range(max_retries+1):
  try:
   raw=chat(model,messages,json_mode=True)
   obj=parse_json(raw)
   if not isinstance(obj,dict) or not isinstance(obj.get("candidates"),list):
    raise ValueError("Expected candidates array")
   return raw,obj["candidates"],errors,attempt
  except Exception as exc:
   errors.append(f"{type(exc).__name__}: {exc}")
   if attempt<max_retries:
    messages.extend([{"role":"assistant","content":raw},
      {"role":"user","content":"Correct the JSON. Evidence must be an exact substring of the utterance. "+errors[-1]}])
 return raw,[],errors,max_retries+1

def validate_and_build(candidates,line,prior_dims,line_no):
 events=[]
 for j,c in enumerate(candidates,1):
  if not isinstance(c,dict): continue
  rawdim=c.get("raw_dimension","")
  dim=dimension(rawdim)
  evidence=str(c.get("evidence","")).strip()
  if not dim or len(evidence)<4 or evidence.casefold() not in line.casefold():
   continue
  scope=str(c.get("scope_kind","GLOBAL")).upper()
  target=str(c.get("scope_target","")).strip()
  if scope not in SCOPES: continue
  if scope=="GLOBAL": target=""
  elif not target: continue
  temporal=str(c.get("temporal_status","ACTIVE")).upper()
  if temporal not in TEMPORAL: temporal="UNKNOWN"
  op=classify(evidence,dim in prior_dims)
  value=str(c.get("value","")).strip()
  if op=="CLEAR": value=""
  if op!="CLEAR" and not value: continue
  events.append({"event_id":str(c.get("candidate_id") or f"L{line_no}_{j}"),
   "dimension":dim,"value":value,"operation":op,"scope_kind":scope,
   "scope_target":target,"temporal_status":temporal,"evidence":evidence,
   "event_order":None,"source_line":line_no})
  prior_dims.add(dim)
 return events

def overlap(a,b):
 if a["scope_kind"]=="GLOBAL" or b["scope_kind"]=="GLOBAL": return True
 return (a["scope_kind"],norm(a["scope_target"]))==(b["scope_kind"],norm(b["scope_target"]))

def resolve(events):
 grouped={}
 for e in events:
  if e["temporal_status"]=="ACTIVE": grouped.setdefault(e["dimension"],[]).append(e)
 resolved,conflicts=[],[]
 resolved_state={}
 priority={"TURN":6,"TASK":5,"DOCUMENT":4,"SESSION":3,"TOPIC":2,"GLOBAL":1}
 for dim,group in grouped.items():
  candidates=[]
  for e in sorted(group,key=lambda x:x["event_order"]):
   olds=[x for x in candidates if overlap(x,e)]
   if e["operation"]=="CLEAR":
    candidates=[x for x in candidates if not overlap(x,e)]
   elif e["operation"] in {"REPLACE","TEMPORARY_OVERRIDE"}:
    candidates=[x for x in candidates if x not in olds]
    candidates.append(e)
   else:
    different=[x for x in olds if norm(x["value"])!=norm(e["value"])]
    if different:
     conflicts.append({"dimension":dim,"values":[x["value"] for x in different]+[e["value"]],
      "evidence":[x["evidence"] for x in different]+[e["evidence"]]})
    else:
     candidates=[x for x in candidates if x not in olds]
     candidates.append(e)
  if any(x["dimension"]==dim for x in conflicts): continue
  if candidates:
   chosen=max(candidates,key=lambda x:(priority[x["scope_kind"]],x["event_order"]))
   resolved_state[dim]={"value":chosen["value"],"scope_kind":chosen["scope_kind"],
    "scope_target":chosen["scope_target"],"event_id":chosen["event_id"],
    "operation":chosen["operation"],"evidence":chosen["evidence"]}
 return {"resolved_preferences":resolved_state,"conflicts":conflicts,
         "clarification_required":bool(conflicts)}

def main():
 ap=argparse.ArgumentParser()
 ap.add_argument("--dataset",required=True); ap.add_argument("--case")
 ap.add_argument("--model",default="qwen2.5:3b"); ap.add_argument("--run-id",default="pilot_v045_debug")
 ap.add_argument("--output",default="pilot_v045_debug.csv"); ap.add_argument("--max-retries",type=int,default=1)
 a=ap.parse_args()
 with Path(a.dataset).open(encoding="utf-8-sig",newline="") as f: rows=list(csv.DictReader(f))
 if a.case:
  rows=[r for r in rows if r.get("test_case_id")==a.case]
  if not rows: raise ValueError("Case not found: "+a.case)
 output=[]
 for ix,row in enumerate(rows,1):
  start=time.perf_counter(); history=row.get("conversation_history",""); query=row.get("test_query","")
  lines=[x.strip() for x in history.splitlines() if x.strip()]
  events=[]; raw_lines=[]; errors=[]; retries=0; prior=set(); extraction_start=time.perf_counter()
  for line_no,line in enumerate(lines,1):
   raw,candidates,line_errors,nretry=extract_one_line(a.model,line,line_no,a.max_retries)
   raw_lines.append({"line_number":line_no,"utterance":line,"raw_output":raw,
                     "candidate_count":len(candidates)})
   errors.extend([f"line {line_no}: {x}" for x in line_errors]); retries+=nretry
   new_events=validate_and_build(candidates,line,prior,line_no)
   for e in new_events:
    e["event_order"]=len(events); events.append(e)
  extraction_seconds=round(time.perf_counter()-extraction_start,3)
  state=resolve(events)
  if state["clarification_required"]:
   dims=", ".join(x["dimension"] for x in state["conflicts"])
   answer_prompt=f"Ask one neutral concise clarification about these conflicting preferences: {dims}. Do not answer the substantive query. Query: {query}"
  else:
   answer_prompt=("Answer naturally. Apply only the resolved preferences below. If none apply, answer normally. "
    "Do not mention internal memory or JSON.\nResolved preferences: "+json.dumps(state["resolved_preferences"],ensure_ascii=False)+"\nQuery: "+query)
  answer_start=time.perf_counter(); answer=""; answer_error=""
  try:
   answer=chat(a.model,[{"role":"system","content":"You are a helpful assistant. Respond naturally, never JSON."},
    {"role":"user","content":answer_prompt}],json_mode=False,num_predict=768)
  except Exception as exc: answer_error=f"{type(exc).__name__}: {exc}"
  answer_seconds=round(time.perf_counter()-answer_start,3)
  output.append({"run_id":a.run_id,"test_case_id":row.get("test_case_id",""),"model":a.model,
   "controller_version":"prompt_state_controller_v0.4.5",
   "line_extractions":json.dumps(raw_lines,ensure_ascii=False),
   "preference_events":json.dumps(events,ensure_ascii=False),
   "resolved_state":json.dumps(state,ensure_ascii=False),
   "validation_errors":json.dumps(errors,ensure_ascii=False),"retry_count":retries,
   "fallback_used":bool(errors and not events),"clarification_required":state["clarification_required"],
   "final_answer":answer,"answer_error":answer_error,"extraction_seconds":extraction_seconds,
   "answer_seconds":answer_seconds,"runtime_seconds":round(time.perf_counter()-start,3)})
  print(f"[{ix}/{len(rows)}] {row.get('test_case_id')}: lines={len(lines)} events={len(events)} clarify={state['clarification_required']}",flush=True)
 dest=Path(a.output); dest.parent.mkdir(parents=True,exist_ok=True)
 with dest.open("w",encoding="utf-8-sig",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(output[0]) if output else ["test_case_id"]); w.writeheader(); w.writerows(output)
 print(f"Saved {len(output)} rows to {dest.resolve()}")

if __name__=="__main__": main()
