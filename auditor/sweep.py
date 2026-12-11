import argparse
import copy
import csv
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import evaluate
import reconcile

FIELDS = [
    "policy",
    "low_threshold",
    "dev_runs",
    "dev_faulty",
    "dev_clean",
    "faulty_forwarded",
    "forward_recall",
    "clean_forwarded",
    "total_findings",
    "needs_review",
    "auto_closed",
    "auto_closed_rate",
    "high_findings",
    "medium_findings",
    "low_findings",
]


def sweep_one(runs_dir, dev_entries, spec, base_rules, policy, use_never_close, low_th):
    rules_cfg = copy.deepcopy(base_rules)
    rules_cfg["thresholds"]["low"] = low_th
    if not use_never_close:
        rules_cfg["never_auto_close"] = []

    dev_runs = 0
    dev_faulty = 0
    dev_clean = 0
    faulty_forwarded = 0
    clean_forwarded = 0
    total_findings = 0
    needs_review = 0
    auto_closed = 0
    high_findings = 0
    medium_findings = 0
    low_findings = 0

    for entry in dev_entries:
        run_dir = runs_dir / entry["run_id"]
        if not (run_dir / "evidence.json").exists():
            continue
        res = reconcile.Auditor(run_dir, spec, rules_cfg).run()
        findings = res["findings"]
        summary = res["summary"]
        forwarded = any(f["status"] == "needs_review" for f in findings)

        dev_runs += 1
        if entry["fault"] == "none":
            dev_clean += 1
            if forwarded:
                clean_forwarded += 1
        else:
            dev_faulty += 1
            if forwarded:
                faulty_forwarded += 1

        total_findings += summary["total"]
        needs_review += summary["needs_review"]
        auto_closed += summary["auto_closed"]
        high_findings += summary["high"]
        medium_findings += summary["medium"]
        low_findings += summary["low"]

    forward_recall = round(faulty_forwarded / dev_faulty, 4) if dev_faulty else 0.0
    auto_closed_rate = round(auto_closed / total_findings, 4) if total_findings else 0.0
    return {
        "policy": policy,
        "low_threshold": round(low_th, 4),
        "dev_runs": dev_runs,
        "dev_faulty": dev_faulty,
        "dev_clean": dev_clean,
        "faulty_forwarded": faulty_forwarded,
        "forward_recall": forward_recall,
        "clean_forwarded": clean_forwarded,
        "total_findings": total_findings,
        "needs_review": needs_review,
        "auto_closed": auto_closed,
        "auto_closed_rate": auto_closed_rate,
        "high_findings": high_findings,
        "medium_findings": medium_findings,
        "low_findings": low_findings,
    }


def main():
    ap = argparse.ArgumentParser(description="Quét ngưỡng low trên tập dev")
    ap.add_argument("--runs", type=Path, default=ROOT / "runs")
    ap.add_argument("--ground-truth", type=Path, default=None)
    ap.add_argument("--spec", type=Path, default=ROOT / "pipelines" / "orders" / "spec.yaml")
    ap.add_argument("--rules", type=Path, default=HERE / "rules.yaml")
    ap.add_argument("--thresholds", type=float, nargs="+", default=[0.15, 0.20, 0.25, 0.30, 0.35, 0.40])
    ap.add_argument("--out", type=Path, default=ROOT / "results" / "threshold_sweep.csv")
    args = ap.parse_args()

    gt_path = args.ground_truth or args.runs / "ground_truth.json"
    entries = evaluate.load_json(gt_path)
    split = evaluate.split_runs(entries)
    dev_entries = [e for e in entries if split[e["run_id"]] == "dev"]

    with open(args.spec, "r", encoding="utf-8") as f:
        spec = yaml.safe_load(f)
    with open(args.rules, "r", encoding="utf-8") as f:
        base_rules = yaml.safe_load(f)

    rows = []
    for policy, use_never_close in (("score_only", False), ("never_auto_close", True)):
        for low_th in args.thresholds:
            rows.append(
                sweep_one(args.runs, dev_entries, spec, base_rules, policy, use_never_close, low_th)
            )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)

    print("Chính sách         low    Forward Recall  Auto-closed %  Clean FP")
    for r in rows:
        print(
            f"{r['policy']:<18} {r['low_threshold']:<6.2f} "
            f"{r['forward_recall']:<15.1%} {r['auto_closed_rate']:<14.1%} {r['clean_forwarded']}"
        )
    print(f"Đã ghi {args.out}")


if __name__ == "__main__":
    main()
