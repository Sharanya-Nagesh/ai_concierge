"""AI Concierge preference controller v0.4.9.
Stage 1: LLM extracts exact preference-bearing text only.
Stage 2: deterministic Python taxonomy maps text to dimension/value.
Stage 3: deterministic validation and chronological resolution.
Gold labels are never read by the controller.
"""
import argparse, csv, json, re, time, urllib.request
from pathlib import Path

# Frozen pilot taxonomy. Patterns are deliberately explicit and auditable.
DIMENSION_PATTERNS = {
    "detail_level": [r"\b(?:detailed|short|brief|in-depth|comprehensive|thorough) explanations?\b", r"\bdepth of (?:the )?explanation\b"],
    "response_length": [r"\b(?:concise|short|brief|full|detailed) answers?\b", r"\bunder \d+ words\b", r"\bno (?:strict )?word limit\b", r"\bexplain fully\b"],
    "include_example": [r"\binclude (?:a |an )?(?:simple )?examples?\b", r"\bwithout examples?\b", r"\bdo not include (?:an )?examples?\b"],
    "programming_language": [r"\b(?:python|java|javascript|js) (?:code|examples?)\b", r"\buse (?:python|java|javascript)\b"],
    "step_format": [r"\b(?:bullet points|numbered steps|numbered list)\b"],
    "language_complexity": [r"\b(?:avoid unnecessary jargon|simple language|plain language|highly technical language)\b"],
    "comparison_format": [r"\b(?:markdown tables?|tables?) for comparisons?\b", r"\b(?:bullet lists?|avoid tables?) for comparisons?\b", r"\bavoid tables?\b"],
    "code_explanation_order": [r"\b(?:explanations? before code|code before explanations?)\b"],
    "unit_preference": [r"\b(?:metric|imperial) units?\b"],
    "explanation_order": [r"\bintuition first\b", r"\boverview first\b"],
    "format": [r"\bshort paragraphs?\b", r"\bbullet points? in answers?\b"],
    "addressing_style": [r"\b(?:do not|don't) use my name\b", r"\bcall me by my first name\b"],
    "solution_style": [r"\b(?:hints first|give hints|complete solution|complete answers?|full solution)\b"],
    "explanation_style": [r"\b(?:simple analogies|precise technical explanations?|avoid analogies)\b"],
    "knowledge_level": [r"\b(?:beginner|know the fundamentals|assume i know the fundamentals)\b"],
    "example_domain": [r"\b(?:healthcare|finance|business|education)\b"],
    "tone": [r"\b(?:informally|informal|formally|formal language)\b"],
    "response_language": [r"\b(?:english|kannada)\b"],
    "technical_detail": [r"\b(?:detailed|concise) technical explanations?\b"],
}
DIMENSIONS = list(DIMENSION_PATTERNS)
REPLACE_CUES = ("from now on", "going forward", "instead", "no longer", "stop using", "actually", "rather", "for future", "change my preference")
TEMP_CUES = ("for this question", "for this answer", "for this task", "for this exercise", "just this once", "for now", "in this session", "for this example", "in this answer only", "today,", "next question")
CLEAR_CUES = ("forget that preference", "clear that preference", "remove that preference", "i have no preference", "no preference anymore")
PRIORITY = {"TURN": 6, "TASK": 5, "DOCUMENT": 4, "SESSION": 3, "TOPIC": 2, "GLOBAL": 1}

