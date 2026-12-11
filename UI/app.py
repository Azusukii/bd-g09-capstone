from __future__ import annotations

import json
import math
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st
import yaml

ROOT = Path(__file__).resolve().parent.parent
RUNS_DIR = ROOT / "runs"
SPEC_PATH = ROOT / "pipelines" / "orders" / "spec.yaml"

RISK_ORDER = ["high", "medium", "low"]
RISK_LABELS = {
    "high": "Cao (high)",
    "medium": "Trung bình (medium)",
    "low": "Thấp (low)",
}
RISK_SHORT = {
    "high": "Cao",
    "medium": "Trung bình",
    "low": "Thấp",
}

STATUS_ORDER = ["needs_review", "auto_closed", "confirmed", "dismissed"]
STATUS_LABELS = {
    "needs_review": "Chờ duyệt",
    "auto_closed": "Tự đóng",
    "confirmed": "Đã xác nhận",
    "dismissed": "Đã bác bỏ",
}

VALID_DECISIONS = {"confirmed", "dismissed"}
PATH_TOKEN_RE = re.compile(r"([^[.\]]+)|\[(\d+)\]")
_MISSING = object()


def load_json_file(path: Path) -> tuple[Any | None, str | None]:
    if not path.exists():
        return None, None
    try:
        text = path.read_text(encoding="utf-8")
        return json.loads(text), None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, str(exc)


def load_yaml_file(path: Path) -> tuple[Any | None, str | None]:
    if not path.exists():
        return None, None
    try:
        text = path.read_text(encoding="utf-8")
        return yaml.safe_load(text), None
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        return None, str(exc)


def load_reviews(run_dir: Path) -> tuple[list[dict[str, Any]], str | None]:
    path = run_dir / "reviews.json"
    if not path.exists():
        return [], None

    data, err = load_json_file(path)
    if err is not None:
        return [], f"Không đọc được reviews.json: {err}"
    if not isinstance(data, list):
        return [], "reviews.json phải là danh sách JSON (list)."

    for idx, item in enumerate(data):
        if not isinstance(item, dict):
            return [], f"Bản ghi thứ {idx} trong reviews.json không phải object."
        finding_id = item.get("finding_id")
        decision = item.get("decision")
        if not isinstance(finding_id, str) or not finding_id.strip():
            return [], f"Bản ghi thứ {idx} thiếu finding_id hợp lệ."
        if decision not in VALID_DECISIONS:
            return [], f"Bản ghi thứ {idx} có decision không hợp lệ: {decision!r}."
        if "reviewer" in item and not isinstance(item["reviewer"], str):
            return [], f"Bản ghi thứ {idx} có reviewer không hợp lệ."

    return data, None


