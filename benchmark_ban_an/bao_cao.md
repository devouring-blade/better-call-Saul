# Benchmark từ bản án

Đã viết 500 câu. Chấm 500 câu còn nhãn và 745 nhãn Điều đi kèm.
Câu hỏi được viết bởi các agent trong phiên theo từng đợt, tối đa 3 agent đồng thời. Phiên không có Sonnet.
Đã loại 500 bản án holdout khỏi hai bảng tra. Cấu hình cục bộ A, k=30, β=0.25.
Dùng nhóm Điều chung quan sát được trong benchmark gốc khi cùng câu có Điều riêng thuộc cùng bộ luật.
Số câu thiếu phản hồi API theo bước gồm viết lại 3, tách vấn đề 3, xếp lại G1 3.

| Hệ | MRR | P@1 | R@20 | R@20 Điều đi kèm |
|---|---:|---:|---:|---:|
| Máy tìm | 0.7881 | 0.7180 | 0.2945 | 0.243 |
| Toàn cục | 0.7895 | 0.7180 | 0.5036 | 0.7235 |
| Cục bộ | 0.7894 | 0.7180 | 0.5052 | 0.7275 |

Chênh R@20 Điều đi kèm của bảng cục bộ so với toàn cục là +0.0040.
