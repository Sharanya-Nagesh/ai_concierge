"""
AI Concierge preference controller v0.4.8
Hybrid LLM candidate extraction + exact evidence validation + deterministic resolution.

This is a research prototype. It does not consume gold labels or expected values.
"""
import argparse, csv, json, re, time, urllib.request
from pathlib import Path

# Canonical dimension taxonomy derived from the pilot's annotation vocabulary.
# Aliases are normalization hints, not case-specific expected answers.
TAXONOMY = {
    "detail_level": ["detail level", "depth", "detailedness"],
    "response_length": ["length", "verbosity", "word limit"],
    "include_example": ["examples", "example inclusion"],
    "programming_language": ["coding language", "language for code"],
    "step_format": ["steps format", "step presentation"],
    "language_complexity": ["language complexity", "plain language", "jargon"],
    "comparison_format": ["comparison presentation", "comparison layout"],
    "code_explanation_order": ["code explanation sequence"],
    "unit_preference": ["measurement units", "units"],
    "explanation_order": ["reasoning order", "explanation sequence"],
    "format": ["answer format", "paragraph or bullet format"],
    "addressing_style": ["form of address", "use of user's name"],
    "solution_style": ["solution completeness", "hints versus full solution"],
    "explanation_style": ["explanation approach", "analogy versus technical explanation"],
    "knowledge_level": ["assumed knowledge", "expertise level"],
    "example_domain": ["example subject area", "example context"],
    "tone": ["communication tone", "formality"],
    "response_language": ["language of response"],
    "technical_detail": ["technical depth", "technical specificity"],
}
DIMENSIONS = list(TAXONOMY)

REPLACE_CUES = (
    "from now on", "going forward", "instead", "no longer", "don't use",
    "do not use", "stop using", "actually", "rather", "change my preference",
    "i now prefer", "please use", "use ... instead",
)
TEMP_CUES = (
    "for this question", "for this answer", "for this task", "for this exercise",
    "just this once", "for now", "in this session", "for this example",
    "in this response",
)
CLEAR_CUES = ("forget that preference", "clear that preference", "remove that preference",
              "i have no preference", "no preference anymore")
PRIORITY = {"TURN": 6, "TASK": 5, "DOCUMENT": 4, "SESSION": 3, "TOPIC": 2, "GLOBAL": 1}

