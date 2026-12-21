# Báo cáo bộ câu hỏi sinh bằng AI (AI_benchmark)

5.421 câu hỏi, phủ đủ 2.107 Điều còn hiệu lực của bốn bộ luật, luật tại ngày 03/12/2026. **Chưa có người kiểm nhãn.**

## 1. Mục tiêu

Bộ benchmark từ hỏi đáp thực tế (918 câu) chỉ chạm tới khoảng một phần ba số Điều của bốn bộ luật. Bộ này đi theo
chiều ngược lại: xuất phát từ từng Điều đang có hiệu lực rồi viết câu hỏi cho Điều đó, nên mỗi Điều đều được hỏi ít nhất hai lần.
Hai bộ bổ sung cho nhau và được báo cáo riêng.

## 2. Căn cứ sinh câu

| Căn cứ | Dùng để |
|---|---|
| Kho luật tầng 1, bản có hiệu lực ngày 03/12/2026 | nguồn duy nhất quyết định nội dung và nhãn |
| Các Điều được dẫn chiếu và các Điều dễ nhầm | xác định nhãn chính, nhãn phụ |
| Câu hỏi thật trong `benchmark/benchmark.csv` | tham khảo giọng văn, không chép câu |

Câu hỏi do mô hình Claude (Opus 5.5) viết trực tiếp sau khi đọc Điều luật, không dùng nội dung từ internet. Nghị quyết
hướng dẫn chưa được dùng làm căn cứ vì nhãn chỉ thuộc bốn bộ luật.

## 3. Nội dung dữ liệu

File `cau_hoi.csv`, mỗi dòng một câu:

| Cột | Ý nghĩa |
|---|---|
| `id` | `AI-BLHS-173-1`: câu 1 viết từ Điều 173 BLHS; `AI-T-001`: câu trộn |
| `dot` | `tuan_tu` (viết từ một Điều) hoặc `tron` (viết từ một vụ việc cần nhiều Điều) |
| `cau_hoi` | câu hỏi |
| `nhan` | nhãn chính: các Điều bắt buộc phải tìm được |
| `nhan_phu` | nhãn phụ: liên quan hoặc dễ nhầm, không bắt buộc |
| `kieu` | `doi_thuong`, `tinh_huong`, `hoi_thang` |
| `can_cu` | với từng nhãn chính: khoản, điểm và lý do |
| `can_cu_phu` | với từng nhãn phụ: lý do |
| `ngay` | ngày xác định luật áp dụng |

## 4. Nguyên tắc viết câu hỏi

1. **Tự nhiên.** Viết như người trong cuộc hỏi: xưng hô đời thường, kể thiếu chi tiết, có câu viết tắt. Tránh kiểu đề
   thi (A, B, "khung hình phạt áp dụng").
2. **Không bắt buộc có số tiền.** Thiếu giá trị tài sản chỉ ảnh hưởng tới khoản, không ảnh hưởng tới Điều.
3. **Tả hành vi, hạn chế nêu tên tội.** "Sáng ra con Wave Alpha biến mất, xem camera thấy thằng xóm bên nửa đêm rón rén
   dắt đi" thay cho "bị trộm xe".
4. **Giữ chi tiết phân biệt** các hành vi gần nhau: *rón rén dắt đi* (trộm cắp), *giật rồi phóng mất* (cướp giật), *dí
   dao bắt đưa* (cướp), *mượn rồi trốn* (lạm dụng tín nhiệm), *chẳng có hàng* (lừa đảo).
5. **Không lộ đáp án.** Không nêu số Điều, tên bộ luật; không chép 7 tiếng liên tiếp của Điều làm nhãn chính.
6. **Trả lời được bằng luật hiện hành**; không dựa vào quy định đã bãi bỏ.
7. **Không trùng nhau.** Các câu của cùng một Điều hỏi những khía cạnh khác nhau.
8. **Rõ hình sự hay dân sự.** Hai bộ luật tố tụng có nhiều quy định song song (kháng cáo, giám đốc thẩm, khiếu nại, thay
   đổi người tiến hành tố tụng…), nên câu tố tụng phải có chi tiết cho biết đó là vụ hình sự hay vụ dân sự.

