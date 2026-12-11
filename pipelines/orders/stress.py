import argparse
import hashlib
import json
import sys
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import inject
import run

NEW_TOTALS_SQL = (
    "CREATE OR REPLACE TABLE order_totals AS\n"
    "SELECT o.o_orderkey, SUM(CAST(o.o_totalprice AS DOUBLE)) AS total_price\n"
    "FROM staging_orders o\n"
    "JOIN staging_lineitem l ON l.l_orderkey = o.o_orderkey\n"
    "GROUP BY o.o_orderkey;\n"
)


def update_event(run_dir, step_name, updater):
    events_path = run_dir / "events.jsonl"
    lines = events_path.read_text(encoding="utf-8").splitlines()
    out_lines = []
    for line in lines:
        if not line.strip():
            continue
        ev = json.loads(line)
        if ev.get("event") == "COMPLETE" and ev.get("step") == step_name:
            updater(ev)
        out_lines.append(json.dumps(ev, ensure_ascii=False))
    events_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")


def build_stress_runs():
    entries = []

    run.run_pipeline("r0301", 0.01, None)
    sql_path = run.RUNS / "r0301" / "steps" / "stage_orders.sql"
    sql_path.write_bytes(sql_path.read_bytes() + b"\n-- tampered\n")
    entries.append({
        "run_id": "r0301",
        "fault": "sql_unverified",
        "step": "stage_orders",
        "params": {},
    })

    run.run_pipeline("r0302", 0.01, None)
    totals_sql_path = run.RUNS / "r0302" / "steps" / "totals.sql"
    new_bytes = NEW_TOTALS_SQL.encode("utf-8")
    totals_sql_path.write_bytes(new_bytes)
    new_sha = hashlib.sha256(new_bytes).hexdigest()
    update_event(run.RUNS / "r0302", "totals", lambda ev: ev.__setitem__("sql_sha256", new_sha))
    entries.append({
        "run_id": "r0302",
        "fault": "lineage_mismatch",
        "step": "totals",
        "params": {"changed_column": "order_totals.total_price"},
    })

    run.run_pipeline("r0303", 0.01, inject.build_fault("drop_rows", step="stage_lineitem", ratio=0.02))
    entries.append({
        "run_id": "r0303",
        "fault": "drop_rows",
        "step": "stage_lineitem",
        "params": {"ratio": 0.02},
    })

    run.run_pipeline("r0304", 0.01, inject.build_fault("duplicate_rows", step="stage_lineitem", ratio=0.02))
    entries.append({
        "run_id": "r0304",
        "fault": "duplicate_rows",
        "step": "stage_lineitem",
        "params": {"ratio": 0.02},
    })

    run.run_pipeline("r0305", 0.01, inject.build_fault("schema_change", step="stage_lineitem"))
    pq_305 = run.RUNS / "r0305" / "tables" / "order_totals.parquet"
    con = duckdb.connect()
    con.execute(f"CREATE TABLE order_totals AS SELECT * FROM read_parquet('{pq_305.as_posix()}')")
    con.execute('DELETE FROM "order_totals" WHERE hash("o_orderkey") % 10000 < 200')
    new_stat = run.stats(con, "order_totals", with_schema=True)
    con.execute(f"COPY \"order_totals\" TO '{pq_305.as_posix()}' (FORMAT PARQUET)")
    con.close()
    update_event(run.RUNS / "r0305", "totals", lambda ev: ev.__setitem__("outputs", [new_stat]))
    entries.append({
        "run_id": "r0305",
        "fault": "schema_change",
        "step": "stage_lineitem",
        "params": {
            "column": "l_extendedprice",
            "to": "VARCHAR",
            "secondary_fault": "drop_rows",
            "secondary_step": "totals",
            "ratio": 0.02,
        },
    })

    run.run_pipeline("r0306", 0.01, inject.build_fault("undocumented_step", step="stage_orders"))
    pq_306 = run.RUNS / "r0306" / "tables" / "staging_orders.parquet"
    con = duckdb.connect()
    con.execute(f"CREATE TABLE staging_orders AS SELECT * FROM read_parquet('{pq_306.as_posix()}')")
    inject.tamper(con, inject.build_fault("hash_mismatch", step="stage_orders", ratio=0.01), "staging_orders")
    con.execute(f"COPY \"staging_orders\" TO '{pq_306.as_posix()}' (FORMAT PARQUET)")
    con.close()
    entries.append({
        "run_id": "r0306",
        "fault": "undocumented_step",
        "step": "stage_orders",
        "params": {"secondary_fault": "hash_mismatch", "ratio": 0.01},
    })

    run.run_pipeline("r0307", 0.02, None)
    entries.append({
        "run_id": "r0307",
        "fault": "none",
        "params": {"sf": 0.02},
    })

    run.run_pipeline("r0308", 0.05, None)
    entries.append({
        "run_id": "r0308",
        "fault": "none",
        "params": {"sf": 0.05},
    })

    entries.sort(key=lambda r: r["run_id"])
    return entries


def main():
    ap = argparse.ArgumentParser(description="Sinh bộ kiểm thử ca biên stress (r0301-r0308)")
    ap.add_argument("--out", type=Path, default=ROOT / "runs" / "ground_truth_stress.json")
    args = ap.parse_args()

    entries = build_stress_runs()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    for e in entries:
        print(e["run_id"], e["fault"], e.get("step", "-"))
    print(f"Đã ghi {args.out}")


if __name__ == "__main__":
    main()
