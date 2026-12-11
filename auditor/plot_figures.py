import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RESULTS = ROOT / "results"
DEFAULT_OUT = DEFAULT_RESULTS / "figures"

MACHINE_NOTE = (
    "Đo đơn máy (trung vị & min–max 3 lần lặp): "
    "AMD Ryzen 9 8945HX (16 nhân / 32 luồng), 32 GB RAM (27,8 GB khả dụng),\n"
    "Windows 11 Home (10.0.26300)."
)

FAULT_LABELS = {
    "drop_rows": "drop_rows",
    "duplicate_rows": "duplicate_rows",
    "hash_mismatch": "hash_mismatch",
    "schema_change": "schema_change",
    "undocumented_step": "undocumented_step",
}


def setup_style():
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.titlesize": 11,
        "axes.titleweight": "bold",
        "axes.labelsize": 10.5,
        "xtick.labelsize": 10,
        "ytick.labelsize": 10,
        "legend.fontsize": 10,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.facecolor": "white",
        "axes.edgecolor": "#444444",
        "axes.linewidth": 0.9,
        "grid.color": "#cccccc",
        "grid.linestyle": "--",
        "grid.linewidth": 0.6,
        "grid.alpha": 0.7,
    })


def read_csv(path):
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def fmt_vn(val, decimals=2):
    return f"{val:.{decimals}f}".replace(".", ",")


def fmt_rows_label(n):
    if n >= 1_000_000:
        return f"{fmt_vn(n / 1e6, 2)}M"
    if n >= 1_000:
        return f"{n / 1e3:.0f}K"
    return str(n)


def fmt_ratio(r):
    if not r:
        return ""
    val = float(r) * 100
    s = f"{val:g}".replace(".", ",")
    return f" ({s}%)"


def raw_ranges(raw_rows, key):
    by_sf = defaultdict(list)
    for r in raw_rows:
        by_sf[float(r["sf"])].append(float(r[key]))
    return {sf: (min(vals), max(vals)) for sf, vals in by_sf.items()}


def err_bars(sfs, medians, ranges):
    low = [max(0.0, m - ranges[sf][0]) for sf, m in zip(sfs, medians)]
    high = [max(0.0, ranges[sf][1] - m) for sf, m in zip(sfs, medians)]
    return np.array([low, high])


