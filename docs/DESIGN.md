# Design Specification — Hệ thống kiểm toán dữ liệu tự động và xác minh lineage

**Nhóm 09 — Đề tài 16** | Phiên bản cập nhật: **20/12/2026**  
Tài liệu này là chuẩn kỹ thuật thống nhất của mã nguồn hiện tại, cập nhật các điều chỉnh từ bản Solution Design Specification (10/11/2026) trong quá trình cài đặt và tái phân công nhóm.

---

## 1. Mục tiêu và phạm vi chốt

Hệ thống thực hiện kiểm toán tự động (read-only) sau mỗi lần pipeline dữ liệu hoàn tất, nhằm trả lời ba câu hỏi:
1. Dữ liệu thực sự đi qua những bước và cột nào, có khớp với khai báo (`pipelines/orders/spec.yaml`) không.
2. Dữ liệu đầu ra ở từng bước có khớp nhật ký thực thi (`events.jsonl`) và thỏa mãn các luật nghiệp vụ (`auditor/rules.yaml`) không.
3. Khi phát hiện sai lệch: xác định bước xảy ra, bảng bị ảnh hưởng, bằng chứng đối chiếu, điểm rủi ro và trạng thái xử lý.

### Bảng điều chỉnh phạm vi so với SDS ngày 10/11

| Hạng mục | Trạng thái | Ghi chú cập nhật (20/12) |
|---|---|---|
| Pipeline mẫu 3 bước + tiêm 5 loại lỗi trên DuckDB | **Bắt buộc (Đã có)** | `pipelines/orders/run.py` (thêm `--no-truth`), `inject.py`, `spec.yaml`, `steps/*.sql` |
| Bộ kiểm thử ca biên `stress` (8 run) và bộ đa cỡ `diverse` (45 run) | **Đã bổ sung (11/12)** | `pipelines/orders/stress.py` (`r0301–r0308`) và `inject.py` ở `sf = 0.005, 0.02, 0.05` (`r0401–r0445`) |
| Thu bằng chứng, recompute hash/schema, profile cột | **Bắt buộc (Đã có)** | `auditor/collect.py` |
| Dựng lineage mức bảng & cột (`sqlglot`) | **Bắt buộc (Đã có)** | `auditor/lineage.py` |
| Đối chiếu 9 luật & chấm điểm rủi ro | **Bắt buộc (Đã chốt)** | `auditor/reconcile.py`, `auditor/rules.yaml` (thêm `never_auto_close`) |
| Quét ngưỡng `thresholds.low` trên tập `dev` | **Đã bổ sung (11/12)** | `auditor/sweep.py` xuất `results/threshold_sweep.csv` |
| Chạy trọn luồng in-process & theo dõi liên tục (`--watch`) | **Bắt buộc (Đã có)** | `auditor/audit.py` |
| Điều phối đa worker (`--workers N`) | **Đã bổ sung (15/12)** | `auditor/audit.py` (`ProcessPoolExecutor`); benchmark 3 vòng lấy trung vị trong `docs/workers_benchmark.md` (`12,29s → 4,17s`, `2,95×`, 0 lỗi) |
| Thí nghiệm đối chứng Baselines | **Đã bổ sung (20/12)** | `auditor/ablation.py` (B1–B3 vs Đề xuất trên 143 run) và `auditor/baseline_pandas.py` (Pandas vs DuckDB 4 quy mô 102K–12M dòng) |
| Giao diện duyệt & xuất báo cáo Markdown | **Bắt buộc (Đã có)** | Chuyển sang `UI/app.py`, do thành viên B phụ trách sau khi vai D rút nhóm |
| Đánh giá Precision/Recall/F1, Coverage & Wilson 95% CI | **Bắt buộc (Đã chốt)** | `auditor/evaluate.py` + 4 biểu đồ 300 DPI trong `results/figures/` |
| Benchmark khả năng mở rộng 4 mốc (~100K → ~12M dòng) | **Bắt buộc (Đã chốt)** | `auditor/scale.py` đo 4 mốc `sf = 0.017, 0.17, 1.0, 2.0` (`0.74s` tại 12M dòng) |
| Nơi lưu kết quả kiểm toán của mỗi lần chạy | **Điều chỉnh đường dẫn** | Ghi trực tiếp vào `runs/<run_id>/` thay vì thư mục con `runs/<run_id>/audit/` |
| Chế độ mở rộng (Isolation Forest, truy ngược đơn hàng `o_orderkey`) | **Ngoài phạm vi cài đặt (Hướng phát triển)** | Dừng triển khai để tránh kết luận thiếu ý nghĩa thống kê trên 4 bộ dữ liệu sạch (Isolation Forest) và tránh xung đột nguyên tắc chỉ lưu số tổng hợp NFR7 (truy ngược bản ghi `o_orderkey`) |
| Hạ tầng ngoài phạm vi prototype (GKE, Docker, Spark, Neo4j, MongoDB, `networkx`, pipeline thứ 2) | **Ngoài phạm vi** | Giữ ở mức thiết kế kiến trúc trong báo cáo, không cài đặt |