| Kiểu | Đặc điểm | Ví dụ |
|---|---|---|
| Đời thường | người dân kể, thường thiếu chi tiết | "Em cho thằng bạn mượn con Wave Alpha đi vài hôm, nó đem cầm rồi tắt máy trốn luôn. Giờ em báo công an thì nó bị tội gì?" |
| Tình huống | đủ tình tiết để xác định khoản, điểm | "Ba em chạy xe ôm bằng con xe cà tàng, bán chắc được 1 triệu 8, cả nhà sống nhờ nó. Tối qua bị người ta lén lấy mất. Giá trị thấp vậy có xử lý hình sự được không?" |
| Hỏi thẳng | hỏi về quy định | "Cho vay nặng lãi thu lợi bao nhiêu tiền thì bị xử lý hình sự?" |

## 5. Nguyên tắc gắn nhãn

### 5.1. Nhãn chính và nhãn phụ

- **Nhãn chính:** bỏ Điều đó đi thì có ít nhất một ý của câu hỏi không trả lời trọn vẹn được.
- **Nhãn phụ:** Điều có thể viện dẫn thêm, Điều dễ nhầm, hoặc chỉ áp dụng khi có tình tiết chưa nêu. Khi đánh giá,
  nhãn phụ không tính đúng cũng không tính sai.

### 5.2. Sáu quy tắc cho câu nhiều nhãn

| Quy tắc | Nội dung | Ví dụ |
|---|---|---|
| 1. Đếm ý hỏi | Nhãn theo số ý cần trả lời, không theo số sự việc được kể | Hỏi mức tù và tiền viện phí: BLHS 171; BLDS 590 |
| 2. Hậu quả đã nằm trong khung | Thương tích, chết người, không bằng lái… đã là tình tiết định khung thì không thêm tội riêng; tội đó chỉ là nhãn phụ | Bị giật dây chuyền ngã, thương tích 15%: điểm e khoản 2 Điều 171 BLHS, Điều 134 là nhãn phụ |
| 3. Dẫn chiếu quyết định kết luận | Điều được dẫn chiếu là nhãn chính nếu thiếu nó thì không kết luận được | 15 tuổi trộm xe: BLHS 12; BLHS 9 (phân loại tội); BLHS 173 |
| 4. Yêu cầu phân biệt | Câu hỏi nêu rõ hai khả năng thì cả hai Điều là nhãn chính; không nêu thì Điều dễ nhầm là nhãn phụ | "Làm nhục hay vu khống?": BLHS 155; BLHS 156 |
| 5. Tình tiết chưa nêu | Điều chỉ áp dụng khi có thêm tình tiết là nhãn phụ | Ghen mà đâm chết người: BLHS 125 là nhãn phụ |
| 6. Quy định chung | Điều nguyên tắc có thể viện dẫn ở mọi câu là nhãn phụ, trừ khi được hỏi thẳng | BLDS 584; BLHS 58; BLTTHS 30 |

**Đáp án có thể tranh luận, nhãn thì không.** Câu mà kết luận pháp lý còn tùy tình tiết vẫn được giữ nếu các Điều cần
tìm đã rõ; câu không chốt được Điều nào là bắt buộc thì sửa hoặc bỏ.

Ràng buộc thêm: không ghép ngẫu nhiên, các Điều phải cùng cần cho một vụ việc; tối đa 4 nhãn chính; mỗi nhãn chính phải
chỉ ra được khoản, điểm.

### 5.3. Ví dụ lập luận

Câu AI-T-003: *"Cho bạn vay tiền có giấy tờ, tới hạn nó không trả. Em đòi được cả gốc lẫn lãi không, và nộp đơn kiện ở
tòa nơi em ở hay nơi nó ở?"*

| Điều | Nhãn | Lý do |
|---|---|---|
| BLDS 466 (khoản 3, 4, 5) | chính | nghĩa vụ trả gốc, lãi chậm trả; nơi trả nợ là nơi bên cho vay cư trú |
| BLTTDS 39 (điểm a khoản 1) | chính | nguyên tắc chung: tòa nơi bị đơn cư trú |
| BLTTDS 40 (điểm g khoản 1) | chính | nguyên đơn được chọn tòa nơi thực hiện hợp đồng, nên "nơi em ở" cũng có thể được |
| BLDS 463, 468; BLTTDS 35 | phụ | định nghĩa, mức lãi, cấp tòa |

## 6. Quy trình

1. Lấy bản đang có hiệu lực của Điều; Điều đã bãi bỏ thì bỏ qua.
2. **Mẻ thử** 100 câu từ 20 Điều BLHS, viết lại một lần vì gắn nhãn chưa chặt (mục 7.4), từ đó chốt sáu quy tắc.
3. **Viết tuần tự**, mỗi bộ luật một lượt riêng: đọc toàn văn Điều, Điều dẫn chiếu và Điều dễ nhầm; viết ít nhất 2 câu
   mỗi Điều, mỗi câu một khía cạnh; Điều nhiều nội dung hoặc hay gặp thì viết nhiều hơn (tới 7 câu).
