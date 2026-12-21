# Giao việc: bảng tra cục bộ, benchmark từ bản án

Dự án E:/Work_Space/better-call-Saul, Python trong .venv, chạy dạng module từ gốc dự án. Không commit. Không viết
README hay hướng dẫn chạy. Tên file, hàm tiếng Anh như các module tầng 2; dữ liệu sinh ra để trong data/ cùng
thư mục. Mỗi việc kết thúc bằng một file báo cáo ngắn (số liệu, kết luận, không hướng dẫn). Không bịa số: thiếu số
thì ghi "chưa đo".

Chạy thẳng, không dừng hỏi. Việc viết 500 câu hỏi (việc 2 bước 2) do chính bạn viết, không gọi API. Các bước
chạy hệ thống tầng 2 trên câu mới gọi API như bình thường.

Làm theo thứ tự 1 → 2 → 3. Việc 3 chỉ làm khi việc 1 cho kết quả dương.

## Bối cảnh (đọc trước)
- retrieval/judgment_corpus/: data/judgments.jsonl (3.439 bản án, trường noi_dung / nhan_dinh / quyet_dinh / dieu),
  cooc.py (dựng bảng tra toàn cục, lift, các cấu hình đã thử), apply.py (ghép bảng tra: 10 neo đứng yên, điểm lan =
  Σ điểm neo × confidence × lift^gamma, chuẩn hóa về max, cộng vào điểm cũ, xếp lại từ hạng 11, chặn Điều BLTTHS/BLTTDS),
  thiet_ke_bang_tra.md, data/baseline_rank.json (50 Điều ứng viên của từng câu sau rerank), data/cooc_metrics.json.
- benchmark/dieu_di_kem.csv: 149 câu, 188 nhãn Điều đi kèm. Số hiện tại: recall Điều đi kèm @20 = 0,548 (máy tìm)
  → 0,644 (bảng tra toàn cục, cấu hình "chot" trong cooc_metrics.json). Tải thêm 70% bản án chỉ +0,011.
- retrieval/fusion_all/signals.py: hàm chấm comBM25 + vn_law (hybrid) trên văn bản bất kỳ, dùng lại được để tìm
  bản án giống câu hỏi. retrieval/evaluate.py: cách chấm MRR / P@k / R@k.
- agent/: luật sư ảo (lawyer.py, tools.py có dieu_di_kem với ngưỡng 80% / 30%).

## Việc 1. Bảng tra cục bộ (không LLM)
Ý tưởng: hệ thống có thêm một máy tìm thứ hai, tìm **bản án** giống câu hỏi (mỗi bản án là một tài liệu, chấm bằng
cùng hybrid đang có). Bảng tra được dựng ngay trên k bản án tìm được, thay vì trên toàn bộ kho. Agent về sau chỉ
nhận bảng tra nhỏ này cùng vài bản án giống nhất để dẫn chứng, không bao giờ nhận cả kho. Việc này xây và đo phần
máy tìm bản án + bảng tra cục bộ; phần đưa vào agent làm sau khi có số.

1. Tìm bản án giống câu hỏi: lập chỉ mục phần **noi_dung** của mọi bản án (không dùng nhan_dinh, quyet_dinh, vì
   chúng chứa Điều luật, sẽ lộ đáp án). Chấm hybrid comBM25 + vn_law như signals.py, cùng λ = 0,3, α = 0,2.
   Bản án trùng benchmark đã bị loại trong cooc.py thì giữ nguyên cách loại.
2. Với mỗi câu trong 149 câu, chọn k bản án theo HAI cách, đo cả hai:
   - Cách A: k bản án có noi_dung giống câu hỏi nhất trên toàn kho.
   - Cách B: lấy 10 Điều neo của câu (10 Điều đầu trong baseline_rank.json), lọc ra các bản án có áp dụng ít nhất
     một Điều neo (ưu tiên neo hạng cao: bản án chứa neo hạng 1–3 lấy trước), rồi trong số đó chấm noi_dung với
     câu hỏi để lấy k bản án cùng tình tiết nhất. Ghi số bản án còn lại sau lọc neo, trung bình trên 149 câu.
   Dựng bảng tra chỉ trên k bản án đó (confidence, lift tính trong k; lift so với tỉ lệ nền của toàn kho).
   Ngưỡng n(u,v) ≥ 2 trong k. Không gọi LLM ở bất kỳ bước nào; LLM không đọc bản án.
3. Trộn với bảng toàn cục: w = β · w_cục_bộ + (1 − β) · w_toàn_cục. Ghép vào xếp hạng bằng đúng apply.ap_dung
   (neo 10, giữ 10, chặn tố tụng), tham số gamma, a như "chot".
4. Dò k ∈ {30, 50, 100, 200}, β ∈ {0, 0,25, 0,5, 0,75, 1}. Dò trên nửa câu, đo trên nửa kia, hai chiều, như cooc.py
   đang làm. Báo R@20 Điều đi kèm, kèm MRR, P@1 trên cả 1.114 câu để chắc không phá.
