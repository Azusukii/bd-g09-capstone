import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent

CORRECT_TYPES = {
    "drop_rows": {"expectation_violated", "conservation_violated"},
    "duplicate_rows": {"duplicate_key", "expectation_violated", "conservation_violated"},
    "undocumented_step": {"undocumented_step"},
    "schema_change": {"schema_drift"},
    "hash_mismatch": {"hash_mismatch"},
    "lineage_mismatch": {"lineage_mismatch"},
    "sql_unverified": {"sql_unverified"},
}


def rel_path(path):
    p = Path(path).resolve()
    try:
        return p.relative_to(ROOT).as_posix()
    except ValueError:
        return p.as_posix()


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def wilson(k, n, z=1.96):
    if n == 0:
        return None, None
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (c - h) / d), min(1.0, (c + h) / d)


def rate(k, n):
    return None if n == 0 else k / n


def split_runs(entries):
    groups = defaultdict(list)
    for e in entries:
        groups[label(e)].append(e["run_id"])
    out = {}
    for ids in groups.values():
        ordered = sorted(ids)
        cut = max(1, round(len(ordered) * 0.4)) if len(ordered) >= 2 else 0
        for i, rid in enumerate(ordered):
            out[rid] = "dev" if i < cut else "test"
    return out


def label(entry):
    ratio = (entry.get("params") or {}).get("ratio")
    return entry["fault"], ratio


def judge(entry, run_dir):
    fp = run_dir / entry["run_id"] / "findings.json"
    if not fp.exists():
        return None
    findings = load_json(fp)["findings"]
    fault = entry["fault"]
    expected_step = "adhoc_update_orders" if fault == "undocumented_step" else entry.get("step")
    return {
        "run_id": entry["run_id"],
        "fault": fault,
        "ratio": label(entry)[1],
        "detected": len(findings) > 0,
        "forwarded": any(f["status"] == "needs_review" for f in findings),
        "type_ok": fault != "none" and any(f["type"] in CORRECT_TYPES.get(fault, set()) for f in findings),
        "step_ok": fault != "none" and any(f["step"] == expected_step for f in findings),
    }


def summarize(rows):
    faulty = [r for r in rows if r["fault"] != "none"]
    clean = [r for r in rows if r["fault"] == "none"]
    tp = sum(r["detected"] for r in faulty)
    fn = len(faulty) - tp
    fp = sum(r["detected"] for r in clean)
    tn = len(clean) - fp
    fwd = sum(r["forwarded"] for r in faulty)
    ok = sum(r["type_ok"] for r in faulty)
    step_ok = sum(r["step_ok"] for r in faulty)
    precision = rate(tp, tp + fp)
    recall = rate(tp, tp + fn)
    f1 = None if not precision or not recall else 2 * precision * recall / (precision + recall)
    return {
        "runs": len(rows), "faulty": len(faulty), "clean": len(clean),
        "TP": tp, "FP": fp, "FN": fn, "TN": tn,
        "precision": precision, "recall": recall, "recall_ci95": wilson(tp, len(faulty)), "f1": f1,
        "forward_recall": rate(fwd, len(faulty)), "forward_recall_ci95": wilson(fwd, len(faulty)),
        "type_match": rate(ok, len(faulty)), "type_match_ci95": wilson(ok, len(faulty)),
        "step_match": rate(step_ok, len(faulty)), "step_match_ci95": wilson(step_ok, len(faulty)),
        "clean_forwarded": sum(r["forwarded"] for r in clean),
    }


def breakdown(rows, set_name):
    cells = defaultdict(list)
    for r in rows:
        cells[(r["fault"], r["ratio"])].append(r)
    out = []
    for (fault, ratio), rs in sorted(cells.items(), key=lambda x: (x[0][0], x[0][1] or 0)):
        n = len(rs)
        det = sum(r["detected"] for r in rs)
        fwd = sum(r["forwarded"] for r in rs)
        ok = sum(r["type_ok"] for r in rs)
        is_clean = fault == "none"
        lo, hi = (None, None) if is_clean else wilson(det, n)
        out.append({
            "set": set_name, "fault": fault, "ratio": ratio, "n": n,
            "detected": det, "recall": None if is_clean else rate(det, n), "ci_low": lo, "ci_high": hi,
            "forwarded": fwd, "forward_recall": None if is_clean else rate(fwd, n),
            "type_ok": None if is_clean else ok, "type_rate": None if is_clean else rate(ok, n),
        })
    return out


def coverage(run_dir, run_ids, spec, rules):
    declared = {(t, c) for st in spec["steps"] for t, cols in (st.get("columns") or {}).items() for c in cols}
    detectable = {t for rule in rules["rules"] for t in [rule["type"]]}
    types_covered = sum(1 for f, ts in CORRECT_TYPES.items() if ts & detectable)
    per_run = []
    for rid in run_ids:
        ep, lp = run_dir / rid / "evidence.json", run_dir / rid / "lineage.json"
        if not ep.exists() or not lp.exists():
            continue
        ev, lin = load_json(ep), load_json(lp)
        steps = ev["steps"]
        full = sum(1 for s in steps if all(o.get("recomputed") and o.get("profile") for o in s["outputs"]))
        known = {s["step"] for s in lin["steps"] if s["column_lineage"] == "known"}
        built = {tuple(e["to"].split(".")) for e in lin["edges"] if e["level"] == "column" and e["step"] in known}
        names, done = set(), set()
        for s in steps:
            for o in s["outputs"]:
                names.add(o["name"])
                if o.get("recomputed") and o.get("profile"):
                    done.add(o["name"])
        per_run.append({
            "run_id": rid, "has_undocumented": any(s["step"] not in {x["id"] for x in spec["steps"]} for s in steps),
            "step": full / max(1, len(steps)),
            "column": len(declared & built) / max(1, len(declared)),
            "table": len(done) / max(1, len(names)),
        })

    def avg(key, rs):
        return None if not rs else sum(r[key] for r in rs) / len(rs)

    und = [r for r in per_run if r["has_undocumented"]]
    return {
        "runs_measured": len(per_run),
        "step_all": avg("step", per_run), "step_undocumented_runs": avg("step", und),
        "column_all": avg("column", per_run), "column_undocumented_runs": avg("column", und),
        "table_all": avg("table", per_run), "table_undocumented_runs": avg("table", und),
        "fault_types_covered": f"{types_covered}/{len(CORRECT_TYPES)}",
    }


