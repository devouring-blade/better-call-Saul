# ap_lenh/ — câu dẫn nghĩa là gì, áp vào Điều ra sao?

Phần "hiểu" văn bản sửa đổi, tất định, không dùng LLM. Câu không khớp mẫu nào thì dừng, chờ người nhập tay.

| File | Bước | Làm gì |
|---|---|---|
| `tach_chi_dan.py` | B2 | Dựng dàn ý văn bản sửa đổi, tìm khối sửa từng bộ luật, tách chỉ dẫn và nội dung trích |
| `hieu_luc.py` | B3, B4 | Ngày hiệu lực (kể cả nhiều mốc) và điều khoản chuyển tiếp |
| `cau_dan.py` | B5 | Câu dẫn → lệnh (sửa đổi, bổ sung, bãi bỏ, thay / bỏ cụm từ, đổi tên…) |
| `ap_vao_cay.py` | B6 | Áp lệnh lên cây Điều/khoản/điểm, kiểm tra lỗi E01–E11 |
| `lenh_thay_the.yaml` | | Lệnh người quản trị chọn thay lệnh máy hiểu, kèm căn cứ (ví dụ Điều 496 BLTTHS) |

**Dùng:** `doc/`, `nen/`.
