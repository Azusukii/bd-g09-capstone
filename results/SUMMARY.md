# Bảng tổng hợp số liệu chốt (Single Source of Truth)

Cập nhật: **20/12/2026** | Nguồn trích xuất: `results/metrics.json`, `results/diverse/metrics.json`, `results/threshold_sweep.csv`, `results/scalability.csv`, `results/scalability_raw.csv`, `docs/workers_benchmark.md`, `results/ablation_baseline.csv`, `results/baseline_pandas.csv` và `runs/r0206`, `runs/r0301..r0308`.  
Mọi thành viên chỉ sử dụng số liệu trong tài liệu này khi viết báo cáo IEEE và làm slide thuyết trình.

---

## 1. Độ chính xác phát hiện trên 4 bộ dữ liệu (Tổng 143 run)

Toàn bộ 143 run (`r0001..r0060`, `r0201..r0230`, `r0301..r0308`, `r0401..r0445`) chạy kiểm toán trọn luồng qua `auditor/audit.py --all runs` (lần chạy đơn ban đầu 11/12 hết **13,81 giây**; trung vị 3 vòng đo chuẩn ngày 15/12 xem tại Mục 6), 0 lỗi, 153 findings (52 high, 152 needs_review, 1 auto_closed).
Lưu ý về mức độ đa dạng: vì dữ liệu nguồn TPC-H cố định theo `sf` và lỗi chọn dòng bằng `hash(key)`, 15 run sạch trong bộ `diverse` thực chất thuộc **3 bộ dữ liệu sạch** (`sf = 0.005, 0.02, 0.05`). Tổng hợp cả 4 bộ thử nghiệm gồm **4 bộ dữ liệu sạch khác nhau** theo 4 mức `sf = 0.005, 0.01, 0.02, 0.05`.

| Tập dữ liệu | Số run (Lỗi / Sạch) | Kịch bản độc nhất | TP / FN / FP / TN | Precision | Recall [Wilson 95% CI] | Forward Recall | Type Match | Step Match | Clean Forwarded |
|---|---|---|---|---|---|---|---|---|---|
| **Chính (`all`)** | 60 (40 / 20) | 12 | 40 / 0 / 0 / 20 | 100,0% | 100,0% [91,2%, 100,0%] | 100,0% | 100,0% | 100,0% | 0 |
| **Tối ưu ngưỡng (`dev`)** | 23 (15 / 8) | 12 | 15 / 0 / 0 / 8 | 100,0% | 100,0% [79,6%, 100,0%] | 100,0% | 100,0% | 100,0% | 0 |
| **Kiểm tra (`test`)** | 37 (25 / 12) | 12 | 25 / 0 / 0 / 12 | 100,0% | 100,0% [86,7%, 100,0%] | 100,0% | 100,0% | 100,0% | 0 |
| **Bộ ẩn (`hidden`)** | 30 (20 / 10) | 12 | 20 / 0 / 0 / 10 | 100,0% | 100,0% [83,9%, 100,0%] | 100,0% | 100,0% | 100,0% | 0 |
| **Ca biên (`stress`)** | 8 (6 / 2) | 8 | 6 / 0 / 0 / 2 | 100,0% | 100,0% [61,0%, 100,0%] | 100,0% | 100,0% | **83,3%** [43,6%, 97,0%] | 0 |
| **Đa cỡ (`diverse`, `sf` 0.005 / 0.02 / 0.05)** | 45 (30 / 15) | 27 | 30 / 0 / 0 / 15 | 100,0% | 100,0% [88,6%, 100,0%] | 100,0% | 100,0% | 100,0% | 0 |

---

## 2. Độ phủ kiểm toán 4 chiều

Số liệu trùng khớp trên cả tập chính (`main`, 60 run), tập ẩn (`hidden`, 30 run) và tập đa cỡ (`diverse`, 45 run):

| Chiều đo | Giá trị toàn bộ run | Run có bước không khai báo (`undocumented_step`) | Ghi chú định nghĩa |
|---|---|---|---|
| **Độ phủ bước (`step`)** | **96,7%** | **75,0%** | Run có bước lậu `adhoc_update_orders` chỉ đạt 3/4 bước khai báo trong `spec.yaml` |
| **Độ phủ cột (`column`)** | **100,0%** | **100,0%** | Tính trên tập các cột đã khai báo trong `spec.yaml` |
| **Độ phủ bảng (`table`)** | **100,0%** | **100,0%** | Tỉ lệ bảng đầu ra được tính lại `recomputed` và `profile` |
| **Loại lỗi có luật phát hiện** | **7 / 7** | **7 / 7** | Đếm số loại lỗi chuẩn có ít nhất một luật định nghĩa trong `auditor/rules.yaml` (9 luật `R01–R09`) |

---