VALUE_RULES = {
 "detail_level": [(r"\b(detailed|in-depth|comprehensive|thorough)\b", "detailed"),(r"\b(short|brief)\b", "concise")],
 "response_length": [(r"\b(concise|short|brief)\b", "concise"),(r"\bunder (\d+) words\b", "under_{1}_words"),(r"\b(no (?:strict )?word limit|explain fully|full)\b", "full_explanation"),(r"\b(detailed)\b", "detailed")],
 "include_example": [(r"\bwithout examples?\b|\bdo not include (?:an )?examples?\b", "no"),(r"\binclude (?:a |an )?(?:simple )?examples?\b", "yes")],
 "programming_language": [(r"\bpython\b", "Python"),(r"\bjava\b", "Java"),(r"\bjavascript|\bjs\b", "JavaScript")],
 "step_format": [(r"\bbullet points?\b", "bullet_points"),(r"\bnumbered (?:steps|list)\b", "numbered_steps")],
 "language_complexity": [(r"\b(?:avoid unnecessary jargon|simple language|plain language)\b", "plain_language"),(r"\bhighly technical language\b", "technical_language")],
 "comparison_format": [(r"\bavoid tables?\b", "no_table"),(r"\bbullet lists?\b", "bullet_list"),(r"\btables?\b", "table")],
 "code_explanation_order": [(r"\bexplanations? before code\b", "explanation_before_code"),(r"\bcode before explanations?\b", "code_before_explanation")],
 "unit_preference": [(r"\bmetric units?\b", "metric"),(r"\bimperial units?\b", "imperial")],
 "explanation_order": [(r"\bintuition first\b", "intuition_first"),(r"\boverview first\b", "overview_first")],
 "format": [(r"\bshort paragraphs?\b", "short_paragraphs"),(r"\bbullet points?\b", "bullet_points")],
 "addressing_style": [(r"\b(?:do not|don't) use my name\b", "do_not_use_name"),(r"\bcall me by my first name\b", "use_name")],
 "solution_style": [(r"\b(?:complete solution|complete answers?|full solution)\b", "complete_solution"),(r"\b(?:hints first|give hints)\b", "hints_first")],
 "explanation_style": [(r"\b(?:precise technical explanations?|avoid analogies)\b", "precise_technical"),(r"\bsimple analogies\b", "simple_analogies")],
 "knowledge_level": [(r"\bbeginner\b", "beginner"),(r"\b(?:know|assume i know) the fundamentals\b", "intermediate")],
 "example_domain": [(r"\b(healthcare|finance|business|education)\b", "{1}")],
 "tone": [(r"\binformal(?:ly)?\b", "informal"),(r"\bformal language|formally\b", "formal")],
 "response_language": [(r"\b(english|kannada)\b", "{1}")],
 "technical_detail": [(r"\bdetailed technical explanations?\b", "detailed"),(r"\bconcise technical explanations?\b", "concise")],
}

