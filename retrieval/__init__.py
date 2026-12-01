"""Tầng 2 – thí nghiệm truy xuất: tìm Điều luật đúng cho một câu hỏi, có xét thời điểm.

Luồng: bo_danh_gia (câu hỏi + nhãn) -> kho (các phiên bản Điều) -> bo_tim (BM25 / embedding / kết hợp)
-> xep_lai (reranker, tùy chọn) -> chi_so (chấm điểm) -> thi_nghiem (chạy nhiều cấu hình, xuất bảng).
"""
