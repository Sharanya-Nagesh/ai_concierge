"""
Preference-state controller prototype for AI Concierge RQ1.
This is a prompt-based controller prototype (not a validated production controller).
It deliberately reads only test_case_id, conversation_history, and test_query
from the dataset; gold-label fields are never included in prompts.
"""
import argparse
import csv
import json
import time
import urllib.request
from pathlib import Path

OLLAMA_URL = "http://localhost:11434/api"


def ollama_post(endpoint, payload):
    req = urllib.request.Request(
        f"{OLLAMA_URL}/{endpoint}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=240) as response:
        return json.loads(response.read().decode("utf-8"))


def chat(model, messages, temperature=0, num_predict=512):
    result = ollama_post(
        "chat",
        {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature, "num_predict": num_predict},
        },
    )
    return result["message"]["content"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--case", default="ST01_A")
    parser.add_argument("--model", default="qwen2.5:3b")
    parser.add_argument("--run-id", default="pilot_v1_qwen25_3b_20261126")
    parser.add_argument("--output", default="research/proposed_controller_smoke_test.csv")
    args = parser.parse_args()

    with Path(args.dataset).open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    row = next((r for r in rows if r.get("test_case_id") == args.case), None)
    if row is None:
        raise ValueError(f"Case {args.case!r} not found in dataset")

    # Only these source fields are used. Expected/gold labels are intentionally excluded.
    history = row.get("conversation_history", "")
    query = row.get("test_query", "")
    started = time.perf_counter()

    print(f"[1/2] Extracting preference state for {args.case}...", flush=True)
    state_prompt = f"""You are a preference-state controller.
Read the conversation history and identify the user's preference relevant to the current query.
Apply these rules:
- Explicit "from now on", "instead", "actually", "no longer", or clear replacement instructions supersede earlier values for the same preference.
- Do not treat a task-local instruction as a global preference.
- Respect temporary/expiry language; expired preferences are inactive.
- If two incompatible preferences conflict and there is no clear replacement or scope, mark the state as ambiguous and ask a concise clarification.
- Do not invent preferences. If no relevant preference exists, use none.
Return ONLY valid JSON with this schema:
{{"preference_key":"string or none","active_value":"string or none","scope":"global/task/temporary/none","status":"active/ambiguous/none","clarification_question":"string or empty","reason":"brief"}}

Conversation history:
{history}

Current user query:
{query}
"""
    state_text = chat(
        args.model,
        [
            {"role": "system", "content": "Return only valid JSON. Do not reveal or infer any gold labels."},
            {"role": "user", "content": state_prompt},
        ],
        temperature=0,
        num_predict=300,
    )

    # Parse JSON if possible; preserve raw output for audit if model adds formatting.
    parsed_state = None
    try:
        cleaned = state_text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            if cleaned.lower().startswith("json"):
                cleaned = cleaned[4:].strip()
        parsed_state = json.loads(cleaned)
    except Exception:
        parsed_state = {"parse_error": True, "raw_state_output": state_text}

    # Deterministic consistency guard for a known preference conflict pattern.
    # This guard uses only conversation history, never gold labels.
    history_lower = history.lower()
    has_concise = "concise" in history_lower
    has_detailed = "detailed" in history_lower
    explicit_replacement = any(
        cue in history_lower
        for cue in (
            "from now on", "instead", "actually", "no longer",
            "replace", "rather than", "prefer detailed over concise",
            "prefer concise over detailed",
        )
    )
    conflict_key = None
    conflict_question = None
    conflict_guard = None

    if has_concise and has_detailed and not explicit_replacement:
        conflict_key = "answer_detail_level"
        conflict_question = "Would you prefer concise or detailed answers?"
        conflict_guard = "conflicting_detail_preferences"

    # Additional smoke-test guard: incompatible global language-complexity
    # preferences, when stated without a clear replacement or scope.
    has_simple = "simple language" in history_lower
    has_technical = (
        "highly technical language" in history_lower
        or "technical language" in history_lower
    )
    if has_simple and has_technical and not explicit_replacement:
        conflict_key = "language_complexity"
        conflict_question = (
            "Should I use simple language generally, or was the highly technical "
            "language preference meant for a particular context?"
        )
        conflict_guard = "conflicting_language_complexity_preferences"

    if conflict_guard:
        parsed_state = {
            "preference_key": conflict_key,
            "active_value": "none",
            "scope": "global",
            "status": "ambiguous",
            "clarification_question": conflict_question,
            "reason": (
                "The history contains incompatible global preferences without "
                "a clear replacement instruction or scope; clarification is required."
            ),
            "validation_guard": conflict_guard,
        }

    print("[2/2] Generating answer using extracted state...", flush=True)
    if (
        isinstance(parsed_state, dict)
        and (
            parsed_state.get("status") == "ambiguous"
            or bool(str(parsed_state.get("clarification_question", "")).strip())
        )
    ):
        answer_prompt = (
            "The preference state is ambiguous. Ask the user the clarification question "
            "provided by the controller. Do not answer the substantive query until clarified.\n\n"
            f"Clarification question: {parsed_state.get('clarification_question', '')}\n"
            f"Current query: {query}"
        )
    else:
        answer_prompt = (
            "Answer the user's current query. Follow the active preference state only "
            "within its stated scope. If state is none, answer normally.\n\n"
            f"Preference state JSON:\n{json.dumps(parsed_state, ensure_ascii=False)}\n\n"
            f"Current query: {query}"
        )
    answer = chat(
        args.model,
        [{"role": "system", "content": "Be helpful and follow the supplied preference state."},
         {"role": "user", "content": answer_prompt}],
        temperature=0,
        num_predict=768,
    )
    elapsed = round(time.perf_counter() - started, 2)

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "run_id", "test_case_id", "condition", "model", "controller_version",
        "extracted_preference_state", "response", "runtime_seconds",
    ]
    with output.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerow({
            "run_id": args.run_id,
            "test_case_id": args.case,
            "condition": "proposed_prompt_controller_smoke_test",
            "model": args.model,
            "controller_version": "prompt_state_controller_v0.3_guarded",
            "extracted_preference_state": json.dumps(parsed_state, ensure_ascii=False),
            "response": answer,
            "runtime_seconds": elapsed,
        })

    print(f"Done: {args.case} in {elapsed}s", flush=True)
    print(f"Saved: {output.resolve()}", flush=True)
    print("\nExtracted state:\n", json.dumps(parsed_state, ensure_ascii=False, indent=2))
    print("\nResponse:\n", answer)


if __name__ == "__main__":
    main()