def plot_scalability_time(results_dir, out_dir):
    med_rows = read_csv(results_dir / "scalability.csv")
    raw_rows = read_csv(results_dir / "scalability_raw.csv")

    sfs = [float(r["sf"]) for r in med_rows]
    x_m = [int(r["lineitem_rows"]) / 1e6 for r in med_rows]
    pipeline = [float(r["pipeline_s"]) for r in med_rows]
    collect = [float(r["collect_s"]) for r in med_rows]
    lineage = [float(r["lineage_s"]) for r in med_rows]
    reconcile = [float(r["reconcile_s"]) for r in med_rows]
    audit = [float(r["audit_s"]) for r in med_rows]

    r_pipe = raw_ranges(raw_rows, "pipeline_s")
    r_audit = raw_ranges(raw_rows, "audit_s")
    r_coll = raw_ranges(raw_rows, "collect_s")
    r_lin = raw_ranges(raw_rows, "lineage_s")
    r_rec = raw_ranges(raw_rows, "reconcile_s")

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.8, 4.9), dpi=300)

    ax1.errorbar(
        x_m, pipeline, yerr=err_bars(sfs, pipeline, r_pipe),
        color="#1f4e79", marker="o", linewidth=2.0, markersize=6, capsize=3.5,
        label="pipeline_s",
    )
    ax1.errorbar(
        x_m, audit, yerr=err_bars(sfs, audit, r_audit),
        color="#d95f02", marker="s", linewidth=2.0, markersize=6, capsize=3.5,
        label="audit_s (tổng kiểm toán)",
    )
    for i, (xm, pv, av) in enumerate(zip(x_m, pipeline, audit)):
        if i == len(x_m) - 1:
            ax1.annotate(
                f"{fmt_vn(pv)}s", (xm, pv), xytext=(-8, 6),
                textcoords="offset points", ha="right", color="#1f4e79", fontweight="bold",
            )
            pct = av / pv * 100
            ax1.annotate(
                f"{fmt_vn(av)}s ({fmt_vn(pct, 1)}%)", (xm, av), xytext=(-4, 11),
                textcoords="offset points", ha="right", color="#d95f02", fontweight="bold",
            )
        elif i == len(x_m) - 2:
            ax1.annotate(
                f"{fmt_vn(pv)}s", (xm, pv), xytext=(0, 14),
                textcoords="offset points", ha="center", color="#1f4e79",
            )
            ax1.annotate(
                f"{fmt_vn(av)}s", (xm, av), xytext=(10, 9),
                textcoords="offset points", ha="left", color="#d95f02",
            )

    ax1.set_title("(a) Pipeline so với tổng kiểm toán")
    ax1.set_xlabel("Số dòng bảng lineitem (triệu dòng)")
    ax1.set_ylabel("Thời gian thực thi (giây)")
    ax1.set_xlim(-0.7, max(x_m) * 1.10)
    ax1.set_ylim(-0.4, max(r_pipe[sfs[-1]][1], pipeline[-1]) * 1.15)
    ax1.grid(True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="upper left", frameon=True, framealpha=0.95)

    ax2.errorbar(
        x_m, collect, yerr=err_bars(sfs, collect, r_coll),
        color="#0072b2", marker="o", linewidth=2.0, markersize=6, capsize=3.5,
        label="collect_s",
    )
    ax2.errorbar(
        x_m, lineage, yerr=err_bars(sfs, lineage, r_lin),
        color="#009e73", marker="^", linewidth=2.0, markersize=6, capsize=3.5,
        label="lineage_s",
    )
    ax2.errorbar(
        x_m, reconcile, yerr=err_bars(sfs, reconcile, r_rec),
        color="#7570b3", marker="D", linewidth=2.0, markersize=5.5, capsize=3.5,
        label="reconcile_s",
    )

    coll_offsets = [(0, 12), (6, 12), (-8, 12), (-8, 10)]
    coll_aligns = ["center", "left", "right", "right"]
    for xm, cv, off, ha in zip(x_m, collect, coll_offsets, coll_aligns):
        ax2.annotate(
            f"{fmt_vn(cv)}s", (xm, cv), xytext=off,
            textcoords="offset points", ha=ha, color="#0072b2", fontweight="bold",
        )
    ax2.annotate(
        f"{fmt_vn(lineage[-1])}s (không đổi)", (x_m[-1], lineage[-1]),
        xytext=(-6, 10), textcoords="offset points", ha="right", color="#009e73", fontweight="bold",
    )
    ax2.annotate(
        f"{fmt_vn(reconcile[-1])}s (không đổi)", (x_m[-1], reconcile[-1]),
        xytext=(-6, -17), textcoords="offset points", ha="right", color="#7570b3", fontweight="bold",
    )

    ax2.set_title("(b) Phân tách thời gian từng pha kiểm toán")
    ax2.set_xlabel("Số dòng bảng lineitem (triệu dòng)")
    ax2.set_ylabel("Thời gian thực thi (giây)")
    ax2.set_xlim(-0.7, max(x_m) * 1.10)
    ax2.set_ylim(-0.11, max(r_coll[sfs[-1]][1], collect[-1]) * 1.25)
    ax2.grid(True)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.legend(loc="upper left", frameon=True, framealpha=0.95)

    first_lbl = fmt_rows_label(int(med_rows[0]["lineitem_rows"]))
    last_lbl = fmt_rows_label(int(med_rows[-1]["lineitem_rows"]))
    fig.suptitle(f"Thời gian thực thi theo quy mô dữ liệu ({first_lbl} → {last_lbl} dòng lineitem)", fontsize=12, fontweight="bold", y=0.97)
    fig.tight_layout(rect=[0, 0.10, 1, 0.92])
    fig.savefig(out_dir / "scalability_time.png", dpi=300)
    plt.close(fig)


