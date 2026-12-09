"""
Batch runner for the fixed 30-case v0.4.7 pilot:
ST01_A..ST10_A, UP01_A..UP10_A, CF01_A..CF10_A.
Does not alter the controller or gold labels.
"""
import argparse
import csv
import json
from pathlib import Path

from proposed_controller_v0_4_7 import run_case

CASE_IDS = (
    [f"ST{i:02d}_A" for i in range(1, 11)]
    + [f"UP{i:02d}_A" for i in range(1, 11)]
    + [f"CF{i:02d}_A" for i in range(1, 11)]
)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--model", default="qwen2.5:3b")
    parser.add_argument("--run-id", default="pilot_v047_30case")
    parser.add_argument("--output", default="pilot_v047_30case.csv")
    parser.add_argument("--no-answer", action="store_true",
                        help="Run extraction and resolution only; do not call Ollama")
    args = parser.parse_args()

    with Path(args.dataset).open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    by_id = {row.get("test_case_id"): row for row in rows}

    missing = [case_id for case_id in CASE_IDS if case_id not in by_id]
    if missing:
        raise ValueError(f"Dataset is missing required cases: {missing}")

    outputs = []
    for index, case_id in enumerate(CASE_IDS, 1):
        result = run_case(
            by_id[case_id], args.model, args.run_id,
            call_llm=not args.no_answer
        )
        outputs.append(result)
        state = json.loads(result["resolved_state"])
        events = json.loads(result["preference_events"])
        print(
            f"[{index:02d}/30] {case_id} | events={len(events)} "
            f"| conflict={state['clarification_required']} "
            f"| fallback={result['fallback_used']} "
            f"| runtime={result['runtime_seconds']}s",
            flush=True
        )

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(outputs[0].keys()))
        writer.writeheader()
        writer.writerows(outputs)

    print(f"Completed {len(outputs)} cases. Results: {output_path.resolve()}")

if __name__ == "__main__":
    main()