## 3. Phân tích 8 ca biên `stress` (`r0301`–`r0308`) và ca tự đóng mềm `r0206`

Tập `stress` xác nhận toàn bộ **9/9 luật đã kích hoạt ít nhất một lần** (riêng `R09` chưa có ca thử riêng mà chỉ kích hoạt một lần như hệ quả phụ tại `r0206` và gán bước theo bảng tử số `stage_orders`), đồng thời ghi nhận các giới hạn thực nghiệm sau:

| Run | Kịch bản tiêm | Luật bắn & Điểm (`score`) | Trạng thái | Phân tích cơ chế |
|---|---|---|---|---|
| `r0301` | `sql_unverified` ở `stage_orders` (sửa 1 byte file SQL) | `R03` (`sql_unverified`, 0,720, `high`) | `needs_review` | Phát hiện SHA-256 file SQL lệch nhật ký; `lineage.py` hạ bước đó xuống `unknown`. |
| `r0302` | `lineage_mismatch` ở `totals` (ghi đè `totals.sql` và cập nhật `sql_sha256` sau khi chạy pipeline sạch) | `R02` (`lineage_mismatch`, 0,800, `high`) | `needs_review` | Cô lập và kiểm chứng kịch bản nhật ký khai lệch `spec.yaml` với `sql_sha256` khớp (thiếu `staging_lineitem.l_extendedprice`, thừa `staging_orders.o_totalprice`). Không kiểm chứng kịch bản pipeline chạy lệch SQL vì auditor không chạy lại SQL trên Parquet. |
| `r0303` | `drop_rows` 2% ở `stage_lineitem` | `R05` (`expectation_violated`, 0,467, `medium`) | `needs_review` | **Định vị lệch bước** (`step = totals` thay vì `stage_lineitem`), kéo `step_match` xuống 83,3% (5/6), do `stage_lineitem` dùng điều kiện `<=` để cho phép lọc NULL nên lỗi trượt xuống `totals`. |
| `r0304` | `duplicate_rows` 2% ở `stage_lineitem` | `R05` (`expectation_violated`, 0,375, `medium`) | `needs_review` | Bắt đúng tại `stage_lineitem` do bảng gốc không có NULL nên nhân đôi 2% vượt `rows(raw_lineitem)`. Nếu dữ liệu thực lọc > 2% dòng NULL hợp lệ thì ca này vẫn có thể lọt qua `<=`. |
| `r0305` | Lỗi kép: `schema_change` (`l_extendedprice` thành `VARCHAR`) + `drop_rows` 2% (`totals`) | `R04` (0,640) + `R05` (0,467), đều `medium` | `needs_review` | **Che khuất lỗi**: cột `l_extendedprice` đổi sang `VARCHAR` khiến `collect.py` không tính được `sum`, làm `R08` bảo toàn tổng không kích hoạt. `evaluate.py` chấm lỗi chính (`schema_change`); việc bắt đủ cả hai lỗi được kiểm tra thủ công trong `findings.json`. |
| `r0306` | Lỗi kép: `undocumented_step` + `hash_mismatch` 1% (`stage_orders`) | `R01` (0,800) + `R07` (0,800), đều `high` | `needs_review` | Bắt đồng thời cả bước không khai báo lẫn chỉnh sửa file Parquet sau khi bước báo `COMPLETE`. `evaluate.py` chấm lỗi chính (`undocumented_step`); việc bắt đủ cả hai lỗi được kiểm tra thủ công trong `findings.json`. |
| `r0307` | Run sạch ở `sf=0.02` | Không có finding | `TN` | 0 cảnh báo nhầm. |
| `r0308` | Run sạch ở `sf=0.05` | Không có finding | `TN` | 0 cảnh báo nhầm. |
| `r0206` | Tập ẩn: `drop_rows` 10% ở `totals` | `R05` (0,900), `R08` (0,850), `R09` (0,275) | `needs_review` (2), `auto_closed` (1) | Minh chứng `never_auto_close`: hai bất biến cứng (`R05`, `R08`) giữ lại duyệt, trong khi cảnh báo mềm `R09` (`value_out_of_range` mức `low`) vẫn được tự đóng (và gán bước theo bảng tử số `stage_orders`). |

---

## 4. Kết quả quét ngưỡng `thresholds.low` trên tập `dev` (23 run, 24 findings)

Trích từ `results/threshold_sweep.csv` (15 run lỗi, 8 run sạch; `Clean FP = 0` ở mọi cấu hình):