def ollama_chat(model, messages, schema=None, num_predict=512):
    payload = {"model": model, "messages": messages, "stream": False,
               "options": {"temperature": 0, "num_predict": num_predict}}
    if schema:
        payload["format"] = schema
    req = urllib.request.Request("http://localhost:11434/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=300) as resp:
        return json.loads(resp.read().decode())["message"]["content"]

EXTRACTION_SCHEMA = {
    "type": "object", "properties": {
        "preferences": {"type": "array", "items": {
            "type": "object", "properties": {
                "dimension": {"type": "string", "enum": DIMENSIONS},
                "value": {"type": "string"},
                "evidence": {"type": "string"},
            },
            "required": ["dimension", "value", "evidence"],
        }}
    }, "required": ["preferences"]
}

def infer_scope(line, candidate_scope):
    t = line.casefold()
    if any(x in t for x in ("for this question", "for this answer", "in this response", "just this once")):
        return "TURN", "current_question"
    if any(x in t for x in ("for this task", "for this exercise")):
        return "TASK", "current_task"
    if "in this session" in t:
        return "SESSION", "current_session"
    if "for this example" in t:
        return "TOPIC", "current_example"
    # Do not let an unconstrained model invent a non-global scope.
    return "GLOBAL", ""

def classify_operation(line, has_prior):
    t=line.casefold()
    if any(c in t for c in CLEAR_CUES): return "CLEAR"
    if any(c in t for c in TEMP_CUES): return "TEMPORARY_OVERRIDE"
    if has_prior and any(c in t for c in REPLACE_CUES): return "REPLACE"
    return "SET"

def canonical_value(dimension, value):
    v = re.sub(r"\s+", " ", str(value).strip()).casefold()
    maps = {
      "detail_level": {"in depth":"detailed","in-depth":"detailed","comprehensive":"detailed","thorough":"detailed","short":"concise","brief":"concise"},
      "response_length": {"short":"concise","brief":"concise","under 100 words":"under_100_words","no strict limit":"full_explanation","explain fully":"full_explanation","full":"full_explanation"},
      "include_example": {"include examples":"yes","include a simple example":"yes","with examples":"yes","without examples":"no"},
      "programming_language": {"python":"Python","java":"Java","javascript":"JavaScript","js":"JavaScript"},
      "step_format": {"bullet points":"bullet_points","bullets":"bullet_points","numbered list":"numbered_steps"},
      "language_complexity": {"simple":"plain_language","plain":"plain_language","avoid jargon":"plain_language","technical":"technical_language"},
      "comparison_format": {"markdown tables":"table","tables":"table","avoid tables":"no_table","bullet lists":"bullet_list","bullet list":"bullet_list"},
      "code_explanation_order": {"explanation before code":"explanation_before_code","code before explanation":"code_before_explanation"},
      "unit_preference": {"metric units":"metric","imperial units":"imperial"},
      "explanation_order": {"intuition first":"intuition_first","overview first":"overview_first"},
      "format": {"short paragraphs":"short_paragraphs","bullet points":"bullet_points","bullets":"bullet_points"},
      "addressing_style": {"do not use my name":"do_not_use_name","don't use my name":"do_not_use_name","use my name":"use_name"},
      "solution_style": {"complete solution":"complete_solution","full solution":"complete_solution","hints first":"hints_first"},
      "explanation_style": {"precise technical explanations":"precise_technical","technical explanations":"precise_technical","simple analogies":"simple_analogies"},
      "knowledge_level": {"beginner":"beginner","fundamentals":"intermediate","know the fundamentals":"intermediate"},
      "example_domain": {"healthcare":"healthcare","finance":"finance","business":"business","education":"education"},
      "tone": {"informal":"informal","formal":"formal"},
      "response_language": {"kannada":"Kannada","english":"English"},
      "technical_detail": {"detailed":"detailed","concise":"concise"},
    }
    return maps.get(dimension, {}).get(v, str(value).strip())

def extract_line_llm(line, line_no, prior_dimensions, model):
    """Ask the model only about this utterance; accept only exact evidence spans."""
    prompt = (
      "Extract preference statements expressed in THIS UTTERANCE ONLY. "
      "Do not infer or repeat preferences from earlier context. "
      "Return zero or more preferences. Choose dimension only from the supplied enum. "
      "Value should be a short normalized value, not a sentence. "
      "Evidence must be an exact contiguous substring copied character-for-character "
      "from this utterance and must itself express the preference. "
      "If no preference is expressed, return an empty preferences array.\\n"
      f"Allowed dimensions: {', '.join(DIMENSIONS)}\\n"
      f"Utterance: {line}"
    )
    raw = ollama_chat(model, [
      {"role":"system","content":"You are a precise preference-span extractor. Output only schema-conforming JSON."},
      {"role":"user","content":prompt}
    ], schema=EXTRACTION_SCHEMA, num_predict=400)
    data = json.loads(raw)
    events=[]
    for idx,c in enumerate(data.get("preferences",[]),1):
        dim=c.get("dimension","")
        val=c.get("value","").strip()
        evidence=c.get("evidence","")
        # Fail closed: exact substring, nonempty value, known canonical dimension.
        if dim not in TAXONOMY or not val or not evidence or evidence not in line:
            continue
        scope,target=infer_scope(line, None)
        op=classify_operation(line, dim in prior_dimensions)
        events.append({
          "event_id":f"L{line_no}_{idx}", "dimension":dim,
          "value":"" if op=="CLEAR" else canonical_value(dim,val),
          "operation":op, "scope_kind":scope, "scope_target":target,
          "temporal_status":"ACTIVE", "evidence":evidence,
          "source_line":line_no, "event_order":None
        })
        prior_dimensions.add(dim)
    return events, raw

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
            if e["operation"]=="CLEAR":
                candidates=[old for old in candidates if not scopes_overlap(old,e)]
            elif e["operation"] in {"REPLACE","TEMPORARY_OVERRIDE"}:
                candidates=[old for old in candidates if old not in overlap]; candidates.append(e)
            else:
                diff=[old for old in overlap if old["value"]!=e["value"]]
                if diff:
                    conflicts.append({"dimension":dim,"values":[x["value"] for x in diff]+[e["value"]],
                                      "evidence":[x["evidence"] for x in diff]+[e["evidence"]]})
                else:
                    candidates=[old for old in candidates if old not in overlap]; candidates.append(e)
        if any(c["dimension"]==dim for c in conflicts): continue
        if candidates:
            chosen=max(candidates,key=lambda x:(PRIORITY[x["scope_kind"]],x["event_order"]))
            resolved[dim]={"value":chosen["value"],"scope_kind":chosen["scope_kind"],
              "scope_target":chosen["scope_target"],"event_id":chosen["event_id"],
              "operation":chosen["operation"],"evidence":chosen["evidence"]}
    return {"resolved_preferences":resolved,"conflicts":conflicts,
            "clarification_required":bool(conflicts)}

def build_clarification(state):
    parts=[]
    for c in state.get("conflicts",[]):
        vals=list(dict.fromkeys(c.get("evidence",[])))
        if len(vals)>=2: parts.append(f'You mentioned "{vals[0]}" and "{vals[1]}". Which preference should I follow?')
        else: parts.append(f"You expressed conflicting preferences for {c['dimension']}. Which should I follow?")
    return " ".join(parts) if parts else "Which preference would you like me to follow?"

def generate_answer(model,query,state):
    if state["clarification_required"]: return build_clarification(state)
    prefs=json.dumps(state["resolved_preferences"],ensure_ascii=False)
    prompt=("Answer naturally and follow the resolved preferences only. Do not mention internal memory or JSON.\\n"
            f"Resolved preferences: {prefs}\\nUser query: {query}")
    return ollama_chat(model,[
      {"role":"system","content":"You are a helpful assistant. Apply relevant preferences faithfully."},
      {"role":"user","content":prompt}],num_predict=768)

def run_case(row,model,run_id,call_llm=True):
    started=time.perf_counter()
    lines=[x.strip() for x in str(row.get("conversation_history","")).splitlines() if x.strip()]
    events,prior,raws=[],set(),[]
    extraction_errors=[]
    for line_no,line in enumerate(lines,1):
        if call_llm:
            try:
                new,raw=extract_line_llm(line,line_no,prior,model); raws.append(raw)
            except Exception as exc:
                new=[]; extraction_errors.append(f"line {line_no}: {type(exc).__name__}: {exc}")
        else:
            new=[]
        for e in new: e["event_order"]=len(events); events.append(e)
    state=resolve(events)
    answer=""; answer_error=""; answer_start=time.perf_counter()
    if call_llm:
        try: answer=generate_answer(model,str(row.get("test_query","")),state)
        except Exception as exc: answer_error=f"{type(exc).__name__}: {exc}"
    answer_seconds=round(time.perf_counter()-answer_start,3)
    return {
      "run_id":run_id,"test_case_id":row.get("test_case_id",""),"model":model,
      "controller_version":"hybrid_preference_controller_v0.4.8",
      "line_extractions":json.dumps(raws,ensure_ascii=False),
      "preference_events":json.dumps(events,ensure_ascii=False),
      "resolved_state":json.dumps(state,ensure_ascii=False),
      "validation_errors":json.dumps(extraction_errors,ensure_ascii=False),
      "retry_count":0,"fallback_used":False,
      "clarification_required":state["clarification_required"],
      "final_answer":answer,"answer_error":answer_error,
      "extraction_seconds":None,"answer_seconds":answer_seconds,
      "runtime_seconds":round(time.perf_counter()-started,3)
    }

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--dataset",required=True); ap.add_argument("--case")
    ap.add_argument("--model",default="qwen2.5:3b"); ap.add_argument("--run-id",default="pilot_v048")
    ap.add_argument("--output",default="pilot_v048.csv"); ap.add_argument("--no-answer",action="store_true")
    args=ap.parse_args()
    with Path(args.dataset).open(encoding="utf-8-sig",newline="") as f: rows=list(csv.DictReader(f))
    ids=[f"{prefix}{i:02d}_A" for prefix in ("ST","UP","CF") for i in range(1,11)]
    byid={r.get("test_case_id"):r for r in rows}
    selected=[byid[x] for x in ids if x in byid]
    if args.case: selected=[r for r in selected if r.get("test_case_id")==args.case]
    if not selected: raise ValueError("No requested cases found in dataset.")
    out=[]
    for i,row in enumerate(selected,1):
        result=run_case(row,args.model,args.run_id,not args.no_answer); out.append(result)
        print(f"[{i}/{len(selected)}] {result['test_case_id']} events={len(json.loads(result['preference_events']))} "
              f"clarify={result['clarification_required']} errors={result['validation_errors']}",flush=True)
    dest=Path(args.output); dest.parent.mkdir(parents=True,exist_ok=True)
    with dest.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    print(f"Saved {len(out)} cases to {dest.resolve()}")

if __name__=="__main__": main()
