"""Prepare a gold-isolated, paired 70-case RQ1 run manifest.

This script creates run instructions only. It does not call a model, inspect
 gold labels, or modify source data. The only source columns copied to the
manifest are test_case_id, evaluation_phase, conversation_history, test_query.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import random
from pathlib import Path

REQUIRED_COLUMNS = {
    "test_case_id", "evaluation_phase", "conversation_history", "test_query"
}
SPEC_VERSION = "RQ1_70_CASE_PAIRED_PROTOCOL_v0_1"


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def prepare(source: Path, output: Path, seed: int = 20261209) -> int:
    with source.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = set(reader.fieldnames or [])
        missing = REQUIRED_COLUMNS - columns
        if missing:
            raise ValueError(f"Missing required source columns: {sorted(missing)}")
        rows = list(reader)

    ids = [row["test_case_id"].strip() for row in rows]
    if len(rows) != 70:
        raise ValueError(f"Expected exactly 70 source cases; found {len(rows)}")
    if len(set(ids)) != len(ids) or any(not item for item in ids):
        raise ValueError("test_case_id values must be non-empty and unique")
    if any(not row["conversation_history"].strip() for row in rows):
        raise ValueError("Every case must have non-empty conversation_history")
    if any(not row["test_query"].strip() for row in rows):
        raise ValueError("Every case must have non-empty test_query")

    rng = random.Random(seed)
    output_rows = []
    for row in rows:
        history = row["conversation_history"].strip()
        query = row["test_query"].strip()
        input_hash = sha256_text(history + "\n---QUERY---\n" + query)
        arms = ["A", "B"]
        rng.shuffle(arms)
        for run_order, arm in enumerate(arms, start=1):
            output_rows.append({
                "protocol_version": SPEC_VERSION,
                "pair_id": row["test_case_id"],
                "case_id": row["test_case_id"],
                "evaluation_phase": row["evaluation_phase"],
                "run_order": run_order,
                "condition_code": arm,
                "conversation_history": history,
                "test_query": query,
                "input_sha256": input_hash,
            })

    output.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(output_rows[0].keys())
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(output_rows)
    return len(output_rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default="data/original/Preference_Memory_Refined_Pilot_Dataset.csv")
    parser.add_argument("--output", default="outputs/paired_experiment/RQ1_70_case_trial_manifest_v0_1.csv")
    parser.add_argument("--seed", type=int, default=20261209)
    args = parser.parse_args()
    count = prepare(Path(args.dataset), Path(args.output), args.seed)
    print(f"Prepared {count} trial rows ({count // 2} pairs).")
    print(f"Output: {args.output}")
    print("Gold/evaluation columns were not read or copied.")


if __name__ == "__main__":
    main()
