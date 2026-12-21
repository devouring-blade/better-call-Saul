# Thiết kế: bảng tra "Điều đi kèm" từ bản án, ghép vào hệ truy xuất

## Đầu vào
- `data/judgments.jsonl` (parse.py): mỗi bản án có `loai`, `dieu` = [{bo, dieu, khoan, diem}], `dieu_chinh`.
- `data/baseline_rank.json`: {id câu: [[mã Điều, điểm], ...] 50 ứng viên} của hệ cơ sở.
- `benchmark/dieu_di_kem.csv` (loai = that) → 149 câu đo chính; bộ đầy đủ 1.114 câu để kiểm không làm hỏng phần còn lại.

## 1. Xây bảng tra (thống kê thuần, không mô hình)
Với mỗi bản án lấy tập Điều T (mã "<bo> - <số>", chỉ BLHS, BLTTHS, BLDS, BLTTDS; KHAC bỏ). Một bản án đếm một lần dù Điều lặp.
- n(u) = số bản án có u; n(u,v) = số bản án có cả u và v.
- P(v|u) = n(u,v) / n(u); chỉ giữ cạnh có n(u) ≥ 5 và n(u,v) ≥ 3 (tránh nhiễu từ Điều hiếm).
- Phạt Điều "đi với mọi thứ" (án phí BLTTHS 136, vật chứng 47/106, tạm giam 329): dùng lift = P(v|u) / P(v), P(v) = n(v)/N.
  Trọng số cạnh w(u→v) = P(v|u) · lift^γ, γ ∈ {0, 0.5, 1} dò.
- Xây riêng hai bảng: từ án hình sự và từ án dân sự; dùng chung thì cộng n.
- Lưu `data/cooc.json`: {u: {v: [n_uv, P(v|u), lift]}} và `data/cooc_stats.json`: N, số Điều phủ, phân bố n(u).

## 2. Ghép vào hệ cơ sở (giữ 10 Điều đầu)
Với một câu: ứng viên C = 50 Điều của baseline_rank với điểm s; chuẩn min-max s' trên 50 Điều.
- Neo A = 10 Điều đầu. g(v) = Σ_{u∈A} s'(u) · w(u→v), với mọi v trong kho (kể cả ngoài C).
- Điểm cuối cho vị trí 11..50: f(v) = s'(v) + a · g'(v), g' = g min-max; a ∈ {0.25, 0.5, 1, 2} dò.
- Điều v có g(v) > 0 nhưng không nằm trong C được chèn vào vùng 11..50 với s'(v) = 0 (đây là cách kéo Điều chung hoàn toàn vắng mặt).
- 10 Điều đầu giữ nguyên thứ tự → P@1, MRR gần như không đổi theo thiết kế; mục tiêu là R@20, R@50 của nhãn chung.
- Biến thể để so: (b) neo = 5 Điều đầu; (c) không giữ 10 đầu mà sắp lại toàn bộ (dự kiến P@1 sập, báo để chứng minh vì sao giữ).

## 3. Chống khớp quá tay
- Siêu tham số (γ, a, kích thước neo) dò chéo hai nửa trên 149 câu: dò nửa 1 chấm nửa 2 và ngược lại, báo trung bình. Cùng cách graph_anle đã làm.
- Loại bản án trùng benchmark: bỏ bản án có số hiệu xuất hiện trong cột tra_loi của benchmark.csv (regex "\d+/\d{4}/HS|DS").
- Báo cả trên 1.114 câu: MRR, P@1 không được giảm quá 0,005.

## 4. Chỉ số báo cáo (cùng định nghĩa với baseline_metrics.json)
Bảng chính, mỗi dòng một hệ: cơ sở | + bảng tra án lệ cũ (graph_anle) | + bảng tra bản án mới | biến thể (b) | (c).
Cột: MRR, P@1, R@20, R@50 trên 1.114 câu; trên 149 câu thêm recall Điều chung @10/20/50, tách BLHS/BLDS.
Phân tích lỗi: nhãn chung vẫn lọt sau khi ghép, nhóm theo Điều; đối chiếu với bảng tra xem vì (i) Điều riêng không vào top 10,
(ii) cạnh không có trong bảng (bản án không phủ), hay (iii) có cạnh nhưng trọng số thấp.

## 5. Công cụ cho agent luật sư (sau khi có số liệu)
`dieu_di_kem(ma_dieu, loai_an)` → [{dieu, ten, P, n, vai_tro}] với vai_tro suy từ nhóm Điều: giảm nhẹ/tăng nặng/đồng phạm/
hình phạt/án treo/thời hiệu/bồi thường. Agent dùng để: (1) liệt kê Điều cần cân nhắc kèm xác suất, (2) với Điều có P trong
khoảng 0,2–0,8 (áp dụng tùy tình tiết) mà hội thoại chưa có thông tin → hỏi lại người dùng đúng tình tiết đó (tiền án, bồi thường,
tuổi, giá trị tài sản) trước khi kết luận.
