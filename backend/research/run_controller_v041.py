"""Run controller v0.4.1 on 30 pilot cases or all 70 cases."""
import argparse, csv, subprocess, sys
from pathlib import Path

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", required=True)
    p.add_argument("--script", default="proposed_controller_v0_4_1.py")
    p.add_argument("--model", default="qwen2.5:3b")
    p.add_argument("--run-id", default="pilot_v041_70")
    p.add_argument("--output-dir", default="pilot_v041_outputs")
    p.add_argument("--scope", choices=["30", "70", "all"], default="70")
    p.add_argument("--max-retries", type=int, default=1)
    args = p.parse_args()

    with Path(args.dataset).open(encoding="utf-8-sig", newline="") as f:
        data = list(csv.DictReader(f))
    if args.scope == "30":
        wanted = {f"{prefix}{i:02d}_A" for prefix in ("ST", "UP", "CF") for i in range(1, 11)}
        data = [r for r in data if r["test_case_id"] in wanted]

    outdir = Path(args.output_dir)
    outdir.mkdir(parents=True, exist_ok=True)
    outputs = []
    for i, row in enumerate(data, 1):
        case = row["test_case_id"]
        out = outdir / f"proposed_v041_{case}.csv"
        cmd = [sys.executable, args.script, "--dataset", args.dataset, "--case", case,
               "--model", args.model, "--run-id", args.run_id,
               "--max-retries", str(args.max_retries), "--output", str(out)]
        print(f"Running {i}/{len(data)}: {case}", flush=True)
        subprocess.run(cmd, check=True)
        with out.open(encoding="utf-8-sig", newline="") as f:
            outputs.extend(csv.DictReader(f))

    combined = outdir / f"proposed_v041_{args.scope}_cases.csv"
    if outputs:
        with combined.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(outputs[0]))
            writer.writeheader()
            writer.writerows(outputs)
    print(f"Completed {len(outputs)} cases. Combined output: {combined.resolve()}")

if __name__ == "__main__":
    main()
