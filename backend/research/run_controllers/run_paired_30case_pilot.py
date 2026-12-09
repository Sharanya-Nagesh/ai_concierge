"""
Run the 30-case paired pilot locally using the existing one-case runners.
This reduces manual commands; it does NOT reduce model runtime.
Run from backend folder. Uses only local Ollama.
"""
import argparse, csv, subprocess, sys
from pathlib import Path

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", default="research/Preference_Memory_Refined_Pilot_Dataset.csv")
    p.add_argument("--baseline-script", default="research/experiment_runner_smoke_test_v2.py")
    p.add_argument("--proposed-script", default="research/proposed_controller_smoke_test_v4.py")
    p.add_argument("--output-dir", default="research/pilot_v1_outputs")
    p.add_argument("--run-id", default="pilot_v1_qwen25_3b_20261126")
    p.add_argument("--model", default="qwen2.5:3b")
    p.add_argument("--embedding-model", default="nomic-embed-text")
    p.add_argument("--top-k", type=int, default=3)
    args = p.parse_args()

    cases = [f"{prefix}{i:02d}_A" for prefix in ("ST", "UP", "CF") for i in range(1, 11)]
    outdir = Path(args.output_dir)
    outdir.mkdir(parents=True, exist_ok=True)
    combined = {"baseline": [], "proposed": []}

    for condition, script in (
        ("baseline", args.baseline_script),
        ("proposed", args.proposed_script),
    ):
        for idx, case in enumerate(cases, 1):
            out = outdir / f"{condition}_{case}.csv"
            cmd = [
                sys.executable, script, "--dataset", args.dataset,
                "--case", case, "--model", args.model,
                "--run-id", args.run_id, "--output", str(out)
            ]
            if condition == "baseline":
                cmd += ["--embedding-model", args.embedding_model, "--top-k", str(args.top_k)]
            print(f"[{condition} {idx}/30] {case}", flush=True)
            subprocess.run(cmd, check=True)
            with out.open("r", encoding="utf-8-sig", newline="") as f:
                combined[condition].extend(csv.DictReader(f))

    for condition, rows in combined.items():
        path = outdir / f"{condition}_30cases.csv"
        if rows:
            with path.open("w", encoding="utf-8-sig", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader(); w.writerows(rows)
        print(f"Saved {len(rows)} rows: {path}", flush=True)

    paired_path = outdir / "paired_60rows.csv"
    base = {r["test_case_id"]: r for r in combined["baseline"]}
    prop = {r["test_case_id"]: r for r in combined["proposed"]}
    fields = ["test_case_id", "baseline_response", "proposed_response",
              "baseline_retrieved_memories", "proposed_extracted_preference_state"]
    with paired_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader()
        for case in cases:
            b, q = base[case], prop[case]
            w.writerow({
                "test_case_id": case,
                "baseline_response": b.get("response", ""),
                "proposed_response": q.get("response", ""),
                "baseline_retrieved_memories": b.get("retrieved_memories", ""),
                "proposed_extracted_preference_state": q.get("extracted_preference_state", ""),
            })
    print(f"Saved paired comparison: {paired_path}", flush=True)

if __name__ == "__main__":
    main()