def plot_scalability_memory(results_dir, out_dir):
    med_rows = read_csv(results_dir / "scalability.csv")
    raw_rows = read_csv(results_dir / "scalability_raw.csv")

    sfs = [float(r["sf"]) for r in med_rows]
    rows_cnt = [int(r["lineitem_rows"]) for r in med_rows]
    peak_mb = [float(r["peak_mb"]) for r in med_rows]
    audit_s = [float(r["audit_s"]) for r in med_rows]
    throughput_m = [n / a / 1e6 for n, a in zip(rows_cnt, audit_s)]
    labels = [f"{fmt_rows_label(n)}\n(sf={sf:g})" for n, sf in zip(rows_cnt, sfs)]

    r_mem = raw_ranges(raw_rows, "peak_mb")
    x = np.arange(len(sfs))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.8, 4.9), dpi=300)

    bars = ax1.bar(
        x, peak_mb, width=0.52, color="#2b6cb0", edgecolor="#1a365d", linewidth=0.9,
        yerr=err_bars(sfs, peak_mb, r_mem), capsize=4, error_kw={"ecolor": "#1a202c", "lw": 1.2},
    )
    for bar, val, sf in zip(bars, peak_mb, sfs):
        top = max(val, r_mem[sf][1])
        ax1.annotate(
            f"{fmt_vn(val, 1)} MB",
            (bar.get_x() + bar.get_width() / 2, top),
            xytext=(0, 6), textcoords="offset points", ha="center", va="bottom",
            fontweight="bold", color="#1a365d",
        )

    ax1.set_title("(a) Bộ nhớ đỉnh tiến trình kiểm toán (peak_wset)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels)
    ax1.set_xlabel("Quy mô bảng lineitem")
    ax1.set_ylabel("Bộ nhớ đỉnh peak_mb (MB)")
    ax1.set_ylim(0, max(r_mem[sfs[-1]][1], max(peak_mb)) * 1.18)
    ax1.grid(True, axis="y")
    ax1.set_axisbelow(True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    ax2.plot(
        x, throughput_m, color="#d95f02", marker="o", linewidth=2.2, markersize=7,
    )
    ax2.fill_between(x, 0, throughput_m, color="#d95f02", alpha=0.10)
    for xi, tp in zip(x, throughput_m):
        ax2.annotate(
            f"{fmt_vn(tp, 2)}M\ndòng/s",
            (xi, tp), xytext=(0, 10), textcoords="offset points",
            ha="center", va="bottom", fontweight="bold", color="#b45309",
        )

    ax2.set_title("(b) Thông lượng kiểm toán (lineitem_rows / audit_s)")
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels)
    ax2.set_xlim(-0.55, len(x) - 0.45)
    ax2.set_xlabel("Quy mô bảng lineitem")
    ax2.set_ylabel("Thông lượng (triệu dòng/giây)")
    ax2.set_ylim(0, max(throughput_m) * 1.28)
    ax2.grid(True, axis="y")
    ax2.set_axisbelow(True)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.suptitle("Bộ nhớ đỉnh và thông lượng kiểm toán theo quy mô dữ liệu", fontsize=12, fontweight="bold", y=0.97)
    fig.tight_layout(rect=[0, 0.10, 1, 0.92])
    fig.savefig(out_dir / "scalability_memory.png", dpi=300)
    plt.close(fig)


def plot_threshold_sweep(results_dir, out_dir):
    rows = read_csv(results_dir / "threshold_sweep.csv")
    by_policy = defaultdict(list)
    for r in rows:
        by_policy[r["policy"]].append(r)

    for p in by_policy:
        by_policy[p].sort(key=lambda r: float(r["low_threshold"]))

    score_rows = by_policy["score_only"]
    never_rows = by_policy["never_auto_close"]

    xs = [float(r["low_threshold"]) for r in score_rows]
    s_rec = [float(r["forward_recall"]) * 100 for r in score_rows]
    n_rec = [float(r["forward_recall"]) * 100 for r in never_rows]
    s_auto = [float(r["auto_closed_rate"]) * 100 for r in score_rows]
    n_auto = [float(r["auto_closed_rate"]) * 100 for r in never_rows]

    dev_runs = int(score_rows[0]["dev_runs"])
    dev_faulty = int(score_rows[0]["dev_faulty"])
    dev_clean = int(score_rows[0]["dev_clean"])
    total_f = int(score_rows[0]["total_findings"])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.8, 4.7), dpi=300)

    ax1.axvline(0.30, color="#666666", linestyle=":", linewidth=1.4, label="Ngưỡng chọn (0,30)")
    ax1.plot(
        xs, n_rec, color="#0072b2", marker="o", linewidth=2.2, markersize=6.5,
        label="never_auto_close (chính sách chốt)",
    )
    ax1.plot(
        xs, s_rec, color="#d55e00", marker="s", linestyle="--", linewidth=2.2, markersize=6.5,
        label="score_only",
    )

    rec_offsets = [(2, -16), (0, -16), (0, -16), (0, -16), (0, -16), (0, -16)]
    for xv, yv, off in zip(xs, s_rec, rec_offsets):
        ax1.annotate(
            f"{fmt_vn(yv, 1)}%", (xv, yv), xytext=off,
            textcoords="offset points", ha="center", color="#d55e00", fontweight="bold",
        )
    ax1.annotate(
        f"100% ({dev_faulty}/{dev_faulty}) ở mọi ngưỡng",
        (0.275, 100.0), xytext=(0, 9), textcoords="offset points",
        ha="center", color="#0072b2", fontweight="bold",
    )

    ax1.set_title("(a) Forward Recall theo ngưỡng low")
    ax1.set_xlabel("Ngưỡng thresholds.low")
    ax1.set_ylabel("Forward Recall (%)")
    ax1.set_xticks(xs)
    ax1.set_xticklabels([fmt_vn(v, 2) for v in xs])
    ax1.set_xlim(0.125, 0.425)
    ax1.set_ylim(58, 109)
    ax1.grid(True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="lower left", frameon=True, framealpha=0.95)

    ax2.axvline(0.30, color="#666666", linestyle=":", linewidth=1.4, label="Ngưỡng chọn (0,30)")
    ax2.plot(
        xs, s_auto, color="#d55e00", marker="s", linestyle="--", linewidth=2.2, markersize=6.5,
        label="score_only",
    )
    ax2.plot(
        xs, n_auto, color="#0072b2", marker="o", linewidth=2.2, markersize=6.5,
        label="never_auto_close (chính sách chốt)",
    )

    auto_offsets = [(4, 9), (0, 9), (0, 9), (12, -14), (0, 9), (0, 9)]
    for xv, yv, off in zip(xs, s_auto, auto_offsets):
        ax2.annotate(
            f"{fmt_vn(yv, 1)}%", (xv, yv), xytext=off,
            textcoords="offset points", ha="center", color="#d55e00", fontweight="bold",
        )
    ax2.annotate(
        f"0,0% (0/{total_f} tự đóng)",
        (0.30, 0.0), xytext=(0, -17), textcoords="offset points",
        ha="center", color="#0072b2", fontweight="bold",
    )

    ax2.set_title("(b) Tỉ lệ finding tự đóng theo ngưỡng low")
    ax2.set_xlabel("Ngưỡng thresholds.low")
    ax2.set_ylabel("Tỉ lệ finding tự đóng (%)")
    ax2.set_xticks(xs)
    ax2.set_xticklabels([fmt_vn(v, 2) for v in xs])
    ax2.set_xlim(0.125, 0.425)
    ax2.set_ylim(-9, 60)
    ax2.grid(True)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.legend(loc="upper left", frameon=True, framealpha=0.95)

    fig.suptitle("Quét ngưỡng thresholds.low trên tập dev: score_only vs. never_auto_close", fontsize=12, fontweight="bold", y=0.97)
    fig.tight_layout(rect=[0, 0.06, 1, 0.92])
    fig.savefig(out_dir / "threshold_sweep.png", dpi=300)
    plt.close(fig)


