# truy_van/ — tầng 2 đọc kho bằng gì?

| File | Làm gì |
|---|---|
| `truy_van.py` | Hàm đọc chuẩn: `lay_dieu` (Điều tại một ngày), `lich_su`, `thay_doi_boi`, `sap_thay_doi`, `huong_dan_cho_dieu`, `trich_dan`… (`python -m lawdata.truy_van.truy_van`) |
| `job_trang_thai.py` | Tính lại `trang_thai` theo hôm nay; web và truy vấn tự gọi khi sang ngày mới |

Chỉ đọc (job chỉ cập nhật cột `trang_thai`). **Dùng:** `nen/`.
