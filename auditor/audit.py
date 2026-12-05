import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import reconcile


def run_stage(script, run_path, extra=()):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    t = time.perf_counter()
    p = subprocess.run([sys.executable, str(HERE / script), str(run_path), *extra],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    if p.returncode != 0:
        raise RuntimeError(f"{script} lỗi ở {run_path}: {(p.stdout + p.stderr).strip()[-400:]}")
    return time.perf_counter() - t


def audit_run(run_path, data_dir, skip_collect=False):
    run_path = Path(run_path)
    timing = {"run_id": run_path.name}
    t0 = time.perf_counter()
    if not skip_collect:
        timing["collect_s"] = round(run_stage("collect.py", run_path), 3)
        timing["lineage_s"] = round(run_stage("lineage.py", run_path, ["--data-dir", str(data_dir)]), 3)
    t = time.perf_counter()
    result = reconcile.reconcile(run_path)
    timing["reconcile_s"] = round(time.perf_counter() - t, 3)
    timing["total_s"] = round(time.perf_counter() - t0, 3)
    with open(run_path / "timing.json", "w", encoding="utf-8") as f:
        json.dump(timing, f, indent=2)
    return result, timing


def find_runs(folder):
    return sorted(p for p in Path(folder).iterdir() if p.is_dir() and re.fullmatch(r"r\d+", p.name))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Chạy kiểm toán trọn luồng cho run")
    parser.add_argument("run_path", type=Path, nargs="*", help="một hoặc nhiều thư mục run")
    parser.add_argument("--all", type=Path, metavar="RUNS_DIR", help="chạy mọi run trong thư mục này")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--skip-collect", action="store_true")
    args = parser.parse_args()

    runs = list(args.run_path) + (find_runs(args.all) if args.all else [])
    if not runs:
        parser.error("cần ít nhất một run hoặc --all")

    failed = skipped = 0
    totals = {"findings": 0, "high": 0, "needs_review": 0, "auto_closed": 0, "seconds": 0.0}
    for rp in runs:
        if args.skip_collect and not (rp / "evidence.json").exists():
            skipped += 1
            print(f"[BỎ QUA] {rp.name}: chưa có evidence.json")
            continue
        try:
            res, tm = audit_run(rp, args.data_dir, args.skip_collect)
        except Exception as e:
            failed += 1
            print(f"[LỖI] {rp.name}: {e}")
            continue
        s = res["summary"]
        totals["findings"] += s["total"]
        totals["high"] += s["high"]
        totals["needs_review"] += s["needs_review"]
        totals["auto_closed"] += s["auto_closed"]
        totals["seconds"] += tm["total_s"]
        print(f"[OK] {rp.name}: {s['total']} sai lệch (high {s['high']}), cần duyệt {s['needs_review']}, tự đóng {s['auto_closed']}, {tm['total_s']}s")
    done = len(runs) - failed - skipped
    print(f"Xong {done}/{len(runs)} run (bỏ qua {skipped}, lỗi {failed}). Tổng {totals['findings']} sai lệch, "
          f"high {totals['high']}, cần duyệt {totals['needs_review']}, tự đóng {totals['auto_closed']}, {totals['seconds']:.1f}s.")
    sys.exit(1 if failed else 0)
