# nen/ — chạy trên DB nào, hôm nay ngày mấy?

| File | Làm gì |
|---|---|
| `nguon.yaml` | Sổ văn bản của kho: mọi văn bản được nạp phải có một dòng ở đây (số hiệu, đích, file) |
| `config.py` | Đọc `nguon.yaml`, tìm file, xác định cơ quan ban hành từ số hiệu |
| `db.py` | Kết nối Postgres; chọn DB bằng `--db chinh` / `--db thu` |
| `schema.sql` | Lược đồ DB |
| `quan_tri.py` | Tạo bảng, reset (bắt buộc ghi rõ `--db`), đếm dòng (`python -m lawdata.nen.quan_tri`) |
| `sao_luu.py` | Sao lưu / khôi phục DB (`python -m lawdata.nen.sao_luu`) |
| `thoi_gian.py` | Ngày hôm nay theo giờ Việt Nam, hàm trạng thái hiệu lực |

Tầng thấp nhất: không import thư mục nào khác của `lawdata/`.
