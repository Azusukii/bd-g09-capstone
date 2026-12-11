# Báo cáo kiểm toán — Run `r0206`

- **Thời điểm kiểm toán:** 2026-12-11T09:30:36+00:00
- **Thời điểm xuất báo cáo:** 2026-12-11T09:36:03Z
- **Tổng số sai lệch:** 3

## 1. Tóm tắt theo mức rủi ro và trạng thái

| Hạng mục | Số lượng |
|---|---:|
| Rủi ro Cao (high) | 2 |
| Rủi ro Trung bình (medium) | 0 |
| Rủi ro Thấp (low) | 1 |
| Chờ duyệt | 1 |
| Tự đóng | 1 |
| Đã xác nhận | 1 |
| Đã bác bỏ | 0 |

## 2. Danh sách sai lệch và quyết định duyệt

| Mã | Luật | Loại | Bước | Bảng | Tác động | Rủi ro | Điểm | Trạng thái | Người duyệt | Thời gian duyệt | Ghi chú | Mô tả |
|---|---|---|---|---|---:|---|---:|---|---|---|---|---|
| r0206-F01 | R05 | expectation_violated | totals | order_totals | 1.000 | Cao | 0.900 | Đã xác nhận | auditor | 2026-12-11T09:36:03Z | Đã kiểm tra order_totals: thiếu 1492 dòng (9.95%) so với staging_orders. | order_totals có 13508 dòng, spec yêu cầu rows(order_totals) == distinct(staging_orders.o_orderkey) (giá trị vế phải 15000). Lệch 9.95%. |
| r0206-F02 | R08 | conservation_violated | totals | order_totals | 1.000 | Cao | 0.850 | Chờ duyệt | — | — | — | Tổng order_totals.total_price = 1934599470.50 khác tổng staging_lineitem.l_extendedprice = 2152189760.47. Lệch 10.11%. |
| r0206-F03 | R09 | value_out_of_range | stage_orders | staging_orders | 0.364 | Thấp | 0.275 | Tự đóng | — | — | — | Tỉ số staging_orders.o_totalprice / order_totals.total_price = 1.0997, ngoài khoảng 0.9 đến 1.08. |

### Bằng chứng chi tiết

- **`r0206-F01`** (luật `R05`, `expectation_violated`, bước `totals`):
  - `evidence.json` → `steps[2].outputs[0].recomputed.rows` = `13508`
  - `evidence.json` → `steps[0].outputs[0].profile.o_orderkey.distinct_count` = `15000`
  - `spec.yaml` → `steps[2].expect`
- **`r0206-F02`** (luật `R08`, `conservation_violated`, bước `totals`):
  - `evidence.json` → `steps[2].outputs[0].profile.total_price.sum` = `1934599470.500001`
  - `evidence.json` → `steps[1].outputs[0].profile.l_extendedprice.sum` = `2152189760.4700003`
- **`r0206-F03`** (luật `R09`, `value_out_of_range`, bước `stage_orders`):
  - `evidence.json` → `steps[0].outputs[0].profile.o_totalprice.sum` = `2127396830.0200024`
  - `evidence.json` → `steps[2].outputs[0].profile.total_price.sum` = `1934599470.500001`

## 3. Lineage dữ liệu

### Cạnh mức bảng

| Nguồn | Đích | Bước |
|---|---|---|
| `raw_orders` | `staging_orders` | `stage_orders` |
| `raw_lineitem` | `staging_lineitem` | `stage_lineitem` |
| `staging_orders` | `order_totals` | `totals` |
| `staging_lineitem` | `order_totals` | `totals` |

### Cạnh mức cột

| Nguồn | Đích | Bước |
|---|---|---|
| `raw_orders.o_orderkey` | `staging_orders.o_orderkey` | `stage_orders` |
| `raw_orders.o_custkey` | `staging_orders.o_custkey` | `stage_orders` |
| `raw_orders.o_totalprice` | `staging_orders.o_totalprice` | `stage_orders` |
| `raw_lineitem.l_orderkey` | `staging_lineitem.l_orderkey` | `stage_lineitem` |
| `raw_lineitem.l_extendedprice` | `staging_lineitem.l_extendedprice` | `stage_lineitem` |
| `staging_orders.o_orderkey` | `order_totals.o_orderkey` | `totals` |
| `staging_lineitem.l_extendedprice` | `order_totals.total_price` | `totals` |

### Trạng thái lineage mức cột từng bước

| Bước | Trạng thái | Lý do |
|---|---|---|
| `stage_orders` | `known` | — |
| `stage_lineitem` | `known` | — |
| `totals` | `known` | — |
