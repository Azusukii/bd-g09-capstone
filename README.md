# bd-g09-capstone

Nhóm 09, Đề tài 16: kiểm toán tự động và xác minh lineage dữ liệu.

Repo gồm pipeline mẫu bị kiểm toán trong `pipelines/orders/`, bộ kiểm toán trong `auditor/` và giao diện duyệt trong `UI/app.py`.

## Kiến trúc hệ thống 4 tầng

![Kiến trúc hệ thống Big Data 4 tầng](docs/architecture_system.png)

## Cài đặt

Cần Python 3.11 trở lên. Lần chạy đầu cần mạng để DuckDB tải extension `tpch` và sinh dữ liệu.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # Linux, macOS
python -m pip install -r requirements.txt
```

> Trên Windows, nếu đổi tên hoặc di chuyển thư mục `.venv`, hãy chạy cài đặt qua `python -m pip` thay vì gọi thẳng `pip`.

## Cấu trúc thư mục

- `pipelines/orders/`: pipeline mẫu 3 bước SQL (`run.py`, `inject.py`, `stress.py`, `spec.yaml`, `steps/*.sql`).
- `auditor/`: bộ kiểm toán (`collect.py`, `lineage.py`, `reconcile.py`, `rules.yaml`, `audit.py`, `evaluate.py`, `scale.py`, `sweep.py`, `plot_figures.py`).
- `UI/app.py`: giao diện Streamlit để xem bằng chứng, duyệt sai lệch và xuất báo cáo.
- `docs/`: tài liệu thiết kế (`DESIGN.md`) và sơ đồ kiến trúc 4 tầng (`architecture_system.drawio`, `architecture_system.png`).
- `samples/`: file mẫu làm hợp đồng định dạng JSON/YAML giữa các module.
- `results/`: kết quả đo chính thức (`metrics.json`, `detection_by_fault.csv`, `scalability.csv`, `scalability_raw.csv`, `threshold_sweep.csv`, `SUMMARY.md`, `diverse/`, `figures/*.png`).
- `data/`, `runs/`: dữ liệu nguồn và dữ liệu sinh theo từng lần chạy (không đưa lên git).

## Chạy pipeline

Chạy từ thư mục gốc của repo.

Một run sạch:

```bash
python pipelines/orders/run.py --run-id r0001 --sf 0.01
```

Một run có lỗi, ví dụ mất 1% dòng ở bước `totals`:

```bash
python pipelines/orders/run.py --run-id r0002 --sf 0.01 --fault drop_rows --ratio 0.01
```

> Lưu ý khi demo/chạy nháp: `run.py` CLI mặc định ghi thêm dòng tương ứng vào `runs/ground_truth.json`. Khi chạy demo hoặc thử nghiệm không muốn làm thay đổi bộ đáp án chuẩn 60 run, thêm cờ `--no-truth`:
> ```bash
> python pipelines/orders/run.py --run-id r9999 --sf 0.01 --fault drop_rows --no-truth
> ```

Bộ thử nghiệm 60 run (20 sạch, 40 lỗi, mỗi loại lỗi 8 run, tỉ lệ xoay vòng 0,5%, 1%, 5%):

```bash
python pipelines/orders/inject.py --n-clean 20 --n-fault 40 --sf 0.01 --seed 1
```

Lệnh này ghi đè các run cùng số thứ tự. Dùng `--start` để bắt đầu từ số khác.

Bộ lỗi ẩn 30 run (10 sạch, 20 lỗi, tỉ lệ 0,2%, 2%, 10%):

```bash
python pipelines/orders/inject.py --n-clean 10 --n-fault 20 --sf 0.01 --seed 2 --start 201 --ratios 0.002 0.02 0.1 --truth runs/ground_truth_hidden.json
```

Bộ ca biên stress 8 run (R02, R03, lỗi bước `stage_lineitem`, lỗi kép và 2 run sạch khác quy mô):

```bash
python pipelines/orders/stress.py
```

Bộ đa cỡ dữ liệu 45 run ở 3 mức `sf = 0.005, 0.02, 0.05` (15 run sạch thuộc 3 bộ dữ liệu gốc, 30 run lỗi, tổng 27 kịch bản độc nhất):

```bash
python pipelines/orders/inject.py --n-clean 5 --n-fault 10 --sf 0.005 --seed 11 --start 401 --truth runs/ground_truth_diverse.json
python pipelines/orders/inject.py --n-clean 5 --n-fault 10 --sf 0.02  --seed 12 --start 416 --truth runs/ground_truth_diverse.json
python pipelines/orders/inject.py --n-clean 5 --n-fault 10 --sf 0.05  --seed 13 --start 431 --truth runs/ground_truth_diverse.json
```

## Chạy kiểm toán

Chạy từ thư mục gốc của repo:

- Kiểm toán một run:

```bash
python auditor/audit.py runs/r0009
```

- Kiểm toán toàn bộ các run trong `runs/` (tuần tự hoặc song song theo `run_id`):

```bash
python auditor/audit.py --all runs
python auditor/audit.py --all runs --workers 4
```

- Chỉ chạy lại phần đối chiếu luật từ `evidence.json` và `lineage.json` có sẵn:

```bash
python auditor/audit.py --all runs --skip-collect
```

- Chế độ theo dõi liên tục thư mục `runs/` (tự động kiểm toán khi run mới ghi sự kiện `DONE`):

```bash
python auditor/audit.py --watch runs
```

## Giao diện duyệt phát hiện

Khởi chạy từ thư mục gốc của repo (sau khi đã chạy kiểm toán ít nhất một run):

```bash
python -m streamlit run UI/app.py
```

Các chức năng chính trên giao diện:

- Chọn run từ thanh bên (có tùy chọn lọc chỉ hiện run còn phát hiện chờ duyệt), lọc theo mức rủi ro và trạng thái.
- Xem bảng sai lệch và đối chiếu từng mục bằng chứng trực tiếp với `evidence.json`, `spec.yaml` và `lineage.json`.
- Nhập tên người duyệt, kèm ghi chú tùy chọn, để bấm **Xác nhận** hoặc **Bác bỏ** (lưu nối thêm theo kiểu append-only vào `runs/<run_id>/reviews.json`, giữ nguyên `findings.json`).
- Tải báo cáo kiểm toán dạng Markdown (`<run_id>_report.md`).
- Xem sơ đồ lineage mức bảng (tô đỏ các bước có sai lệch chưa bị bác bỏ) cùng bảng trạng thái và cạnh lineage mức cột.

## Đánh giá và đo khả năng mở rộng

- Tính độ phủ kiểm toán và độ chính xác phát hiện (Precision, Recall phát hiện, Recall chuyển duyệt, F1, khoảng tin cậy Wilson 95%):

```bash
python auditor/evaluate.py
```

Kết quả được ghi vào `results/metrics.json` và `results/detection_by_fault.csv` (tự động bao gồm tập ẩn `hidden` và tập `stress` nếu tồn tại file ground truth tương ứng).

- Đánh giá riêng bộ đa cỡ dữ liệu (lưu vào `results/diverse/` để không ghi đè số chính thức):

```bash
python auditor/evaluate.py --ground-truth runs/ground_truth_diverse.json --out results/diverse
```

- Quét ngưỡng `thresholds.low` (`0.15` đến `0.40`) trên tập `dev` để so sánh chính sách `score_only` và `never_auto_close`:

```bash
python auditor/sweep.py
```

Kết quả được ghi vào `results/threshold_sweep.csv`.

- Vẽ bộ 4 biểu đồ 300 DPI từ các file CSV/JSON trong `results/`:

```bash
python auditor/plot_figures.py
```

Kết quả được ghi vào `results/figures/*.png`.

- Đo thời gian từng module và bộ nhớ đỉnh ở các quy mô từ ~100 nghìn đến ~12 triệu dòng `lineitem`:

```bash
python auditor/scale.py --sf 0.017 0.17 1 2
```

Kết quả được ghi vào `results/scalability.csv` và `results/scalability_raw.csv`. Số đo chính thức thực hiện trên máy cấu hình AMD Ryzen 9 8945HX (16 nhân / 32 luồng), 32 GB RAM, Windows 11 Home; chỉ `audit_s` là thời gian chạy trong tiến trình (`in-process`, không gồm thời gian khởi động Python interpreter), còn `peak_mb` đo trên tiến trình con `audit.py` nên bao gồm ~70 MB nền trình thông dịch Python.

- Bảng tổng hợp số liệu chốt dùng cho báo cáo và slide xem tại `results/SUMMARY.md`.

## Kết quả của mỗi run

```text
data/tpch_sf0.01.duckdb      dữ liệu nguồn, sinh một lần
runs/<run_id>/
  events.jsonl               nhật ký thực thi: START, COMPLETE, DONE
  logs.txt                   log dạng chữ
  steps/*.sql                đúng các câu SQL đã chạy, kể cả bước không khai báo
  tables/*.parquet           bảng đầu ra của từng bước
  evidence.json              bằng chứng thu thập và thống kê cột (collect.py)
  lineage.json               đồ thị lineage bảng và cột (lineage.py)
  findings.json              danh sách sai lệch và điểm rủi ro (reconcile.py)
  timing.json                thời gian chạy từng bước kiểm toán (audit.py)
  reviews.json               lịch sử quyết định của người duyệt (UI/app.py)
runs/ground_truth.json       đáp án lỗi đã tiêm, auditor không được đọc
```

`data/` và `runs/` không đưa lên git. Mỗi người tự chạy để có dữ liệu.

## Năm loại lỗi

| Lỗi | Bước | Làm gì |
|---|---|---|
| drop_rows | totals | xóa một phần dòng của order_totals |
| duplicate_rows | stage_orders | chèn lặp một phần dòng của staging_orders |
| undocumented_step | stage_orders | chạy thêm `adhoc_update_orders`, tăng 10% giá khoảng 5% số đơn |
| schema_change | stage_lineitem | đổi `l_extendedprice` sang VARCHAR |
| hash_mismatch | stage_orders | tăng 1% giá sau khi bước báo COMPLETE, trước khi lưu parquet |

## Cấu hình và định dạng file

- Khai báo pipeline, schema, kỳ vọng và nguồn cột: `pipelines/orders/spec.yaml`.
- Luật kiểm tra, trọng số, độ quan trọng bước và ngưỡng rủi ro: `auditor/rules.yaml`.
- Quy ước định dạng file mẫu: `samples/README.md`.
