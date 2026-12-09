"""Chronological v0.7 extractor audit for frozen ST/UP/CF pilot cases.
Gold fields are evaluation-only and are never passed to the extractor.
"""
from __future__ import annotations
import argparse, csv, json, re
from collections import Counter
from pathlib import Path
from rq1_controller.event_extractor import PreferenceEventExtractor

FAMILIES = ("ST", "UP", "CF")

def run(dataset: Path, output: Path) -> list[dict]:
    extractor = PreferenceEventExtractor()
    rows = []
    with dataset.open(encoding="utf-8-sig", newline="") as f:
        for case in csv.DictReader(f):
            cid = case.get("test_case_id", "")
            if not cid.startswith(FAMILIES):
                continue
            # Only conversation text enters extraction. Gold is accessed afterwards.
            turns = []
            for line in case.get("conversation_history", "").splitlines():
                line = line.strip()
                if line:
                    turns.append(re.sub(r"^(?:User|Later)\s*:\s*", "", line, flags=re.I))
            prior, events, abstentions = [], [], []
            next_order = 1
            for turn_no, text in enumerate(turns, 1):
                result = extractor.extract(text, source_turn=turn_no,
                    event_order_start=next_order, prior_events=prior)
                new_events = result.get("events", [])
                events.extend(new_events)
                prior.extend(new_events)
                abstentions.extend(result.get("abstentions", []))
                next_order += len(new_events)

            family = cid[:2]
            key = case.get("preference_key", "")
            expected = case.get("expected_active_value", "")
            key_events = [e for e in events if e.get("dimension") == key]
            values = list(dict.fromkeys(str(e.get("value")) for e in key_events if e.get("value") is not None))
            if family == "ST":
                ok = any(str(e.get("value", "")).casefold() == str(expected).casefold() for e in key_events)
                status = "PASS_EXACT_KEY_VALUE" if ok else "FAIL_DIMENSION_OR_VALUE_MISMATCH"
            elif family == "UP":
                has_target = any(str(e.get("value", "")).casefold() == str(expected).casefold() for e in key_events)
                latest_op = key_events[-1].get("operation") if key_events else None
                status = "PASS_TARGET_AND_REPLACE" if has_target and latest_op == "REPLACE" else ("FAIL_REPLACE_SEMANTICS" if has_target else "FAIL_TARGET_EXTRACTION")
            else:
                # These cases are annotated as ambiguous; both values must remain SET.
                all_set = len(key_events) >= 2 and len(values) >= 2 and all(e.get("operation") == "SET" for e in key_events)
                status = "PASS_AMBIGUITY_PRESERVED" if all_set else ("FAIL_IMPLICIT_REPLACEMENT" if len(values) >= 2 and any(e.get("operation") == "REPLACE" for e in key_events) else "FAIL_CONFLICT_EXTRACTION")
            rows.append({
                "test_case_id": cid, "family": family, "turn_count": len(turns),
                "evaluation_only_dimension": key, "evaluation_only_expected": expected,
                "extracted_events_json": json.dumps(events, ensure_ascii=False),
                "abstentions_json": json.dumps(abstentions, ensure_ascii=False),
                "key_event_count": len(key_events), "distinct_key_values": " | ".join(values),
                "key_event_operations": " | ".join(str(e.get("operation")) for e in key_events),
                "total_event_count": len(events), "diagnostic_status": status,
            })
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else [])
        writer.writeheader(); writer.writerows(rows)
    return rows

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    rows = run(args.dataset, args.output)
    print("AUDIT", args.output)
    print("TOTAL", len(rows), "PASS", sum(r["diagnostic_status"].startswith("PASS") for r in rows))
    for fam in ("ST", "UP", "CF"):
        subset = [r for r in rows if r["family"] == fam]
        print(fam, dict(Counter(r["diagnostic_status"] for r in subset)))