def latest_reviews_map(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    latest: dict[str, dict[str, Any]] = {}
    for rec in records:
        latest[rec["finding_id"]] = rec
    return latest


def append_review(
    run_dir: Path,
    finding_id: str,
    decision: str,
    reviewer: str,
    note: str = "",
) -> dict[str, Any]:
    if decision not in VALID_DECISIONS:
        raise ValueError(f"Quyết định không hợp lệ: {decision!r}")
    reviewer_clean = reviewer.strip()
    if not reviewer_clean:
        raise ValueError("Tên người duyệt không được để trống.")

    records, err = load_reviews(run_dir)
    if err is not None:
        raise ValueError(f"Từ chối ghi đè reviews.json đang hỏng: {err}")

    record = {
        "run_id": run_dir.name,
        "finding_id": finding_id,
        "decision": decision,
        "reviewer": reviewer_clean,
        "reviewed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "note": note.strip(),
    }
    updated = [*records, record]

    target = run_dir / "reviews.json"
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=run_dir,
            prefix=".reviews.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)
            json.dump(updated, tmp, ensure_ascii=False, indent=2)
            tmp.write("\n")
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise

    return record


def effective_status(finding: dict[str, Any], latest_reviews: dict[str, dict[str, Any]]) -> str:
    fid = finding.get("id", "")
    if fid in latest_reviews:
        return latest_reviews[fid]["decision"]
    return finding.get("status") or "needs_review"


def resolve_evidence_path(evidence_data: Any, path_expr: str) -> Any:
    if evidence_data is None or not path_expr:
        return _MISSING

    tokens = [
        int(idx_str) if idx_str else key_str
        for key_str, idx_str in PATH_TOKEN_RE.findall(path_expr)
    ]
    if not tokens:
        return _MISSING

    cur = evidence_data
    for tok in tokens:
        if isinstance(tok, int):
            if isinstance(cur, list) and 0 <= tok < len(cur):
                cur = cur[tok]
            else:
                return _MISSING
        else:
            if isinstance(cur, dict) and tok in cur:
                cur = cur[tok]
            elif (
                isinstance(cur, dict)
                and isinstance(cur.get("recomputed"), dict)
                and tok in cur["recomputed"]
            ):
                cur = cur["recomputed"][tok]
            else:
                return _MISSING
    return cur


def values_match(expected: Any, actual: Any) -> bool:
    if isinstance(expected, bool) or isinstance(actual, bool):
        return type(expected) is type(actual) and expected == actual
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        return math.isclose(float(expected), float(actual), rel_tol=1e-9, abs_tol=1e-9)
    return expected == actual


def format_value(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, (dict, list)):
        return json.dumps(val, ensure_ascii=False)
    return str(val)


def verify_evidence_item(
    ev: dict[str, Any],
    evidence_data: Any | None,
    evidence_error: str | None = None,
    spec_data: Any | None = None,
    spec_error: str | None = None,
    lineage_data: Any | None = None,
    lineage_error: str | None = None,
) -> dict[str, str]:
    file_name = str(ev.get("file", "—"))
    path_expr = str(ev.get("path", "—"))
    has_expected = "value" in ev
    expected_str = format_value(ev["value"]) if has_expected else "—"

    sources = {
        "evidence.json": (evidence_data, evidence_error),
        "spec.yaml": (spec_data, spec_error),
        "lineage.json": (lineage_data, lineage_error),
    }

    if file_name not in sources:
        return {
            "File": file_name,
            "Đường dẫn": path_expr,
            "Giá trị phát hiện": expected_str,
            "Giá trị trong file": "—",
            "Đối chiếu": "—",
        }

    target_data, target_err = sources[file_name]
    if target_err is not None:
        return {
            "File": file_name,
            "Đường dẫn": path_expr,
            "Giá trị phát hiện": expected_str,
            "Giá trị trong file": f"Lỗi đọc file: {target_err}",
            "Đối chiếu": "Lệch",
        }

    if target_data is None:
        return {
            "File": file_name,
            "Đường dẫn": path_expr,
            "Giá trị phát hiện": expected_str,
            "Giá trị trong file": f"Không có {file_name}",
            "Đối chiếu": "Lệch",
        }

    actual = resolve_evidence_path(target_data, path_expr)
    if actual is _MISSING:
        return {
            "File": file_name,
            "Đường dẫn": path_expr,
            "Giá trị phát hiện": expected_str,
            "Giá trị trong file": "Không tìm thấy đường dẫn",
            "Đối chiếu": "Lệch",
        }

    if (
        has_expected
        and isinstance(actual, list)
        and isinstance(ev["value"], int)
        and not isinstance(ev["value"], bool)
    ):
        actual_str = f"{len(actual)} phần tử"
        status_str = "Khớp" if len(actual) == ev["value"] else "Lệch"
    elif not has_expected:
        actual_str = format_value(actual)
        status_str = "Tìm thấy"
    else:
        actual_str = format_value(actual)
        status_str = "Khớp" if values_match(ev["value"], actual) else "Lệch"

    return {
        "File": file_name,
        "Đường dẫn": path_expr,
        "Giá trị phát hiện": expected_str,
        "Giá trị trong file": actual_str,
        "Đối chiếu": status_str,
    }


def _escape_md(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def build_report_md(
    selected_id: str,
    findings_data: dict[str, Any],
    findings: list[dict[str, Any]],
    latest_reviews: dict[str, dict[str, Any]],
    lineage_data: dict[str, Any] | None,
) -> str:
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    audited_at = findings_data.get("audited_at", "—")

    risk_counts = {r: 0 for r in RISK_ORDER}
    status_counts = {s: 0 for s in STATUS_ORDER}
    for f in findings:
        r = str(f.get("risk", ""))
        if r in risk_counts:
            risk_counts[r] += 1
        st_code = effective_status(f, latest_reviews)
        status_counts[st_code] = status_counts.get(st_code, 0) + 1

    lines = [
        f"# Báo cáo kiểm toán — Run `{selected_id}`",
        "",
        f"- **Thời điểm kiểm toán:** {audited_at}",
        f"- **Thời điểm xuất báo cáo:** {now_utc}",
        f"- **Tổng số sai lệch:** {len(findings)}",
        "",
        "## 1. Tóm tắt theo mức rủi ro và trạng thái",
        "",
        "| Hạng mục | Số lượng |",
        "|---|---:|",
        f"| Rủi ro Cao (high) | {risk_counts['high']} |",
        f"| Rủi ro Trung bình (medium) | {risk_counts['medium']} |",
        f"| Rủi ro Thấp (low) | {risk_counts['low']} |",
        f"| Chờ duyệt | {status_counts['needs_review']} |",
        f"| Tự đóng | {status_counts['auto_closed']} |",
        f"| Đã xác nhận | {status_counts['confirmed']} |",
        f"| Đã bác bỏ | {status_counts['dismissed']} |",
        "",
        "## 2. Danh sách sai lệch và quyết định duyệt",
        "",
    ]

    if not findings:
        lines.append("Run này không có sai lệch nào.")
        lines.append("")
    else:
        lines.append(
            "| Mã | Luật | Loại | Bước | Bảng | Tác động | Rủi ro | Điểm | Trạng thái | Người duyệt | Thời gian duyệt | Ghi chú | Mô tả |"
        )
        lines.append("|---|---|---|---|---|---:|---|---:|---|---|---|---|---|")
        for f in findings:
            fid = str(f.get("id", "—"))
            rule_txt = str(f.get("rule") or "—")
            st_code = effective_status(f, latest_reviews)
            rec = latest_reviews.get(fid)
            reviewer_txt = rec.get("reviewer") or "—" if rec else "—"
            reviewed_at_txt = rec.get("reviewed_at") or "—" if rec else "—"
            note_txt = rec.get("note") or "—" if rec else "—"
            impact_val = f.get("impact")
            impact_txt = f"{impact_val:.3f}" if isinstance(impact_val, (int, float)) else "—"
            score_val = f.get("score")
            score_txt = f"{score_val:.3f}" if isinstance(score_val, (int, float)) else "—"
            lines.append(
                "| "
                + " | ".join(
                    [
                        _escape_md(fid),
                        _escape_md(rule_txt),
                        _escape_md(f.get("type", "—")),
                        _escape_md(f.get("step", "—")),
                        _escape_md(f.get("table", "—")),
                        impact_txt,
                        _escape_md(RISK_SHORT.get(str(f.get("risk", "")), f.get("risk", "—"))),
                        score_txt,
                        _escape_md(STATUS_LABELS.get(st_code, st_code)),
                        _escape_md(reviewer_txt),
                        _escape_md(reviewed_at_txt),
                        _escape_md(note_txt),
                        _escape_md(f.get("detail", "")),
                    ]
                )
                + " |"
            )

        lines.append("")
        lines.append("### Bằng chứng chi tiết")
        lines.append("")
        for f in findings:
            fid = str(f.get("id", "—"))
            rule_part = f"luật `{f['rule']}`, " if f.get("rule") else ""
            lines.append(f"- **`{fid}`** ({rule_part}`{f.get('type', '—')}`, bước `{f.get('step', '—')}`):")
            ev_list = f.get("evidence") or []
            if not ev_list:
                lines.append("  - Không có bằng chứng đính kèm.")
            else:
                for ev in ev_list:
                    val_part = f" = `{format_value(ev['value'])}`" if "value" in ev else ""
                    lines.append(
                        f"  - `{ev.get('file', '—')}` → `{ev.get('path', '—')}`{val_part}"
                    )
        lines.append("")

    lines.append("## 3. Lineage dữ liệu")
    lines.append("")
    if not isinstance(lineage_data, dict):
        lines.append("Run này không có dữ liệu `lineage.json`.")
        lines.append("")
    else:
        edges = lineage_data.get("edges") or []
        table_edges = [e for e in edges if e.get("level") == "table"]
        col_edges = [e for e in edges if e.get("level") == "column"]
        steps_info = lineage_data.get("steps") or []

        lines.append("### Cạnh mức bảng")
        lines.append("")
        if table_edges:
            lines.append("| Nguồn | Đích | Bước |")
            lines.append("|---|---|---|")
            for e in table_edges:
                lines.append(
                    f"| `{_escape_md(e.get('from', '—'))}` | `{_escape_md(e.get('to', '—'))}` | `{_escape_md(e.get('step', '—'))}` |"
                )
        else:
            lines.append("Không có cạnh mức bảng.")
        lines.append("")

        lines.append("### Cạnh mức cột")
        lines.append("")
        if col_edges:
            lines.append("| Nguồn | Đích | Bước |")
            lines.append("|---|---|---|")
            for e in col_edges:
                lines.append(
                    f"| `{_escape_md(e.get('from', '—'))}` | `{_escape_md(e.get('to', '—'))}` | `{_escape_md(e.get('step', '—'))}` |"
                )
        else:
            lines.append("Không có cạnh mức cột.")
        lines.append("")

        if steps_info:
            lines.append("### Trạng thái lineage mức cột từng bước")
            lines.append("")
            lines.append("| Bước | Trạng thái | Lý do |")
            lines.append("|---|---|---|")
            for s in steps_info:
                lines.append(
                    f"| `{_escape_md(s.get('step', '—'))}` | `{_escape_md(s.get('column_lineage', '—'))}` | {_escape_md(s.get('reason') or '—')} |"
                )
            lines.append("")

    return "\n".join(lines)


def _escape_dot(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def build_table_lineage_dot(lineage: dict[str, Any], finding_steps: set[str]) -> str | None:
    table_nodes: list[str] = []
    seen_nodes: set[str] = set()

    for node in lineage.get("nodes", []):
        if node.get("type") == "table":
            nid = str(node["id"])
            if nid not in seen_nodes:
                seen_nodes.add(nid)
                table_nodes.append(nid)

    table_edges = [
        e for e in lineage.get("edges", []) if e.get("level") == "table" and "from" in e and "to" in e
    ]
    for edge in table_edges:
        for endpoint in (str(edge["from"]), str(edge["to"])):
            if endpoint not in seen_nodes:
                seen_nodes.add(endpoint)
                table_nodes.append(endpoint)

    if not table_nodes and not table_edges:
        return None

    lines = [
        "digraph lineage {",
        "  rankdir=LR;",
        '  node [shape=box, style="rounded,filled", fillcolor="#f8fafc", '
        'color="#64748b", fontname="sans-serif", fontsize=11];',
        '  edge [fontname="sans-serif", fontsize=10];',
    ]

    for nid in table_nodes:
        esc = _escape_dot(nid)
        lines.append(f'  "{esc}";')

    for edge in table_edges:
        src = _escape_dot(str(edge["from"]))
        dst = _escape_dot(str(edge["to"]))
        step = str(edge.get("step", ""))
        esc_step = _escape_dot(step)
        if step in finding_steps:
            attrs = f'label="{esc_step}", color="#dc2626", fontcolor="#dc2626", penwidth=2.5'
        else:
            attrs = f'label="{esc_step}", color="#475569", fontcolor="#334155", penwidth=1.3'
        lines.append(f'  "{src}" -> "{dst}" [{attrs}];')

    lines.append("}")
    return "\n".join(lines)


def discover_runs(runs_dir: Path) -> tuple[list[dict[str, Any]], int]:
    if not runs_dir.exists():
        return [], 0

    run_dirs = sorted(p for p in runs_dir.iterdir() if p.is_dir())
    audited: list[dict[str, Any]] = []
    unaudited_count = 0

    for run_dir in run_dirs:
        findings_path = run_dir / "findings.json"
        if not findings_path.exists():
            unaudited_count += 1
            continue

        data, err = load_json_file(findings_path)
        reviews, rev_err = load_reviews(run_dir)
        latest = latest_reviews_map(reviews)

        if err is not None or not isinstance(data, dict):
            audited.append(
                {
                    "run_id": run_dir.name,
                    "path": run_dir,
                    "pending": 0,
                    "total": 0,
                    "findings_error": err or "findings.json không đúng định dạng",
                    "reviews_error": rev_err,
                }
            )
            continue

        findings = data.get("findings") or []
        pending = sum(1 for f in findings if effective_status(f, latest) == "needs_review")
        audited.append(
            {
                "run_id": run_dir.name,
                "path": run_dir,
                "pending": pending,
                "total": len(findings),
                "findings_error": None,
                "reviews_error": rev_err,
            }
        )

    return audited, unaudited_count


def main() -> None:
    st.set_page_config(
        page_title="Duyệt phát hiện kiểm toán pipeline",
        layout="wide",
    )

    if "toast_msg" in st.session_state:
        st.toast(st.session_state.pop("toast_msg"))

    st.sidebar.title("Kiểm toán pipeline")
    reviewer = st.sidebar.text_input("Người duyệt", value="auditor")
    reviewer_clean = reviewer.strip()
    if not reviewer_clean:
        st.sidebar.warning("Vui lòng nhập tên người duyệt để mở khóa nút Xác nhận/Bác bỏ.")

    runs, unaudited_count = discover_runs(RUNS_DIR)

    if not runs:
        st.title("Duyệt phát hiện kiểm toán")
        st.warning(
            "Chưa tìm thấy run nào có `findings.json` trong thư mục `runs/`. "
            "Hãy chạy `python auditor/audit.py --all runs` trước."
        )
        return

    only_pending = st.sidebar.checkbox("Chỉ hiện run còn chờ duyệt", value=False)
    visible_runs = [r for r in runs if r["pending"] > 0] if only_pending else runs

    if not visible_runs:
        st.sidebar.info("Không còn run nào đang chờ duyệt.")
        st.title("Duyệt phát hiện kiểm toán")
        st.info(
            "Hiện không có run nào còn phát hiện chờ duyệt. "
            "Bỏ chọn \"Chỉ hiện run còn chờ duyệt\" ở thanh bên trái để xem tất cả các run."
        )
        return

    run_by_id = {r["run_id"]: r for r in visible_runs}
    run_ids = [r["run_id"] for r in visible_runs]

    def format_run_option(rid: str) -> str:
        info = run_by_id[rid]
        warn = " ⚠" if (info["findings_error"] or info["reviews_error"]) else ""
        return f"{rid} ({info['pending']} chờ duyệt){warn}"

    if st.session_state.get("selected_run") not in run_ids:
        st.session_state["selected_run"] = run_ids[0]

    selected_id = st.sidebar.selectbox(
        "Danh sách run",
        options=run_ids,
        format_func=format_run_option,
        key="selected_run",
    )

    st.sidebar.divider()
    selected_risks = st.sidebar.multiselect(
        "Mức rủi ro",
        options=RISK_ORDER,
        default=RISK_ORDER,
        format_func=lambda r: RISK_LABELS.get(r, r),
    )
    selected_statuses = st.sidebar.multiselect(
        "Trạng thái",
        options=STATUS_ORDER,
        default=["needs_review"],
        format_func=lambda s: STATUS_LABELS.get(s, s),
    )

    total_pending_all = sum(r["pending"] for r in runs)
    st.sidebar.divider()
    st.sidebar.caption(
        f"Đã kiểm toán: {len(runs)} run · Chờ duyệt toàn bộ: {total_pending_all}"
    )
    if unaudited_count:
        st.sidebar.caption(f"Chưa có findings.json: {unaudited_count} thư mục run")

    run_dir = run_by_id[selected_id]["path"]
    findings_data, findings_err = load_json_file(run_dir / "findings.json")
    reviews, reviews_err = load_reviews(run_dir)
    reviews_corrupted = reviews_err is not None
    actions_disabled = reviews_corrupted or not reviewer_clean
    latest_reviews = latest_reviews_map(reviews)

    evidence_data, evidence_err = load_json_file(run_dir / "evidence.json")
    lineage_data, lineage_err = load_json_file(run_dir / "lineage.json")
    spec_data, spec_err = load_yaml_file(SPEC_PATH)

    st.title(f"Run `{selected_id}`")
    if isinstance(findings_data, dict) and findings_data.get("audited_at"):
        st.caption(f"Thời điểm kiểm toán: {findings_data['audited_at']}")

    if findings_err is not None or not isinstance(findings_data, dict):
        st.error(f"Không thể đọc `{selected_id}/findings.json`: {findings_err or 'Sai định dạng JSON'}")
        return

    if reviews_corrupted:
        st.error(
            f"File `runs/{selected_id}/reviews.json` bị hỏng ({reviews_err}). "
            "Các nút Xác nhận và Bác bỏ đã bị khóa để tránh ghi đè dữ liệu cũ."
        )
    elif not reviewer_clean:
        st.warning("Chưa nhập tên Người duyệt ở thanh bên trái — các nút Xác nhận và Bác bỏ đang bị khóa.")

    findings: list[dict[str, Any]] = findings_data.get("findings") or []

    status_counts = {s: 0 for s in STATUS_ORDER}
    for f in findings:
        st_code = effective_status(f, latest_reviews)
        status_counts[st_code] = status_counts.get(st_code, 0) + 1

    cols = st.columns(5)
    cols[0].metric("Tổng số", len(findings))
    cols[1].metric("Chờ duyệt", status_counts["needs_review"])
    cols[2].metric("Tự đóng", status_counts["auto_closed"])
    cols[3].metric("Đã xác nhận", status_counts["confirmed"])
    cols[4].metric("Đã bác bỏ", status_counts["dismissed"])

    report_md = build_report_md(
        selected_id,
        findings_data,
        findings,
        latest_reviews,
        lineage_data if isinstance(lineage_data, dict) else None,
    )
    st.download_button(
        "Xuất báo cáo kiểm toán (.md)",
        data=report_md,
        file_name=f"{selected_id}_report.md",
        mime="text/markdown",
    )

    with st.expander(f"Xem trước log `reviews.json` và báo cáo `{selected_id}_report.md`", expanded=False):
        rev_col, rep_col = st.columns([1, 1.35])
        with rev_col:
            st.markdown(f"**Nhật ký duyệt (`runs/{selected_id}/reviews.json`)**")
            reviews_path = run_dir / "reviews.json"
            if reviews_path.exists():
                st.code(reviews_path.read_text(encoding="utf-8"), language="json")
            else:
                st.caption("Chưa có quyết định duyệt nào được ghi cho run này.")
        with rep_col:
            st.markdown(f"**Nội dung báo cáo xuất ra (`{selected_id}_report.md`)**")
            st.code(report_md, language="markdown")

    filtered = [
        f
        for f in findings
        if f.get("risk") in selected_risks
        and effective_status(f, latest_reviews) in selected_statuses
    ]

    st.subheader("Danh sách sai lệch")
    if not findings:
        st.success("Run này không có sai lệch nào.")
    elif not filtered:
        st.info(
            "Không có sai lệch nào khớp bộ lọc hiện tại. "
            "Lưu ý bộ lọc trạng thái mặc định chỉ hiển thị mục \"Chờ duyệt\"."
        )
    else:
        rows = []
        for f in filtered:
            st_code = effective_status(f, latest_reviews)
            impact_val = f.get("impact")
            score_val = f.get("score")
            rows.append(
                {
                    "Mã": str(f.get("id", "—")),
                    "Luật": str(f.get("rule") or "—"),
                    "Loại": str(f.get("type", "—")),
                    "Bước": str(f.get("step", "—")),
                    "Tác động": f"{impact_val:.3f}" if isinstance(impact_val, (int, float)) else "—",
                    "Mức rủi ro": RISK_SHORT.get(str(f.get("risk", "")), str(f.get("risk", "—"))),
                    "Điểm": f"{score_val:.3f}" if isinstance(score_val, (int, float)) else "—",
                    "Trạng thái": STATUS_LABELS.get(st_code, st_code),
                    "Mô tả": str(f.get("detail", "")),
                }
            )
        st.dataframe(
            pd.DataFrame(rows),
            hide_index=True,
            column_config={
                "Mã": st.column_config.TextColumn(width="small"),
                "Luật": st.column_config.TextColumn(width="small"),
                "Tác động": st.column_config.TextColumn(width="small"),
                "Mức rủi ro": st.column_config.TextColumn(width="small"),
                "Điểm": st.column_config.TextColumn(width="small"),
                "Trạng thái": st.column_config.TextColumn(width="small"),
                "Mô tả": st.column_config.TextColumn(width="large"),
            },
        )

        st.subheader("Chi tiết và duyệt từng sai lệch")
        reviews_by_fid: dict[str, list[dict[str, Any]]] = {}
        for rec in reviews:
            reviews_by_fid.setdefault(rec["finding_id"], []).append(rec)

        for f in filtered:
            fid = str(f.get("id", "unknown"))
            rule_id = f.get("rule")
            risk = str(f.get("risk", "unknown")).upper()
            ftype = str(f.get("type", "unknown"))
            step = str(f.get("step", "—"))
            st_code = effective_status(f, latest_reviews)
            st_label = STATUS_LABELS.get(st_code, st_code)
            impact_val = f.get("impact")
            score_val = f.get("score")
            rule_txt = f"{rule_id} · " if rule_id else ""
            impact_txt = f" · tác động {impact_val:.3f}" if isinstance(impact_val, (int, float)) else ""
            score_txt = f" · điểm {score_val:.3f}" if isinstance(score_val, (int, float)) else ""

            header = f"[{risk}] {fid} · {rule_txt}{ftype} ({step}){impact_txt}{score_txt} — {st_label}"
            with st.expander(header, expanded=(st_code == "needs_review")):
                st.write(f"**Mô tả:** {f.get('detail', '—')}")
                meta_parts = []
                if rule_id:
                    meta_parts.append(f"Luật: `{rule_id}`")
                if isinstance(impact_val, (int, float)):
                    meta_parts.append(f"Tác động (impact): `{impact_val:.3f}`")
                meta_parts.append(f"Bảng: `{f.get('table', '—')}`")
                if f.get("suspected_fault"):
                    meta_parts.append(f"Lỗi nghi ngờ: `{f['suspected_fault']}`")
                st.caption(" · ".join(meta_parts))

                latest_rec = latest_reviews.get(fid)
                if latest_rec is not None:
                    dec_label = STATUS_LABELS.get(latest_rec["decision"], latest_rec["decision"])
                    reviewer_txt = f" · Người duyệt: {latest_rec['reviewer']}" if latest_rec.get("reviewer") else ""
                    note_txt = f" · Ghi chú: {latest_rec['note']}" if latest_rec.get("note") else ""
                    ts_txt = latest_rec.get("reviewed_at", "")
                    st.info(f"Quyết định hiện hành: **{dec_label}** ({ts_txt}){reviewer_txt}{note_txt}")

                    history = reviews_by_fid.get(fid, [])
                    if len(history) > 1:
                        st.caption(f"Lịch sử duyệt ({len(history)} bản ghi, giữ nguyên toàn bộ):")
                        hist_rows = [
                            {
                                "Thời gian": str(h.get("reviewed_at", "—")),
                                "Người duyệt": str(h.get("reviewer") or "—"),
                                "Quyết định": STATUS_LABELS.get(h["decision"], h["decision"]),
                                "Ghi chú": str(h.get("note", "")),
                            }
                            for h in history
                        ]
                        st.dataframe(pd.DataFrame(hist_rows), hide_index=True)

                ev_list = f.get("evidence") or []
                if ev_list:
                    st.markdown("**Bảng bằng chứng (đối chiếu với `evidence.json`, `spec.yaml`, `lineage.json`)**")
                    ev_rows = [
                        verify_evidence_item(
                            ev,
                            evidence_data,
                            evidence_err,
                            spec_data,
                            spec_err,
                            lineage_data,
                            lineage_err,
                        )
                        for ev in ev_list
                    ]
                    st.dataframe(
                        pd.DataFrame(ev_rows),
                        hide_index=True,
                        column_config={
                            "File": st.column_config.TextColumn(width="small"),
                            "Đường dẫn": st.column_config.TextColumn(width="medium"),
                            "Giá trị phát hiện": st.column_config.TextColumn(width="small"),
                            "Giá trị trong file": st.column_config.TextColumn(width="medium"),
                            "Đối chiếu": st.column_config.TextColumn(width="small"),
                        },
                    )
                else:
                    st.caption("Phát hiện này không đính kèm bằng chứng.")

                note_key = f"note_{selected_id}_{fid}"
                default_note = latest_rec.get("note", "") if latest_rec else ""
                note_val = st.text_input(
                    "Ghi chú",
                    value=default_note,
                    key=note_key,
                    placeholder="Nhập ghi chú kiểm tra tay (không bắt buộc)...",
                    disabled=actions_disabled,
                )

                with st.container(horizontal=True):
                    if st.button(
                        "Xác nhận",
                        key=f"confirm_{selected_id}_{fid}",
                        type="primary",
                        disabled=actions_disabled,
                    ):
                        try:
                            append_review(run_dir, fid, "confirmed", reviewer_clean, note_val)
                        except Exception as exc:
                            st.error(f"Không lưu được quyết định: {exc}")
                        else:
                            st.session_state["toast_msg"] = f"Đã lưu quyết định cho {fid}"
                            st.rerun()

                    if st.button(
                        "Bác bỏ",
                        key=f"dismiss_{selected_id}_{fid}",
                        disabled=actions_disabled,
                    ):
                        try:
                            append_review(run_dir, fid, "dismissed", reviewer_clean, note_val)
                        except Exception as exc:
                            st.error(f"Không lưu được quyết định: {exc}")
                        else:
                            st.session_state["toast_msg"] = f"Đã lưu quyết định cho {fid}"
                            st.rerun()

    if (run_dir / "lineage.json").exists():
        st.divider()
        st.subheader("Sơ đồ lineage mức bảng")
        if lineage_err is not None or not isinstance(lineage_data, dict):
            st.warning(f"Không đọc được `lineage.json`: {lineage_err or 'Sai định dạng JSON'}")
        else:
            finding_steps = {
                str(f.get("step", ""))
                for f in findings
                if f.get("step") and effective_status(f, latest_reviews) != "dismissed"
            }
            dot = build_table_lineage_dot(lineage_data, finding_steps)
            if dot:
                st.caption("Cạnh màu đỏ là bước có phát hiện chưa bị bác bỏ trong run này.")
                st.graphviz_chart(dot)
            else:
                st.info("`lineage.json` không có nút hoặc cạnh mức bảng.")

            with st.expander("Lineage mức cột và trạng thái từng bước", expanded=False):
                steps_info = lineage_data.get("steps") or []
                if steps_info:
                    st.markdown("**Trạng thái lineage mức cột theo bước**")
                    step_rows = [
                        {
                            "Bước": str(s.get("step", "—")),
                            "Lineage cột": str(s.get("column_lineage", "—")),
                            "Lý do": str(s.get("reason") or "—"),
                            "Cột chưa rõ": format_value(s.get("unknown_columns"))
                            if s.get("unknown_columns")
                            else "—",
                        }
                        for s in steps_info
                    ]
                    st.dataframe(pd.DataFrame(step_rows), hide_index=True)

                col_edges = [
                    e for e in lineage_data.get("edges", []) if e.get("level") == "column"
                ]
                st.markdown("**Danh sách cạnh lineage mức cột**")
                if col_edges:
                    col_rows = [
                        {
                            "Nguồn": str(e.get("from", "—")),
                            "Đích": str(e.get("to", "—")),
                            "Bước": str(e.get("step", "—")),
                        }
                        for e in col_edges
                    ]
                    st.dataframe(pd.DataFrame(col_rows), hide_index=True)
                else:
                    st.caption("Không có cạnh lineage mức cột.")


if __name__ == "__main__":
    main()