---

## 2. Kiến trúc và luồng dữ liệu chuẩn

```text
pipelines/orders/run.py
   │  sinh dữ liệu nguồn 1 lần vào data/tpch_sf*.duckdb
   │  ghi runs/<run_id>/{events.jsonl, logs.txt, steps/*.sql, tables/*.parquet}
   ▼
auditor/audit.py  (gọi trực tiếp in-process, hỗ trợ 1 run / --all / --watch / --workers N)
   ├──► 1. collect.process_run(run_path)            ──► evidence.json
   ├──► 2. lineage.process_run(run_path, data_dir)  ──► lineage.json
   └──► 3. reconcile.reconcile(run_path)            ──► findings.json
                                                    └──► timing.json
          │
          ├──► UI/app.py (Streamlit)                ──► reviews.json (append-only) + <run_id>_report.md
          ├──► auditor/evaluate.py (đọc ground_truth*.json) ──► results/{metrics.json, detection_by_fault.csv}
          └──► auditor/scale.py (đo 4 quy mô + peak_wset)   ──► results/{scalability.csv, scalability_raw.csv}
```

---

## 3. Hợp đồng giao diện hàm giữa các module

Không tự ý thay đổi tên hàm hoặc thứ tự tham số đầu vào của các điểm nối sau:

- `auditor/collect.py`:
  ```python
  process_run(run_path: Path, pipeline_name: str = "orders") -> None
  ```
- `auditor/lineage.py`:
  ```python
  process_run(run_path: Path, data_dir: Path) -> None
  ```
- `auditor/reconcile.py`:
  ```python
  reconcile(run_dir: Path | str, spec_path: Path = DEFAULT_SPEC, rules_path: Path = DEFAULT_RULES) -> dict
  ```
- `auditor/audit.py`:
  ```python
  audit_run(run_path: Path | str, data_dir: Path | str, skip_collect: bool = False) -> tuple[dict, dict]
  ```

---

## 4. Hợp đồng định dạng dữ liệu (`runs/<run_id>/` và `results/`)

Mọi thay đổi tên trường JSON phải cập nhật đồng thời file mẫu tương ứng trong `samples/`.

