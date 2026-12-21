"""Ablation & Baseline comparison on the 143 existing runs (read-only).

Evaluates 4 configurations without modifying any core module, run artifact,
or existing result file:
  - B1 (dq_basic): Schema + Expect + Duplicate Key only (R04, R05, R06), no Hash, no AST lineage.
  - B2 (dq_hash): B1 + Content Hash + Conservation (R04..R08), no undocumented/SQL/AST lineage.
  - B3 (full_score_only): All 9 rules + SQLGlot AST, but SDS 10/11 policy (no never_auto_close, low=0.30).
  - Proposed (proposed): All 9 rules + SQLGlot AST + two-tier policy (always_review + never_auto_close).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import evaluate  # noqa: E402

CONFIGS = [
    ("B1_dq_basic", "B1: DQ cơ bản\n(R04–R06)", {"R04", "R05", "R06"}, False, False),
    ("B2_dq_hash", "B2: DQ + Hash\n(R04–R08)", {"R04", "R05", "R06", "R07", "R08"}, False, False),
    ("B3_full_score_only", "B3: 9 luật + AST\nscore_only @0.30", {f"R0{i}" for i in range(1, 10)}, True, False),
    ("Proposed", "Đề xuất: 9 luật + AST\ntwo-tier @0.30", {f"R0{i}" for i in range(1, 10)}, True, True),
]

FIELDS = [
    "config_id",
    "config_label",
    "dataset",
    "runs",
    "faulty",
    "clean",
    "TP",
    "FN",
    "FP",
    "TN",
    "precision",
    "recall",
    "recall_ci_lo",
    "recall_ci_hi",
    "forward_recall",
    "forward_recall_ci_lo",
    "forward_recall_ci_hi",
    "f1",
    "type_match",
    "step_match",
    "column_coverage",
    "total_findings",
    "needs_review",
    "auto_closed",
    "auto_closed_rate",
    "clean_forwarded",
]


def load_yaml(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def compute_declared_col_count(spec: dict) -> int:
    total = 0
    for st in spec.get("steps", []):
        for _out, cols in (st.get("columns") or {}).items():
            total += len(cols)
    return total


def eval_column_coverage(runs_dir: Path, entries: list[dict], spec: dict, use_ast: bool) -> float:
    if not use_ast:
        return 0.0
    declared_edges = set()
    for st in spec.get("steps", []):
        for out, cols in (st.get("columns") or {}).items():
            for c, srcs in cols.items():
                for src in srcs:
                    declared_edges.add((src, f"{out}.{c}"))
    declared_cols = compute_declared_col_count(spec)
    if declared_cols == 0:
        return 0.0

    covs = []
    for e in entries:
        lp = runs_dir / e["run_id"] / "lineage.json"
        if not lp.exists():
            continue
        lin = evaluate.load_json(lp)
        # Match evaluate.py definition: declared columns with >=1 resolved column edge or status known/partial
        col_edges_to = {
            edge["to"] for edge in lin.get("edges", []) if edge.get("level") == "column"
        }
        covered = 0
        for st in spec.get("steps", []):
            for out, cols in (st.get("columns") or {}).items():
                for c in cols:
                    if f"{out}.{c}" in col_edges_to:
                        covered += 1
        covs.append(covered / declared_cols)
    return sum(covs) / len(covs) if covs else 0.0


def eval_config(
    runs_dir: Path,
    entries: list[dict],
    spec: dict,
    rules_cfg: dict,
    dataset_name: str,
    config_id: str,
    config_label: str,
    allowed_rules: set[str],
    use_ast: bool,
    use_never_auto_close: bool,
) -> dict:
    low_th = float(rules_cfg["thresholds"]["low"])
    always_types = set(rules_cfg.get("always_review", []))
    never_close_types = always_types | set(rules_cfg.get("never_auto_close", [])) if use_never_auto_close else always_types

    rows = []
    total_findings = 0
    needs_review = 0
    auto_closed = 0

    for entry in entries:
        rid = entry["run_id"]
        fp = runs_dir / rid / "findings.json"
        if not fp.exists():
            continue
        raw_findings = evaluate.load_json(fp)["findings"]
        kept = []
        for f in raw_findings:
            if f["rule"] not in allowed_rules:
                continue
            f_copy = dict(f)
            if use_never_auto_close:
                status = f_copy["status"]
            else:
                # Recompute status under SDS 10/11 score_only @ low_th (keep always_review high >=0.70)
                status = (
                    "auto_closed"
                    if f_copy["score"] < low_th and f_copy["type"] not in never_close_types
                    else "needs_review"
                )
            f_copy["eff_status"] = status
            kept.append(f_copy)

        total_findings += len(kept)
        needs_review += sum(1 for f in kept if f["eff_status"] == "needs_review")
        auto_closed += sum(1 for f in kept if f["eff_status"] == "auto_closed")

        fault = entry["fault"]
        expected_step = "adhoc_update_orders" if fault == "undocumented_step" else entry.get("step")
        rows.append({
            "run_id": rid,
            "fault": fault,
            "ratio": (entry.get("params") or {}).get("ratio"),
            "detected": len(kept) > 0,
            "forwarded": any(f["eff_status"] == "needs_review" for f in kept),
            "type_ok": fault != "none" and any(f["type"] in evaluate.CORRECT_TYPES.get(fault, set()) for f in kept),
            "step_ok": fault != "none" and any(f["step"] == expected_step for f in kept),
        })

    s = evaluate.summarize(rows)
    col_cov = eval_column_coverage(runs_dir, entries, spec, use_ast)
    r_lo, r_hi = s["recall_ci95"]
    f_lo, f_hi = s["forward_recall_ci95"]
    return {
        "config_id": config_id,
        "config_label": config_label.replace("\n", " "),
        "dataset": dataset_name,
        "runs": s["runs"],
        "faulty": s["faulty"],
        "clean": s["clean"],
        "TP": s["TP"],
        "FN": s["FN"],
        "FP": s["FP"],
        "TN": s["TN"],
        "precision": round(s["precision"], 4) if s["precision"] is not None else "",
        "recall": round(s["recall"], 4) if s["recall"] is not None else "",
        "recall_ci_lo": round(r_lo, 4) if r_lo is not None else "",
        "recall_ci_hi": round(r_hi, 4) if r_hi is not None else "",
        "forward_recall": round(s["forward_recall"], 4) if s["forward_recall"] is not None else "",
        "forward_recall_ci_lo": round(f_lo, 4) if f_lo is not None else "",
        "forward_recall_ci_hi": round(f_hi, 4) if f_hi is not None else "",
        "f1": round(s["f1"], 4) if s["f1"] is not None else "",
        "type_match": round(s["type_match"], 4) if s["type_match"] is not None else "",
        "step_match": round(s["step_match"], 4) if s["step_match"] is not None else "",
        "column_coverage": round(col_cov, 4),
        "total_findings": total_findings,
        "needs_review": needs_review,
        "auto_closed": auto_closed,
        "auto_closed_rate": round(auto_closed / total_findings, 4) if total_findings else 0.0,
        "clean_forwarded": s["clean_forwarded"],
    }


def fmt_pct(v) -> str:
    return "—" if v == "" else f"{float(v) * 100:.1f}%"


def plot_ablation(all_rows: list[dict], out_path: Path) -> None:
    overall = [r for r in all_rows if r["dataset"] == "all_143"]
    labels = [c[1] for c in CONFIGS]
    det_rec = [float(r["recall"]) * 100 for r in overall]
    fwd_rec = [float(r["forward_recall"]) * 100 for r in overall]
    col_cov = [float(r["column_coverage"]) * 100 for r in overall]

    x = np.arange(len(labels))
    w = 0.25

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9.5})
    fig, ax = plt.subplots(figsize=(8.6, 4.6), dpi=300)

    b1 = ax.bar(x - w, det_rec, w, label="Detection Recall (143 run)", color="#2B5C8F", edgecolor="#1E3F63", linewidth=0.7)
    b2 = ax.bar(x, fwd_rec, w, label="Forward Recall (chuyển duyệt)", color="#D97706", edgecolor="#92400E", linewidth=0.7)
    b3 = ax.bar(x + w, col_cov, w, label="Độ phủ Lineage mức cột", color="#1F8A70", edgecolor="#135746", linewidth=0.7)

    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax.annotate(
                f"{h:.1f}%",
                xy=(bar.get_x() + bar.get_width() / 2, h),
                xytext=(0, 3),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=8,
                fontweight="bold",
            )

    ax.set_ylabel("Tỉ lệ (%)")
    ax.set_title("So sánh Ablation Baseline trên toàn bộ 143 lượt chạy (96 lỗi, 47 sạch)", fontweight="bold", pad=12)
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylim(0, 118)
    ax.grid(axis="y", linestyle="--", alpha=0.45)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, ncol=3, fontsize=8.3)

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def write_markdown(rows: list[dict], out_md: Path, missed_by_fault: dict[str, dict[str, int]]) -> None:
    lines = [
        "# Kết quả Đối chứng Ablation Baseline (143 lượt chạy)",
        "",
        "Nguồn dữ liệu: chạy **chỉ đọc** trên 143 thư mục `runs/r*` (`60 main` + `30 hidden` + `8 stress` + `45 diverse`) qua `auditor/ablation.py`.",
        "",
        "## 1. Bảng tổng hợp toàn bộ 143 run (96 lỗi / 47 sạch)",
        "",
        "| Cấu hình | TP / FN / FP / TN | Precision | Detection Recall [95% CI] | Forward Recall [95% CI] | F1 | Type Match | Step Match | Col Coverage | Needs Review / Auto-Closed |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        if r["dataset"] != "all_143":
            continue
        lines.append(
            f"| **{r['config_label']}** | {r['TP']}/{r['FN']}/{r['FP']}/{r['TN']} "
            f"| {fmt_pct(r['precision'])} "
            f"| {fmt_pct(r['recall'])} [{fmt_pct(r['recall_ci_lo'])}, {fmt_pct(r['recall_ci_hi'])}] "
            f"| {fmt_pct(r['forward_recall'])} [{fmt_pct(r['forward_recall_ci_lo'])}, {fmt_pct(r['forward_recall_ci_hi'])}] "
            f"| {fmt_pct(r['f1'])} | {fmt_pct(r['type_match'])} | {fmt_pct(r['step_match'])} "
            f"| {fmt_pct(r['column_coverage'])} | {r['needs_review']} / {r['auto_closed']} ({fmt_pct(r['auto_closed_rate'])}) |"
        )

    lines += [
        "",
        "## 2. Chi tiết theo từng tập dữ liệu",
        "",
        "| Tập | Cấu hình | Runs (L/S) | Detection Recall | Forward Recall | Type Match | Step Match | Auto-Closed |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for ds in ("dev", "test", "main", "hidden", "stress", "diverse"):
        for r in rows:
            if r["dataset"] != ds:
                continue
            lines.append(
                f"| `{ds}` | {r['config_id']} | {r['runs']} ({r['faulty']}/{r['clean']}) "
                f"| {fmt_pct(r['recall'])} | {fmt_pct(r['forward_recall'])} "
                f"| {fmt_pct(r['type_match'])} | {fmt_pct(r['step_match'])} "
                f"| {r['auto_closed']}/{r['total_findings']} ({fmt_pct(r['auto_closed_rate'])}) |"
            )

    lines += [
        "",
        "## 3. Phân rã số ca lỗi bị bỏ lọt (FN hoặc tự đóng nhầm) theo loại lỗi (toàn bộ 96 run lỗi)",
        "",
        "| Cấu hình | Loại lỗi bị bỏ lọt ở tầng phát hiện (FN) | Loại lỗi bị tự đóng nhầm (auto_closed hết) |",
        "|---|---|---|",
    ]
    for cid, _lbl, _rules, _ast, _nac in CONFIGS:
        fn_str = ", ".join(f"`{k}` ({v})" for k, v in sorted(missed_by_fault[f"{cid}:fn"].items())) or "Không"
        ac_str = ", ".join(f"`{k}` ({v})" for k, v in sorted(missed_by_fault[f"{cid}:ac"].items())) or "Không"
        lines.append(f"| `{cid}` | {fn_str} | {ac_str} |")

    lines += [
        "",
        "## 4. Lưu ý phương pháp",
        "- `B1 (dq_basic)` mô phỏng kiểm tra chất lượng dữ liệu truyền thống chỉ kiểm tra schema, số dòng và khóa trùng (`R04, R05, R06`), không có `content_hash` hay phân tích AST SQL.",
        "- `B2 (dq_hash)` bổ sung băm nội dung và bảo toàn tổng (`R07, R08`), nhưng vẫn thiếu xác minh bước lạ, toàn vẹn SQL và đối chiếu lineage (`R01–R03`).",
        "- `B3 (full_score_only)` tái tạo chính sách chấm điểm cũ trong SDS ngày 10/11 (ngưỡng `low = 0.30`, giữ `always_review` cho `R01/R03/R07`, không có `never_auto_close`).",
        "- `Proposed` là cấu hình hiện tại trong `auditor/rules.yaml` và khớp tuyệt đối với `results/metrics.json`.",
        "",
    ]
    out_md.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=Path, default=ROOT / "runs")
    ap.add_argument("--out", type=Path, default=ROOT / "results")
    args = ap.parse_args()

    spec = load_yaml(ROOT / "pipelines" / "orders" / "spec.yaml")
    rules_cfg = load_yaml(HERE / "rules.yaml")

    main_e = evaluate.load_json(args.runs / "ground_truth.json")
    split = evaluate.split_runs(main_e)
    dev_e = [e for e in main_e if split[e["run_id"]] == "dev"]
    test_e = [e for e in main_e if split[e["run_id"]] == "test"]
    hidden_e = evaluate.load_json(args.runs / "ground_truth_hidden.json")
    stress_e = evaluate.load_json(args.runs / "ground_truth_stress.json")
    diverse_e = evaluate.load_json(args.runs / "ground_truth_diverse.json")
    all_e = main_e + hidden_e + stress_e + diverse_e

    datasets = [
        ("dev", dev_e),
        ("test", test_e),
        ("main", main_e),
        ("hidden", hidden_e),
        ("stress", stress_e),
        ("diverse", diverse_e),
        ("all_143", all_e),
    ]

    all_rows = []
    for ds_name, entries in datasets:
        for cid, clbl, allowed, use_ast, use_nac in CONFIGS:
            all_rows.append(
                eval_config(
                    args.runs, entries, spec, rules_cfg, ds_name, cid, clbl, allowed, use_ast, use_nac
                )
            )

    # Track missed fault types across all_143
    low_th = float(rules_cfg["thresholds"]["low"])
    always_types = set(rules_cfg.get("always_review", []))
    missed_by_fault: dict[str, dict[str, int]] = {}
    for cid, _lbl, allowed, _ast, use_nac in CONFIGS:
        fn_map: dict[str, int] = {}
        ac_map: dict[str, int] = {}
        never_close = always_types | set(rules_cfg.get("never_auto_close", [])) if use_nac else always_types
        for entry in all_e:
            if entry["fault"] == "none":
                continue
            raw_findings = evaluate.load_json(args.runs / entry["run_id"] / "findings.json")["findings"]
            kept = [f for f in raw_findings if f["rule"] in allowed]
            if not kept:
                fn_map[entry["fault"]] = fn_map.get(entry["fault"], 0) + 1
            else:
                if use_nac:
                    fwd = any(f["status"] == "needs_review" for f in kept)
                else:
                    fwd = any(not (f["score"] < low_th and f["type"] not in never_close) for f in kept)
                if not fwd:
                    ac_map[entry["fault"]] = ac_map.get(entry["fault"], 0) + 1
        missed_by_fault[f"{cid}:fn"] = fn_map
        missed_by_fault[f"{cid}:ac"] = ac_map

    args.out.mkdir(parents=True, exist_ok=True)
    csv_path = args.out / "ablation_baseline.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(all_rows)

    md_path = args.out / "ablation_baseline.md"
    write_markdown(all_rows, md_path, missed_by_fault)

    fig_path = args.out / "figures" / "ablation_baseline.png"
    plot_ablation(all_rows, fig_path)

    print("=== ABLATION SUMMARY (all_143) ===")
    for r in all_rows:
        if r["dataset"] == "all_143":
            print(
                f"{r['config_id']:<20} TP={r['TP']:>2} FN={r['FN']:>2} FP={r['FP']:>2} "
                f"DetRec={float(r['recall']):.1%} FwdRec={float(r['forward_recall']):.1%} "
                f"ColCov={float(r['column_coverage']):.1%} "
                f"Rev={r['needs_review']:>3} AutoClosed={r['auto_closed']:>2}"
            )
    print("\n=== CHECK dev B3 vs threshold_sweep.csv (score_only @ 0.30) ===")
    for r in all_rows:
        if r["dataset"] == "dev" and r["config_id"] in ("B3_full_score_only", "Proposed"):
            print(
                f"{r['config_id']:<20} FwdRec={float(r['forward_recall']):.4f} "
                f"AutoClosed={r['auto_closed']}/{r['total_findings']}"
            )
    print(f"\nSaved: {csv_path}\nSaved: {md_path}\nSaved: {fig_path}")


if __name__ == "__main__":
    main()
