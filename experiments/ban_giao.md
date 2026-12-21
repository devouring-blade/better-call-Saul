# Hướng cải tiến tiếp theo — better-call-Saul

Viết 12/12/2026, từ toàn bộ số liệu đã đo. Mỗi hướng ghi: làm gì, vì sao tin là có lợi, đo thế nào, tốn gì, kỳ vọng.
Thứ tự ưu tiên ở mục cuối. Không hướng nào ở đây đã làm; số "kỳ vọng" là ước đoán, không phải kết quả.

## 0. Trạng thái chốt

| Tập | Chỉ số | Số |
|---|---|---|
| 1.114 câu thật | MRR / P@1 / R@20 máy tìm | 0,822 / 0,742 / 0,798 |
| 1.114 câu thật | R@20 sau bảng tra toàn cục | 0,815 |
| 149 câu, 188 nhãn Điều đi kèm | R@20 máy tìm → toàn cục → cục bộ A | 0,548 → 0,622 → 0,628 |
| 500 câu từ bản án | R@20 Điều đi kèm toàn cục → cục bộ | 0,7235 → 0,7275 |
| Kho bản án | đã tách / PDF trên đĩa | 3.439 / ~7.600 |

Phần hụt còn lại, theo thứ tự lớn:
1. 59/188 nhãn đi kèm nằm ngoài top 50 và phần lớn là Điều **định nghĩa** (BLHS 9, 12, 14, 19, 40; BLDS 116, 117, 119, 149). Bản án
   không viện dẫn chúng trong Quyết định, nên bảng tra từ bản án ra 0 cho cả 9 Điều này ở mọi cấu hình. Đây là trần của hướng bản án.
2. Trên 1.114 câu, 1/5 nhãn vẫn ngoài top 20 sau mọi cải tiến; rerank không cứu được vì chúng ngoài 50.
3. Dense một mình chỉ 0,622 MRR; vn_law chưa từng được huấn luyện trên câu hỏi người dân → Điều luật.
4. Tầng 3 (hỏi lại) chưa có số nào.

## 1. Tầng 2 — truy xuất Điều

### 1.1 Bảng tra từ chính văn bản luật (cứu Điều định nghĩa) — ưu tiên cao, không tốn tiền
Vì sao: Điều 9, 12, 14, 19, 40 không có trong bản án, nhưng có trong **luật**: Điều 173 nói "tội phạm ít nghiêm trọng" (định nghĩa ở
Điều 9), "người từ đủ 14 tuổi" (Điều 12), "chuẩn bị phạm tội" (Điều 14), "che giấu" (Điều 18/19). Nghị quyết HĐTP cũng ghi rõ hướng dẫn
Điều nào (tầng 1 đã gắn 211 Điều).
Làm: dựng đồ thị thứ hai, cạnh Điều A → Điều B khi: (a) văn bản A viện dẫn số Điều B; (b) văn bản A chứa cụm thuật ngữ được định nghĩa
ở B (lấy danh sách thuật ngữ từ tên Điều phần chung + Điều 3/4 giải thích từ ngữ); (c) nghị quyết hướng dẫn cả A và B. Trọng số cạnh
đặt tay 1 / 0,5 / 0,3 rồi dò. Ghép y hệt apply.py, cộng thêm vào điểm lan của bảng bản án: w = w_bản_án + μ·w_luật.
Đo: 149 câu, in riêng 9 Điều mục tiêu "thêm / rơi" như local_report.md. Tốn: 0. Kỳ vọng: kéo thêm 10–20 nhãn trong 59 nhãn ngoài 50;
R@20 đi kèm 0,62 → 0,68–0,72. Đây là hướng duy nhất còn đường cho nhóm Điều định nghĩa. (Louis 2023 dùng cấu trúc luật; ở đây
dùng viện dẫn + thuật ngữ, khác và dễ giải thích.)

### 1.2 Học trọng số gộp thay coordinate ascent — nhỏ, rẻ
Hiện: 6 tín hiệu + điểm LLM, trọng số dò từng chiều trên MRR. Làm: hồi quy logistic / LambdaMART (lightgbm) trên vector đặc trưng
mỗi (câu, Điều): 6 tín hiệu, hạng từng tín hiệu, muc LLM, điểm lan bản án, điểm lan luật, độ dài Điều, bộ luật. Train trên 500 câu
bản án + AI benchmark, đo trên 1.114 câu (không train trên tập đo). Tốn: 0. Kỳ vọng: +0,01–0,02 MRR, +0,01 R@20. Lợi thật là có
tập dev riêng để dừng overfit 1.114 câu.

