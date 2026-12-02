# cong/ — các cổng nạp văn bản

**Trả lời:** văn bản loại này vào kho thế nào? Mỗi loại văn bản một cổng; người nạp tự chọn cổng.

```powershell
python -m lawdata.cong <cổng> --so-hieu <số hiệu> [--xem-truoc] [--db thu]
python -m lawdata.cong ds
```

| File | Cổng / vai trò | Nhận (nhóm trong `nguon.yaml`) | Tạo ra |
|---|---|---|---|
| `chung.py` | Phần chung: bảng cổng, kiểm tra trước khi nạp, `nap()`, danh sách thứ tự | | |
| `bo_luat.py` | `bo_luat` | `bo_luat` | Phiên bản gốc của từng Điều (ghi thẳng sau khi xem trước) |
| `sua_doi.py` | `sua_doi` | `van_ban_sua_doi` | Chỉ dẫn → lệnh → đề xuất phiên bản mới, chờ duyệt |
| `huong_dan.py` | `huong_dan` | `nghi_quyet_hdtp` | Đề xuất Điều hướng dẫn + liên kết tới Điều luật, chờ duyệt |
| (qua `sua_doi.py`) | `huong_dan` | `nghi_quyet_hdtp_sua_doi` | Nghị quyết sửa nghị quyết: cùng các bước với `sua_doi`, bảng đích `huong_dan` |
| `vbhn.py` | `vbhn` | `van_ban_hop_nhat` | Kết quả chấm từng Điều (việc chấm ở `kiem_chung/`) |

**Luồng:** đọc → kiểm tra (đúng nhóm, lấy được chữ, thứ tự) → tạo đề xuất → người duyệt (`duyet/`) → ghi kho.

**Lỗi chặn:** văn bản không có trong nhóm của cổng (nạp nhầm cổng / chưa khai báo); `E00_KHONG_CO_CHU`; B0 (văn bản
sớm hơn cùng đích chưa xử lý, hoặc đích chưa nạp); văn bản đã xử lý xong.

**Dùng:** `doc/`, `ap_lenh/`, `duyet/`, `kiem_chung/`, `nen/`.