def fmt(x, pct=True):
    if x is None:
        return "-"
    return f"{x:.1%}" if pct else f"{x:.3f}"


def ci(c):
    return "-" if c is None or c[0] is None else f"[{c[0]:.0%}, {c[1]:.0%}]"


def show(name, s):
    print(f"\n== {name}: {s['runs']} run ({s['faulty']} lỗi, {s['clean']} sạch)")
    print(f"   TP {s['TP']}  FN {s['FN']}  FP {s['FP']}  TN {s['TN']}")
    print(f"   precision {fmt(s['precision'])}  recall {fmt(s['recall'])} {ci(s['recall_ci95'])}  F1 {fmt(s['f1'])}")
    print(f"   recall chuyển duyệt {fmt(s['forward_recall'])} {ci(s['forward_recall_ci95'])}  đúng loại {fmt(s['type_match'])} {ci(s['type_match_ci95'])}  đúng bước {fmt(s['step_match'])} {ci(s['step_match_ci95'])}")
    print(f"   run sạch bị chuyển duyệt: {s['clean_forwarded']}")


def show_coverage(c, label_name=None):
    title = f"{label_name}, {c['runs_measured']} run" if label_name else f"{c['runs_measured']} run"
    print(f"\n== Độ phủ ({title})")
    print(f"   bước {fmt(c['step_all'])} (run có bước lạ {fmt(c['step_undocumented_runs'])})")
    print(f"   cột {fmt(c['column_all'])} (run có bước lạ {fmt(c['column_undocumented_runs'])})")
    print(f"   bảng {fmt(c['table_all'])} (run có bước lạ {fmt(c['table_undocumented_runs'])})")
    print(f"   loại lỗi có luật phát hiện {c['fault_types_covered']}")


def main():
    ap = argparse.ArgumentParser(description="Tính độ phủ và độ chính xác phát hiện")
    ap.add_argument("--runs", type=Path, default=ROOT / "runs")
    ap.add_argument("--ground-truth", type=Path, default=None)
    ap.add_argument("--hidden", type=Path, default=None)
    ap.add_argument("--stress", type=Path, default=None)
    ap.add_argument("--spec", type=Path, default=ROOT / "pipelines" / "orders" / "spec.yaml")
    ap.add_argument("--rules", type=Path, default=ROOT / "auditor" / "rules.yaml")
    ap.add_argument("--out", type=Path, default=ROOT / "results")
    args = ap.parse_args()

    gt_path = args.ground_truth or args.runs / "ground_truth.json"
    entries = load_json(gt_path)
    split = split_runs(entries)
    rows = [r for r in (judge(e, args.runs) for e in entries) if r]
    missing = len(entries) - len(rows)
    for r in rows:
        r["set"] = split[r["run_id"]]

    sets = {"all": rows, "dev": [r for r in rows if r["set"] == "dev"], "test": [r for r in rows if r["set"] == "test"]}
    hidden_path = args.hidden or (args.runs / "ground_truth_hidden.json" if args.ground_truth is None else None)
    if hidden_path and hidden_path.exists():
        hrows = [r for r in (judge(e, args.runs) for e in load_json(hidden_path)) if r]
        sets["hidden"] = hrows
    stress_path = args.stress or (args.runs / "ground_truth_stress.json" if args.ground_truth is None else None)
    if stress_path and stress_path.exists():
        srows = [r for r in (judge(e, args.runs) for e in load_json(stress_path)) if r]
        sets["stress"] = srows

    with open(args.spec, "r", encoding="utf-8") as f:
        spec = yaml.safe_load(f)
    with open(args.rules, "r", encoding="utf-8") as f:
        rules = yaml.safe_load(f)

    main_cov = coverage(args.runs, [r["run_id"] for r in rows], spec, rules)
    if "hidden" in sets:
        cov = {
            "main": main_cov,
            "hidden": coverage(args.runs, [r["run_id"] for r in sets["hidden"]], spec, rules),
        }
    else:
        cov = main_cov

    result = {
        "ground_truth": rel_path(gt_path), "runs_without_findings": missing,
        "split": {"dev": sorted(r for r, s in split.items() if s == "dev"),
                  "test": sorted(r for r, s in split.items() if s == "test")},
        "detection": {name: summarize(rs) for name, rs in sets.items()},
        "coverage": cov,
    }
    table = [row for name, rs in sets.items() for row in breakdown(rs, name)]

    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    if table:
        with open(args.out / "detection_by_fault.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(table[0].keys()))
            w.writeheader()
            w.writerows(table)

    for name in sets:
        show(name, result["detection"][name])
    if "hidden" in sets:
        show_coverage(cov["main"], "main")
        show_coverage(cov["hidden"], "hidden")
    else:
        show_coverage(cov)
    if missing:
        print(f"\nCảnh báo: {missing} run trong ground truth chưa có findings.json")
    print(f"\nĐã ghi {args.out / 'metrics.json'} và {args.out / 'detection_by_fault.csv'}")


if __name__ == "__main__":
    sys.exit(main())