def ollama_chat(model, messages, schema=None, num_predict=512):
    payload={"model":model,"messages":messages,"stream":False,"options":{"temperature":0,"num_predict":num_predict}}
    if schema: payload["format"]=schema
    req=urllib.request.Request("http://localhost:11434/api/chat",data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"},method="POST")
    with urllib.request.urlopen(req,timeout=300) as resp: return json.loads(resp.read().decode())["message"]["content"]

SPAN_SCHEMA={"type":"object","properties":{"preference_spans":{"type":"array","items":{"type":"object","properties":{"span":{"type":"string"}},"required":["span"]}}},"required":["preference_spans"]}

def extract_spans_llm(line, model):
    prompt=("Identify only exact, contiguous text spans in this single utterance that express a user preference. "
            "Do not assign a category, dimension, canonical value, scope, or operation. Do not use context from other lines. "
            "Copy each span exactly. If none, return an empty array.\nUTTERANCE: "+line)
    raw=ollama_chat(model,[{"role":"system","content":"Extract exact preference-bearing spans only."},{"role":"user","content":prompt}],schema=SPAN_SCHEMA,num_predict=250)
    data=json.loads(raw); accepted=[]; rejected=[]
    for item in data.get("preference_spans",[]):
        span=str(item.get("span", "")).strip()
        if span and span in line: accepted.append(span)
        else: rejected.append(span)
    # De-duplicate identical spans while preserving order.
    return list(dict.fromkeys(accepted)), raw, rejected

def classify_span(span):
    text=span.casefold()
    matches=[]
    for dim,patterns in DIMENSION_PATTERNS.items():
        if any(re.search(p,text,re.I) for p in patterns):
            matches.append(dim)
    # Ambiguous dimension assignment fails closed rather than guessing.
    if len(matches)!=1: return None, None, ("no_dimension_match" if not matches else "multiple_dimension_matches")
    dim=matches[0]; value=None
    for pattern, canonical in VALUE_RULES.get(dim,[]):
        m=re.search(pattern,text,re.I)
        if m:
            value=canonical
            if "{1}" in value: value=value.replace("{1}",m.group(1))
            break
    if value is None: return None, None, "unrecognized_value"
    return dim,value,""

def infer_scope(line):
    t=line.casefold()
    if any(x in t for x in ("for this question","for this answer","in this response","just this once","in this answer only","next question")): return "TURN","current_question"
    if any(x in t for x in ("for this task","for this exercise")): return "TASK","current_task"
    if "in this session" in t: return "SESSION","current_session"
    if "for this example" in t: return "TOPIC","current_example"
    return "GLOBAL",""

def classify_operation(line, has_prior):
    t=line.casefold()
    if any(x in t for x in CLEAR_CUES): return "CLEAR"
    if any(x in t for x in TEMP_CUES): return "TEMPORARY_OVERRIDE"
    if has_prior and any(x in t for x in REPLACE_CUES): return "REPLACE"
    return "SET"

def extract_line(line,line_no,prior_dimensions,model):
    spans,raw,rejected=extract_spans_llm(line,model); events=[]; diagnostics=[]
    for i,span in enumerate(spans,1):
        dim,val,error=classify_span(span)
        if error:
            diagnostics.append({"span":span,"reason":error}); continue
        scope,target=infer_scope(line); op=classify_operation(line,dim in prior_dimensions)
        events.append({"event_id":f"L{line_no}_{i}","dimension":dim,"value":"" if op=="CLEAR" else val,
          "operation":op,"scope_kind":scope,"scope_target":target,"temporal_status":"ACTIVE",
          "evidence":span,"source_line":line_no,"event_order":None})
        prior_dimensions.add(dim)
    return events,raw,diagnostics,rejected

def scopes_overlap(a,b):
    if a["scope_kind"]=="GLOBAL" or b["scope_kind"]=="GLOBAL": return True
    return (a["scope_kind"],a["scope_target"].casefold())==(b["scope_kind"],b["scope_target"].casefold())

def resolve(events):
    grouped={}
    for e in events:
        if e["temporal_status"]=="ACTIVE": grouped.setdefault(e["dimension"],[]).append(e)
    resolved,conflicts={},[]
    for dim,group in grouped.items():
        candidates=[]
        for e in sorted(group,key=lambda x:x["event_order"]):
            overlap=[old for old in candidates if scopes_overlap(old,e)]
            if e["operation"]=="CLEAR": candidates=[old for old in candidates if not scopes_overlap(old,e)]
            elif e["operation"] in {"REPLACE","TEMPORARY_OVERRIDE"}:
                candidates=[old for old in candidates if old not in overlap]; candidates.append(e)
            else:
                diff=[old for old in overlap if old["value"]!=e["value"]]
                if diff:
                    conflicts.append({"dimension":dim,"values":[x["value"] for x in diff]+[e["value"]],"evidence":[x["evidence"] for x in diff]+[e["evidence"]]})
                else:
                    candidates=[old for old in candidates if old not in overlap]; candidates.append(e)
        if any(c["dimension"]==dim for c in conflicts): continue
        if candidates:
            chosen=max(candidates,key=lambda x:(PRIORITY[x["scope_kind"]],x["event_order"]))
            resolved[dim]={"value":chosen["value"],"scope_kind":chosen["scope_kind"],"scope_target":chosen["scope_target"],"event_id":chosen["event_id"],"operation":chosen["operation"],"evidence":chosen["evidence"]}
    return {"resolved_preferences":resolved,"conflicts":conflicts,"clarification_required":bool(conflicts)}

def build_clarification(state):
    out=[]
    for c in state["conflicts"]:
        ev=list(dict.fromkeys(c["evidence"]))
        out.append(f'You mentioned "{ev[0]}" and "{ev[1]}". Which preference should I follow?' if len(ev)>1 else f"Which preference should I follow for {c['dimension']}?")
    return " ".join(out) or "Which preference would you like me to follow?"

def generate_answer(model,query,state):
    if state["clarification_required"]: return build_clarification(state)
    prefs=json.dumps(state["resolved_preferences"],ensure_ascii=False)
    return ollama_chat(model,[{"role":"system","content":"You are a helpful assistant. Apply relevant preferences faithfully."},{"role":"user","content":f"Follow these resolved preferences without mentioning internal memory: {prefs}\nUser query: {query}"}],num_predict=768)

def run_case(row,model,run_id,call_llm=True):
    start=time.perf_counter(); lines=[x.strip() for x in str(row.get("conversation_history","")).splitlines() if x.strip()]
    events=[]; prior=set(); raws=[]; diagnostics=[]; rejected=[]; errors=[]; extract_start=time.perf_counter()
    for line_no,line in enumerate(lines,1):
        if not call_llm: continue
        try:
            new,raw,diag,rej=extract_line(line,line_no,prior,model); raws.append(raw); diagnostics.extend([{"line":line_no,**x} for x in diag]); rejected.extend([{"line":line_no,"span":x} for x in rej])
            for e in new: e["event_order"]=len(events); events.append(e)
        except Exception as exc: errors.append(f"line {line_no}: {type(exc).__name__}: {exc}")
    extraction_seconds=round(time.perf_counter()-extract_start,3); state=resolve(events); ans_start=time.perf_counter(); answer=""; answer_error=""
    if call_llm:
        try: answer=generate_answer(model,str(row.get("test_query","")),state)
        except Exception as exc: answer_error=f"{type(exc).__name__}: {exc}"
    answer_seconds=round(time.perf_counter()-ans_start,3)
    return {"run_id":run_id,"test_case_id":row.get("test_case_id",""),"model":model,"controller_version":"hybrid_preference_controller_v0.4.9",
      "line_extractions":json.dumps(raws,ensure_ascii=False),"preference_events":json.dumps(events,ensure_ascii=False),"resolved_state":json.dumps(state,ensure_ascii=False),
      "extraction_diagnostics":json.dumps(diagnostics,ensure_ascii=False),"rejected_spans":json.dumps(rejected,ensure_ascii=False),"validation_errors":json.dumps(errors,ensure_ascii=False),
      "retry_count":0,"fallback_used":False,"clarification_required":state["clarification_required"],"final_answer":answer,"answer_error":answer_error,
      "extraction_seconds":extraction_seconds,"answer_seconds":answer_seconds,"runtime_seconds":round(time.perf_counter()-start,3)}

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--dataset",required=True); ap.add_argument("--case"); ap.add_argument("--model",default="qwen2.5:3b"); ap.add_argument("--run-id",default="pilot_v049"); ap.add_argument("--output",default="pilot_v049.csv"); ap.add_argument("--no-answer",action="store_true")
    a=ap.parse_args()
    with Path(a.dataset).open(encoding="utf-8-sig",newline="") as f: rows=list(csv.DictReader(f))
    ids=[f"{p}{i:02d}_A" for p in ("ST","UP","CF") for i in range(1,11)]; byid={r.get("test_case_id"):r for r in rows}
    selected=[byid[x] for x in ids if x in byid]
    if a.case: selected=[r for r in selected if r.get("test_case_id")==a.case]
    if not selected: raise ValueError("No requested cases found in dataset.")
    out=[]
    for i,row in enumerate(selected,1):
        result=run_case(row,a.model,a.run_id,not a.no_answer); out.append(result)
        print(f"[{i}/{len(selected)}] {result['test_case_id']} events={len(json.loads(result['preference_events']))} clarify={result['clarification_required']} diagnostics={len(json.loads(result['extraction_diagnostics']))} errors={result['validation_errors']}",flush=True)
    dest=Path(a.output); dest.parent.mkdir(parents=True,exist_ok=True)
    with dest.open("w",encoding="utf-8-sig",newline="") as f: w=csv.DictWriter(f,fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    print(f"Saved {len(out)} cases to {dest.resolve()}")
if __name__=="__main__": main()
