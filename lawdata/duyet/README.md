# duyet/ — ai đồng ý thay đổi này?

Mọi thay đổi vào kho (trừ bản gốc bộ luật) là một **đề xuất**; người duyệt xem bản cũ cạnh bản mới rồi duyệt, từ chối
hoặc nhập tay.

| File | Làm gì |
|---|---|
| `de_xuat.py` | Từ chỉ dẫn đã hiểu: áp lệnh lên phiên bản hiện tại, ghi đề xuất (lỗi E05 nếu Điều đã có phiên bản muộn hơn) |
| `duyet.py` | Duyệt / từ chối đề xuất, nhập tay chỉ dẫn, đóng văn bản khi xong (`python -m lawdata.duyet.duyet`, trang `/hang-cho`) |
| `luu_quyet_dinh.py` | Lưu quyết định vào `duyet_da_luu` theo dấu vết, để dựng lại kho không phải duyệt lại |
| `xac_nhan.py` | Người thật xác nhận / không đồng ý với quyết định do `chay_thu` tự đưa ra (trang `/xac-nhan`) |
| `ra_soat_huong_dan.py` | Gắn cờ cần rà soát cho hướng dẫn khi Điều luật nó trỏ tới bị sửa (trang `/ra-soat-huong-dan`) |

**Dùng:** `ap_lenh/`, `doc/`, `nen/`.