5. In riêng 5 Điều mục tiêu (BLHS 9, 12, 14, 19, 40; BLDS 116, 117, 119, 149): có kéo thêm được nhãn nào không.
   Với Điều 65 án treo: tỉ lệ kèm 318 trong k bản án giống câu VM nào đó có khác 38% toàn cục không, cho 3 ví dụ.

Đầu ra: retrieval/judgment_corpus/local_cooc.py (hàm tìm bản án giống câu hỏi + dựng bảng tra cục bộ, gọi được từ
agent/tools.py sau này), data/local_metrics.json, data/local_report.md.
Kết luận cần có: A và B hơn toàn cục bao nhiêu, cách nào hơn, k và β tốt nhất, có đáng tải thêm bản án không.

## Việc 2. Benchmark từ bản án
1. Chọn 300 bản án hình sự + 200 dân sự, ngẫu nhiên (seed 0), noi_dung 300–1.500 âm tiết, có ≥ 2 Điều trong
   quyet_dinh thuộc 4 bộ luật. Ghi id vào retrieval/judgment_corpus/data/holdout_ids.json; loại các bản án này khỏi
   bảng tra khi đo.
2. Viết câu hỏi bằng **agent con** (Agent tool, subagent_type general-purpose, model sonnet), mỗi con một lô 50 bản án,
   10 con chạy song song. Bạn (agent chính) KHÔNG đọc bản án, để giữ ngữ cảnh cho thí nghiệm. Mỗi agent con: đọc
   phần noi_dung của 50 bản án trong lô (truyền danh sách id và đường dẫn file, không truyền nội dung), viết mỗi bản
   án thành một câu hỏi như người trong cuộc hỏi luật sư: 60–150 âm tiết, giữ các tình tiết quyết định (tuổi, tái
   phạm, bồi thường, giá trị, thương tích…), không nêu số Điều, tên bộ luật, tên tội, không nhìn phần quyet_dinh.
   Ghi lô vào benchmark_ban_an/lo_<n>.csv (id, loai, cau_hoi), trả về cho bạn chỉ số câu đã viết. Bạn gộp các lô
   thành benchmark_ban_an/cau_hoi.csv và thêm cột nhan. Không gọi API.
3. Nhãn = Điều trong quyet_dinh thuộc 4 bộ luật, bỏ Điều BLTTHS/BLTTDS về án phí, thẩm quyền (danh sách chặn trong
   cooc.py). Thêm cột dieu_di_kem theo quy tắc của benchmark/dieu_di_kem.csv.
4. Chạy hệ thống trên 500 câu đúng như đang chạy với 1.114 câu (các module tầng 2 theo thứ tự, cache tự ghi).
   Đo: máy tìm thường và máy tìm + bảng tra (toàn cục, và cục bộ tốt nhất của việc 1). Báo MRR, P@1, R@20 chung,
   và riêng recall Điều đi kèm.

Đầu ra: benchmark_ban_an/ (cau_hoi.csv, bao_cao.md).

## Việc 3. Tải thêm bản án cho bảng tra cục bộ (không LLM)
Kết quả việc 1: cục bộ thuần (β = 1) thấp hơn toàn cục ở mọi k; nghi do kho 3.377 bản án quá ít để 30 bản án giống
nhất thật sự giống. Việc này kiểm tra giả thuyết đó rồi mới tải.

1. **Kiểm trước, 10 phút:** chạy lại A với β = 1, k ∈ {30, 100}, trên (a) một nửa kho ngẫu nhiên (seed 0) và (b) cả kho.
   Lặp 3 lần với 3 nửa khác nhau, lấy trung bình. Ghi hai số cạnh nhau. Nếu cả kho không hơn nửa kho ≥ 0,01 thì
   DỪNG việc 3, ghi "kho lớn hơn không giúp cục bộ", không tải.
2. Nếu có xu hướng tăng: đếm số bản án mỗi Điều tội danh trong kho (dieu_chinh / dinh_toi). Liệt kê các tội có dưới
   30 bản án nhưng xuất hiện trong nhãn của 149 câu hoặc 500 câu. Tải ưu tiên các tội đó bằng download.py (tìm theo
   từ khóa tên tội nếu trang hỗ trợ; không thì tải theo trang, --luong 4). Mục tiêu +6.000 hình sự, +3.000 dân sự.
3. parse.py, chạy lại cooc.py (toàn cục) và local_cooc.py (A, β ∈ {1, 0,5, 0,25}, k ∈ {30, 100, 200}). Ghi số cũ và
   số mới cạnh nhau trên cả 149 câu và 500 câu. Nếu tổng thêm < +0,02 thì ghi rõ "không đáng tải tiếp".

## Khi báo cáo cuối
Một file tổng: ket_qua_tiep.md ở gốc dự án, 3 mục tương ứng 3 việc, mỗi mục ≤ 15 dòng: số trước, số sau, kết luận,
việc chưa làm hoặc đang chờ duyệt tiền.