| File | Các trường và quy ước bắt buộc |
|---|---|
| `events.jsonl` | Mỗi dòng là JSON: `START`, `COMPLETE` (gồm `inputs`, `outputs`, `sql_file`, `sql_sha256`, `duration_s`), cuối run có `DONE`. |
| `evidence.json` | `run_id`, `pipeline`, `collected_at`, `steps[]` (`step`, `sql_file`, `sql_verified`, `recomputed_sql_sha256`, `duration_s`, `inputs[]`, `outputs[]`). Mỗi phần tử trong `outputs[]` gồm `name`, `reported`, `recomputed` (`rows`, `content_hash`, `schema`), `profile` (`null_count`, `distinct_count`, `min`, `max`, `sum`) và `superseded_by` nếu bị bước sau ghi đè. |
| `lineage.json` | `run_id`, `pipeline`, `built_at`, `nodes[]`, `edges[]` (`from`, `to`, `step`, `level` là `"table"` hoặc `"column"`), `steps[]` (`step`, `column_lineage` nhận `"known"`, `"partial"` hoặc `"unknown"`, `reason`, `unknown_columns`, `sql_inputs`). |
| `findings.json` | `run_id`, `audited_at`, `findings[]`, `summary`. Mỗi finding gồm: `id`, `rule` (`R01`–`R09`), `type`, `step`, `table`, `detail`, `evidence[]` (`file`, `path`, `value`), `impact`, `score`, `risk`, `status`, `suspected_fault`. Đường dẫn bằng chứng trỏ vào `evidence.json` phải dùng đúng nhánh `steps[i].outputs[j].recomputed.rows` và `.recomputed.schema` khi đối chiếu dữ liệu đã tính lại. |
| `reviews.json` | Danh sách JSON (append-only, không sửa `findings.json`). Mỗi bản ghi gồm: `run_id`, `finding_id`, `decision` (`"confirmed"` \| `"dismissed"`), `reviewer`, `reviewed_at`, `note`. Ghi nguyên tử qua file tạm + `fsync` + `os.replace`. |
| `timing.json` | `run_id`, `collect_s`, `lineage_s`, `reconcile_s`, `total_s`. Khi chạy `--skip-collect`, phải giữ lại `collect_s` và `lineage_s` đã đo trước đó nếu file đã tồn tại. |
| `results/` | `metrics.json` (đường dẫn tương đối tới `runs/ground_truth.json`), `detection_by_fault.csv`, `scalability.csv`, `scalability_raw.csv`, `threshold_sweep.csv`, `SUMMARY.md`, `diverse/`, `figures/*.png`. |

---

## 5. Đặc tả 9 luật kiểm tra và chấm điểm rủi ro

### Danh sách luật (`auditor/rules.yaml` và `auditor/reconcile.py`)

| Mã | Loại phát hiện (`type`) | Điều kiện vi phạm | Công thức tỉ lệ ảnh hưởng (`ratio`) |
|---|---|---|---|
| **R01** | `undocumented_step` | Bước có trong `evidence.json` nhưng không khai báo trong `spec.yaml` | `None` (tác động = `1.0`) |
| **R02** | `lineage_mismatch` | Cạnh bảng/cột trong `lineage.json` (hoặc `sql_inputs` nếu có) khác `spec.yaml` | `(len(miss) + len(extra)) / max(1, tổng cạnh khai báo đang xét)` |
| **R03** | `sql_unverified` | `sql_verified` là `false` | `None` (tác động = `1.0`) |
| **R04** | `schema_drift` | `recomputed.schema` khác `schema` trong `spec.yaml` | `số cột lệch / max(1, số cột khai báo)` |
| **R05** | `expectation_violated` | Vi phạm biểu thức `expect` trong `spec.yaml` | `abs(a - b) / b` (hoặc `1.0` nếu `b == 0`) |
| **R06** | `duplicate_key` | `distinct_count` của khóa trong `unique_keys` nhỏ hơn `rows` | `(rows - distinct_count) / rows` |
| **R07** | `hash_mismatch` | `recomputed.content_hash` khác `reported.content_hash` | `None` (tác động = `1.0`) |
| **R08** | `conservation_violated` | Độ lệch tương đối hai tổng cột vượt `tolerance` | `abs(left - right) / abs(right)` |
| **R09** | `value_out_of_range` | Tỉ số giá trị vượt ngoài `[min, max]` | `abs(q - edge) / edge` |

*(Ghi chú kỹ thuật về R08 & R09: khi một run đồng thời có `schema_change` làm mất thống kê `sum` của cột số như ca `r0305`, `R08` không có dữ liệu đầu vào nên không kích hoạt, nhưng `R04` và `R05` vẫn bắt đủ. `R09` hiện kiểm tra tỉ số tổng ở mức bảng theo ràng buộc tổng hợp NFR7 và mới kích hoạt một lần như hệ quả phụ tại `r0206`.)*

### Công thức chấm điểm và quy tắc hiệu chỉnh

```text
impact = 1.0 if ratio is None else min(1.0, ratio / impact_cap)
score  = weight[type] * (0.2 + 0.8 * impact) * step_importance[step]
```

