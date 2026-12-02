# kiem_chung/ — kho có đúng và đủ không?

| File | Làm gì | Lệnh / trang |
|---|---|---|
| `doi_chieu_vbhn.py` | Chấm kho theo văn bản hợp nhất, từng Điều; chỉ số khớp nội dung và khớp không nhờ sửa theo VBHN | `python -m lawdata.cong vbhn` · `/benchmark` |
| `ra_soat.py` | Đọc kết quả chấm và sổ kết luận | `python -m lawdata.kiem_chung.ra_soat [--chua]` |
| `sua_chinh_ta.py` | Sửa lỗi gõ trực tiếp trong file nguồn, có sao lưu | `python -m lawdata.kiem_chung.sua_chinh_ta [--ghi \| --xem]` |
| `do_day_du.py` | Dò văn bản sửa đổi bị sót | `python -m lawdata.kiem_chung.do_day_du` |
| `lien_ket.py` | Chấm liên kết hướng dẫn → Điều luật trên mẫu cố định | `python -m lawdata.kiem_chung.lien_ket` · `/lien-ket` |

| Sổ (`.yaml`, người ghi) | Nội dung |
|---|---|
| `doi_chieu_da_xem.yaml` | Kết luận cho từng Điều chưa khớp VBHN |
| `da_sua_chinh_ta.yaml` | Chỗ sửa lỗi gõ file nguồn + căn cứ; `chi_theo_vbhn: true` nếu căn cứ duy nhất là VBHN |
| `kiem_tra_du.yaml` | Ngày tra lược đồ văn bản của từng bộ luật; file đã xem không cần khai báo |
| `lien_ket_da_xem.yaml` | Đúng / sai cho từng liên kết hướng dẫn trong mẫu |

Chỉ đọc kho (trừ `doi_chieu_vbhn.py` ghi kết quả chấm vào `van_ban_hop_nhat`, và `sua_chinh_ta.py` sửa file nguồn).
**Dùng:** `doc/`, `nen/`.
