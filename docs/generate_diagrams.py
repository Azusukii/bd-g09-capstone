"""Generate docs/architecture_system.png (16:9, 300 DPI):
Clean 5-Layer Big Data Architecture + Right Target Scale-Out Panel.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Circle, Polygon, FancyArrowPatch
import numpy as np

DOCS_DIR = Path(__file__).resolve().parent


def setup_font():
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "axes.edgecolor": "none",
    })


def rounded_box(ax, x, y, w, h, fc, ec, lw=1.5, r=0.12, ls="-", alpha=1.0, zorder=2):
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad=0,rounding_size={r}",
        facecolor=fc, edgecolor=ec, linewidth=lw, linestyle=ls,
        alpha=alpha, zorder=zorder,
    )
    ax.add_patch(patch)
    return patch


def draw_icon(ax, kind, cx, cy, size=0.20, color="#1d4ed8", zorder=5):
    s = size
    if kind == "db":
        rounded_box(ax, cx - s * 0.72, cy - s * 0.65, s * 1.44, s * 1.30, fc=color, ec="none", r=s * 0.28, alpha=0.18, zorder=zorder)
        for dy in (-0.36, 0.0, 0.36):
            rounded_box(ax, cx - s * 0.56, cy + dy * s - s * 0.13, s * 1.12, s * 0.26, fc=color, ec="none", r=s * 0.11, zorder=zorder + 1)
    elif kind == "gear":
        ax.add_patch(Circle((cx, cy), s * 0.60, facecolor="none", edgecolor=color, lw=2.1, zorder=zorder + 1))
        ax.add_patch(Circle((cx, cy), s * 0.23, facecolor=color, edgecolor="none", zorder=zorder + 1))
        for ang in np.linspace(0, 2 * np.pi, 8, endpoint=False):
            px, py = cx + np.cos(ang) * s * 0.70, cy + np.sin(ang) * s * 0.70
            ax.add_patch(Circle((px, py), s * 0.12, facecolor=color, edgecolor="none", zorder=zorder + 1))
    elif kind == "search":
        ax.add_patch(Circle((cx - s * 0.12, cy + s * 0.12), s * 0.44, facecolor="none", edgecolor=color, lw=2.2, zorder=zorder + 1))
        ax.plot([cx + s * 0.18, cx + s * 0.58], [cy - s * 0.18, cy - s * 0.58], color=color, lw=2.6, solid_capstyle="round", zorder=zorder + 1)
    elif kind == "dag":
        p1, p2, p3 = (cx - s * 0.50, cy + s * 0.34), (cx - s * 0.50, cy - s * 0.34), (cx + s * 0.50, cy)
        ax.plot([p1[0], p3[0]], [p1[1], p3[1]], color=color, lw=1.7, zorder=zorder)
        ax.plot([p2[0], p3[0]], [p2[1], p3[1]], color=color, lw=1.7, zorder=zorder)
        for p in (p1, p2, p3):
            ax.add_patch(Circle(p, s * 0.19, facecolor=color, edgecolor="none", zorder=zorder + 1))
    elif kind == "shield":
        pts = np.array([
            [cx, cy + s * 0.72],
            [cx + s * 0.60, cy + s * 0.40],
            [cx + s * 0.46, cy - s * 0.34],
            [cx, cy - s * 0.72],
            [cx - s * 0.46, cy - s * 0.34],
            [cx - s * 0.60, cy + s * 0.40],
        ])
        ax.add_patch(Polygon(pts, closed=True, facecolor=color, edgecolor=color, alpha=0.18, lw=1.8, zorder=zorder))
        ax.add_patch(Polygon(pts, closed=True, facecolor="none", edgecolor=color, lw=1.9, zorder=zorder + 1))
        ax.plot([cx - s * 0.22, cx - s * 0.03, cx + s * 0.26], [cy - s * 0.02, cy - s * 0.20, cy + s * 0.20], color=color, lw=2.1, solid_capstyle="round", zorder=zorder + 2)
    elif kind == "user":
        ax.add_patch(Circle((cx, cy + s * 0.28), s * 0.26, facecolor=color, edgecolor="none", zorder=zorder + 1))
        arc = np.linspace(0, np.pi, 30)
        xs = cx + np.cos(arc) * s * 0.54
        ys = cy - s * 0.52 + np.sin(arc) * s * 0.40
        ax.add_patch(Polygon(np.column_stack([xs, ys]), closed=True, facecolor=color, edgecolor="none", zorder=zorder + 1))
    elif kind == "file":
        pts = np.array([
            [cx - s * 0.44, cy + s * 0.62],
            [cx + s * 0.18, cy + s * 0.62],
            [cx + s * 0.46, cy + s * 0.34],
            [cx + s * 0.46, cy - s * 0.62],
            [cx - s * 0.44, cy - s * 0.62],
        ])
        ax.add_patch(Polygon(pts, closed=True, facecolor=color, alpha=0.16, edgecolor=color, lw=1.8, zorder=zorder))
        ax.plot([cx - s * 0.22, cx + s * 0.22], [cy + s * 0.08, cy + s * 0.08], color=color, lw=1.6, zorder=zorder + 1)
        ax.plot([cx - s * 0.22, cx + s * 0.22], [cy - s * 0.22, cy - s * 0.22], color=color, lw=1.6, zorder=zorder + 1)
    elif kind == "workers":
        top = (cx, cy + s * 0.46)
        bots = [(cx - s * 0.50, cy - s * 0.38), (cx, cy - s * 0.38), (cx + s * 0.50, cy - s * 0.38)]
        for bx, by in bots:
            ax.plot([top[0], bx], [top[1], by], color=color, lw=1.6, zorder=zorder)
            ax.add_patch(Circle((bx, by), s * 0.17, facecolor=color, edgecolor="none", zorder=zorder + 1))
        ax.add_patch(Circle(top, s * 0.21, facecolor=color, edgecolor="none", zorder=zorder + 2))
    elif kind == "chart":
        bars = [(-0.42, 0.45), (-0.08, 0.80), (0.26, 0.60)]
        for bx, bh in bars:
            rounded_box(ax, cx + bx * s, cy - s * 0.52, s * 0.24, s * bh * 1.15, fc=color, ec="none", r=0.04, zorder=zorder + 1)
    elif kind == "cloud":
        for dx, dy, r in [(-0.28, -0.05, 0.26), (0.0, 0.18, 0.32), (0.30, -0.05, 0.24), (0.0, -0.10, 0.26)]:
            ax.add_patch(Circle((cx + dx * s, cy + dy * s), r * s, facecolor=color, alpha=0.88, edgecolor="none", zorder=zorder + 1))


def arrow(ax, p1, p2, color="#475569", lw=1.9, ls="-", rad=0.0, zorder=4):
    ax.add_patch(
        FancyArrowPatch(
            p1, p2,
            connectionstyle=f"arc3,rad={rad}",
            arrowstyle="-|>,head_length=6.5,head_width=4.2",
            color=color, linewidth=lw, linestyle=ls, zorder=zorder,
        )
    )


def card(ax, x, y, w, h, title, sub, icon, color, fc="#ffffff", title_size=8.6, sub_size=7.3, title_color="#0f172a", sub_color="#475569"):
    rounded_box(ax, x, y, w, h, fc=fc, ec=color, lw=1.35, r=0.10, zorder=3)
    draw_icon(ax, icon, x + 0.28, y + h / 2, size=0.18, color=color, zorder=5)
    ax.text(x + 0.54, y + h * 0.65, title, ha="left", va="center", fontsize=title_size, fontweight="bold", color=title_color, zorder=6)
    ax.text(x + 0.54, y + h * 0.30, sub, ha="left", va="center", fontsize=sub_size, color=sub_color, zorder=6)


def build_architecture_system():
    fig, ax = plt.subplots(figsize=(16, 9), dpi=300)
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 9)
    ax.axis("off")
    fig.patch.set_facecolor("#ffffff")

    # Top Banner
    rounded_box(ax, 0.22, 8.12, 15.56, 0.68, fc="#0f172a", ec="#1e293b", lw=1.2, r=0.14)
    ax.text(8.0, 8.54, "KIẾN TRÚC HỆ THỐNG BIG DATA THEO 5 LAYER HẠ TẦNG & CÔNG NGHỆ",
            ha="center", va="center", color="#ffffff", fontsize=14.0, fontweight="bold")
    ax.text(8.0, 8.26, "Nhóm 09 · Đề tài 16 · Nguyên mẫu đơn nút hiệu năng cao (Parquet + DuckDB 16C/32T + SQL AST) & Lộ trình Scale-out phân tán",
            ha="center", va="center", color="#94a3b8", fontsize=9.3)

    # Left 5 Horizontal Layers (x: 0.22 .. 11.42, width 11.20)
    # Right Dashed Target Column (x: 12.12 .. 15.78, width 3.66)
    # Dedicated gutter between x=11.42 and x=12.12 for clean horizontal arrows!

    layers = [
        # (y, h, fc, ec, label, label_col)
        (6.62, 1.24, "#fff7ed", "#ea580c", "LAYER 5 · SERVING & HUMAN-IN-THE-LOOP (HITL)", "#9a3412"),
        (5.06, 1.24, "#eff6ff", "#2563eb", "LAYER 4 · ORCHESTRATION & TELEMETRY", "#1e40af"),
        (3.50, 1.24, "#f5f3ff", "#7c3aed", "LAYER 3 · LINEAGE & AUDIT RULE ENGINE — O(1) METADATA", "#5b21b6"),
        (1.94, 1.24, "#ecfdf5", "#059669", "LAYER 2 · VECTORIZED COMPUTE & PIPELINE — O(N) SCAN", "#065f46"),
        (0.38, 1.24, "#f8fafc", "#475569", "LAYER 1 · COLUMNAR STORAGE & ARTIFACT LAKE", "#334155"),
    ]
    for ly, lh, lfc, lec, ltitle, lcol in layers:
        rounded_box(ax, 0.22, ly, 11.20, lh, fc=lfc, ec=lec, lw=1.6, r=0.14, zorder=1)
        ax.text(0.42, ly + lh - 0.20, ltitle, ha="left", va="center", fontsize=9.6, fontweight="bold", color=lcol, zorder=5)

    # ---- Layer 5 cards (y_card = 6.74, h = 0.76) ----
    cw = 2.54
    xs4 = [0.42, 3.18, 5.94, 8.70]
    card(ax, xs4[0], 6.74, cw, 0.76, "Streamlit 1.68 UI", "UI/app.py · Lọc & Đối chiếu", "user", "#ea580c", title_size=8.4, sub_size=7.1)
    card(ax, xs4[1], 6.74, cw, 0.76, "Graphviz DOT", "DAG bảng · Tô đỏ bước lỗi", "dag", "#dc2626", title_size=8.4, sub_size=7.1)
    card(ax, xs4[2], 6.74, cw, 0.76, "Atomic Ledger", "reviews.json (fsync+replace)", "file", "#0d9488", title_size=8.4, sub_size=7.1)
    card(ax, xs4[3], 6.74, cw, 0.76, "Report (.md)", "Tất định · Không dùng LLM", "shield", "#2563eb", title_size=8.4, sub_size=7.1)
    arrow(ax, (xs4[0] + cw, 7.12), (xs4[1], 7.12), color="#ea580c", lw=1.6)
    arrow(ax, (xs4[1] + cw, 7.12), (xs4[2], 7.12), color="#ea580c", lw=1.6)
    arrow(ax, (xs4[2] + cw, 7.12), (xs4[3], 7.12), color="#0d9488", lw=1.6)

    # ---- Layer 4 cards (y_card = 5.18, h = 0.76) ----
    w3 = 3.44
    xs3 = [0.42, 4.10, 7.78]
    card(ax, xs3[0], 5.18, w3, 0.76, "Coordinator (audit.py)", "--watch DONE · In-process", "workers", "#1d4ed8")
    card(ax, xs3[1], 5.18, w3, 0.76, "Workers (--workers N)", "ProcessPool theo run_id", "workers", "#0284c7")
    card(ax, xs3[2], 5.18, w3, 0.76, "Telemetry & Eval", "timing.json · psutil · Wilson CI", "chart", "#0369a1")
    arrow(ax, (xs3[0] + w3, 5.56), (xs3[1], 5.56), color="#1d4ed8", lw=1.8)
    arrow(ax, (xs3[1] + w3, 5.56), (xs3[2], 5.56), color="#0284c7", lw=1.6)

    # ---- Layer 3 cards (y_card = 3.62, h = 0.76) ----
    card(ax, xs3[0], 3.62, w3, 0.76, "sqlglot AST (lineage.py)", "DAG 2 cấp · SHA-256 (0,05s)", "dag", "#7c3aed")
    card(ax, xs3[1], 3.62, w3, 0.76, "9-Rule (reconcile.py)", "R01–R09 · never_auto_close", "shield", "#dc2626")
    card(ax, xs3[2], 3.62, w3, 0.76, "YAML Config (PyYAML)", "spec.yaml + rules.yaml", "file", "#15803d")
    arrow(ax, (xs3[0] + w3, 4.00), (xs3[1], 4.00), color="#7c3aed", lw=1.8)
    arrow(ax, (xs3[2], 4.00), (xs3[1] + w3, 4.00), color="#15803d", lw=1.6, ls="--")

    # ---- Layer 2 cards (y_card = 2.06, h = 0.76) ----
    card(ax, xs3[0], 2.06, w3, 0.76, "3-Step SQL ETL (run.py)", "DuckDB · Parquet · --no-truth", "gear", "#15803d")
    card(ax, xs3[1], 2.06, w3, 0.76, "DuckDB OLAP (collect.py)", "1-pass 32T (16,21M dòng/s)", "search", "#059669")
    card(ax, xs3[2], 2.06, w3, 0.76, "64-bit Hash & Injector", "concat_ws · 7 lỗi tất định", "shield", "#b45309")
    arrow(ax, (xs3[0] + w3, 2.44), (xs3[1], 2.44), color="#059669", lw=1.8)
    arrow(ax, (xs3[2], 2.44), (xs3[1] + w3, 2.44), color="#b45309", lw=1.5, ls="--")

    # ---- Layer 1 cards (y_card = 0.50, h = 0.76) ----
    card(ax, xs3[0], 0.50, w3, 0.76, "TPC-H DuckDB Source", "tpch_sf*.duckdb (0.005→2.0)", "db", "#334155")
    card(ax, xs3[1], 0.50, w3, 0.76, "Apache Parquet (PyArrow)", "*.parquet · Tối đa 12M dòng", "db", "#0369a1")
    card(ax, xs3[2], 0.50, w3, 0.76, "Events & Evidence Store", "events / evidence / findings JSON", "file", "#4338ca")

    # Clean vertical arrows in the empty gaps BETWEEN layers (never crossing cards/labels!)
    for vx, vy1, vy2, vcol, vls in [
        (5.82, 1.62, 1.94, "#0369a1", "-"),   # L1 -> L2 (Read-Only Parquet scan)
        (5.82, 3.18, 3.50, "#7c3aed", "-"),   # L2 -> L3 (evidence -> lineage/reconcile)
        (5.82, 4.74, 5.06, "#2563eb", "-"),   # L3 -> L4 (findings -> orchestrator/telemetry)
        (5.82, 6.30, 6.62, "#ea580c", "-"),   # L4 -> L5 (artifacts -> Streamlit HITL)
    ]:
        arrow(ax, (vx, vy1), (vx, vy2), color=vcol, lw=2.2, ls=vls)

    # Clear short labels in layer gap centered away from cards
    ax.text(5.98, 1.77, "Read-Only Scan (NFR1)", ha="left", va="center", fontsize=8.0, fontweight="bold", color="#0369a1")
    ax.text(5.98, 3.33, "evidence.json + SQL SHA-256", ha="left", va="center", fontsize=8.0, fontweight="bold", color="#6d28d9")
    ax.text(5.98, 4.89, "Orchestration & Metrics", ha="left", va="center", fontsize=8.0, fontweight="bold", color="#1d4ed8")
    ax.text(5.98, 6.45, "findings.json + lineage.json", ha="left", va="center", fontsize=8.0, fontweight="bold", color="#9a3412")

    # ---- Right Panel: Target Distributed Scale-Out (x: 12.12 .. 15.78) ----
    rounded_box(ax, 12.12, 0.38, 3.66, 7.48, fc="#f5f3ff", ec="#7c3aed", lw=1.8, ls="--", r=0.16, zorder=1)
    rounded_box(ax, 12.28, 7.42, 3.34, 0.36, fc="#5b21b6", ec="none", r=0.10, zorder=3)
    draw_icon(ax, "cloud", 12.56, 7.60, size=0.14, color="#ddd6fe", zorder=5)
    ax.text(14.08, 7.60, "KIẾN TRÚC ĐÍCH PHÂN TÁN", ha="center", va="center", fontsize=8.8, fontweight="bold", color="#ffffff", zorder=6)

    tx, tw = 12.30, 3.30
    target_rows = [
        (6.60, 0.70, "Web UI Cluster + Alerts", "RBAC · Slack / Jira Webhook", "user", "#ea580c", 6.95),
        (5.18, 0.76, "Kafka + Airflow / Dagster", "Thay --watch / ProcessPool", "workers", "#2563eb", 5.56),
        (3.62, 0.76, "GIỮ NGUYÊN 100% LÕI", "sqlglot AST + 9 Luật R01–R09", "shield", "#15803d", 4.00),
        (2.06, 0.76, "Apache Spark / Trino", "Thay DuckDB đơn nút (collect)", "gear", "#7c3aed", 2.44),
        (0.50, 0.76, "S3 / HDFS + Iceberg", "Parquet phân vùng quy mô TB+", "db", "#0369a1", 0.88),
    ]
    for ty, th, tt, ts, ti, tc, _ in target_rows:
        card(ax, tx, ty, tw, th, tt, ts, ti, tc, fc="#ffffff", title_size=8.6, sub_size=7.3)

    # Clean horizontal arrows in the empty gutter (x = 11.42 .. 12.12)
    for _, _, _, _, _, rc, gy in target_rows:
        lbl = {6.95: "UI", 5.56: "Bus", 4.00: "Reuse", 2.44: "Plug", 0.88: "Lake"}[gy]
        arrow(ax, (11.42, gy), (12.12, gy), color=rc, lw=1.8, ls="--")
        ax.text(11.77, gy + 0.14, lbl, ha="center", va="center", fontsize=7.5, fontweight="bold", color=rc)

    # Vertical dashed spine inside Target column
    for ry1, ry2 in [(1.26, 2.06), (2.82, 3.62), (4.38, 5.18), (5.94, 6.60)]:
        arrow(ax, (13.95, ry1), (13.95, ry2), color="#7c3aed", lw=1.6, ls="--")

    out_path = DOCS_DIR / "architecture_system.png"
    fig.savefig(out_path, dpi=300, bbox_inches="tight", pad_inches=0.12)
    plt.close(fig)
    return out_path


if __name__ == "__main__":
    setup_font()
    p = build_architecture_system()
    print(f"[OK] {p}")
