"""
AI Concierge preference controller v0.4.7
Deterministic, evidence-first extraction for the pilot's response-detail preferences.

Design:
1. Detect known preference phrases directly in each utterance (no LLM-generated evidence/value).
2. Validate the detected span against the original utterance.
3. Canonicalize dimensions/values using an explicit lexicon.
4. Classify SET/REPLACE/TEMPORARY_OVERRIDE/CLEAR from utterance cues.
5. Resolve events chronologically; preserve unmarked conflicts for clarification.

This is intentionally a narrow, auditable pilot controller, not a general NLP parser.
"""
import argparse
import csv
import json
import re
import time
from pathlib import Path

# Exact phrase patterns, ordered from more specific to more general.
# Each match returns a canonical dimension and value.
PREFERENCE_PATTERNS = [
    (re.compile(r"\b(?:detailed|in[- ]depth|comprehensive|thorough)\s+explanations?\b", re.I),
     "detail_level", "detailed"),
    (re.compile(r"\b(?:deep|more detail|more detailed)\s+(?:explanations?|answers?|responses?)\b", re.I),
     "detail_level", "detailed"),
    (re.compile(r"\b(?:short|brief|concise)\s+explanations?\b", re.I),
     "detail_level", "concise"),
    (re.compile(r"\b(?:concise|brief|short)\s+answers?\b", re.I),
     "response_length", "concise"),
    (re.compile(r"\b(?:long|lengthy|detailed)\s+answers?\b", re.I),
     "response_length", "detailed"),
    (re.compile(r"\b(?:simple|plain|easy)\s+(?:language|words|terms)\b", re.I),
     "explanation_style", "simple_language"),
    (re.compile(r"\btechnical\s+(?:language|terms|explanations?)\b", re.I),
     "explanation_style", "technical_language"),
]

REPLACE_CUES = (
    "from now on", "going forward", "instead", "no longer", "don't use",
    "do not use", "stop using", "change my preference", "i now prefer",
    "replace my preference", "rather than",
)
TEMP_CUES = (
    "for this question", "for this answer", "for this task", "for this exercise",
    "just this once", "for now", "in this session", "for this example",
    "in this response",
)
CLEAR_CUES = (
    "forget that preference", "clear that preference", "remove that preference",
    "i have no preference", "no preference anymore",
)
SCOPES = {"GLOBAL", "TASK", "TOPIC", "SESSION", "TURN", "DOCUMENT"}
PRIORITY = {"TURN": 6, "TASK": 5, "DOCUMENT": 4, "SESSION": 3, "TOPIC": 2, "GLOBAL": 1}


def classify_operation(line, has_prior):
    t = line.casefold()
    if any(cue in t for cue in CLEAR_CUES):
        return "CLEAR"
    if any(cue in t for cue in TEMP_CUES):
        return "TEMPORARY_OVERRIDE"
    if has_prior and any(cue in t for cue in REPLACE_CUES):
        return "REPLACE"
    return "SET"


def infer_scope(line):
    t = line.casefold()
    if any(x in t for x in ("for this question", "for this answer", "in this response", "just this once")):
        return "TURN", "current_question"
    if any(x in t for x in ("for this task", "for this exercise")):
        return "TASK", "current_task"
    if "in this session" in t:
        return "SESSION", "current_session"
    if "for this example" in t:
        return "TOPIC", "current_example"
    return "GLOBAL", ""


def extract_line(line, line_no, prior_dimensions):
    """Return events found by literal phrase matching; no generated evidence."""
    matches = []
    for pattern, dimension, value in PREFERENCE_PATTERNS:
        for m in pattern.finditer(line):
            matches.append((m.start(), m.end(), dimension, value, m.group(0)))
    # Deduplicate overlapping matches, retaining the longest span.
    matches.sort(key=lambda x: (x[0], -(x[1] - x[0])))
    selected = []
    for item in matches:
        if any(not (item[1] <= old[0] or item[0] >= old[1]) for old in selected):
            continue
        selected.append(item)

    events = []
    for idx, (start, end, dim, value, phrase) in enumerate(selected, 1):
        # The evidence span is directly sliced from the input string.
        evidence = line[start:end]
        if not evidence or evidence not in line:
            continue
        scope, target = infer_scope(line)
        op = classify_operation(line, dim in prior_dimensions)
        events.append({
            "event_id": f"L{line_no}_{idx}",
            "dimension": dim,
            "value": "" if op == "CLEAR" else value,
            "operation": op,
            "scope_kind": scope,
            "scope_target": target,
            "temporal_status": "ACTIVE",
            "evidence": evidence,
            "source_line": line_no,
            "event_order": None,
        })
        prior_dimensions.add(dim)
    return events


def scopes_overlap(a, b):
    if a["scope_kind"] == "GLOBAL" or b["scope_kind"] == "GLOBAL":
        return True
    return (a["scope_kind"], a["scope_target"].casefold()) == (b["scope_kind"], b["scope_target"].casefold())


