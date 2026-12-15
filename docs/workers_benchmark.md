# Benchmark Điều phối Đa Worker (`audit.py --workers N`)

Tài liệu ghi nhận kết quả đo thực nghiệm có tái lập cho cơ chế điều phối đa tiến trình (`ProcessPoolExecutor`) của `auditor/audit.py` trên toàn bộ **143 runs**, lặp **3 vòng liên tiếp** ở mỗi cấu hình worker và lấy **trung vị (median)**.

## 1. Môi trường & Tập dữ liệu đo
- **Ngày đo:** 2026-12-15 (UTC+7)
- **Phần cứng & HĐH:** AMD Ryzen 9 8945HX (16 cores / 32 threads), 32 GB RAM, Windows 11
- **Python runtime:** Python 3.14.4 (`.venv\Scripts\python.exe`)
- **Phạm vi dữ liệu:** `143 runs` (`60 main` + `30 hidden` + `8 stress` + `45 diverse`)

## 2. Lệnh tái lập
Chạy tuần tự 3 vòng từ thư mục gốc `bd-g09-capstone/`:

```powershell
foreach ($r in 1, 2, 3) {
  foreach ($w in 1, 2, 4, 8) {
    .\.venv\Scripts\python.exe auditor/audit.py --all runs --workers $w
  }
}
```

## 3. Kết quả thô qua 3 vòng đo

Cả **12/12 lượt đo** đều thoát mã `0` và xuất kết quả **khớp tuyệt đối**:
> `Xong 143/143 run (bỏ qua 0, lỗi 0). Tổng 153 sai lệch, high 52, cần duyệt 152, tự đóng 1`

| Cấu hình | Vòng 1 Audit (CLI) | Vòng 2 Audit (CLI) | Vòng 3 Audit (CLI) | Trung vị Audit | Trung vị CLI | Cộng dồn Workers (V1 / V2 / V3 → **Median**) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`--workers 1`** | 12.28s (13.84s) | 12.29s (14.62s) | 12.31s (14.66s) | **12.29s** | **14.62s** | 12.28s / 12.29s / 12.31s → **12.29s** |
| **`--workers 2`** | 7.12s (8.63s) | 7.26s (7.98s) | 7.08s (7.82s) | **7.12s** | **7.98s** | 12.92s / 13.16s / 12.79s → **12.92s** |
| **`--workers 4`** | 4.44s (6.75s) | 4.46s (6.77s) | 4.47s (6.76s) | **4.46s** | **6.76s** | 13.90s / 13.96s / 14.16s → **13.96s** |
| **`--workers 8`** | 4.17s (6.49s) | 4.17s (6.51s) | 4.14s (6.47s) | **4.17s** | **6.49s** | 16.26s / 16.16s / 16.29s → **16.26s** |

*Ghi chú 2 cột thời gian:*
- **Audit (`audit.py`):** Thời gian vòng lặp kiểm toán 143 runs do chính `auditor/audit.py` báo cáo (không gồm khởi động interpreter ban đầu; ở `N >= 2` gồm cả thời gian spawn worker pool).
- **CLI (Wall-clock):** Tổng thời gian tiến trình đo bằng `System.Diagnostics.Stopwatch` (gồm cả startup Python, import `duckdb`/`sqlglot` và teardown).

## 4. Bảng tổng hợp trung vị (Số chuẩn đưa lên Slide)

| Số Worker (`--workers N`) | Trung vị Audit (`audit.py`) | Speedup (Audit) | Hiệu suất song song | Trung vị CLI (Wall-clock) | Speedup (CLI) | Kết quả kiểm toán |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1W (baseline)** | **12.29s** | **1.00×** | 100.0% | 14.62s | 1.00× | 143/143 run, 0 lỗi, 153 finding |
| **2W** | **7.12s** | **1.73×** | 86.3% | 7.98s | 1.83× | 143/143 run, 0 lỗi, 153 finding |
| **4W** | **4.46s** | **2.76×** | 68.9% | 6.76s | 2.16× | 143/143 run, 0 lỗi, 153 finding |
| **8W** | **4.17s** | **2.95×** | 36.8% | 6.49s | 2.25× | 143/143 run, 0 lỗi, 153 finding |

## 5. Giả thuyết kỹ thuật về hiện tượng bão hòa ở 8 Workers trên 1 máy đơn
*(Lưu ý: các nguyên nhân dưới đây là phân tích hợp lý từ kiến trúc chạy, chưa tách riêng thí nghiệm đơn biến để kiểm chứng độc lập.)*
1. **Nhiều khả năng do song song 2 tầng (2-level parallelism):** Tầng ngoài `ProcessPoolExecutor` chạy song song theo `run_id`, bên trong mỗi Worker thì DuckDB cũng tận dụng đa luồng. Khi tăng lên `8W`, tổng số luồng nội bộ có thể tranh chấp CPU trên cùng 1 máy làm thời gian cộng dồn tăng từ `12.29s` (`1W`) $\rightarrow$ `13.96s` (`4W`) $\rightarrow$ `16.26s` (`8W`).
2. **Chi phí Windows `spawn` & chia sẻ I/O trên tác vụ nhỏ:** Mỗi run quy mô chuẩn (`sf 0.005–0.05`) chỉ mất ~`0.09s–0.11s` khi ấm cache, nên từ `4W` lên `8W` lợi ích xử lý tiệm cận chi phí khởi tạo process trên Windows và đọc/ghi chung ổ đĩa (`4.46s` $\rightarrow$ `4.17s`). Khi scale out lên nhiều node/container độc lập (mục V.D), tranh chấp tài nguyên cục bộ sẽ được loại bỏ.
