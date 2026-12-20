# Kết quả giao việc tiếp

## 1. Bảng tra cục bộ

- Đã triển khai hybrid trên `noi_dung`, hai cách chọn bản án, bảng cục bộ và trộn điểm qua `apply.ap_dung`. Đã kiểm tra ngưỡng cặp, giữ 10 neo và chặn chèn Điều tố tụng.
- Trên 188 nhãn của 148 ID câu duy nhất, R@20 của máy tìm là 0,5479 và bảng toàn cục là 0,6223. MRR/P@1 lần lượt là 0,8227/0,7424 và 0,8228/0,7424 trên 1.114 câu. Số 0,6436 thuộc `A+B` và `A+B_lift`. Cấu hình `chot` đang trỏ tới `A+B_co_dinh`.
- Đo chéo hai nửa 74/74 câu. A đạt 0,6277 (+0,0054), MRR/P@1 0,8229/0,7424. B đạt 0,6170 (−0,0053), MRR/P@1 0,8228/0,7424. Dò toàn tập chọn A với k=30 và β=0,25.
- B còn trung bình 625,44 bản án sau lọc neo, gồm 621,83 bản có nội dung. A và B thêm 0 nhãn trong các Điều mục tiêu. B làm rơi một nhãn BLDS 116.
- Tỷ lệ Điều 318 trong án có Điều 65 là 29/331 (8,8%). Ba ví dụ của A lần lượt là 20,0%, 9,1% và 11,1%. A cải thiện nhẹ so với `chot`, đủ điều kiện đo tiếp trên kho mở rộng.

## 2. Benchmark từ bản án

- Đã chọn ngẫu nhiên 300 bản án hình sự và 200 dân sự với seed 0, từ 915 và 613 bản đủ điều kiện. ID đã lưu trong `holdout_ids.json`.
- Đã gộp đủ 500 câu duy nhất, 3.897 nhãn và 745 nhãn Điều đi kèm trên 335 câu. Dùng 10 agent theo từng đợt, tối đa 3 đồng thời, với model có sẵn thay Sonnet. Không gọi API ở bước soạn câu.
- Đã đo sau khi loại 500 bản án holdout khỏi cả hai bảng tra. Chỉ báo theo thứ tự MRR, P@1, R@20 chung, R@20 Điều đi kèm.
- Máy tìm đạt 0,7881 / 0,7180 / 0,2945 / 0,2430. Bảng toàn cục đạt 0,7895 / 0,7180 / 0,5036 / 0,7235. Bảng cục bộ A đạt 0,7894 / 0,7180 / 0,5052 / 0,7275.
- Sau thử lại, mỗi bước API còn thiếu 3 phản hồi và dùng điểm mặc định của bước tương ứng. A hơn toàn cục 0,0040 R@20 Điều đi kèm trên holdout.

## 3. Tải thêm bản án

- Kiểm trên kho gốc với A thuần và ba nửa kho. Với k = 30, R@20 Điều đi kèm tăng 0,5869 → 0,6064 (+0,0195). Với k = 100, chỉ số giảm 0,6028 → 0,5957 (−0,0071).
- Kho sau lọc tăng từ 3.377 lên 7.990 bản án, thêm 3.313 hình sự và 1.300 dân sự. Mục tiêu sửa đổi là +6.000 hình sự và +3.000 dân sự.
- Trên 148 câu gốc, R@20 Điều đi kèm của A giảm 0,6277 → 0,6064. Toàn cục giảm 0,6223 → 0,5957.
- Trên 500 câu holdout, A giảm 0,7275 → 0,6940. Toàn cục giảm 0,7235 → 0,6376.
- Lượt chỉnh ngưỡng bảng toàn cục sau đó đạt lần lượt 0,6223 và 0,7047. Kết luận từ phép so kho cũ và mới là **không đáng tải tiếp**.