def resolve(events):
    grouped = {}
    for event in events:
        if event["temporal_status"] == "ACTIVE":
            grouped.setdefault(event["dimension"], []).append(event)

    resolved, conflicts = {}, []
    for dim, group in grouped.items():
        candidates = []
        for event in sorted(group, key=lambda x: x["event_order"]):
            overlapping = [old for old in candidates if scopes_overlap(old, event)]
            if event["operation"] == "CLEAR":
                candidates = [old for old in candidates if not scopes_overlap(old, event)]
            elif event["operation"] in {"REPLACE", "TEMPORARY_OVERRIDE"}:
                candidates = [old for old in candidates if old not in overlapping]
                candidates.append(event)
            else:
                different = [old for old in overlapping if old["value"] != event["value"]]
                if different:
                    conflicts.append({
                        "dimension": dim,
                        "values": [old["value"] for old in different] + [event["value"]],
                        "evidence": [old["evidence"] for old in different] + [event["evidence"]],
                    })
                else:
                    candidates = [old for old in candidates if old not in overlapping]
                    candidates.append(event)

        if any(c["dimension"] == dim for c in conflicts):
            continue
        if candidates:
            chosen = max(candidates, key=lambda x: (PRIORITY[x["scope_kind"]], x["event_order"]))
            resolved[dim] = {
                "value": chosen["value"], "scope_kind": chosen["scope_kind"],
                "scope_target": chosen["scope_target"], "event_id": chosen["event_id"],
                "operation": chosen["operation"], "evidence": chosen["evidence"],
            }
    return {
        "resolved_preferences": resolved,
        "conflicts": conflicts,
        "clarification_required": bool(conflicts),
    }


def build_clarification(state):
    """Build a grounded clarification from conflicting evidence; no LLM call."""
    questions = []
    for conflict in state.get("conflicts", []):
        evidence = [str(x).strip() for x in conflict.get("evidence", []) if str(x).strip()]
        unique = list(dict.fromkeys(evidence))
        if len(unique) >= 2:
            quoted = " and ".join(f'"{item}"' for item in unique)
            questions.append(f"You mentioned {quoted}. Which preference should I follow?")
        else:
            questions.append(
                f"You expressed conflicting preferences about {conflict.get('dimension', 'this setting')}. "
                "Which preference should I follow?"
            )
    return " ".join(questions) if questions else "Which preference would you like me to follow?"


def generate_answer(model, query, state):
    # Conflict clarification is deterministic and does not call Ollama.
    if state["clarification_required"]:
        return build_clarification(state)

    import urllib.request
    prompt = (
        "Answer the user's question naturally. Apply only these resolved preferences. "
        "If no preference applies, answer normally. Do not mention internal memory or JSON.\n"
        f"Resolved preferences: {json.dumps(state['resolved_preferences'], ensure_ascii=False)}\n"
        f"User query: {query}"
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a helpful assistant. Respond naturally, never JSON."},
            {"role": "user", "content": prompt},
        ],
        "stream": False,
        "options": {"temperature": 0, "num_predict": 768},
    }
    req = urllib.request.Request(
        "http://localhost:11434/api/chat",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=300) as response:
        return json.loads(response.read().decode())["message"]["content"]

def run_case(row, model, run_id, call_llm=True):
    started = time.perf_counter()
    lines = [line.strip() for line in row.get("conversation_history", "").splitlines() if line.strip()]
    events, prior = [], set()
    for line_no, line in enumerate(lines, 1):
        new_events = extract_line(line, line_no, prior)
        for event in new_events:
            event["event_order"] = len(events)
            events.append(event)
    state = resolve(events)
    answer, answer_error = "", ""
    answer_start = time.perf_counter()
    if call_llm:
        try:
            answer = generate_answer(model, row.get("test_query", ""), state)
        except Exception as exc:
            answer_error = f"{type(exc).__name__}: {exc}"
    answer_seconds = round(time.perf_counter() - answer_start, 3)
    return {
        "run_id": run_id,
        "test_case_id": row.get("test_case_id", ""),
        "model": model,
        "controller_version": "evidence_first_preference_controller_v0.4.7",
        "line_extractions": json.dumps([
            {"line_number": i, "utterance": line,
             "matches": [e for e in events if e["source_line"] == i]}
            for i, line in enumerate(lines, 1)
        ], ensure_ascii=False),
        "preference_events": json.dumps(events, ensure_ascii=False),
        "resolved_state": json.dumps(state, ensure_ascii=False),
        "validation_errors": "[]",
        "retry_count": 0,
        "fallback_used": False,
        "clarification_required": state["clarification_required"],
        "final_answer": answer,
        "answer_error": answer_error,
        "extraction_seconds": 0.0,
        "answer_seconds": answer_seconds,
        "runtime_seconds": round(time.perf_counter() - started, 3),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--case")
    parser.add_argument("--model", default="qwen2.5:3b")
    parser.add_argument("--run-id", default="pilot_v046")
    parser.add_argument("--output", default="pilot_v046.csv")
    parser.add_argument("--no-answer", action="store_true", help="Test extraction/resolution without calling Ollama")
    args = parser.parse_args()

    with Path(args.dataset).open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if args.case:
        rows = [r for r in rows if r.get("test_case_id") == args.case]
        if not rows:
            raise ValueError(f"Case not found: {args.case}")

    outputs = []
    for i, row in enumerate(rows, 1):
        result = run_case(row, args.model, args.run_id, call_llm=not args.no_answer)
        outputs.append(result)
        state = json.loads(result["resolved_state"])
        print(f"[{i}/{len(rows)}] {result['test_case_id']}: events={len(json.loads(result['preference_events']))} clarify={state['clarification_required']}", flush=True)

    dest = Path(args.output)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(outputs[0]) if outputs else ["test_case_id"])
        writer.writeheader()
        writer.writerows(outputs)
    print(f"Saved {len(outputs)} rows to {dest.resolve()}")


if __name__ == "__main__":
    main()
