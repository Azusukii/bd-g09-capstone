import argparse
import csv
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import duckdb
import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipelines" / "orders"))
import run  # noqa: E402

FIELDS = ["sf", "repeat", "orders_rows", "lineitem_rows", "pipeline_s",
          "collect_s", "lineage_s", "reconcile_s", "audit_s", "peak_mb"]


def count_rows(sf):
    con = duckdb.connect(str(run.get_source(sf)), read_only=True)
    orders = con.execute("SELECT count(*) FROM orders").fetchone()[0]
    lineitem = con.execute("SELECT count(*) FROM lineitem").fetchone()[0]
    con.close()
    return orders, lineitem

def proc_peak_bytes(proc):
    mi = proc.memory_info()
    return getattr(mi, "peak_wset", mi.rss)

def audit_with_memory(run_id):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as err_file:
        proc = subprocess.Popen(
            [sys.executable, str(ROOT / "auditor" / "audit.py"), str(run.RUNS / run_id)],
            cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=err_file, text=True)
        try:
            watcher = psutil.Process(proc.pid)
        except psutil.Error:
            watcher = None
        peak = 0

        def sample_peak():
            nonlocal peak
            if watcher is None:
                return
            try:
                total = proc_peak_bytes(watcher)
                for child in watcher.children(recursive=True):
                    total += proc_peak_bytes(child)
                peak = max(peak, total)
            except psutil.Error:
                pass

        sample_peak()
        while proc.poll() is None:
            sample_peak()
            time.sleep(0.01)
        err_file.seek(0)
        err = err_file.read()
    if proc.returncode != 0:
        raise RuntimeError(f"audit lỗi ở {run_id}: {err[-500:]}")
    return peak / 1024 / 1024


def measure(sf, repeat):
    run_id = f"scale_{sf:g}_{repeat}"
    t0 = time.perf_counter()
    run.run_pipeline(run_id, sf)
    pipeline_s = time.perf_counter() - t0
    peak_mb = audit_with_memory(run_id)
    timing = json.loads((run.RUNS / run_id / "timing.json").read_text(encoding="utf-8"))
    shutil.rmtree(run.RUNS / run_id, ignore_errors=True)
    return {
        "pipeline_s": round(pipeline_s, 2),
        "collect_s": timing["collect_s"],
        "lineage_s": timing["lineage_s"],
        "reconcile_s": timing["reconcile_s"],
        "audit_s": timing["total_s"],
        "peak_mb": round(peak_mb, 1),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sf", type=float, nargs="+", default=[0.017, 0.17, 1.0, 2.0])
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--out", default=str(ROOT / "results"))
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(exist_ok=True)
    raw = []
    for sf in args.sf:
        orders, lineitem = count_rows(sf)
        print(f"sf {sf:g}: {orders} orders, {lineitem} lineitem", flush=True)
        for repeat in range(1, args.repeats + 1):
            row = {"sf": sf, "repeat": repeat, "orders_rows": orders, "lineitem_rows": lineitem}
            row.update(measure(sf, repeat))
            raw.append(row)
            print(f"  lần {repeat}: audit {row['audit_s']}s, bộ nhớ {row['peak_mb']} MB", flush=True)

    with open(out / "scalability_raw.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(raw)

    summary = []
    for sf in args.sf:
        rows = [r for r in raw if r["sf"] == sf]
        item = {"sf": sf, "repeat": len(rows),
                "orders_rows": rows[0]["orders_rows"], "lineitem_rows": rows[0]["lineitem_rows"]}
        for key in FIELDS[4:]:
            item[key] = round(statistics.median(r[key] for r in rows), 2)
        summary.append(item)
    with open(out / "scalability.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(summary)

    print("\nTrung vị theo quy mô")
    print("sf      lineitem    pipeline_s audit_s   collect_s  lineage_s  reconcile_s peak_mb  rows/s")
    for s in summary:
        rps = int(s["lineitem_rows"] / s["audit_s"]) if s["audit_s"] else 0
        print(
            f"{s['sf']:<7g} {s['lineitem_rows']:<11} {s['pipeline_s']:<10} {s['audit_s']:<9} "
            f"{s['collect_s']:<10} {s['lineage_s']:<10} {s['reconcile_s']:<11} {s['peak_mb']:<8} {rps:,}"
        )
    if len(summary) > 1:
        first, last = summary[0], summary[-1]
        data_x = last["lineitem_rows"] / first["lineitem_rows"]
        time_x = last["audit_s"] / first["audit_s"] if first["audit_s"] else float("nan")
        print(f"\nDữ liệu tăng {data_x:.0f} lần, thời gian audit tăng {time_x:.1f} lần")
    print(f"Đã ghi {out / 'scalability.csv'} và {out / 'scalability_raw.csv'}")


if __name__ == "__main__":
    main()