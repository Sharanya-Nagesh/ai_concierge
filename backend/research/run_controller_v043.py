"""Batch runner for controller v0.4.3."""
import argparse,csv,subprocess,sys
from pathlib import Path

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--dataset",required=True)
    p.add_argument("--script",default="proposed_controller_v0_4_3.py")
    p.add_argument("--model",default="qwen2.5:3b")
    p.add_argument("--run-id",default="pilot_v043_30")
    p.add_argument("--output-dir",default="pilot_v043_30_outputs")
    p.add_argument("--scope",choices=["30","70"],default="30")
    p.add_argument("--max-retries",type=int,default=2)
    a=p.parse_args()
    with Path(a.dataset).open(encoding="utf-8-sig",newline="") as f: data=list(csv.DictReader(f))
    if a.scope=="30":
        ids={f"{pfx}{n:02d}_A" for pfx in ("ST","UP","CF") for n in range(1,11)}
        data=[r for r in data if r["test_case_id"] in ids]
    outdir=Path(a.output_dir); outdir.mkdir(parents=True,exist_ok=True); all_rows=[]
    for i,row in enumerate(data,1):
        case=row["test_case_id"]; outfile=outdir/f"v043_{case}.csv"
        cmd=[sys.executable,a.script,"--dataset",a.dataset,"--case",case,"--model",a.model,
             "--run-id",a.run_id,"--max-retries",str(a.max_retries),"--output",str(outfile)]
        print(f"Running {i}/{len(data)}: {case}",flush=True); subprocess.run(cmd,check=True)
        with outfile.open(encoding="utf-8-sig",newline="") as f: all_rows.extend(csv.DictReader(f))
    combined=outdir/f"proposed_v043_{a.scope}_cases.csv"
    if all_rows:
        with combined.open("w",encoding="utf-8-sig",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(all_rows[0])); w.writeheader(); w.writerows(all_rows)
    print(f"Completed {len(all_rows)} cases: {combined.resolve()}")
if __name__=="__main__": main()
