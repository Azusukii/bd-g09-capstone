# Kết quả Đối chứng Ablation Baseline (143 lượt chạy)

Nguồn dữ liệu: chạy **chỉ đọc** trên 143 thư mục `runs/r*` (`60 main` + `30 hidden` + `8 stress` + `45 diverse`) qua `auditor/ablation.py`.

## 1. Bảng tổng hợp toàn bộ 143 run (96 lỗi / 47 sạch)

| Cấu hình | TP / FN / FP / TN | Precision | Detection Recall [95% CI] | Forward Recall [95% CI] | F1 | Type Match | Step Match | Col Coverage | Needs Review / Auto-Closed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **B1: DQ cơ bản (R04–R06)** | 57/39/0/47 | 100.0% | 59.4% [49.4%, 68.7%] | 36.5% [27.5%, 46.4%] | 74.5% | 59.4% | 58.3% | 0.0% | 40 / 36 (47.4%) |
| **B2: DQ + Hash (R04–R08)** | 76/20/0/47 | 100.0% | 79.2% [70.0%, 86.1%] | 61.5% [51.5%, 70.6%] | 88.4% | 78.1% | 78.1% | 0.0% | 77 / 54 (41.2%) |
| **B3: 9 luật + AST score_only @0.30** | 96/0/0/47 | 100.0% | 100.0% [96.2%, 100.0%] | 82.3% [73.5%, 88.6%] | 100.0% | 100.0% | 99.0% | 99.7% | 98 / 55 (35.9%) |
| **Đề xuất: 9 luật + AST two-tier @0.30** | 96/0/0/47 | 100.0% | 100.0% [96.2%, 100.0%] | 100.0% [96.2%, 100.0%] | 100.0% | 100.0% | 99.0% | 99.7% | 152 / 1 (0.7%) |

## 2. Chi tiết theo từng tập dữ liệu

| Tập | Cấu hình | Runs (L/S) | Detection Recall | Forward Recall | Type Match | Step Match | Auto-Closed |
|---|---|---:|---:|---:|---:|---:|---:|
| `dev` | B1_dq_basic | 23 (15/8) | 60.0% | 40.0% | 60.0% | 60.0% | 5/12 (41.7%) |
| `dev` | B2_dq_hash | 23 (15/8) | 80.0% | 66.7% | 80.0% | 80.0% | 7/21 (33.3%) |
| `dev` | B3_full_score_only | 23 (15/8) | 100.0% | 86.7% | 100.0% | 100.0% | 7/24 (29.2%) |
| `dev` | Proposed | 23 (15/8) | 100.0% | 100.0% | 100.0% | 100.0% | 0/24 (0.0%) |
| `test` | B1_dq_basic | 37 (25/12) | 60.0% | 36.0% | 60.0% | 60.0% | 10/20 (50.0%) |
| `test` | B2_dq_hash | 37 (25/12) | 80.0% | 64.0% | 80.0% | 80.0% | 14/35 (40.0%) |
| `test` | B3_full_score_only | 37 (25/12) | 100.0% | 84.0% | 100.0% | 100.0% | 14/40 (35.0%) |
| `test` | Proposed | 37 (25/12) | 100.0% | 100.0% | 100.0% | 100.0% | 0/40 (0.0%) |
| `main` | B1_dq_basic | 60 (40/20) | 60.0% | 37.5% | 60.0% | 60.0% | 15/32 (46.9%) |
| `main` | B2_dq_hash | 60 (40/20) | 80.0% | 65.0% | 80.0% | 80.0% | 21/56 (37.5%) |
| `main` | B3_full_score_only | 60 (40/20) | 100.0% | 85.0% | 100.0% | 100.0% | 21/64 (32.8%) |
| `main` | Proposed | 60 (40/20) | 100.0% | 100.0% | 100.0% | 100.0% | 0/64 (0.0%) |
| `hidden` | B1_dq_basic | 30 (20/10) | 60.0% | 40.0% | 60.0% | 60.0% | 6/16 (37.5%) |
| `hidden` | B2_dq_hash | 30 (20/10) | 80.0% | 60.0% | 80.0% | 80.0% | 10/28 (35.7%) |
| `hidden` | B3_full_score_only | 30 (20/10) | 100.0% | 80.0% | 100.0% | 100.0% | 11/33 (33.3%) |
| `hidden` | Proposed | 30 (20/10) | 100.0% | 100.0% | 100.0% | 100.0% | 1/33 (3.0%) |
| `stress` | B1_dq_basic | 8 (6/2) | 50.0% | 50.0% | 50.0% | 33.3% | 0/4 (0.0%) |
| `stress` | B2_dq_hash | 8 (6/2) | 66.7% | 66.7% | 50.0% | 50.0% | 0/5 (0.0%) |
| `stress` | B3_full_score_only | 8 (6/2) | 100.0% | 100.0% | 100.0% | 83.3% | 0/8 (0.0%) |
| `stress` | Proposed | 8 (6/2) | 100.0% | 100.0% | 100.0% | 83.3% | 0/8 (0.0%) |
| `diverse` | B1_dq_basic | 45 (30/15) | 60.0% | 30.0% | 60.0% | 60.0% | 15/24 (62.5%) |
| `diverse` | B2_dq_hash | 45 (30/15) | 80.0% | 56.7% | 80.0% | 80.0% | 23/42 (54.8%) |
| `diverse` | B3_full_score_only | 45 (30/15) | 100.0% | 76.7% | 100.0% | 100.0% | 23/48 (47.9%) |
| `diverse` | Proposed | 45 (30/15) | 100.0% | 100.0% | 100.0% | 100.0% | 0/48 (0.0%) |

## 3. Phân rã số ca lỗi bị bỏ lọt (FN hoặc tự đóng nhầm) theo loại lỗi (toàn bộ 96 run lỗi)

| Cấu hình | Loại lỗi bị bỏ lọt ở tầng phát hiện (FN) | Loại lỗi bị tự đóng nhầm (auto_closed hết) |
|---|---|---|
| `B1_dq_basic` | `hash_mismatch` (18), `lineage_mismatch` (1), `sql_unverified` (1), `undocumented_step` (19) | `drop_rows` (8), `duplicate_rows` (14) |
| `B2_dq_hash` | `lineage_mismatch` (1), `sql_unverified` (1), `undocumented_step` (18) | `drop_rows` (8), `duplicate_rows` (9) |
| `B3_full_score_only` | Không | `drop_rows` (8), `duplicate_rows` (9) |
| `Proposed` | Không | Không |

## 4. Lưu ý phương pháp
- `B1 (dq_basic)` mô phỏng kiểm tra chất lượng dữ liệu truyền thống chỉ kiểm tra schema, số dòng và khóa trùng (`R04, R05, R06`), không có `content_hash` hay phân tích AST SQL.
- `B2 (dq_hash)` bổ sung băm nội dung và bảo toàn tổng (`R07, R08`), nhưng vẫn thiếu xác minh bước lạ, toàn vẹn SQL và đối chiếu lineage (`R01–R03`).
- `B3 (full_score_only)` tái tạo chính sách chấm điểm cũ trong SDS ngày 10/11 (ngưỡng `low = 0.30`, giữ `always_review` cho `R01/R03/R07`, không có `never_auto_close`).
- `Proposed` là cấu hình hiện tại trong `auditor/rules.yaml` và khớp tuyệt đối với `results/metrics.json`.
