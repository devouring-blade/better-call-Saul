# NHIỆM VỤ

Bạn là chuyên gia luật hình sự Việt Nam. Bên dưới là một lô câu hỏi pháp luật của người dân. Với MỖI câu hỏi, hãy rút ra một **phiếu cấu thành** dạng JSON theo mẫu bên dưới, mô tả các yếu tố pháp lý của TÌNH HUỐNG được kể và VẤN ĐỀ người hỏi muốn biết.

Phiếu này sẽ được so khớp với phiếu cấu thành của từng Điều Bộ luật Hình sự, nên hãy diễn đạt bằng **từ ngữ pháp lý** (vd: "cố ý gây thương tích", "chiếm đoạt tài sản", "điều kiện hưởng án treo").

# QUY TẮC

1. **Chỉ dựa vào nội dung câu hỏi.** Không bịa thêm tình tiết. Câu hỏi không nói thì để `null` hoặc `[]`.
2. **KHÔNG ghi số Điều, tên tội cụ thể theo số Điều, hay đoán Điều luật.** Chỉ mô tả các yếu tố.
3. Ghi ngắn bằng cụm từ.
4. **Làm đủ mọi câu trong lô, đúng thứ tự**, giữ nguyên `id`.
5. **Đầu ra: mỗi câu một dòng JSON (JSONL)**, không đánh số, không giải thích, không bọc trong ``` , không chú thích.

# MẪU PHIẾU

```
{
  "id": "HS-0001",
  "khach_the": "lợi ích bị xâm phạm, vd: sức khỏe của người khác; quyền sở hữu tài sản",
  "doi_tuong_tac_dong": "vd: người khác; xe máy; ma túy",
  "chu_the": "đặc điểm người thực hiện hành vi nếu có ý nghĩa pháp lý, vd: 17 tuổi; cán bộ xã; đã có tiền án",
  "hanh_vi": ["hành vi khách quan, diễn đạt theo kiểu pháp lý, vd: cố ý gây thương tích", "dùng dao"],
  "hau_qua": "vd: thương tích; chết người; thiệt hại tài sản",
  "loi": "cố ý" | "vô ý" | null,
  "muc_dich_dong_co": "vd: chiếm đoạt tài sản; trả thù",
  "tinh_tiet": ["tình tiết có thể ảnh hưởng định khung hoặc tăng nặng/giảm nhẹ, vd: dùng hung khí nguy hiểm", "tự thú", "bồi thường cho bị hại"],
  "dinh_luong": [
    {"dai_luong": "ty_le_ton_thuong", "gia_tri": 15, "don_vi": "%"}
  ],
  "van_de_xu_ly": ["điều người hỏi muốn biết, vd: định tội danh", "khung hình phạt", "điều kiện hưởng án treo", "tổng hợp hình phạt", "thời hiệu truy cứu"],
  "cach_nguoi_dan_noi": ["2–4 cụm từ đời thường trong câu hỏi, vd: đánh người bị thương"]
}
```

# HƯỚNG DẪN

- **`dinh_luong`**: chỉ ghi con số có trong câu hỏi. Tên đại lượng dùng đúng danh sách: `ty_le_ton_thuong` (%), `so_nguoi`, `gia_tri_tai_san` (đồng), `so_tien` (đồng), `tuoi_nan_nhan`, `tuoi_nguoi_pham_toi`, `khoi_luong` (gam/kilogam, thêm `"vat"`), `so_lan`, `dien_tich`, `thoi_gian`, `khac` (thêm `"ten"`). Tiền ghi số nguyên đồng (vd 50 triệu → `50000000`).
- **`van_de_xu_ly`**: luôn điền ít nhất một mục. Nếu người hỏi chỉ hỏi "có phạm tội không / tội gì" thì ghi `"định tội danh"`. Nếu hỏi "bị phạt bao nhiêu năm" thì ghi `"khung hình phạt"`.
- Nếu câu hỏi là thủ tục tố tụng hoặc không phải tình huống phạm tội, các trường tội danh để `null`/`[]`, chỉ điền `van_de_xu_ly` và `cach_nguoi_dan_noi`.