- `always_review`: `[undocumented_step, hash_mismatch, sql_unverified]` — điểm nâng lên tối thiểu bằng `thresholds.high` (`0.7`) và luôn ở trạng thái `needs_review`.
- `never_auto_close`: `[expectation_violated, duplicate_key, conservation_violated, schema_drift]` — vẫn giữ nguyên phân hạng `low` / `medium` / `high` theo công thức điểm để ưu tiên thứ tự hiển thị, nhưng không tự đóng thành `auto_closed` (luôn ở `needs_review`). Các cảnh báo mềm không nằm trong danh sách này như `value_out_of_range` (`R09`) vẫn tự đóng khi điểm `< 0.3`.
- Ngưỡng mặc định: `< 0.3` là `low` (tự đóng trừ `never_auto_close`), `0.3` đến `< 0.7` là `medium` (`needs_review`), `>= 0.7` là `high` (`needs_review`).
- **Quy tắc chống rò rỉ dữ liệu:** Mọi thử nghiệm chỉnh ngưỡng hoặc trọng số chỉ được đánh giá trên tập **`dev`**. Tập **`test`** và tập **`hidden`** chỉ dùng để báo cáo sau khi đã chốt `rules.yaml`.

---

## 6. Quy ước đánh giá và đo khả năng mở rộng

1. **Bộ thử nghiệm chính (60 run, `r0001`–`r0060`)**: 20 sạch, 40 lỗi (8 run/loại ở các mức `0.5%`, `1%`, `5%`), chia **`dev` / `test` có phân tầng theo `(fault, ratio)`** trong `auditor/evaluate.py` để mỗi ô tỉ lệ đều có mặt ở cả hai tập.
2. **Bộ lỗi ẩn (30 run, `r0201`–`r0230`)**: lưu đáp án tại `runs/ground_truth_hidden.json` (10 sạch, 20 lỗi ở mức `0.2%`, `2%`, `10%`), báo cáo tách biệt hoàn toàn (bao gồm cả `coverage` và `detection`).
3. **Bộ kiểm thử ca biên (Stress Test — 8 run, `r0301`–`r0308`)**: sinh bằng `pipelines/orders/stress.py`, lưu đáp án tại `runs/ground_truth_stress.json` để kiểm chứng R02, R03, lỗi tiêm ở bước trung gian (`stage_lineitem`) và đa lỗi đồng thời. Giữ nguyên luật đối chiếu để ghi nhận trung thực ca lệch bước (`step_match = 83.3%`).
4. **Bộ đa cỡ dữ liệu (Diverse Set — 45 run, `r0401`–`r0445`)**: sinh bằng `inject.py` ở 3 mức `sf = 0.005, 0.02, 0.05` (15 run sạch thuộc 3 bộ dữ liệu gốc, 30 run lỗi, tổng 27 kịch bản độc nhất), lưu kết quả tách riêng tại `results/diverse/`.
5. **Chỉ số bắt buộc**: Độ phủ (bước, cột, bảng, loại lỗi), Precision, Detection Recall, Forward Recall, F1, tỉ lệ đúng loại, tỉ lệ đúng bước và khoảng tin cậy Wilson 95%.
6. **Khả năng mở rộng (`auditor/scale.py`)**: đo 3 lần lặp lấy trung vị tại 4 mốc `sf = 0.017, 0.17, 1.0, 2.0` (~100K, 1M, 6M, 12M dòng `lineitem`). Chỉ `audit_s` đo thời gian chạy trong tiến trình (`in-process`, không tính khởi động Python); `peak_mb` (`peak_wset`) đo trên tiến trình con `audit.py` nên bao gồm ~70 MB nền trình thông dịch Python, trên cấu hình máy đo chuẩn (**AMD Ryzen 9 8945HX, 32 GB RAM, Windows 11**).

---

## 7. Phân công 4 thành viên và quyền sở hữu file

Nguyên tắc: mỗi file chỉ có một chủ sở hữu để chỉnh sửa song song không xung đột.