### 1.3 Tách ý có "vấn đề chung" — rẻ, đo nhanh
Hiện prompt tách ý chỉ liệt kê vấn đề trực tiếp. Thêm một mục: "các quy định chung có thể áp dụng (tuổi, giảm nhẹ, đồng phạm, án treo,
thời hiệu, bồi thường ngoài hợp đồng)". Mỗi vấn đề chung chấm hybrid riêng như tách ý, trọng số nhỏ (0,3). Tốn: ~1.114 lượt Haiku,
~1 USD (hoặc cache lại từ agent chat). Kỳ vọng: cứu một phần nhóm "26 ở 21–50"; cẩn thận P@1, vì Điều chung đi với mọi câu.

### 1.4 Fine-tune embedding — lớn nhất về tiềm năng, cần GPU
Dữ liệu: cặp (câu hỏi, Điều) từ AI benchmark 5.421 câu (train) + 500 câu bản án (dev); hard negative = Điều BM25 hạng cao nhưng sai.
Mô hình nền: vn_law hoặc bge-m3; loss MultipleNegativesRanking; 3 epoch trên T4 Colab ~1 giờ. Đo trên 1.114 câu thật, chỉ dense,
rồi hybrid. Tốn: 0 tiền, 1 ngày công. Kỳ vọng: dense 0,62 → 0,70+, hybrid +0,02–0,04 MRR. Rủi ro: AI benchmark chưa kiểm nhãn, học
luôn lỗi của nó; nên lọc câu AI có nhãn trùng với Điều mà BM25 cũng tìm ra (nhãn "dễ tin").

### 1.5 Nhúng tên Điều + ngữ cảnh riêng — rất rẻ
ten_bm chỉ có trọng số 0,1, ten_cos chưa vào công thức. Thử tín hiệu "cosine câu hỏi với dòng ngữ cảnh + tên Điều" (ngắn, sạch) như
một kênh riêng. Tốn 0, 30 phút. Kỳ vọng nhỏ, +0,005; làm để đóng sổ.

### 1.6 Không làm nữa (đã có số)
Đoán Chương (+0,007), chuẩn hóa văn bản, doc2query, đọc lại 21–50 (precision 2%), lớp Nhận định (nhỏ), ngưỡng lift, bảng tra cục bộ
để kéo (+0,005), tải thêm bản án cho bảng toàn cục (+0,011).

## 2. Đồ thị từ bản án

### 2.1 Chốt vai trò
Toàn cục dùng để **kéo** (xong, +0,074 trên 149 câu, không phá top 10). Cục bộ dùng để **hỏi lại** (tỉ lệ sát vụ việc: 65 kèm 318 toàn cục
36%, cục bộ cách B tới 100% ở vài vụ). Đừng tốn thêm công cho "cục bộ để kéo".

### 2.2 Kiểm giả thuyết kho lớn hơn — làm ngay khi parse xong 7.600 PDF
Chạy A với β = 1, k ∈ {30, 100} trên nửa kho và cả kho, 3 lần. Nếu cả kho không hơn nửa kho ≥ 0,01: đóng hướng "tải thêm cho cục bộ".
Đã ghi trong giao_viec_tiep.md việc 3.

### 2.3 Cạnh có điều kiện theo tình tiết — hướng đáng giá nhất cho tầng 3
Rút tình tiết từ phần Nội dung / Nhận định bằng regex (không LLM): đã bồi thường (có/không), tiền án (có/không), tuổi (<16, 16–18, ≥18),
tái phạm, thành khẩn, đồng phạm, giá trị tài sản (khoảng), thương tích (%). Tính P(B | A, tình tiết = x). Với mỗi Điều đi kèm B đang ở
mức "tùy tình tiết" (30–80%), chọn tình tiết x làm P tách xa 0,5 nhất (information gain lớn nhất). Đó chính là câu agent nên hỏi lại,
có số đứng sau thay vì ngưỡng 80/30 đặt tay. Đo: trên bản án holdout, mô phỏng người dùng trả lời đúng tình tiết, xem Điều đi kèm
kết luận đúng bao nhiêu so với Quyết định; so với không hỏi. Tốn: 0 tiền (regex + đếm), 1–2 ngày. Đây là phần "của mình" rõ nhất.