def plot_recall_by_fault(results_dir, out_dir):
    rows = read_csv(results_dir / "detection_by_fault.csv")
    metrics = read_json(results_dir / "metrics.json")

    def prep_panel(set_name, total_label):
        items = [r for r in rows if r["set"] == set_name and r["fault"] != "none"]
        labels, recalls, ci_lows, texts = [], [], [], []
        for r in items:
            lbl = f"{FAULT_LABELS.get(r['fault'], r['fault'])}{fmt_ratio(r['ratio'])}"
            rec = float(r["recall"]) * 100
            lo = float(r["ci_low"]) * 100
            hi = float(r["ci_high"]) * 100
            labels.append(lbl)
            recalls.append(rec)
            ci_lows.append(lo)
            texts.append(f"{r['detected']}/{r['n']}  [{lo:.0f}%–{hi:.0f}%]")
        s = metrics["detection"][set_name]
        lo_t, hi_t = s["recall_ci95"][0] * 100, s["recall_ci95"][1] * 100
        labels.append(total_label)
        recalls.append(s["recall"] * 100)
        ci_lows.append(lo_t)
        texts.append(f"{s['TP']}/{s['faulty']}  [{fmt_vn(lo_t, 1)}%–{hi_t:.0f}%]")
        return labels, recalls, ci_lows, texts

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 5.7), dpi=300)

    panels = [
        (ax1, "all", "(a) Tập chính — all (40 run lỗi)", "TỔNG (tập chính)", "#2b6cb0", "#1a365d"),
        (ax2, "hidden", "(b) Tập ẩn — hidden (20 run lỗi)", "TỔNG (tập ẩn)", "#009e73", "#065f46"),
    ]

    for ax, set_name, title, total_label, bar_color, ci_color in panels:
        labels, recalls, ci_lows, texts = prep_panel(set_name, total_label)
        y = np.arange(len(labels))

        colors = [bar_color] * (len(labels) - 1) + [ci_color]
        alphas = [0.22] * (len(labels) - 1) + [0.35]
        for yi, rec, col, alp in zip(y, recalls, colors, alphas):
            ax.barh(yi, rec, height=0.58, color=col, alpha=alp, edgecolor="none")

        for yi, rec, lo in zip(y, recalls, ci_lows):
            lw = 3.0 if yi == len(labels) - 1 else 2.2
            ax.plot([lo, rec], [yi, yi], color=ci_color, linewidth=lw)
            ax.plot([lo, lo], [yi - 0.16, yi + 0.16], color=ci_color, linewidth=lw)
            ax.scatter([rec], [yi], color=ci_color, s=42 if yi == len(labels) - 1 else 30, zorder=5)

        ax.axhline(len(labels) - 1.5, color="#888888", linestyle="--", linewidth=0.9)

        for yi, txt in zip(y, texts):
            weight = "bold" if yi == len(labels) - 1 else "normal"
            ax.text(104, yi, txt, va="center", ha="left", fontsize=10, fontweight=weight, color="#111111")

        ax.set_yticks(y)
        ax.set_yticklabels(labels)
        ax.get_yticklabels()[-1].set_fontweight("bold")
        ax.invert_yaxis()
        ax.set_xlim(0, 172)
        ax.set_xticks([0, 20, 40, 60, 80, 100])
        ax.set_xlabel("Recall & khoảng tin cậy Wilson 95% (%)")
        ax.set_title(title)
        ax.grid(True, axis="x")
        ax.set_axisbelow(True)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    fig.suptitle("Recall theo từng loại lỗi & tỉ lệ tiêm kèm khoảng tin cậy Wilson 95%", fontsize=12, fontweight="bold", y=0.97)
    fig.tight_layout(rect=[0, 0.055, 1, 0.92])
    fig.savefig(out_dir / "recall_by_fault.png", dpi=300)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description="Vẽ bộ biểu đồ IEEE 300 DPI từ kết quả Pha 2")
    ap.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    setup_style()
    plot_scalability_time(args.results, args.out)
    plot_scalability_memory(args.results, args.out)
    plot_threshold_sweep(args.results, args.out)
    plot_recall_by_fault(args.results, args.out)
    print(f"[OK] Đã xuất 4 biểu đồ 300 DPI vào {args.out}")


if __name__ == "__main__":
    main()