| Vai | Thành viên | File sở hữu | Trạng thái hiện tại (20/12) |
|---|---|---|---|
| **A** | Nguyễn Đức Dũng | `pipelines/orders/*`, `auditor/audit.py`, `auditor/scale.py`, `auditor/sweep.py`, `auditor/ablation.py`, `auditor/baseline_pandas.py`, `samples/lineage.json`, `README.md`, `requirements.txt`, `results/*.json`, `results/*.csv`, `results/SUMMARY.md`, `results/diverse/*` | Đã hoàn thành toàn bộ mã nguồn, bộ `stress`/`diverse`, benchmark đa worker, 2 baseline đối chứng và `SUMMARY.md` |
| **B** | Lê Hoàng Anh | `auditor/collect.py`, `auditor/lineage.py`, `UI/app.py`, bộ ẩn 30 run | Đã hoàn thành `collect.py`, `lineage.py`, `UI/app.py`, bộ ẩn 30 run, bộ ảnh minh chứng UI và sơ đồ kiến trúc |
| **C** | Nguyễn Thị Kiều Trinh | `auditor/reconcile.py`, `auditor/rules.yaml`, `samples/findings.json` (khi thêm `rule`/`impact`) | Đã chốt `reconcile.py` và `rules.yaml` (`never_auto_close`); đã đồng bộ `samples/findings.json` |
| **E** | Nguyễn Xuân Bắc | `auditor/evaluate.py`, `results/figures/*.png` | Đã chốt `evaluate.py` và merge PR #2 bộ 4 biểu đồ 300 DPI (`results/figures/*.png`) |

---

## 8. Bất biến kỹ thuật và tiêu chí hoàn thành (Definition of Done)

### Các bất biến không được vi phạm
- **NFR1 (Chỉ đọc):** `auditor/` và `UI/app.py` tuyệt đối không sửa dữ liệu pipeline hay `findings.json`.
- **NFR2 (Truy vết):** Mọi finding đều có ít nhất một mục `evidence[]` đối chiếu được.
- **NFR3 (Độc lập):** Không module kiểm toán nào được đọc `runs/ground_truth*.json`; chỉ `auditor/evaluate.py` được đọc.
- **NFR4 (Tái lập):** Chạy lại cùng đầu vào và tham số cho cùng kết quả phát hiện.
- **NFR7 (Riêng tư):** Bằng chứng trong `evidence.json` và `findings.json` chỉ chứa số tổng hợp, không lưu dữ liệu thô từng bản ghi.
- **NFR5 (Hiệu năng) & NFR6 (Mở rộng cấu hình):** giữ từ SDS 10/11 — NFR5 chứng minh qua benchmark 4 quy mô tới 12M dòng (`0,74s`), NFR6 thể hiện qua việc thêm cặp bảo toàn/khoảng giá trị/khóa duy nhất trong `auditor/rules.yaml` (loại luật mới hoàn toàn vẫn cài trong `reconcile.py`).
- **Trung thực thực nghiệm:** Không báo cáo số đo chưa chạy thật; không giữ các gói không sử dụng trong `requirements.txt` (xóa `networkx` nếu không import ở bất kỳ file nào).

### Tiêu chí đóng băng code (Checklist cuối cùng)
- [x] `auditor/reconcile.py` và `auditor/rules.yaml` hoàn tất sửa lỗi và chốt ngưỡng trên tập `dev`.
- [x] `auditor/evaluate.py` chia phân tầng theo `(fault, ratio)`, tính coverage cho cả `hidden`, dùng đường dẫn tương đối trong `results/metrics.json`.
- [x] Chạy sạch trên máy tích hợp: `python auditor/audit.py --all runs` (không `--skip-collect`), `python auditor/scale.py --sf 0.017 0.17 1 2`, `python auditor/evaluate.py`, `python auditor/sweep.py`.
- [x] `UI/app.py` chạy sạch với `python -m streamlit run UI/app.py` (không còn run lỗi cũ ngoài bộ chính/ẩn/stress/diverse).
- [x] Đủ biểu đồ chuẩn trong `results/figures/*.png` khớp số liệu `results/*.csv`, `results/metrics.json`.
- [x] `README.md`, `requirements.txt` và `samples/` đồng bộ 100% với mã nguồn; các ghi chú nội bộ không nằm trong lịch sử GitHub công khai.
