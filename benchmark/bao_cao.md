# Báo cáo: bộ benchmark đánh giá truy xuất Điều luật

*Số liệu lấy từ notebook [thong_ke.ipynb](thong_ke.ipynb), chạy ngày 03/12/2026.
Hình nằm trong [hinh/](hinh/).*

## 1. Mục đích

Tầng 2 của hệ thống nhận câu hỏi pháp luật và phải tìm ra những Điều luật liên quan. Để đo xem nó tìm đúng đến
đâu, cần một bộ câu hỏi thật mà mỗi câu đã biết trước đáp án: các Điều mà người trả lời (cơ quan tư pháp, luật sư)
đã viện dẫn. Đó là bộ benchmark này.

Cách dùng: embed `cau_hoi` → truy xuất top-k Điều → so với `nhan`, tính Recall@k và MRR.

## 2. Dữ liệu gốc

7 tập hỏi đáp (`benchmark/raw_data/*.docx`), tổng **1.257 câu**:

| Tập | Số câu | Nguồn |
|---|---|---|
| Hỏi đáp Dân sự (3 tập) | 542 | VKSND tối cao, LuatVietnam, luatsuhcm.com |
| Hỏi đáp Hình sự (3 tập) | 523 | như trên |
| Giải đáp vướng mắc | 192 | 19 công văn của TANDTC (144 câu) và VKSNDTC (48 câu) |

Câu giải đáp vướng mắc được xếp lĩnh vực theo tiêu đề mục, nên tính chung có 644 câu dân sự và 613 câu hình sự.

Mỗi câu gồm: câu hỏi (thường là một tình huống), câu trả lời, nguồn, ngày trả lời, đường link bài gốc. Không câu nào có
sẵn trường "Điều áp dụng": các Điều chỉ nằm lẫn trong chữ của câu trả lời.

## 3. Quy trình tạo (`python -m benchmark`)

Mỗi câu đi qua 3 bước. Hỏng ở bước nào thì câu đó bị vứt, không ghi vào file:

1. **Tách** (`tach.py`): đọc docx, cắt theo mốc `Câu N.` → `Câu hỏi:` → `Trả lời:` → `Nguồn:` → url. Bỏ phần quảng
   cáo, chữ ký, lời chào hotline. Chuẩn hóa Unicode về NFC, vì 764 đoạn trong file gốc gõ dấu kiểu tổ hợp.
2. **Rút nhãn** (`nhan.py`): tìm mọi chỗ "Điều N" trong câu trả lời và xác định nó thuộc văn bản nào.
   - Có tên văn bản đứng ngay sau ("Điều 173 Bộ luật Hình sự", "Điều 51 và Điều 52 của BLHS") thì lấy văn bản đó.
   - Không có tên, hoặc ghi "Bộ luật này", thì lấy văn bản được nhắc gần nhất phía trước.
   - "Tội … (Điều 251)" và "Điều 134: Tội …" thì tính là BLHS.
   - Chỉ giữ 4 bộ luật bản 2015. Bộ luật cũ (BLDS 2005, BLHS 1999) và văn bản khác (nghị quyết, nghị định, luật sửa
     đổi…) bị loại.
   - Chữ trong ngoặc kép “…” là lời trích nguyên văn luật, không tính.

   Không rút được Điều nào thì vứt câu.
3. **Kiểm với kho**: nhãn trỏ tới Điều không có trong kho luật tầng 1 thì bỏ nhãn đó. Câu không còn nhãn nào thì vứt.

Ví dụ (câu DS-0016): câu trả lời trích Điều 663, 664, 668, 669 BLDS **2005** và Điều 640, 644 BLDS **2015**.
Nhãn chỉ giữ `BLDS - 640; BLDS - 644`.

## 4. Kết quả: file `benchmark/benchmark.csv`

**918 câu**, câu nào cũng có nhãn. Các cột: `id, linh_vuc, nguon, cau_hoi, nhan, tra_loi, ngay, url`.
Nhãn có dạng `BLHS - 173; BLDS - 584`.

### 4.1. Giữ lại bao nhiêu

| | Số câu |
|---|---|
| Đọc được | 1.257 |
| Vứt: câu trả lời không trích Điều nào của 4 bộ luật | 337 |
| Vứt: Điều được trích không có trong kho | 2 |
| **Giữ** | **918 (73,0%)** |

![Số câu giữ lại theo nguồn](hinh/1_giu_theo_nguon.png)

| Nguồn | Đọc | Giữ | Tỉ lệ giữ |
|---|---|---|---|
| luatvietnam | 548 | 412 | 75,2% |
| luatsuhcm | 328 | 173 | 52,7% |
| vksndtc | 189 | 152 | 80,4% |
| tandtc | 144 | 137 | 95,1% |
| vkstc | 48 | 44 | 91,7% |

Nguồn chính thống (TANDTC, VKSNDTC) giữ được trên 90%, vì câu trả lời luôn ghi rõ Điều và bộ luật.
luatsuhcm chỉ giữ được 53%: nhiều bài trả lời chung chung, hoặc dẫn luật đất đai, hôn nhân gia đình, thi hành án
thay vì 4 bộ luật.

Theo lĩnh vực: hình sự giữ 499/613 (81,4%), dân sự giữ 419/644 (65,1%). Câu dân sự hay dựa vào luật chuyên ngành
(Luật Đất đai, Luật Hôn nhân và gia đình) nằm ngoài kho.

### 4.2. Nhãn

