import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
DEFAULT_SPEC = HERE.parent / "pipelines" / "orders" / "spec.yaml"
DEFAULT_RULES = HERE / "rules.yaml"

EXPECT_RE = re.compile(
    r"^rows\((\w+)\)\s*(<=|>=|==|<|>)\s*(rows|distinct)\((\w+)(?:\.(\w+))?\)$"
)
OPS = {
    "<=": lambda a, b: a <= b,
    ">=": lambda a, b: a >= b,
    "==": lambda a, b: a == b,
    "<": lambda a, b: a < b,
    ">": lambda a, b: a > b,
}


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def tables_state(evidence):
    final, raw = {}, {}
    for i, s in enumerate(evidence["steps"]):
        for j, inp in enumerate(s.get("inputs", [])):
            raw.setdefault(inp["name"], {"rows": inp["rows"], "path": f"steps[{i}].inputs[{j}]"})
        for j, o in enumerate(s.get("outputs", [])):
            rc = o.get("recomputed")
            if rc is None:
                continue
            final[o["name"]] = {
                "rows": rc["rows"],
                "schema": rc["schema"],
                "hash": rc["content_hash"],
                "profile": o.get("profile") or {},
                "step": s["step"],
                "path": f"steps[{i}].outputs[{j}]",
            }
    return final, raw