4. **Viết câu trộn:** bắt đầu từ một vụ việc người dân hay gặp (tai nạn, đánh nhau, vay nợ, thừa kế, ly hôn, bị tạm
   giam…), ưu tiên việc cần nhiều bộ luật.
5. Tách các ý hỏi, gắn nhãn theo sáu quy tắc, ghi khoản, điểm và lý do cho từng nhãn chính.
6. **Kiểm tự động:** nhãn tồn tại và còn hiệu lực; khoản, điểm có thật; mỗi nhãn có lý do; nhãn chính không trùng nhãn
   phụ; tối đa 4 nhãn chính; câu tuần tự phải chứa Điều gốc; không lộ đáp án; không chép 7 tiếng liên tiếp của luật;
   không gần trùng với câu khác trong bộ và 918 câu thật (độ giống Jaccard trên 0,7).
7. **Đọc lại theo mẫu** và sửa (mục 7.4); câu trộn mới được đối chiếu từng khoản, điểm với nguyên văn luật.
8. Người kiểm đọc một mẫu và ghi tỷ lệ đúng (chưa làm).

## 7. Kết quả

### 7.1. Quy mô

| Phần | Số câu | Đời thường | Tình huống | Hỏi thẳng | Câu từ 2 nhãn chính | Câu có nhãn từ 2 bộ luật | Câu có nhãn phụ |
|---|---|---|---|---|---|---|---|
| BLHS (409 Điều) | 1.095 | 573 | 374 | 148 | 351 (32,1%) | 70 | 828 |
| BLDS (689 Điều) | 1.720 | 913 | 587 | 220 | 533 (31,0%) | 37 | 1.697 |
| BLTTHS (493 Điều) | 1.221 | 495 | 420 | 306 | 313 (25,6%) | 42 | 963 |
| BLTTDS (516 Điều) | 1.190 | 603 | 353 | 234 | 341 (28,7%) | 38 | 1.190 |
| Câu trộn | 195 | 164 | 31 | 0 | 195 (100%) | 96 | 192 |
| **Tổng** | **5.421** | **2.748 (50,7%)** | **1.765 (32,6%)** | **908 (16,7%)** | **1.733 (32,0%)** | **283** | **4.870 (89,8%)** |

| | Giá trị |
|---|---|
| Câu 1 / 2 / 3 / 4 nhãn chính | 3.688 / 1.563 / 164 / 6 |
| Số cặp (câu, nhãn chính) | 7.330, trung bình 1,35 nhãn mỗi câu |
| Số câu tuần tự mỗi Điều | từ 2 đến 7 |
| Độ dài | trung bình 28 từ, trung vị 27, từ 6 đến 58 |

### 7.2. Độ phủ

Cả 2.107 Điều đều là nhãn chính của ít nhất 2 câu, trung bình 3,5 câu. Các Điều xuất hiện nhiều nhất là Điều mà nhiều vụ
việc cùng cần: BLDS 590 (48 câu), BLTTDS 39 (32), BLHS 9 (27), BLDS 651 (27), BLHS 173 (26), BLHS 17 (23).

### 7.3. Kiểm tự động

Bản cuối không còn lỗi nào trong các phép kiểm ở bước 6 và không có cặp câu gần trùng. Kiểm tự động không chứng minh nhãn
đúng về pháp lý.

### 7.4. Các lỗi phát hiện khi đọc lại và cách sửa

| Lỗi | Cách sửa |
|---|---|
| Mẻ thử bản 1 (70 câu): 42 câu thiếu nhãn phụ; thiếu quyền chọn tòa (BLTTDS 40), phân loại tội (BLHS 9), đồng phạm (BLHS 17), danh mục tội phải tố giác (BLHS 389); căn cứ chỉ ghi chung cho cả câu | viết lại toàn bộ, ghi khoản, điểm và lý do cho từng nhãn |
| 445 câu tố tụng (303 hình sự, 142 dân sự) không cho biết vụ hình sự hay dân sự, nên Điều song song ở bộ luật kia cũng có thể đúng | thêm chi tiết phân biệt vào câu hỏi |
| 83 câu BLHS có phần câu kết lặp theo khuôn | viết lại từng câu |
| 12 câu trộn mới bị sai khoản hoặc viện dẫn Điều không phù hợp | sửa khoản, đổi Điều hoặc bỏ câu (bỏ 2 câu) |
| Mẫu ngẫu nhiên 220 câu (140 nhiều nhãn, 80 một nhãn): 4 câu thừa nhãn, thiếu nhãn hoặc hỏi một ý chưa có nhãn | sửa |

