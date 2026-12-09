"""
AI Concierge preference controller v0.5.0
Deterministic, evidence-first preference extraction and resolution.

Design choice:
- No LLM is used to discover preferences. This removes the observed empty-span
  and context-contamination failures from v0.4.9.
- A frozen, explicit phrase grammar extracts candidate events from each utterance.
- Every event retains exact evidence offsets and source utterance.
- Dimension/value classification is deterministic and ambiguity is surfaced.
- Chronological resolution distinguishes explicit replacement from unresolved conflict.
- Ollama is used only for the final substantive answer (optional).

This is a conservative English pilot controller, not a general multilingual parser.
It intentionally abstains when a phrase cannot be classified safely.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import time
import urllib.request
from pathlib import Path
from typing import Any

VERSION = "deterministic_preference_controller_v0.5.0"
PRIORITY = {"TURN": 6, "TASK": 5, "DOCUMENT": 4, "SESSION": 3, "TOPIC": 2, "GLOBAL": 1}

# Each rule is (dimension, canonical_value, regex). Patterns target the preference
# expression itself, not the surrounding sentence. Order is significant only
# within a dimension; cross-dimension ambiguity is explicitly rejected.
RULES = [
    ("detail_level", "detailed", r"\b(?:detailed|in[- ]depth|comprehensive|thorough)\s+explanations?\b"),
    ("detail_level", "concise", r"\b(?:short|brief)\s+explanations?\b"),
    ("detail_level", "detailed", r"\b(?:give|provide|show)\s+(?:me\s+)?(?:a\s+)?detailed\s+explanation\b"),
    ("detail_level", "concise", r"\b(?:give|provide|show)\s+(?:me\s+)?(?:a\s+)?(?:short|brief)\s+explanation\b"),

    ("response_length", "concise", r"\b(?:concise|short|brief)\s+answers?\b"),
    ("response_length", "detailed", r"\bdetailed\s+answers?\b"),
    
    ("response_length", "full_explanation", r"\b(?:explain|cover)\s+(?:it\s+)?fully\b"),
    ("response_length", "full_explanation", r"\bno\s+(?:strict\s+)?word\s+limit\b"),
    ("response_length", "concise", r"\bunder\s+(\d+)\s+words\b"),
    ("response_length", "concise", r"\bkeep\s+(?:the\s+)?answers?\s+short\b"),
    ("response_length", "full_explanation", r"\binclude\s+all\s+relevant\s+details\b"),

    ("include_example", "yes", r"\binclude\s+(?:a\s+|an\s+)?(?:simple\s+)?examples?\b"),
    ("include_example", "no", r"\b(?:without|omit|exclude)\s+examples?\b|\bdo\s+not\s+include\s+(?:an?\s+)?examples?\b"),

    ("programming_language", "Python", r"\bpython\s+(?:code|examples?)\b|\buse\s+python\b"),
    ("programming_language", "Java", r"\bjava\s+(?:code|examples?)\b|\buse\s+java\b"),
    ("programming_language", "JavaScript", r"\bjavascript\s+(?:code|examples?)\b|\buse\s+javascript\b"),
    ("programming_language", "JavaScript", r"\bjs\s+(?:code|examples?)\b"),

    ("step_format", "bullet_points", r"\bbullet\s+points?\s+when\s+listing\s+steps\b|\bbullet\s+points?\s+for\s+steps\b"),
    ("step_format", "numbered_steps", r"\bnumbered\s+(?:steps|list)\b"),

    ("language_complexity", "plain_language", r"\b(?:simple|plain)\s+language\b|\bavoid\s+unnecessary\s+jargon\b"),
    ("language_complexity", "technical_language", r"\bhighly\s+technical\s+language\b"),

    ("comparison_format", "table", r"\bwhen\s+comparing\s+(?:options|items|things),?\s+use\s+(?:a\s+)?table\b|\buse\s+(?:a\s+)?table\s+for\s+comparisons?\b|\btables?\s+for\s+comparisons?\b"),
    ("comparison_format", "no_table", r"\bavoid\s+tables?\b|\bdo\s+not\s+use\s+tables?\b"),
    ("comparison_format", "bullet_list", r"\bbullet\s+lists?\s+for\s+comparisons?\b"),

    ("code_explanation_order", "explanation_before_code", r"\bexplanations?\s+before\s+code\b"),
    ("code_explanation_order", "code_before_explanation", r"\bcode\s+before\s+explanations?\b"),

    ("unit_preference", "metric", r"\bmetric\s+units?\b"),
    ("unit_preference", "imperial", r"\bimperial\s+units?\b"),

    ("explanation_order", "intuition_first", r"\bintuition\s+first\b"),
    ("explanation_order", "overview_first", r"\boverview\s+first\b"),

    ("format", "short_paragraphs", r"\bshort\s+paragraphs?\b"),
    ("format", "bullet_points", r"\bbullet\s+points?\s+in\s+answers?\b"),
    ("format", "bullet_points", r"\bbullet\s+points?\s+in\s+answers?\b"),

    ("addressing_style", "do_not_use_name", r"\b(?:do\s+not|don't)\s+use\s+my\s+name\b"),
    ("addressing_style", "use_name", r"\bcall\s+me\s+by\s+my\s+first\s+name\b"),

    ("solution_style", "hints_first", r"\b(?:give|show)\s+hints\s+first\b|\bhints\s+before\s+(?:the\s+)?solutions?\b|\bgive\s+hints\s+before\s+revealing\s+solutions?\b"),
    ("solution_style", "complete_solution", r"\b(?:show|give|provide)\s+(?:me\s+)?the\s+complete\s+solution\b|\bcomplete\s+solution\s+directly\b|\bcomplete\s+answers?(?:\s+directly)?\b"),

    ("explanation_style", "simple_analogies", r"\bsimple\s+analogies\b"),
    ("explanation_style", "precise_technical", r"\bprecise\s+technical\s+explanations?\b"),

    ("knowledge_level", "beginner", r"\b(?:assume\s+i\s+am\s+a\s+)?beginner\b"),
    ("knowledge_level", "intermediate", r"\b(?:assume\s+i\s+know|i\s+know)\s+the\s+fundamentals\b"),

    ("example_domain", "healthcare", r"\bhealthcare\s+examples?\b|\bexamples?\s+from\s+healthcare\b|\buse\s+healthcare\b"),
    ("example_domain", "finance", r"\bfinance\s+examples?\b|\bexamples?\s+from\s+finance\b|\buse\s+finance\b"),
    ("example_domain", "business", r"\bbusiness\s+examples?\b|\bexamples?\s+from\s+business\b|\buse\s+business\b"),
    ("example_domain", "education", r"\beducation\s+examples?\b|\bexamples?\s+from\s+education\b|\buse\s+examples?\s+from\s+education\b"),

    ("tone", "informal", r"\binformally\b|\binformal\s+(?:tone|language)\b"),
    ("tone", "formal", r"\bformal\s+language\b|\bformally\b"),

    ("response_language", "English", r"\benglish\b"),
    ("response_language", "Kannada", r"\bkannada\b"),

    ("technical_detail", "detailed", r"\bdetailed\s+technical\s+explanations?\b"),
    ("technical_detail", "concise", r"\bconcise\s+technical\s+explanations?\b"),
]

CLEAR_PATTERNS = [
    r"\bforget\s+(?:that\s+)?preference\b",
    r"\bclear\s+(?:that\s+)?preference\b",
    r"\bremove\s+(?:that\s+)?preference\b",
    r"\bno\s+preference\s+anymore\b",
]
REPLACE_CUES = (
    "from now on", "going forward", "instead", "no longer", "stop using",
    "actually", "rather", "for future", "change my preference", "now", "avoid analogies",
)
TEMP_CUES = (
    "for this question", "for this answer", "for this task", "for this exercise",
    "just this once", "for now", "in this session", "for this example",
    "in this answer only", "next question",
)
SCOPE_CUES = [
    ("TURN", "current_question", ("for this question", "for this answer", "in this response", "just this once", "in this answer only", "next question")),
    ("TASK", "current_task", ("for this task", "for this exercise")),
    ("SESSION", "current_session", ("in this session",)),
    ("TOPIC", "current_example", ("for this example",)),
]

def split_history(history: str) -> list[str]:
    """Split on newlines; remove speaker prefixes without altering evidence text."""
    out = []
    for raw in str(history or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        line = re.sub(r"^(?:user|assistant)\s*:\s*", "", line, flags=re.I).strip()
        if line:
            out.append(line)
    return out

def _negated(text: str, start: int) -> bool:
    """Reject preference mentions governed by local negation/quotation cues."""
    prefix = text[max(0, start - 32):start].casefold()
    return bool(re.search(r"\b(?:don't|do not|never|not|without|stop(?:\s+using)?|no longer)\s+(?:always\s+)?$", prefix))

def extract_candidates(line: str) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Extract all matched phrases with exact offsets; overlapping matches are resolved."""
    text = line.casefold()
    found = []
    for dim, value, pattern in RULES:
        for m in re.finditer(pattern, text, flags=re.I):
            if _negated(text, m.start()):
                continue
            found.append({
                "dimension": dim, "value": value,
                "start": m.start(), "end": m.end(),
                "evidence": line[m.start():m.end()],
                "pattern": pattern,
            })
    # Keep longest match at each overlapping region; duplicate same-span same-value
    # matches collapse. Different dimensions on the same phrase remain ambiguous.
    found.sort(key=lambda x: (x["start"], -(x["end"] - x["start"]), x["dimension"]))
    selected = []
    for item in found:
        overlaps = [x for x in selected if item["start"] < x["end"] and x["start"] < item["end"]]
        if not overlaps:
            selected.append(item)
        elif any(x["dimension"] == item["dimension"] and x["value"] == item["value"] for x in overlaps):
            continue
        else:
            # Preserve ambiguity rather than silently picking a dimension.
            selected.append(item)
    diagnostics = []
    # If same evidence span maps to multiple dimensions, reject all competing mappings.
    by_span: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for item in selected:
        by_span.setdefault((item["start"], item["end"]), []).append(item)
    accepted = []
    for key, group in by_span.items():
        dims = {x["dimension"] for x in group}
        if len(dims) > 1:
            diagnostics.append({"evidence": line[key[0]:key[1]], "reason": "ambiguous_dimension", "dimensions": ",".join(sorted(dims))})
        else:
            # if multiple values for same dimension at same span, reject
            vals = {x["value"] for x in group}
            if len(vals) > 1:
                diagnostics.append({"evidence": line[key[0]:key[1]], "reason": "ambiguous_value"})
            else:
                accepted.append(group[0])
    accepted.sort(key=lambda x: (x["start"], x["end"]))
    # Collapse duplicate same-dimension/same-value hits within one utterance.
    deduped, seen = [], set()
    for item in accepted:
        key = (item["dimension"], item["value"])
        if key not in seen:
            seen.add(key)
            deduped.append(item)
    return deduped, diagnostics

