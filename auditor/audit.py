import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import collect
import lineage
import reconcile


def audit_run(run_path, data_dir, skip_collect=False):
    run_path = Path(run_path)
    timing_path = run_path / "timing.json"
    timing = {"run_id": run_path.name}
    if skip_collect and timing_path.exists():
        timing.update(json.loads(timing_path.read_text(encoding="utf-8")))
    t0 = time.perf_counter()
    if not skip_collect:
        t = time.perf_counter()
        collect.process_run(run_path)
        timing["collect_s"] = round(time.perf_counter() - t, 4)
        t = time.perf_counter()
        lineage.process_run(run_path, Path(data_dir))
        timing["lineage_s"] = round(time.perf_counter() - t, 4)
    t = time.perf_counter()
    result = reconcile.reconcile(run_path)
    timing["reconcile_s"] = round(time.perf_counter() - t, 4)
    if skip_collect and "collect_s" in timing and "lineage_s" in timing:
        timing["total_s"] = round(
            timing["collect_s"] + timing["lineage_s"] + timing["reconcile_s"], 4
        )
    else:
        timing["total_s"] = round(time.perf_counter() - t0, 4)
    with open(timing_path, "w", encoding="utf-8") as f:
        json.dump(timing, f, indent=2)
    return result, timing


def find_runs(folder):
    root = Path(folder)
    if not root.exists():
        return []
    return sorted(
        p for p in root.iterdir()
        if p.is_dir() and re.fullmatch(r"r\d+", p.name)
    )


def is_done(run_path):
    events_path = run_path / "events.jsonl"
    if not events_path.exists():
        return False
    try:
        lines = events_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    for line in lines:
        if not line.strip():
            continue
        try:
            if json.loads(line).get("event") == "DONE":
                return True
        except json.JSONDecodeError:
            continue
    return False


def events_mtime(run_path):
    try:
        return (run_path / "events.jsonl").stat().st_mtime_ns
    except OSError:
        return None


def _audit_worker(task):
    rp_str, data_dir_str, skip_collect = task
    rp = Path(rp_str)
    try:
        res, tm = audit_run(rp, Path(data_dir_str), skip_collect)
        return rp.name, res, tm, None
    except (Exception, SystemExit) as e:
        return rp.name, None, None, str(e)


def watch_runs(folder, data_dir, interval=2.0):
    print(f"Đang theo dõi {folder} (mỗi {interval:g}s, Ctrl+C để dừng)...", flush=True)
    failed = {}
    try:
        while True:
            for rp in find_runs(folder):
                if (rp / "findings.json").exists():
                    failed.pop(rp.name, None)
                    continue
                if not is_done(rp):
                    continue
                mtime = events_mtime(rp)
                if mtime is None or failed.get(rp.name) == mtime:
                    continue
                try:
                    res, tm = audit_run(rp, data_dir, skip_collect=False)
                except (Exception, SystemExit) as e:
                    failed[rp.name] = mtime
                    print(f"[LỖI] {rp.name}: {e}", flush=True)
                    continue
                failed.pop(rp.name, None)
                s = res["summary"]
                print(
                    f"[OK] {rp.name}: {s['total']} sai lệch (high {s['high']}), "
                    f"cần duyệt {s['needs_review']}, tự đóng {s['auto_closed']}, {tm['total_s']}s",
                    flush=True,
                )
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\nĐã dừng theo dõi.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Chạy kiểm toán trọn luồng cho run")
    parser.add_argument("run_path", type=Path, nargs="*", help="một hoặc nhiều thư mục run")
    parser.add_argument("--all", type=Path, metavar="RUNS_DIR", help="chạy mọi run trong thư mục này")
    parser.add_argument("--watch", type=Path, metavar="RUNS_DIR", help="theo dõi và tự kiểm toán run mới")
    parser.add_argument("--interval", type=float, default=2.0, help="chu kỳ quét khi dùng --watch (giây)")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--skip-collect", action="store_true")
    parser.add_argument("--workers", type=int, default=1, help="số worker chạy song song theo run_id (mặc định 1)")
    args = parser.parse_args()

    if args.workers < 1:
        parser.error("--workers phải >= 1")

    if args.watch:
        watch_runs(args.watch, args.data_dir, args.interval)
        sys.exit(0)

    runs = list(args.run_path) + (find_runs(args.all) if args.all else [])
    if not runs:
        parser.error("cần ít nhất một run, --all hoặc --watch")

    failed = skipped = 0
    totals = {"findings": 0, "high": 0, "needs_review": 0, "auto_closed": 0, "seconds": 0.0}
    t_wall = time.perf_counter()

    if args.workers == 1 or len(runs) <= 1:
        for rp in runs:
            if args.skip_collect and not (rp / "evidence.json").exists():
                skipped += 1
                print(f"[BỎ QUA] {rp.name}: chưa có evidence.json")
                continue
            try:
                res, tm = audit_run(rp, args.data_dir, args.skip_collect)
            except (Exception, SystemExit) as e:
                failed += 1
                print(f"[LỖI] {rp.name}: {e}")
                continue
            s = res["summary"]
            totals["findings"] += s["total"]
            totals["high"] += s["high"]
            totals["needs_review"] += s["needs_review"]
            totals["auto_closed"] += s["auto_closed"]
            totals["seconds"] += tm["total_s"]
            print(
                f"[OK] {rp.name}: {s['total']} sai lệch (high {s['high']}), "
                f"cần duyệt {s['needs_review']}, tự đóng {s['auto_closed']}, {tm['total_s']}s"
            )
        wall_s = time.perf_counter() - t_wall
        done = len(runs) - failed - skipped
        print(
            f"Xong {done}/{len(runs)} run (bỏ qua {skipped}, lỗi {failed}). Tổng {totals['findings']} sai lệch, "
            f"high {totals['high']}, cần duyệt {totals['needs_review']}, tự đóng {totals['auto_closed']}, {totals['seconds']:.2f}s."
        )
    else:
        runnable = []
        for rp in runs:
            if args.skip_collect and not (rp / "evidence.json").exists():
                skipped += 1
                print(f"[BỎ QUA] {rp.name}: chưa có evidence.json")
            else:
                runnable.append(rp)
        max_workers = min(args.workers, max(1, len(runnable)))
        if runnable:
            tasks = [(str(rp), str(args.data_dir), args.skip_collect) for rp in runnable]
            with ProcessPoolExecutor(max_workers=max_workers) as pool:
                for name, res, tm, err in pool.map(_audit_worker, tasks):
                    if err is not None:
                        failed += 1
                        print(f"[LỖI] {name}: {err}")
                        continue
                    s = res["summary"]
                    totals["findings"] += s["total"]
                    totals["high"] += s["high"]
                    totals["needs_review"] += s["needs_review"]
                    totals["auto_closed"] += s["auto_closed"]
                    totals["seconds"] += tm["total_s"]
                    print(
                        f"[OK] {name}: {s['total']} sai lệch (high {s['high']}), "
                        f"cần duyệt {s['needs_review']}, tự đóng {s['auto_closed']}, {tm['total_s']}s"
                    )
        wall_s = time.perf_counter() - t_wall
        done = len(runs) - failed - skipped
        print(
            f"Xong {done}/{len(runs)} run (bỏ qua {skipped}, lỗi {failed}). Tổng {totals['findings']} sai lệch, "
            f"high {totals['high']}, cần duyệt {totals['needs_review']}, tự đóng {totals['auto_closed']}, "
            f"thực tế {wall_s:.2f}s (cộng dồn {totals['seconds']:.2f}s, {max_workers} workers)."
        )
    sys.exit(1 if failed else 0)