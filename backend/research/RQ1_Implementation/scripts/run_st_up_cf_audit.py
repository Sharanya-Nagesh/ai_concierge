"""Diagnostic extraction audit for frozen ST/UP/CF pilot cases.
Gold fields are read only after extraction and are never passed to the controller.
"""
from __future__ import annotations
import argparse, csv, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rq1_controller.event_extractor import PreferenceEventExtractor

FAMILIES = ("ST", "UP", "CF")

def run(dataset: Path, output: Path) -> dict:
    extractor = PreferenceEventExtractor()
    rows = []
    with dataset.open(encoding="utf-8-sig", newline="") as f:
        for case in csv.DictReader(f):
            case_id = case.get("test_case_id", "")
            if not case_id.startswith(FAMILIES):
                continue
            # Critical separation: only conversation_history is passed to extraction.
            extracted = extractor.extract(case.get("conversation_history", ""), source_turn=1)
            events = extracted.get("events", [])
            expected = case.get("expected_active_value", "")
            key = case.get("preference_key", "")
            family = case_id[:2]
            if family == "CF":
                status = "REVIEW_CONFLICT_HANDLING"
            else:
                exact = any(e.get("dimension") == key and str(e.get("value", "")).casefold() == str(expected).casefold() for e in events)
                status = "EXACT_KEY_VALUE_FOUND" if exact else "MISSING_OR_MISMATCHED_KEY_VALUE"
            rows.append({
                "test_case_id": case_id,
                "family": family,
                "expected_dimension_eval_only": key,
                "expected_value_eval_only": expected,
                "extracted_events_json": json.dumps(events, ensure_ascii=False),
                "abstentions_json": json.dumps(extracted.get("abstentions", []), ensure_ascii=False),
                "diagnostic_status": status,
                "event_count": len(events),
                "abstention_count": extracted.get("abstention_count", 0),
            })
    output.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0]) if rows else []
    with output.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)
    counts = {k: sum(r["diagnostic_status"] == k for r in rows) for k in sorted({r["diagnostic_status"] for r in rows})}
    return {"case_count": len(rows), "family_counts": {fam: sum(r["family"] == fam for r in rows) for fam in FAMILIES}, "diagnostic_counts": counts, "output": str(output)}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True, type=Path)
    ap.add_argument("--output", default=Path("outputs/regression/st_up_cf_extraction_audit.csv"), type=Path)
    args = ap.parse_args()
    print(json.dumps(run(args.dataset, args.output), indent=2))