### 7.5. Độ khó

BM25 đơn giản (tách theo tiếng, k1 = 1,2, b = 0,75) trên 2.107 Điều hiện hành, chỉ tính nhãn chính:

| Tập câu | Số câu | Recall@10 | Hit@10 |
|---|---|---|---|
| AI, toàn bộ | 5.421 | 0,485 | 0,547 |
| AI, tuần tự | 5.226 | 0,493 | 0,549 |
| AI, trộn | 195 | 0,276 | 0,503 |
| AI, đời thường | 2.748 | 0,395 | 0,452 |
| AI, tình huống | 1.765 | 0,532 | 0,616 |
| AI, hỏi thẳng | 908 | 0,665 | 0,700 |
| AI, một nhãn | 3.688 | 0,547 | 0,547 |
| AI, nhiều nhãn | 1.733 | 0,352 | 0,546 |
| Viết từ BLHS | 1.095 | 0,497 | 0,560 |
| Viết từ BLDS | 1.720 | 0,407 | 0,460 |
| Viết từ BLTTHS | 1.221 | 0,550 | 0,601 |
| Viết từ BLTTDS | 1.190 | 0,553 | 0,613 |
| Câu thật (`benchmark.csv`) | 918 | 0,385 | 0,542 |

- Câu đời thường khó hơn hẳn câu hỏi thẳng vì người dân không dùng từ của luật.
- Câu nhiều nhãn dễ trúng ít nhất một Điều nhưng khó tìm đủ, nên cần báo cáo cả Recall và Hit.
- Câu trộn khó nhất; đây là phần gần với vụ việc thật nhất và nên được báo cáo riêng.
- Câu tố tụng dễ hơn vì thuật ngữ tố tụng (kháng cáo, tạm giam, khởi tố) khó tránh trong câu hỏi.
- So sánh với câu thật chỉ là tham khảo: hai bộ khác nhau về Điều, độ dài và số nhãn; câu thật còn có nhãn trỏ tới Điều
  đã bãi bỏ.

## 8. Hạn chế

1. Người viết, người gắn nhãn và người soát là cùng một mô hình; chưa có người kiểm. Mẫu 220 câu đọc lại chỉ khoảng 4%
   của bộ, nên phần chưa đọc vẫn có thể còn lỗi nhãn tương tự.
2. Kiểm gần trùng chỉ dựa trên từ ngữ, không phát hiện hai câu cùng ý nhưng khác chữ.
3. Câu nhiều nhãn chiếm 32%, dưới mức dự kiến 35–50%; không gắn thêm nhãn khi vụ việc không cần. Câu trộn mới có 195.
4. 445 câu tố tụng có chi tiết phân biệt được thêm sau nên một số câu nghe chưa thật liền mạch.
5. Một số Điều hiếm gặp trong đời sống (tội phạm chiến tranh, trách nhiệm quân nhân, tương trợ tư pháp, công nhận phán
   quyết nước ngoài) có câu hỏi ngắn và kém tự nhiên hơn.
6. Nhãn chỉ thuộc bốn bộ luật. Một số câu còn cần nghị quyết hướng dẫn hoặc luật khác để trả lời trọn vẹn, như án treo,
   án phí, đất đai, hôn nhân, người chưa thành niên.
7. Câu ngắn hơn câu thật (28 so với 98 từ).
8. Chỉ dùng luật hiện hành nên không đánh giá được yếu tố thời gian.
9. Có câu mà đáp án (không phải nhãn) còn tranh luận, như AI-BLHS-015-2, AI-BLHS-141-2, AI-BLHS-174-2, AI-T-001,
   AI-T-018.

## 9. Kết luận

Bộ câu hỏi phủ hết các Điều còn hiệu lực của bốn bộ luật, điều mà câu hỏi thật không làm được, và mỗi nhãn chính đều chỉ
ra khoản, điểm cùng lý do nên có thể kiểm lại. Phần khó không nằm ở viết câu mà ở gắn nhãn: phải đọc cả Điều được dẫn
chiếu, Điều dễ nhầm và Điều song song ở bộ luật khác. Bộ này phù hợp để đo độ phủ và so sánh các cấu hình truy xuất; con
số tuyệt đối chỉ nên dùng sau khi có người kiểm một mẫu nhãn.