def infer_scope(line: str) -> tuple[str, str]:
    t = line.casefold()
    for kind, target, cues in SCOPE_CUES:
        if any(cue in t for cue in cues):
            return kind, target
    return "GLOBAL", ""

def infer_operation(line: str, has_prior: bool) -> str:
    t = line.casefold()
    if any(re.search(p, t) for p in CLEAR_PATTERNS):
        return "CLEAR"
    if any(cue in t for cue in TEMP_CUES):
        return "TEMPORARY_OVERRIDE"
    if has_prior and any(cue in t for cue in REPLACE_CUES):
        return "REPLACE"
    return "SET"

def scopes_overlap(a: dict, b: dict) -> bool:
    if a["scope_kind"] == "GLOBAL" or b["scope_kind"] == "GLOBAL":
        return True
    return (a["scope_kind"], a["scope_target"].casefold()) == (b["scope_kind"], b["scope_target"].casefold())

def resolve(events: list[dict]) -> dict:
    grouped: dict[str, list[dict]] = {}
    for e in events:
        if e["temporal_status"] == "ACTIVE":
            grouped.setdefault(e["dimension"], []).append(e)
    resolved, conflicts = {}, []
    for dim, group in grouped.items():
        candidates = []
        for e in sorted(group, key=lambda x: x["event_order"]):
            overlapping = [old for old in candidates if scopes_overlap(old, e)]
            if e["operation"] == "CLEAR":
                candidates = [old for old in candidates if not scopes_overlap(old, e)]
            elif e["operation"] in {"REPLACE", "TEMPORARY_OVERRIDE"}:
                candidates = [old for old in candidates if old not in overlapping]
                candidates.append(e)
            else:
                different = [old for old in overlapping if old["value"] != e["value"]]
                if different:
                    conflicts.append({
                        "dimension": dim,
                        "values": [x["value"] for x in different] + [e["value"]],
                        "evidence": [x["evidence"] for x in different] + [e["evidence"]],
                    })
                else:
                    candidates = [old for old in candidates if old not in overlapping]
                    candidates.append(e)
        if not any(c["dimension"] == dim for c in conflicts) and candidates:
            chosen = max(candidates, key=lambda x: (PRIORITY[x["scope_kind"]], x["event_order"]))
            resolved[dim] = {
                "value": chosen["value"], "scope_kind": chosen["scope_kind"],
                "scope_target": chosen["scope_target"], "event_id": chosen["event_id"],
                "operation": chosen["operation"], "evidence": chosen["evidence"],
            }
    return {"resolved_preferences": resolved, "conflicts": conflicts, "clarification_required": bool(conflicts)}