class Auditor:
    
    FINDING_FIELDS = (
        "id", "rule", "type", "step", "table", "detail",
        "evidence", "impact", "risk", "score", "status",
        "suspected_fault",
    )

    def __init__(self, run_dir, spec, rules):
        self.run_dir = Path(run_dir)
        self.run_id = self.run_dir.name
        self.spec = spec
        self.rules = rules
        self.evidence = load_json(self.run_dir / "evidence.json")
        lp = self.run_dir / "lineage.json"
        self.lineage = load_json(lp) if lp.exists() else None
        self.final, self.raw = tables_state(self.evidence)
        self.spec_steps = {s["id"]: (k, s) for k, s in enumerate(spec["steps"])}
        self.findings = []

    def rows_of(self, table):
        if table in self.final:
            return self.final[table]["rows"], f"{self.final[table]['path']}.recomputed.rows"
        if table in self.raw:
            return self.raw[table]["rows"], f"{self.raw[table]['path']}.rows"
        return None, None

    def col_stat(self, ref, stat):
        table, col = ref.split(".")
        t = self.final.get(table)
        if not t or col not in t["profile"] or stat not in t["profile"][col]:
            return None, None
        return t["profile"][col][stat], f"{t['path']}.profile.{col}.{stat}"

    def add(self, ftype, step, table, detail, evidence, ratio=None, hint=None):
        self.findings.append({
            "type": ftype, "step": step, "table": table, "detail": detail,
            "evidence": evidence, "ratio": ratio, "suspected_fault": hint,
        })

    def ev(self, path, value):
        return {"file": "evidence.json", "path": path, "value": value}

    def r01_undocumented(self):
        for i, s in enumerate(self.evidence["steps"]):
            if s["step"] not in self.spec_steps:
                tables = [o["name"] for o in s.get("outputs", [])]
                self.add("undocumented_step", s["step"], ",".join(tables),
                         f"Bước {s['step']} có chạy nhưng không khai báo trong spec.yaml, ghi vào {', '.join(tables)}.",
                         [self.ev(f"steps[{i}].step", s["step"])], None, "undocumented_step")

    def r02_lineage(self):
        if not self.lineage:
            return
        steps = {s["step"]: s for s in self.lineage.get("steps", [])}
        edges = self.lineage.get("edges", [])

        for sid, (k, st) in self.spec_steps.items():
            info = steps.get(sid, {})
            use_cols = info.get("column_lineage") == "known"

            exp_tab = {(a, b) for a in st["inputs"] for b in st["outputs"]}
            act_tab = {(e["from"], e["to"]) for e in edges
                       if e["step"] == sid and e["level"] == "table"}
            miss, extra = exp_tab - act_tab, act_tab - exp_tab

            sql_in = set(info.get("sql_inputs") or [])
            if sql_in:
                declared = set(st["inputs"])
                miss |= {(a, b) for a in declared - sql_in for b in st["outputs"]}
                extra |= {(a, b) for a in sql_in - declared for b in st["outputs"]}

            exp_col = set()
            for out, cols in (st.get("columns") or {}).items():
                for c, srcs in cols.items():
                    exp_col |= {(src, f"{out}.{c}") for src in srcs}
            act_col = {(e["from"], e["to"]) for e in edges
                       if e["step"] == sid and e["level"] == "column"}
            if use_cols:
                miss |= exp_col - act_col
                extra |= act_col - exp_col

            if not (miss or extra):
                continue

            parts = []
            if miss:
                parts.append("thiếu " + ", ".join(f"{a}->{b}" for a, b in sorted(miss)))
            if extra:
                parts.append("thừa " + ", ".join(f"{a}->{b}" for a, b in sorted(extra)))

            total = len(exp_tab) + (len(exp_col) if use_cols else 0)
            ratio = (len(miss) + len(extra)) / max(1, total)

            self.add("lineage_mismatch", sid, ",".join(st["outputs"]),
                     f"Lineage bước {sid} khác khai báo: " + "; ".join(parts) + ".",
                     [{"file": "lineage.json", "path": "edges", "value": len(edges)},
                      {"file": "spec.yaml", "path": f"steps[{k}].columns"}],
                     ratio, None)

    def r03_sql(self):
        for i, s in enumerate(self.evidence["steps"]):
            if not s.get("sql_verified", False):
                self.add("sql_unverified", s["step"], ",".join(o["name"] for o in s.get("outputs", [])),
                         f"File SQL của bước {s['step']} không khớp SHA-256 trong nhật ký.",
                         [self.ev(f"steps[{i}].sql_verified", False)], None, None)

    def r04_schema(self):
        for sid, (k, st) in self.spec_steps.items():
            for table, declared in (st.get("schema") or {}).items():
                t = self.final.get(table)
                if not t:
                    continue
                diff = [f"{c}: {declared.get(c, 'không có')} thành {t['schema'].get(c, 'không có')}"
                        for c in sorted(set(declared) | set(t["schema"]))
                        if declared.get(c) != t["schema"].get(c)]
                if diff:
                    ratio = len(diff) / max(1, len(declared))
                    self.add("schema_drift", sid, table,
                             f"Schema {table} khác spec: " + ", ".join(diff) + ".",
                             [self.ev(f"{t['path']}.recomputed.schema", t["schema"]),
                              {"file": "spec.yaml", "path": f"steps[{k}].schema.{table}"}],
                             ratio, "schema_change")

    def r05_expect(self):
        for sid, (k, st) in self.spec_steps.items():
            text = st.get("expect")
            m = EXPECT_RE.match(text.strip()) if text else None
            if not m:
                continue
            t1, op, kind, t2, col = m.groups()
            a, pa = self.rows_of(t1)
            if kind == "rows":
                b, pb = self.rows_of(t2)
            else:
                b, pb = self.col_stat(f"{t2}.{col}", "distinct_count")
            if a is None or b is None or OPS[op](a, b):
                continue
            ratio = abs(a - b) / b if b else 1.0
            hint = "drop_rows" if a < b else "duplicate_rows"
            self.add("expectation_violated", sid, t1,
                     f"{t1} có {a} dòng, spec yêu cầu {text} (giá trị vế phải {b}). Lệch {ratio:.2%}.",
                     [self.ev(pa, a), self.ev(pb, b), {"file": "spec.yaml", "path": f"steps[{k}].expect"}],
                     ratio, hint)

    def r06_keys(self):
        for table, col in (self.rules.get("unique_keys") or {}).items():
            t = self.final.get(table)
            if not t or col not in t["profile"]:
                continue
            d = t["profile"][col]["distinct_count"]
            if d < t["rows"]:
                ratio = (t["rows"] - d) / t["rows"]
                self.add("duplicate_key", t["step"], table,
                         f"{table} có {t['rows']} dòng nhưng chỉ {d} giá trị {col} khác nhau ({t['rows'] - d} dòng trùng khóa).",
                         [self.ev(f"{t['path']}.recomputed.rows", t["rows"]),
                          self.ev(f"{t['path']}.profile.{col}.distinct_count", d)],
                         ratio, "duplicate_rows")

    def r07_hash(self):
        for i, s in enumerate(self.evidence["steps"]):
            for j, o in enumerate(s.get("outputs", [])):
                rc, rp = o.get("recomputed"), o.get("reported")
                if rc and rp and rc["content_hash"] != rp["content_hash"]:
                    self.add("hash_mismatch", s["step"], o["name"],
                             f"Hash {o['name']} pipeline báo {rp['content_hash']}, tính lại từ file ra {rc['content_hash']}"
                             f" (số dòng báo {rp['rows']}, tính lại {rc['rows']}).",
                             [self.ev(f"steps[{i}].outputs[{j}].reported.content_hash", rp["content_hash"]),
                              self.ev(f"steps[{i}].outputs[{j}].recomputed.content_hash", rc["content_hash"])],
                             None, "hash_mismatch")

    def r08_conservation(self):
        for rule in self.rules.get("conservation") or []:
            l, pl = self.col_stat(rule["left"], "sum")
            r, pr = self.col_stat(rule["right"], "sum")
            if l is None or r is None or not r:
                continue
            rel = abs(l - r) / abs(r)
            if rel > rule["tolerance"]:
                table = rule["left"].split(".")[0]
                self.add("conservation_violated", self.final[table]["step"], table,
                         f"Tổng {rule['left']} = {l:.2f} khác tổng {rule['right']} = {r:.2f}. Lệch {rel:.2%}.",
                         [self.ev(pl, l), self.ev(pr, r)], rel,
                         "drop_rows" if l < r else "duplicate_rows")

    def r09_range(self):
        for rule in self.rules.get("ranges") or []:
            n, pn = self.col_stat(rule["numerator"], "sum")
            d, pd = self.col_stat(rule["denominator"], "sum")
            if n is None or not d:
                continue
            q = n / d
            if not rule["min"] <= q <= rule["max"]:
                table = rule["numerator"].split(".")[0]
                edge = rule["min"] if q < rule["min"] else rule["max"]
                ratio = abs(q - edge) / edge if edge else abs(q - edge)
                self.add("value_out_of_range", self.final[table]["step"], table,
                         f"Tỉ số {rule['numerator']} / {rule['denominator']} = {q:.4f}, ngoài khoảng {rule['min']} đến {rule['max']}.",
                         [self.ev(pn, n), self.ev(pd, d)], ratio, None)

    def score(self):
        weights = {r["type"]: r["weight"] for r in self.rules["rules"]}
        rule_ids = {r["type"]: r["id"] for r in self.rules["rules"]}
        th = self.rules["thresholds"]
        cap = self.rules["impact_cap"]
        imp = self.rules["step_importance"]
        always = set(self.rules.get("always_review", []))            # luôn ở mức high
        never_close = always | set(self.rules.get("never_auto_close", []))
        for f in self.findings:
            impact = 1.0 if f["ratio"] is None else min(1.0, f["ratio"] / cap)
            s = weights[f["type"]] * (0.2 + 0.8 * impact) * imp.get(f["step"], imp["default"])
            if f["type"] in always:
                s = max(s, th["high"])
            f["rule"] = rule_ids[f["type"]]
            f["impact"] = round(impact, 3)
            f["score"] = round(s, 3)
            f["risk"] = "high" if s >= th["high"] else ("medium" if s >= th["low"] else "low")
            f["status"] = ("auto_closed"
                           if f["risk"] == "low" and f["type"] not in never_close
                           else "needs_review")
            
    def run(self):
        rules = (self.r01_undocumented, self.r02_lineage, self.r03_sql, self.r04_schema,
                 self.r05_expect, self.r06_keys, self.r07_hash, self.r08_conservation,
                 self.r09_range)
        for check in rules:
            check()

        self.score()
        self.findings.sort(key=lambda f: -f["score"])
        for n, f in enumerate(self.findings, 1):
            f["id"] = f"{self.run_id}-F{n:02d}"

        findings = [{k: f[k] for k in self.FINDING_FIELDS} for f in self.findings]

        def count(key, value):
            return sum(1 for f in findings if f[key] == value)

        return {
            "run_id": self.run_id,
            "audited_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "findings": findings,
            "summary": {
                "total": len(findings),
                "high": count("risk", "high"),
                "medium": count("risk", "medium"),
                "low": count("risk", "low"),
                "auto_closed": count("status", "auto_closed"),
                "needs_review": count("status", "needs_review"),
            },
        }


def reconcile(run_dir, spec_path=DEFAULT_SPEC, rules_path=DEFAULT_RULES):
    with open(spec_path, "r", encoding="utf-8") as f:
        spec = yaml.safe_load(f)
    with open(rules_path, "r", encoding="utf-8") as f:
        rules = yaml.safe_load(f)
    result = Auditor(run_dir, spec, rules).run()
    with open(Path(run_dir) / "findings.json", "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Đối chiếu bằng chứng của run với spec và luật")
    parser.add_argument("run_path", type=Path)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC)
    parser.add_argument("--rules", type=Path, default=DEFAULT_RULES)
    args = parser.parse_args()
    if not (args.run_path / "evidence.json").exists():
        print(f"Lỗi: chưa có {args.run_path / 'evidence.json'}, chạy collect.py trước")
        sys.exit(1)
    res = reconcile(args.run_path, args.spec, args.rules)
    s = res["summary"]
    print(f"[OK] {res['run_id']}: {s['total']} sai lệch (high {s['high']}, medium {s['medium']}, low {s['low']}), ghi findings.json")