### 2.4 Nút ở mức khoản
Bản án ghi "điểm a khoản 2 Điều 173". Đồ thị hiện gom về Điều. Nút = khoản cho phép: 173k1 (giá trị thấp) → 65 án treo nhiều; 173k3 → 38
tù. Tỉ lệ sẽ sắc hơn. Đo trên 149 câu không đổi (nhãn mức Điều), nhưng cho tầng 3 là thêm thông tin. Tốn 0; parse.py đã rút khoản, điểm.

### 2.5 Ba nguồn cạnh gộp lại
w = w_bản_án + μ₁·w_luật (1.1) + μ₂·w_nghị_quyết. Dò μ trên 500 câu bản án, đo trên 149 câu. Báo cáo một bảng "từng nguồn / gộp".

### 2.6 Đo trần một lần cho rõ
Với mỗi nhãn đi kèm bị sót: có cạnh từ bất kỳ neo nào tới nó không (bản án / luật / nghị quyết)? Chia 59 nhãn thành "không có cạnh"
(không thể cứu bằng đồ thị) và "có cạnh nhưng điểm chưa đủ" (chỉnh công thức được). Con số này quyết định dừng ở đâu.

## 3. Tầng 3 — agent

### 3.1 Đo hỏi lại bằng người dùng mô phỏng
Bản án holdout (đã chọn 500 trong việc 2). Người dùng = LLM biết phần Nội dung, trả lời đúng câu được hỏi, không kể thêm. Agent hỏi tối
đa 3 lượt rồi kết luận. Chấm recall Điều đi kèm so với Quyết định, so với agent tắt hỏi lại. 50–100 vụ. Tốn: nếu dùng API ~3–6 USD;
dùng agent chat đóng cả hai vai thì 0. Đây là số còn thiếu cho cả tầng 3.

### 3.2 Chọn câu hỏi lại theo information gain (từ 2.3)
Thay ngưỡng 80/30 bằng: hỏi tình tiết có IG cao nhất về tập Điều đi kèm còn mơ hồ; dừng khi mọi Điều có P > 0,8 hoặc < 0,2. Tối đa 2
câu/lượt như hiện nay.

### 3.3 Bản án tham chiếu cho người hỏi
Dùng máy tìm bản án (cách B: lọc theo Điều neo, chấm hybrid trên đoạn Nội dung). Hiện cho người dùng 2–3 bản án kèm một dòng: tòa áp
dụng Điều nào, mức án. Đo: bản án làm câu hỏi, bản án đúng = cùng tập Điều, recall@10. Chưa cần LLM.

## 4. Dữ liệu

### 4.1 Bộ 500 câu từ bản án
Dùng làm **dev** cho mọi phép dò trọng số (1.2, 2.5); 1.114 câu chỉ để báo số cuối. Ghi rõ trong mọi báo cáo để tránh nghi overfit.

### 4.2 AI benchmark 5.421 câu
Dùng làm **train** (1.4), không bao giờ làm số báo cáo, vì chưa người kiểm nhãn. Nếu muốn dùng để đo: lấy mẫu 200 câu cho người kiểm.

### 4.3 Kho bản án
- Sau parse, phần chữ nằm trong data/judgments.jsonl (noi_dung, nhan_dinh, quyet_dinh, dieu). PDF gốc có thể xóa, giữ raw/index_*.jsonl
  (id, tiêu đề, ngày) để tải lại nếu cần. Nén PDF bằng zip trước khi xóa nếu còn chỗ.
- Tải tiếp: 4 luồng, nghỉ 1 giây, chạy đêm; 16 luồng không nhanh hơn và máy chủ chậm lại. Tỉ lệ PDF có chữ ~40%; OCR phần scan
  không đáng (chất lượng thấp, tốn giờ).
- Trăm nghìn bản án: thẻ tình tiết bằng regex (2.3), nhúng theo đoạn 200 âm tiết của Nội dung; LLM chỉ cho mẫu nhỏ để so.

### 4.4 Nhãn 149 câu
21 nhãn sai mã đã sửa; tập còn nhỏ. Mở rộng bằng 500 câu bản án (cột dieu_di_kem đã có). Khi báo cáo, luôn ghi cả hai tập.

## 5. Thứ tự làm, chi phí, cách đo