def build_clarification(state: dict) -> str:
    questions = []
    for c in state["conflicts"]:
        evidence = list(dict.fromkeys(c["evidence"]))
        if len(evidence) >= 2:
            questions.append(f'You mentioned "{evidence[0]}" and "{evidence[1]}". Which preference should I follow?')
        else:
            questions.append(f"Which preference should I follow for {c['dimension']}?")
    return " ".join(questions) or "Which preference would you like me to follow?"

def ollama_answer(model: str, query: str, preferences: dict, num_predict: int = 768) -> str:
    payload = {
        "model": model, "stream": False,
        "messages": [
            {"role": "system", "content": (
                "Answer the user's question accurately. Follow the preference state. "
                "Treat the preference state as response guidance, not as user-provided facts. "
                "If a length preference is concise, answer in 1-3 sentences. "
                "If detail_level is detailed, provide a thorough explanation."
            )},
            {"role": "user", "content": f"Preference state (JSON): {json.dumps(preferences, ensure_ascii=False)}\n\nUser query: {query}"},
        ],
        "options": {"temperature": 0, "num_predict": num_predict},
    }
    req = urllib.request.Request(
        "http://localhost:11434/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["message"]["content"]

def run_case(row: dict, model: str, run_id: str, generate_answer: bool = True) -> dict:
    started = time.perf_counter()
    events, diagnostics = [], []
    prior_dims = set()
    for line_no, line in enumerate(split_history(row.get("conversation_history", "")), 1):
        candidates, line_diags = extract_candidates(line)
        diagnostics.extend({"source_line": line_no, **d} for d in line_diags)
        for idx, c in enumerate(candidates, 1):
            operation = infer_operation(line, c["dimension"] in prior_dims)
            scope_kind, scope_target = infer_scope(line)
            event = {
                "event_id": f"L{line_no}_{idx}",
                "dimension": c["dimension"], "value": "" if operation == "CLEAR" else c["value"],
                "operation": operation, "scope_kind": scope_kind, "scope_target": scope_target,
                "temporal_status": "ACTIVE", "evidence": c["evidence"],
                "source_line": line_no, "start_offset": c["start"], "end_offset": c["end"],
                "event_order": len(events),
            }
            events.append(event)
            prior_dims.add(c["dimension"])
    extraction_seconds = round(time.perf_counter() - started, 4)
    state = resolve(events)
    answer, answer_error = "", ""
    answer_started = time.perf_counter()
    if state["clarification_required"]:
        answer = build_clarification(state)
    elif generate_answer:
        try:
            answer = ollama_answer(model, str(row.get("test_query", "")), state["resolved_preferences"])
        except Exception as exc:
            answer_error = f"{type(exc).__name__}: {exc}"
    answer_seconds = round(time.perf_counter() - answer_started, 4)
    return {
        "run_id": run_id, "test_case_id": row.get("test_case_id", ""), "model": model,
        "controller_version": VERSION,
        "preference_events": json.dumps(events, ensure_ascii=False),
        "resolved_state": json.dumps(state, ensure_ascii=False),
        "extraction_diagnostics": json.dumps(diagnostics, ensure_ascii=False),
        "validation_errors": "[]", "retry_count": 0, "fallback_used": False,
        "clarification_required": state["clarification_required"],
        "final_answer": answer, "answer_error": answer_error,
        "extraction_seconds": extraction_seconds, "answer_seconds": answer_seconds,
        "runtime_seconds": round(time.perf_counter() - started, 4),
    }

def load_rows(path: str) -> list[dict]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def main() -> None:
    ap = argparse.ArgumentParser(description="AI Concierge preference controller v0.5.0")
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--case", help="Optional exact test_case_id, e.g. UP01_A")
    ap.add_argument("--model", default="qwen2.5:3b")
    ap.add_argument("--run-id", default="pilot_v050")
    ap.add_argument("--output", default="pilot_v050.csv")
    ap.add_argument("--no-answer", action="store_true", help="Run extraction/resolution only; do not call Ollama")
    args = ap.parse_args()
    rows = load_rows(args.dataset)
    ids = [f"{p}{i:02d}_A" for p in ("ST", "UP", "CF") for i in range(1, 11)]
    by_id = {r.get("test_case_id"): r for r in rows}
    selected = [by_id[x] for x in ids if x in by_id]
    if args.case:
        selected = [r for r in selected if r.get("test_case_id") == args.case]
    if not selected:
        raise SystemExit("No requested cases found in dataset.")
    output = []
    for i, row in enumerate(selected, 1):
        result = run_case(row, args.model, args.run_id, not args.no_answer)
        output.append(result)
        ev = json.loads(result["preference_events"])
        state = json.loads(result["resolved_state"])
        print(f"[{i}/{len(selected)}] {result['test_case_id']}: events={len(ev)}, conflicts={len(state['conflicts'])}, diagnostics={len(json.loads(result['extraction_diagnostics']))}", flush=True)
    dest = Path(args.output)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)
    print(f"Saved {len(output)} case(s) to {dest.resolve()}")

if __name__ == "__main__":
    main()
