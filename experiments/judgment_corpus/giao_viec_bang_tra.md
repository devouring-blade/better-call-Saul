# Giao việc: xây bảng tra Điều đi kèm từ bản án và ghép vào hệ truy xuất

Dự án E:/Work_Space/better-call-Saul, Python trong .venv, chạy dạng module từ gốc dự án. KHÔNG gọi API LLM.
Chỉ tạo retrieval/judgment_corpus/cooc.py và ghi vào retrieval/judgment_corpus/data/. Không commit, không viết README.
Làm ĐÚNG theo retrieval/judgment_corpus/thiet_ke_bang_tra.md (đọc trước, cả 5 mục); dưới đây chỉ là trình tự và đầu ra.

## Điều kiện bắt đầu (kiểm tra, thiếu thì dừng và báo)
- data/judgments.jsonl tồn tại, ≥ 800 bản án mỗi loại hinh_su / dan_su, trường `dieu` = [{bo, dieu, khoan, diem}].
- data/baseline_rank.json tồn tại: {id câu: [[mã Điều, điểm], ...]} đủ 50 ứng viên cho mọi câu.
- data/baseline_metrics.json tồn tại (để so cùng định nghĩa chỉ số).
- benchmark/dieu_di_kem.csv có cột loai; benchmark/benchmark.csv.
Mã Điều thống nhất dạng "BLHS - 318" (khớp retrieval.evaluate.ma_dieu); kiểm bằng cách giao tập Điều của bảng tra với
tập Điều trong baseline_rank: phải giao ≥ 90% Điều BLHS có trong bảng.

## Trình tự
1. Lọc bản án trùng benchmark (mục 3 thiết kế). Báo số bị loại.
2. Xây bảng tra theo mục 1: lưu data/cooc.json, data/cooc_stats.json. In: N bản án mỗi loại; số Điều BLHS/BLDS có n(u) ≥ 5;
   bảng tra của 318, 173, 134, 249 (hình sự) và của 3 Điều BLDS hay gặp nhất, mỗi bảng 8 Điều đi kèm đầu với n, P, lift.
   Dừng lại ở đây và ghi các bảng này vào báo cáo trước khi đi tiếp: người đọc luật sẽ kiểm tính hợp lý.
3. Ghép theo mục 2, dò siêu tham số theo mục 3 (chéo hai nửa trên 149 câu, hạt giống cố định 0). Ba cấu hình: neo 10, neo 5,
   sắp lại toàn bộ. Thêm một dòng "bảng tra án lệ cũ": dùng lại đồ thị của retrieval/graph_anle nếu lấy ra được dễ, không thì bỏ và ghi rõ.
4. Chấm theo mục 4, ghi data/cooc_metrics.json và data/cooc_miss.csv (cùng cột với baseline_miss.csv, thêm cột nguyen_nhan ∈
   {khong_vao_top10, khong_co_canh, canh_yeu}).
5. Kiểm: trên 1.114 câu MRR và P@1 không giảm quá 0,005 so với baseline_metrics.json; nếu giảm hơn, báo và không tự đổi thiết kế.

## Báo cáo về (ngắn, tiếng Việt, mọi số đếm từ file đã ghi)
- Thống kê kho: N mỗi loại, số bị loại vì trùng, số Điều phủ.
- Các bảng tra mẫu ở bước 2.
- Bảng kết quả chính: dòng = cơ sở | +án lệ cũ | +bản án neo 10 | neo 5 | sắp lại toàn bộ; cột = MRR, P@1, R@20, R@50 (1.114 câu),
  recall Điều chung @10/20/50 trên 149 câu, tách BLHS / BLDS. Siêu tham số chọn được của mỗi nửa.
- Phân bố nguyen_nhan của nhãn chung còn lọt; 10 Điều chung lọt nhiều nhất trước và sau.
- Điều gì trong thiết kế tỏ ra sai hoặc không áp dụng được, kèm bằng chứng.