| # | Việc | Tốn | Thời gian | Đo bằng | Kỳ vọng |
|---|---|---|---|---|---|
| 1 | 2.2 kiểm nửa kho (sau parse 7.600 PDF) | 0 | 1 giờ | 149 câu, β=1 | đóng/mở hướng tải thêm |
| 2 | 1.1 bảng tra từ văn bản luật | 0 | 1 ngày | 149 câu, 9 Điều mục tiêu | +0,05–0,10 R@20 đi kèm |
| 3 | 2.6 đo trần | 0 | 2 giờ | 59 nhãn ngoài 50 | biết dừng ở đâu |
| 4 | 2.3 cạnh theo tình tiết + 3.2 IG | 0 | 2 ngày | bản án holdout | tầng 3 có số |
| 5 | 3.1 đo hỏi lại | 0–6 USD | 1 ngày | 50–100 vụ | recall đi kèm có/không hỏi |
| 6 | 1.2 học trọng số | 0 | 1 ngày | dev 500 / test 1.114 | +0,01–0,02 MRR |
| 7 | 1.4 fine-tune embedding | 0 (Colab) | 1–2 ngày | 1.114 câu | +0,02–0,04 MRR |
| 8 | 3.3 bản án tham chiếu | 0 | 1 ngày | recall@10 bản án | tính năng mới |
| 9 | 1.3 tách ý vấn đề chung | ~1 USD | nửa ngày | 149 + 1.114 | +0,01 R@20 |
| 10 | 2.4 nút mức khoản | 0 | 1 ngày | tầng 3 | tỉ lệ sắc hơn |

Nguyên tắc giữ: mỗi việc một thư mục, một báo cáo ngắn có số trước / số sau; dò trên dev 500, báo trên 1.114 và 149; không bịa số;
không commit khi chưa được bảo; hỏi trước khi tốn tiền API.

## 6. Báo cáo và slide cần cập nhật sau khi có số
- Slide "Có bớt sót không?": thêm dòng "+ bảng tra từ luật" nếu 1.1 có lợi; thêm số toàn cục R@20 0,798 → 0,815.
- Slide hạn chế: thay "ngưỡng 80/30 đặt tay" bằng kết quả 2.3 nếu làm.
- bao_cao_do_an.docx: chương 4 còn mô tả RRF và thiếu tách ý; chương 5 thiếu bảng tra cục bộ (+0,005, kết luận dùng cho hỏi lại),
  thiếu bộ 500 câu bản án; phần liên quan: Louis 2023, Chen 2024, SBV-LawGraph; đóng góp ghi đúng: cạnh từ thực tế xét xử + cách ghép
  không phá + bộ dữ liệu + hiện tượng đo được.

## 7. Ý tưởng và việc dở từ các ngày trước (10–11/12), gộp để khỏi quên
- Bản án làm dữ liệu huấn luyện: cặp "Nội dung vụ án → Điều áp dụng" để fine-tune embedding / reranker (kiểu CAIL2018, LADAN).
  Có hàng nghìn cặp sẵn, nhãn do tòa; bổ sung cho 1.4. Loại bản án trùng benchmark.
- Agent: thiết kế đã chốt là "máy tìm → bảng tra → Điều mơ hồ thì hỏi lại → người dùng xác nhận → mới kết luận"; đo bằng
  người dùng mô phỏng (3.1). Trong agent, nối thêm tối đa 5 Điều đi kèm sau top 20 RRF (+0,016 mọi nhãn) chứ không chèn vào 11–20;
  đổi bộ tìm thì phải đo lại, hệ số dò trên hệ cơ sở không chuyển sang RRF.
- Chưa làm từ 11/12: bảng 2×2 bộ AI (retrieval/ai_signals/giao_viec_sol.md, cache đã có); ghép đồ thị án lệ với G1; dọn
  retrieval/cau_thanh/phan_xu/dau_vao/lo_1..lo_4.txt; pyarrow đã cài nhưng chưa ghi requirements.txt; chưa commit gì.
- Kỹ thuật: ma_hoa (level4_embedding/embedding.py) băm cả danh sách câu, đổi bộ câu là mã hóa lại hết → sửa cache theo từng câu
  (user đã hỏi, chưa duyệt).
- Gác: IRT, Sonnet xếp lại (~18 USD/lượt, chỉ thử mẫu nhỏ).
