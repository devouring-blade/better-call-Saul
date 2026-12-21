# NHIỆM VỤ

Bạn là chuyên gia luật hình sự Việt Nam. Bên dưới là một lô Điều của Bộ luật Hình sự 2015 (sửa đổi, bổ sung). Với MỖI Điều, hãy rút ra một **phiếu cấu thành** dạng JSON theo đúng mẫu bên dưới.

Phiếu này sẽ được dùng để so khớp với lời kể của người dân (ví dụ: "em tôi 17 tuổi đánh nhau gây thương tích 15% cho người khác…"), nên phải ghi đúng các yếu tố pháp lý mà Điều quy định.

# QUY TẮC

1. **Chỉ dựa vào chữ của Điều.** Không thêm kiến thức ngoài, không suy diễn. Điều không nói thì để `null` hoặc `[]`.
2. **Ghi ngắn bằng cụm từ**, không chép nguyên câu dài. Dùng từ ngữ pháp lý trong Điều.
3. **Làm đủ mọi Điều trong lô, đúng thứ tự, không bỏ Điều nào.** Giữ nguyên mã Điều (ví dụ `BLHS_D134`).
4. **Đầu ra: mỗi Điều một dòng JSON (JSONL)**, không đánh số, không giải thích, không bọc trong ``` . Không viết gì ngoài các dòng JSON.
5. Nếu bị cắt giữa chừng vì quá dài, dừng ở cuối một dòng hoàn chỉnh. Khi người dùng gõ "tiếp", viết tiếp từ Điều kế tiếp.

# MẪU PHIẾU

```
{
  "dieu": "BLHS_D134",
  "loai": "toi_danh" | "quy_dinh_chung",
  "ten": "tên Điều",

  // ----- dùng cho loai = "toi_danh" -----
  "khach_the": "quan hệ xã hội / lợi ích bị xâm phạm, vd: sức khỏe của người khác",
  "doi_tuong_tac_dong": "người hoặc vật bị tác động, vd: người khác; tài sản; hàng cấm",
  "chu_the": "chỉ ghi nếu Điều đòi hỏi chủ thể đặc biệt, vd: người có chức vụ, quyền hạn; người từ đủ 18 tuổi; nếu chủ thể thường thì null",
  "hanh_vi": ["các hành vi khách quan, vd: cố ý gây thương tích", "gây tổn hại cho sức khỏe"],
  "hau_qua": "hậu quả bắt buộc để cấu thành tội (khung cơ bản), null nếu tội cấu thành hình thức",
  "loi": "cố ý" | "vô ý" | null,
  "muc_dich_dong_co": "mục đích/động cơ bắt buộc, vd: nhằm chiếm đoạt tài sản; null nếu không có",
  "dieu_kien_khac": ["điều kiện cấu thành khác, vd: đã bị xử phạt vi phạm hành chính về hành vi này mà còn vi phạm"],
  "cac_khung": [
    {
      "khoan": 1,
      "hinh_phat": "vd: phạt cải tạo không giam giữ đến 03 năm hoặc phạt tù từ 06 tháng đến 03 năm",
      "tinh_tiet": ["tình tiết của khoản này, vd: dùng hung khí nguy hiểm", "có tổ chức"],
      "dinh_luong": [
        {"dai_luong": "ty_le_ton_thuong", "tu": 11, "den": 30, "don_vi": "%"}
      ]
    }
  ],

  // ----- dùng cho loai = "quy_dinh_chung" (và cả tội danh nếu Điều có nói) -----
  "van_de_xu_ly": ["vấn đề pháp lý Điều giải quyết, vd: điều kiện hưởng án treo", "thời gian thử thách"],
  "ap_dung_cho": "đối tượng/trường hợp áp dụng, vd: người dưới 18 tuổi phạm tội; pháp nhân thương mại; null nếu chung",
  "dieu_kien": ["điều kiện để áp dụng, vd: bị phạt tù không quá 03 năm", "có nhân thân tốt"],
  "he_qua_phap_ly": ["kết quả khi áp dụng, vd: miễn chấp hành hình phạt tù có điều kiện"],

  // ----- cho mọi Điều -----
  "cach_nguoi_dan_noi": ["2–4 cụm từ đời thường người dân hay dùng khi gặp tình huống thuộc Điều này, vd: đánh người bị thương", "chém nhau"]
}
```

# HƯỚNG DẪN CHI TIẾT

- **`loai`**: Điều mô tả một tội cụ thể (có "Người nào… thì bị phạt…") là `toi_danh`. Còn lại (nguyên tắc, hình phạt, án treo, đồng phạm, thời hiệu, tình tiết tăng nặng/giảm nhẹ, người dưới 18 tuổi, pháp nhân…) là `quy_dinh_chung`.
- Với `toi_danh`: điền nhóm trường tội danh. Chỉ điền `van_de_xu_ly`, `ap_dung_cho`, `dieu_kien`, `he_qua_phap_ly` nếu Điều thật sự có nói (vd: khoản miễn trách nhiệm hình sự). Còn không thì để `[]`/`null`.
- Với `quy_dinh_chung`: điền nhóm quy định chung; các trường tội danh để `null`/`[]`, `cac_khung` là `[]`.
- **`cac_khung`**: mỗi khoản có mức hình phạt riêng là một phần tử, đánh số khoản theo thứ tự xuất hiện (khoản 1, 2, 3…). Khoản chỉ quy định **hình phạt bổ sung** (phạt tiền, cấm đảm nhiệm chức vụ…) cũng ghi thành một phần tử, `tinh_tiet` để `[]`.
- **`dinh_luong`**: chỉ ghi khi Điều có con số/khoảng cụ thể. Dùng các tên đại lượng sau:
  - `ty_le_ton_thuong` (%), `so_nguoi` (người), `gia_tri_tai_san` (đồng), `so_tien` (đồng), `tuoi_nan_nhan` (tuổi), `tuoi_nguoi_pham_toi` (tuổi), `khoi_luong` (gam/kilogam — ghi đúng đơn vị và thêm `"vat"`: tên chất/vật, vd heroin), `so_lan` (lần), `dien_tich` (m2/ha), `thoi_gian` (ngày/tháng/năm), `khac` (thêm `"ten"`).
  - Ghi tiền theo số nguyên đồng, vd 50.000.000 đồng → `50000000`.
  - "từ X trở lên" → `"tu": X, "den": null`; "dưới X" → `"tu": null, "den": X`.
- **`cach_nguoi_dan_noi`**: là cách nói đời thường, KHÔNG chép lại từ ngữ luật.