| Chính sách | Ngưỡng `low` | Faulty Forwarded | Forward Recall | Findings tự đóng | Tỉ lệ tự đóng | High / Medium / Low |
|---|---|---|---|---|---|---|
| `score_only` | 0,15 | 15 / 15 | 100,0% | 0 / 24 | 0,0% | 10 / 14 / 0 |
| `score_only` | 0,20 | 15 / 15 | 100,0% | 1 / 24 | 4,2% | 10 / 13 / 1 |
| `score_only` | 0,25 | 14 / 15 | 93,3% | 5 / 24 | 20,8% | 10 / 9 / 5 |
| `score_only` | 0,30 | 13 / 15 | 86,7% | 7 / 24 | 29,2% | 10 / 7 / 7 |
| `score_only` | 0,35 | 11 / 15 | 73,3% | 10 / 24 | 41,7% | 10 / 4 / 10 |
| `score_only` | 0,40 | 11 / 15 | 73,3% | 10 / 24 | 41,7% | 10 / 4 / 10 |
| `never_auto_close` | 0,15 | 15 / 15 | 100,0% | 0 / 24 | 0,0% | 10 / 14 / 0 |
| `never_auto_close` | 0,20 | 15 / 15 | 100,0% | 0 / 24 | 0,0% | 10 / 13 / 1 |
| `never_auto_close` | 0,25 | 15 / 15 | 100,0% | 0 / 24 | 0,0% | 10 / 9 / 5 |
| **`never_auto_close`** | **0,30 (chốt)** | **15 / 15** | **100,0%** | **0 / 24** | **0,0%** | **10 / 7 / 7** |
| `never_auto_close` | 0,35 | 15 / 15 | 100,0% | 0 / 24 | 0,0% | 10 / 4 / 10 |
| `never_auto_close` | 0,40 | 15 / 15 | 100,0% | 0 / 24 | 0,0% | 10 / 4 / 10 |

---

## 5. Khả năng mở rộng (Scalability từ ~102K đến ~12M dòng `lineitem`)

Đo trung vị qua 3 lần lặp mỗi mốc trên máy **AMD Ryzen 9 8945HX (16 nhân / 32 luồng), 32 GB RAM (27,8 GB khả dụng), Windows 11 Home (build 10.0.26300)**.

| `sf` | `orders_rows` | `lineitem_rows` | `pipeline_s` (min–max) | `collect_s` | `lineage_s` | `reconcile_s` | `audit_s` | `peak_mb` (min–max) | Thông lượng (`lineitem_rows / audit_s`) |
|---|---|---|---|---|---|---|---|---|---|
| 0,017 | 25.500 | 102.431 | 0,20s (0,20–0,24) | 0,09s | 0,05s | 0,01s | 0,15s | 76,4 MB (76,2–77,2) | 682.873 dòng/s |
| 0,17 | 255.000 | 1.020.116 | 0,37s (0,36–0,39) | 0,18s | 0,05s | 0,01s | 0,24s | 116,9 MB (116,6–118,3) | 4.250.483 dòng/s |
| 1,0 | 1.500.000 | 6.001.215 | 2,00s (1,20–2,51) | 0,44s | 0,05s | 0,01s | 0,50s | 347,8 MB (311,9–354,7) | 12.002.430 dòng/s |
| 2,0 | 3.000.000 | 11.997.996 | 8,48s (4,99–10,51) | 0,68s | 0,05s | 0,01s | 0,74s | 546,3 MB (539,6–552,7) | 16.213.508 dòng/s |

- **Tỉ lệ tăng trưởng:** Khi dữ liệu bảng `lineitem` tăng **117 lần** (102.431 lên 11.997.996 dòng), thời gian kiểm toán chỉ tăng **4,9 lần** (0,15s lên 0,74s).
- **Overhead kiểm toán tại 12M dòng:** `audit_s / pipeline_s = 0,74 / 8,48 = 8,7%` (tính theo trung vị; qua 3 lần lặp `pipeline_s` dao động `4,99–10,51s` nên overhead dao động trong khoảng **7,0%–14,8%**).
- **Chi phí cố định vs. tuyến tính dưới tuyến:** `lineage_s` (0,05s) và `reconcile_s` (0,01s) bất biến theo kích thước dữ liệu vì chỉ đọc câu SQL và số tổng hợp trong `evidence.json`; `collect_s` tăng chậm nhờ thực thi vector hóa và bỏ qua quét từng bản ghi của DuckDB trên định dạng cột Parquet.
- **Lưu ý phương pháp đo:** Chỉ `audit_s` đo thời gian chạy trong tiến trình (`in-process`, không gồm chi phí khởi động Python interpreter). Ngược lại, `peak_mb` (`peak_wset`) đo trên tiến trình con `audit.py` khởi chạy từ `scale.py`, nên đã bao gồm khoảng 70 MB bộ nhớ nền của trình thông dịch Python và các thư viện nạp sẵn. `pipeline_s` ở mốc 12M dòng dao động 4,99–10,51s do biến thiên I/O ghi Parquet ra đĩa giữa các lần lặp.

---

## 6. Benchmark điều phối đa worker (`docs/workers_benchmark.md`)

