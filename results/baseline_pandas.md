# Benchmark Đối chứng Hiệu năng: Pandas (In-Memory) vs DuckDB (Vectorized)

Đo cùng tác vụ thu thập bằng chứng trên 3 tệp Parquet (`staging_orders`, `staging_lineitem`, `order_totals`) + xác thực SHA-256 tệp `.sql`, mỗi engine chạy trong tiến trình con độc lập với cơ chế lấy mẫu `psutil.Process.memory_info().peak_wset` giống `auditor/scale.py`.

## 1. Bảng tổng hợp trung vị (3 vòng lặp)

| `sf` | `orders_rows` | `lineitem_rows` | DuckDB `collect_s` | Pandas `collect_s` | Speedup (Pandas / DuckDB) | DuckDB `peak_mb` | Pandas `peak_mb` | Tỉ lệ RAM (Pandas / DuckDB) | Ghi chú |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.017 | 25,500 | 102,431 | **0.09s** | 0.55s | **6.36×** | **112.3 MB** | 155.5 MB | **1.38×** | ok |
| 0.17 | 255,000 | 1,020,116 | **0.18s** | 0.69s | **3.82×** | **152.7 MB** | 234.2 MB | **1.53×** | ok |
| 1 | 1,500,000 | 6,001,215 | **0.50s** | 2.85s | **5.75×** | **369.1 MB** | 566.9 MB | **1.54×** | ok |
| 2 | 3,000,000 | 11,997,996 | **0.87s** | 5.26s | **6.03×** | **578.1 MB** | 941.0 MB | **1.63×** | ok |

## 2. Kết quả thô từng vòng

| `sf` | Engine | Lần | `collect_s` | `peak_mb` | Trạng thái |
|---:|---|---:|---:|---:|---|
| 0.017 | `duckdb` | 1 | 0.119s | 112.0 MB | ok |
| 0.017 | `duckdb` | 2 | 0.084s | 112.3 MB | ok |
| 0.017 | `duckdb` | 3 | 0.086s | 112.8 MB | ok |
| 0.017 | `pandas` | 1 | 2.222s | 156.7 MB | ok |
| 0.017 | `pandas` | 2 | 0.547s | 155.5 MB | ok |
| 0.017 | `pandas` | 3 | 0.475s | 155.3 MB | ok |
| 0.17 | `duckdb` | 1 | 0.209s | 151.1 MB | ok |
| 0.17 | `duckdb` | 2 | 0.173s | 152.7 MB | ok |
| 0.17 | `duckdb` | 3 | 0.181s | 153.9 MB | ok |
| 0.17 | `pandas` | 1 | 0.692s | 236.4 MB | ok |
| 0.17 | `pandas` | 2 | 0.670s | 234.2 MB | ok |
| 0.17 | `pandas` | 3 | 0.727s | 233.9 MB | ok |
| 1 | `duckdb` | 1 | 0.552s | 383.2 MB | ok |
| 1 | `duckdb` | 2 | 0.492s | 351.9 MB | ok |
| 1 | `duckdb` | 3 | 0.496s | 369.1 MB | ok |
| 1 | `pandas` | 1 | 2.850s | 570.5 MB | ok |
| 1 | `pandas` | 2 | 2.930s | 566.9 MB | ok |
| 1 | `pandas` | 3 | 2.576s | 566.1 MB | ok |
| 2 | `duckdb` | 1 | 0.869s | 578.1 MB | ok |
| 2 | `duckdb` | 2 | 1.291s | 578.6 MB | ok |
| 2 | `duckdb` | 3 | 0.872s | 549.3 MB | ok |
| 2 | `pandas` | 1 | 6.268s | 941.0 MB | ok |
| 2 | `pandas` | 2 | 5.215s | 941.2 MB | ok |
| 2 | `pandas` | 3 | 5.262s | 936.0 MB | ok |

## 3. Lưu ý phương pháp đo
- **DuckDB** gọi trực tiếp `auditor/collect.py` (`process_run`), dùng 2 truy vấn vector hóa trên Parquet (`recompute` + 1-pass `profile`) và `DESCRIBE` đọc metadata.
- **Pandas** dùng phiên bản vector hóa tốt nhất hiện có trên `pandas 3.0.6` (`pd.read_parquet` + Cython `pd.util.hash_pandas_object` + `isna().sum()`, `nunique()`, `min()`, `max()`, `sum()`), KHÔNG dùng vòng lặp dòng Python để đảm bảo so sánh công bằng.
- Cả hai tiến trình đều đo `peak_wset` từ khi khởi chạy Python interpreter, nên bao gồm bộ nhớ nền của runtime + thư viện.
- Dữ liệu băm của Pandas (`hash_pandas_object`) là hàm băm 64-bit nội bộ khác với `hash(concat_ws('|', ...))` của DuckDB, do đó chỉ dùng để so sánh chi phí tính toán tương đương chứ không thay thế giao thức băm của `collect.py`.