| Thông số | Giá trị |
|---|---|
| Tổng số nhãn (cặp câu – Điều) | 2.252 |
| Số Điều khác nhau | 749 |
| Nhãn trung bình / câu | 2,45 (trung vị 2) |
| Câu có đúng 1 nhãn | 405 (44%) |
| Câu có nhãn ở 2 bộ luật trở lên | 133 |
| Nhiều nhất | 72 (VM-0192) |

![Phân bố số nhãn mỗi câu](hinh/2_so_nhan_moi_cau.png)

Phần lớn câu có 1–3 nhãn. Có 24 câu từ 10 nhãn trở lên, thường là bài tổng hợp liệt kê cả loạt tội danh
(VM-0192: 72 Điều, HS-0342: 31 Điều). Khi tính Recall@k với k nhỏ, những câu này luôn cho điểm thấp, nên báo thêm
kết quả riêng cho nhóm câu có ≤ 5 nhãn.

**Theo bộ luật, độ phủ của kho:**

| Bộ luật | Số nhãn | Số câu | Điều khác nhau | Tổng Điều trong kho | Độ phủ |
|---|---|---|---|---|---|
| BLHS | 1.064 | 493 | 212 | 428 | 49,5% |
| BLTTHS | 282 | 122 | 151 | 511 | 29,5% |
| BLDS | 708 | 355 | 265 | 689 | 38,5% |
| BLTTDS | 198 | 84 | 121 | 517 | 23,4% |

![Độ phủ](hinh/3_do_phu_bo_luat.png)

Benchmark nghiêng về luật nội dung (BLHS, BLDS) hơn luật tố tụng. Đây cũng là những gì người dân hay hỏi.
Khoảng 63% số Điều trong kho chưa có câu hỏi nào, nên benchmark không đo được hệ truy xuất trên các Điều đó.

![15 Điều được hỏi nhiều nhất](hinh/4_top_dieu.png)

Các Điều được hỏi nhiều nhất là tội phạm phổ biến (cố ý gây thương tích, lừa đảo, trộm cắp, đánh bạc, ma túy), tình
tiết giảm nhẹ/tăng nặng (Điều 51, 52 BLHS) và thừa kế, bồi thường (BLDS 651, 584, 590).

### 4.3. Độ dài (số từ)

| | Trung bình | Trung vị | 90% câu ngắn hơn | Dài nhất |
|---|---|---|---|---|
| Câu hỏi | 98 | 83 | 160 | 1.068 |
| Câu trả lời | 500 | 407 | 926 | 12.911 |

Câu hỏi khá ngắn (trung vị 83 từ), nên embed nguyên câu được, không cần cắt. Câu hỏi của VKSTC ngắn nhất
(trung vị 51 từ), của VKSND dài nhất (101 từ, thường là tình huống nhiều tình tiết).

## 5. Yếu tố thời gian

![Số câu theo năm](hinh/5_theo_nam.png)

Câu trả lời trải từ 2016 đến 2026, nhiều nhất 2020–2021. 176 câu không có ngày (173 câu luatsuhcm, nguồn này không ghi ngày).
Với công văn giải đáp, chỉ biết năm.

Hệ thống của đồ án lưu luật theo thời gian, nên có thể kiểm: **bản Điều lúc trả lời có còn là bản đang có hiệu lực
không?** Với câu chỉ có năm, coi như trả lời ngày 31/12 năm đó.

| Tình trạng nhãn | Số nhãn |
|---|---|
| Giữ nguyên đến nay | 1.648 |
| **Đã bị sửa sau ngày trả lời** | **219** |
| Đã bị bãi bỏ | 24 |
| Chưa có hiệu lực lúc trả lời (trả lời trước 2017/2018, dựa trên luật cũ) | 23 |
| Không có ngày | 338 |

**135 câu** có ít nhất một nhãn trỏ tới Điều đã bị sửa sau ngày trả lời. Nhiều nhất là Điều 134 BLHS
(cố ý gây thương tích, 35 câu) và nhóm tội ma túy (Điều 248–251, 255). Với những câu này, câu trả lời mẫu có thể
**đã lỗi thời**. Đây là tập con hợp để thử khả năng "trả lời theo luật hiện hành" của hệ thống, đúng với mục tiêu cập
nhật theo thời gian của đồ án.

## 6. Hạn chế

- **Trích luật cũ mà không ghi năm.** Một số bài (hay gặp ở luatsuhcm) viết "Điều 202 Bộ luật Hình sự" theo số Điều
  của BLHS 1999. Code không phân biệt được nên gán sang bản 2015, thành nhãn sai. Vì vậy nên báo kết quả riêng cho
  nhóm nguồn chính thống `tandtc` + `vkstc` + `vksndtc` (333 câu).
- **Nhãn chỉ đến mức Điều**, không đến khoản/điểm.
- **Nhãn là những Điều người trả lời đã trích**, chưa chắc là tất cả các Điều liên quan. Hệ truy xuất tìm ra một Điều
  đúng nhưng không được trích thì vẫn bị tính là sai. Recall đo được vì thế là cận dưới.
- **Chất lượng rút nhãn mới kiểm tay trên khoảng 30 câu.** Các lỗi tìm thấy đều đã sửa trong code: dấu gạch
  "Điều 205 - Bộ luật…", Unicode tổ hợp, "Bộ Luật" viết hoa. Nên kiểm thêm 50 câu ngẫu nhiên để có con số độ chính
  xác đưa vào báo cáo cuối.

## 7. Tái tạo

```powershell
.venv\Scripts\python.exe -m data_processing tat_ca     # dựng kho (nếu chưa có)
.venv\Scripts\python.exe -m benchmark                  # tạo benchmark/benchmark.csv
```

Sau đó mở `benchmark/thong_ke.ipynb`, chọn *Run All* để tính lại số liệu và vẽ lại hình.