Đo 3 vòng lặp liên tiếp trên toàn bộ 143 run (12/12 lượt khớp tuyệt đối `143/143 run, 0 lỗi, 153 finding`):

| Cấu hình | Trung vị Audit | Speedup (Audit) | Hiệu suất | Trung vị CLI |
|---|---:|---:|---:|---:|
| `1W` (baseline) | 12,29s | 1,00× | 100,0% | 14,62s |
| `2W` | 7,12s | 1,73× | 86,3% | 7,98s |
| `4W` | 4,46s | 2,76× | 68,9% | 6,76s |
| `8W` | **4,17s** | **2,95×** | 36,8% | **6,49s** |

---

## 7. Hai thí nghiệm đối chứng (Baselines)

- **Tắt từng nhóm luật (`results/ablation_baseline.md`, 143 run, 96 lỗi / 47 sạch):**
  - Chỉ `R04–R06` (lược đồ, số dòng, trùng khóa): Detection Recall **59,4%**, Forward Recall **36,5%**, độ phủ cột **0,0%**.
  - Thêm `R07–R08` (mã băm, bảo toàn tổng): Detection Recall **79,2%**, Forward Recall **61,5%**, độ phủ cột **0,0%**.
  - Đủ 9 luật + SQL nhưng dùng ngưỡng cũ `score_only @ 0.30`: Detection Recall **100,0%**, Forward Recall **82,3%**, độ phủ cột **99,7%** (`998/1.001` cặp cột do `r0301` từ chối SQL sai SHA-256).
  - Cấu hình hiện tại (đủ 9 luật + SQL + `always_review`/`never_auto_close`): Detection Recall **100,0%**, Forward Recall **100,0%**, độ phủ cột **99,7%**, `0` FP.
- **Pandas vs DuckDB (`results/baseline_pandas.md`, trung vị 3 vòng, tiến trình con khởi tạo nguội):**
  - Qua 4 mốc `102K → 12M` dòng, DuckDB nhanh hơn Pandas **`3,82×–6,36×`** và tiết kiệm RAM đỉnh **`1,38×–1,63×`**.
  - Tại **12 triệu dòng (`sf = 2.0`)**: DuckDB **`0,87s / 578,1 MB`** so với Pandas **`5,26s / 941,0 MB`** (nhanh hơn **6,03×**, ít RAM hơn **1,63×**). *(Giá trị này cao hơn nhẹ `0,68s / 546,3 MB` trong `scale.py` do mỗi vòng đều chạy trong tiến trình con khởi tạo nguội.)*

---

## 8. Quy ước thuật ngữ và giả định trình bày bắt buộc

1. **Thuật ngữ thu bằng chứng:** Viết **"tính lại từ file Parquet đầu ra"** thay vì "tính toán độc lập", vì `run.py` và `collect.py` dùng chung hàm băm `hash(concat_ws('|', ...))` để kiểm tra tính nhất quán giữa nhật ký và file lưu trữ.
2. **Mô hình tin cậy (Trust Model):** Bộ kiểm toán tin tưởng các bản ghi `events.jsonl` (trừ trường hợp sửa file sau `COMPLETE` do R07 kiểm tra) và các file SQL được lưu trong `runs/<run_id>/steps/` (đối chiếu SHA-256 bởi R03). Do auditor không thực thi lại câu SQL trên dữ liệu thô, hệ thống không phát hiện trường hợp dữ liệu Parquet sinh từ một SQL nhưng nhật ký và file SQL lưu trữ bị thay bằng một SQL khác có SHA-256 khớp (như kịch bản `r0302`).
3. **Quan sát lineage:** Lineage cấp bảng đọc từ sự kiện thực thi (`events.jsonl`) kết hợp trích xuất bảng nguồn trong SQL (`sql_inputs`); lineage cấp cột dựng từ phân tích tĩnh AST bằng `sqlglot`, không theo vết từng dòng lúc thực thi (row-level runtime instrumentation).
4. **Giới hạn hàm băm:** `concat_ws('|', ...)` bỏ qua giá trị `NULL` nên hai hàng có vị trí `NULL` khác nhau có thể cho cùng chuỗi ghép; tổng hash 64-bit theo từng dòng bảo đảm bất biến thứ tự dòng nhưng không phải hàm băm mật mã chống va chạm có chủ đích.
5. **Tách tập đánh giá và hiệu lực tự đóng:** Chính sách `never_auto_close` được chốt sau khi phân tích kết quả 60 run chính (06/12); do đó chỉ hai bộ `stress` và `diverse` sinh sau mốc chốt mới đóng vai trò tập giữ kín hoàn toàn. Với chính sách mới, chỉ có 1/153 finding được tự đóng (`r0206-F03` từ `R09`), nên tải duyệt thực tế gần 100% và điểm số rủi ro chủ yếu phục vụ xếp hạng ưu tiên.
