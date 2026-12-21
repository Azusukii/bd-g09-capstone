"""Performance baseline: Pandas (in-memory vectorized) vs DuckDB (columnar vectorized).

Compares the evidence collection stage (collect_s and subprocess peak_wset RAM)
on identical TPC-H run artifacts across the 4 official scale points:
  sf = 0.017 (~102K lineitem), 0.17 (~1M), 1.0 (~6M), 2.0 (~12M).

Does NOT modify any core module, existing results/*.csv, or the 143 run directories.
Temporary baseline runs are removed after each scale point completes.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipelines" / "orders"))
sys.path.insert(0, str(ROOT / "auditor"))
import collect  # noqa: E402
import run as pipeline_run  # noqa: E402

FIELDS = [
    "sf",
    "orders_rows",
    "lineitem_rows",
    "duckdb_collect_s",
    "duckdb_peak_mb",
    "pandas_collect_s",
    "pandas_peak_mb",
    "speedup_x",
    "ram_ratio_x",
    "pandas_repeats",
    "pandas_note",
]

RAW_FIELDS = [
    "sf",
    "engine",
    "repeat",
    "orders_rows",
    "lineitem_rows",
    "collect_s",
    "peak_mb",
    "status",
]


def proc_peak_bytes(proc: psutil.Process) -> int:
    mi = proc.memory_info()
    return getattr(mi, "peak_wset", mi.rss)


def worker_duckdb(run_path: Path) -> float:
    t0 = time.perf_counter()
    collect.process_run(run_path)
    return time.perf_counter() - t0


def _pandas_recompute_and_profile(pq_path: Path) -> tuple[int, str, dict, dict]:
    import pandas as pd

    df = pd.read_parquet(pq_path)
    rows = len(df)
    schema = {c: str(dt) for c, dt in df.dtypes.items()}

    # Best-effort vectorized row hash in Pandas (Cython hash_pandas_object)
    # Sum mod 2^64 gives order-invariant 64-bit content digest equivalent to collect.py
    hashed = pd.util.hash_pandas_object(df, index=False).to_numpy(dtype=np.uint64)
    total = int(hashed.sum(dtype=np.uint64))
    content_hash = format(total, "016x")

    profile = {}
    for c in df.columns:
        s = df[c]
        entry = {
            "null_count": int(s.isna().sum()),
            "distinct_count": int(s.nunique(dropna=True)),
        }
        if pd.api.types.is_numeric_dtype(s) or pd.api.types.is_datetime64_any_dtype(s):
            mn = s.min()
            mx = s.max()
            entry["min"] = None if pd.isna(mn) else str(mn)
            entry["max"] = None if pd.isna(mx) else str(mx)
        if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            sm = s.sum()
            entry["sum"] = None if pd.isna(sm) else float(sm)
        profile[c] = entry

    return rows, content_hash, schema, profile


def worker_pandas(run_path: Path) -> float:
    t0 = time.perf_counter()
    events_file = run_path / "events.jsonl"
    with open(events_file, "r", encoding="utf-8") as f:
        events = [json.loads(l) for l in f if l.strip()]

    last_writer = {}
    for e in events:
        if e.get("event") == "COMPLETE":
            for o in e.get("outputs", []):
                last_writer[o["name"]] = e.get("step")

    evidence = {
        "run_id": run_path.name,
        "pipeline": "orders",
        "collected_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "steps": [],
    }
    for e in events:
        if e.get("event") != "COMPLETE":
            continue
        step = e.get("step")
        sql_file = e.get("sql_file")
        sql_sha256 = e.get("sql_sha256")
        if sql_file:
            sql_path = collect.resolve_sql(run_path, sql_file)
            if sql_path.exists():
                actual = hashlib.sha256(sql_path.read_bytes()).hexdigest()
                sql_verified = sql_sha256 is not None and actual == sql_sha256
            else:
                sql_verified, actual = False, None
        else:
            sql_verified, actual = False, None

        outputs_ev = []
        for out_table in e.get("outputs", []):
            tb_name = out_table["name"]
            pq_path = run_path / "tables" / f"{tb_name}.parquet"
            item = {
                "name": tb_name,
                "reported": {
                    "rows": out_table.get("rows"),
                    "content_hash": out_table.get("content_hash"),
                    "schema": out_table.get("schema"),
                },
            }
            if pq_path.exists() and last_writer.get(tb_name) == step:
                rows, chash, schema, prof = _pandas_recompute_and_profile(pq_path)
                item["recomputed"] = {"rows": rows, "content_hash": chash, "schema": schema}
                item["profile"] = prof
            outputs_ev.append(item)
        evidence["steps"].append({
            "step": step,
            "sql_file": sql_file,
            "sql_verified": sql_verified,
            "recomputed_sql_sha256": actual,
            "duration_s": e.get("duration_s"),
            "inputs": e.get("inputs", []),
            "outputs": outputs_ev,
        })

    out_tmp = run_path / "_evidence_pandas_tmp.json"
    out_tmp.write_text(json.dumps(evidence, ensure_ascii=False), encoding="utf-8")
    out_tmp.unlink(missing_ok=True)
    return time.perf_counter() - t0


def run_child(engine: str, run_path: Path, timeout_s: int = 180) -> tuple[float | None, float | None, str]:
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as out_f, \
         tempfile.TemporaryFile(mode="w+", encoding="utf-8") as err_f:
        proc = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "--worker", engine, str(run_path)],
            cwd=ROOT,
            env=env,
            stdout=out_f,
            stderr=err_f,
            text=True,
        )
        try:
            watcher = psutil.Process(proc.pid)
        except psutil.Error:
            watcher = None
        peak = 0
        t0 = time.perf_counter()
        timed_out = False
        while proc.poll() is None:
            if watcher is not None:
                try:
                    total = proc_peak_bytes(watcher)
                    for ch in watcher.children(recursive=True):
                        total += proc_peak_bytes(ch)
                    peak = max(peak, total)
                except psutil.Error:
                    pass
            if time.perf_counter() - t0 > timeout_s:
                proc.kill()
                timed_out = True
                break
            time.sleep(0.01)

        out_f.seek(0)
        err_f.seek(0)
        out_txt = out_f.read().strip()
        err_txt = err_f.read().strip()

        if timed_out:
            return None, round(peak / 1024 / 1024, 1), f"timeout>{timeout_s}s"
        if proc.returncode != 0:
            return None, round(peak / 1024 / 1024, 1), f"error:{err_txt[-160:]}"

        try:
            elapsed = float(out_txt.splitlines()[-1])
        except Exception:
            return None, round(peak / 1024 / 1024, 1), f"parse_error:{out_txt[-80:]}"
        return round(elapsed, 3), round(peak / 1024 / 1024, 1), "ok"


def plot_comparison(summary: list[dict], out_path: Path) -> None:
    rows_m = [r["lineitem_rows"] / 1e6 for r in summary]
    x_labels = [f"{m:.1f}M" if m >= 1 else f"{int(r['lineitem_rows']/1000)}K" for m, r in zip(rows_m, summary)]
    x = np.arange(len(x_labels))
    w = 0.36

    duck_t = [r["duckdb_collect_s"] for r in summary]
    pd_t = [r["pandas_collect_s"] if r["pandas_collect_s"] is not None else 0 for r in summary]
    duck_m = [r["duckdb_peak_mb"] for r in summary]
    pd_m = [r["pandas_peak_mb"] if r["pandas_peak_mb"] is not None else 0 for r in summary]

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9.5})
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.3), dpi=300)

    # Panel 1: Time
    b1 = ax1.bar(x - w / 2, duck_t, w, label="DuckDB (vector hóa trên Parquet)", color="#1F8A70", edgecolor="#135746", linewidth=0.7)
    b2 = ax1.bar(x + w / 2, pd_t, w, label="Pandas (in-memory)", color="#C2410C", edgecolor="#7C2D12", linewidth=0.7)
    for bar in b1:
        h = bar.get_height()
        ax1.annotate(f"{h:.2f}s", (bar.get_x() + bar.get_width() / 2, h), (0, 3), textcoords="offset points", ha="center", fontsize=8, fontweight="bold")
    for bar, r in zip(b2, summary):
        h = bar.get_height()
        lbl = f"{h:.2f}s" if r["pandas_collect_s"] is not None else "ERR"
        ax1.annotate(lbl, (bar.get_x() + bar.get_width() / 2, h), (0, 3), textcoords="offset points", ha="center", fontsize=8, fontweight="bold")
    ax1.set_title("(a) Thời gian thu thập bằng chứng (collect_s)", fontweight="bold", pad=10)
    ax1.set_xlabel("Số dòng bảng lineitem")
    ax1.set_ylabel("Thời gian (giây) — thấp hơn là tốt hơn")
    ax1.set_xticks(x)
    ax1.set_xticklabels(x_labels)
    ax1.set_ylim(0, max(max(pd_t), max(duck_t)) * 1.22)
    ax1.grid(axis="y", linestyle="--", alpha=0.45)
    ax1.set_axisbelow(True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="upper left", fontsize=8, frameon=True, facecolor="white")

    # Panel 2: Peak RAM
    m1 = ax2.bar(x - w / 2, duck_m, w, label="DuckDB (peak_wset)", color="#1F8A70", edgecolor="#135746", linewidth=0.7)
    m2 = ax2.bar(x + w / 2, pd_m, w, label="Pandas (peak_wset)", color="#C2410C", edgecolor="#7C2D12", linewidth=0.7)
    for bar in m1:
        h = bar.get_height()
        ax2.annotate(f"{h:.0f}", (bar.get_x() + bar.get_width() / 2, h), (0, 3), textcoords="offset points", ha="center", fontsize=8, fontweight="bold")
    for bar in m2:
        h = bar.get_height()
        ax2.annotate(f"{h:.0f}", (bar.get_x() + bar.get_width() / 2, h), (0, 3), textcoords="offset points", ha="center", fontsize=8, fontweight="bold")
    ax2.set_title("(b) Bộ nhớ đỉnh tiến trình (peak_mb)", fontweight="bold", pad=10)
    ax2.set_xlabel("Số dòng bảng lineitem")
    ax2.set_ylabel("RAM đỉnh (MB) — thấp hơn là tốt hơn")
    ax2.set_xticks(x)
    ax2.set_xticklabels(x_labels)
    ax2.set_ylim(0, max(max(pd_m), max(duck_m)) * 1.22)
    ax2.grid(axis="y", linestyle="--", alpha=0.45)
    ax2.set_axisbelow(True)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.legend(loc="upper left", fontsize=8, frameon=True, facecolor="white")

    fig.suptitle("Đối chứng hiệu năng thu thập bằng chứng: DuckDB vs Pandas (trung vị 3 vòng)", fontweight="bold", y=1.01)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def write_markdown(summary: list[dict], raw: list[dict], out_md: Path) -> None:
    lines = [
        "# Benchmark Đối chứng Hiệu năng: Pandas (In-Memory) vs DuckDB (Vectorized)",
        "",
        "Đo cùng tác vụ thu thập bằng chứng trên 3 tệp Parquet (`staging_orders`, `staging_lineitem`, `order_totals`) + xác thực SHA-256 tệp `.sql`, mỗi engine chạy trong tiến trình con độc lập với cơ chế lấy mẫu `psutil.Process.memory_info().peak_wset` giống `auditor/scale.py`.",
        "",
        "## 1. Bảng tổng hợp trung vị (3 vòng lặp)",
        "",
        "| `sf` | `orders_rows` | `lineitem_rows` | DuckDB `collect_s` | Pandas `collect_s` | Speedup (Pandas / DuckDB) | DuckDB `peak_mb` | Pandas `peak_mb` | Tỉ lệ RAM (Pandas / DuckDB) | Ghi chú |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in summary:
        pd_t = f"{r['pandas_collect_s']:.2f}s" if r["pandas_collect_s"] is not None else "—"
        sp = f"{r['speedup_x']:.2f}×" if r["speedup_x"] is not None else "—"
        pd_m = f"{r['pandas_peak_mb']:.1f} MB" if r["pandas_peak_mb"] is not None else "—"
        rm = f"{r['ram_ratio_x']:.2f}×" if r["ram_ratio_x"] is not None else "—"
        lines.append(
            f"| {r['sf']:g} | {r['orders_rows']:,} | {r['lineitem_rows']:,} "
            f"| **{r['duckdb_collect_s']:.2f}s** | {pd_t} | **{sp}** "
            f"| **{r['duckdb_peak_mb']:.1f} MB** | {pd_m} | **{rm}** | {r['pandas_note']} |"
        )

    lines += [
        "",
        "## 2. Kết quả thô từng vòng",
        "",
        "| `sf` | Engine | Lần | `collect_s` | `peak_mb` | Trạng thái |",
        "|---:|---|---:|---:|---:|---|",
    ]
    for row in raw:
        t_str = f"{row['collect_s']:.3f}s" if row["collect_s"] is not None else "—"
        m_str = f"{row['peak_mb']:.1f} MB" if row["peak_mb"] is not None else "—"
        lines.append(f"| {row['sf']:g} | `{row['engine']}` | {row['repeat']} | {t_str} | {m_str} | {row['status']} |")

    lines += [
        "",
        "## 3. Lưu ý phương pháp đo",
        "- **DuckDB** gọi trực tiếp `auditor/collect.py` (`process_run`), dùng 2 truy vấn vector hóa trên Parquet (`recompute` + 1-pass `profile`) và `DESCRIBE` đọc metadata.",
        "- **Pandas** dùng phiên bản vector hóa tốt nhất hiện có trên `pandas 3.0.6` (`pd.read_parquet` + Cython `pd.util.hash_pandas_object` + `isna().sum()`, `nunique()`, `min()`, `max()`, `sum()`), KHÔNG dùng vòng lặp dòng Python để đảm bảo so sánh công bằng.",
        "- Cả hai tiến trình đều đo `peak_wset` từ khi khởi chạy Python interpreter, nên bao gồm bộ nhớ nền của runtime + thư viện.",
        "- Dữ liệu băm của Pandas (`hash_pandas_object`) là hàm băm 64-bit nội bộ khác với `hash(concat_ws('|', ...))` của DuckDB, do đó chỉ dùng để so sánh chi phí tính toán tương đương chứ không thay thế giao thức băm của `collect.py`.",
        "",
    ]
    out_md.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--worker", nargs=2, metavar=("ENGINE", "RUN_PATH"))
    ap.add_argument("--sf", type=float, nargs="+", default=[0.017, 0.17, 1.0, 2.0])
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--out", type=Path, default=ROOT / "results")
    args = ap.parse_args()

    if args.worker:
        eng, rp = args.worker[0], Path(args.worker[1])
        dt = worker_duckdb(rp) if eng == "duckdb" else worker_pandas(rp)
        print(f"{dt:.6f}", flush=True)
        return

    import duckdb

    raw: list[dict] = []
    summary: list[dict] = []

    for sf in args.sf:
        src_db = pipeline_run.get_source(sf)
        con = duckdb.connect(str(src_db), read_only=True)
        orders_rows = con.execute("SELECT count(*) FROM orders").fetchone()[0]
        lineitem_rows = con.execute("SELECT count(*) FROM lineitem").fetchone()[0]
        con.close()

        run_id = f"baseline_sf{sf:g}".replace(".", "_")
        run_path = pipeline_run.RUNS / run_id
        print(f"\n=== sf={sf:g} (orders={orders_rows:,}, lineitem={lineitem_rows:,}) ===", flush=True)
        if run_path.exists():
            shutil.rmtree(run_path, ignore_errors=True)
        pipeline_run.run_pipeline(run_id, sf)

        try:
            duck_rows, pd_rows = [], []
            for rep in range(1, args.repeats + 1):
                dt, mb, st = run_child("duckdb", run_path, timeout_s=args.timeout)
                rec = {"sf": sf, "engine": "duckdb", "repeat": rep, "orders_rows": orders_rows, "lineitem_rows": lineitem_rows, "collect_s": dt, "peak_mb": mb, "status": st}
                raw.append(rec)
                if st == "ok":
                    duck_rows.append(rec)
                print(f"  duckdb rep {rep}: {dt}s, {mb} MB ({st})", flush=True)

            for rep in range(1, args.repeats + 1):
                dt, mb, st = run_child("pandas", run_path, timeout_s=args.timeout)
                rec = {"sf": sf, "engine": "pandas", "repeat": rep, "orders_rows": orders_rows, "lineitem_rows": lineitem_rows, "collect_s": dt, "peak_mb": mb, "status": st}
                raw.append(rec)
                if st == "ok":
                    pd_rows.append(rec)
                print(f"  pandas rep {rep}: {dt}s, {mb} MB ({st})", flush=True)
                # If pandas timed out or errored on huge sf, stop repeating that sf
                if st != "ok":
                    break

            duck_t = round(statistics.median(r["collect_s"] for r in duck_rows), 3) if duck_rows else None
            duck_m = round(statistics.median(r["peak_mb"] for r in duck_rows), 1) if duck_rows else None
            pd_t = round(statistics.median(r["collect_s"] for r in pd_rows), 3) if pd_rows else None
            pd_m = round(statistics.median(r["peak_mb"] for r in pd_rows), 1) if pd_rows else None
            speedup = round(pd_t / duck_t, 2) if (pd_t is not None and duck_t) else None
            ram_ratio = round(pd_m / duck_m, 2) if (pd_m is not None and duck_m) else None
            note = "ok" if len(pd_rows) == args.repeats else f"{len(pd_rows)}/{args.repeats} ok"

            summary.append({
                "sf": sf,
                "orders_rows": orders_rows,
                "lineitem_rows": lineitem_rows,
                "duckdb_collect_s": duck_t,
                "duckdb_peak_mb": duck_m,
                "pandas_collect_s": pd_t,
                "pandas_peak_mb": pd_m,
                "speedup_x": speedup,
                "ram_ratio_x": ram_ratio,
                "pandas_repeats": len(pd_rows),
                "pandas_note": note,
            })
        finally:
            shutil.rmtree(run_path, ignore_errors=True)

    args.out.mkdir(parents=True, exist_ok=True)
    raw_csv = args.out / "baseline_pandas_raw.csv"
    with open(raw_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=RAW_FIELDS)
        w.writeheader()
        w.writerows(raw)

    sum_csv = args.out / "baseline_pandas.csv"
    with open(sum_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(summary)

    md_path = args.out / "baseline_pandas.md"
    write_markdown(summary, raw, md_path)

    fig_path = args.out / "figures" / "baseline_pandas_duckdb.png"
    plot_comparison(summary, fig_path)

    print(f"\nSaved: {sum_csv}\nSaved: {raw_csv}\nSaved: {md_path}\nSaved: {fig_path}")


if __name__ == "__main__":
    main()
