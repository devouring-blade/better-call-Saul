"""Bước 1: nhận diện vấn đề pháp lý trong câu hỏi.

Người hỏi kể chuyện bằng lời đời thường ("phá khóa xe nhưng chưa lấy được"), còn luật viết bằng thuật ngữ ("phạm tội
chưa đạt", "trộm cắp tài sản"); BM25 không nối được hai cách nói. LLM đọc câu hỏi như một luật sư, chỉ viết ra các
khái niệm pháp lý mà câu hỏi đụng tới, gọi đúng tên như trong bốn bộ luật. LLM KHÔNG được đoán số Điều: mọi "Điều N"
lọt vào vẫn bị xóa, để kết quả chỉ nhờ cách gọi tên khái niệm chứ không nhờ trí nhớ về số Điều.

Câu hỏi mở rộng được chấm bằng comBM25 (cấp 3) theo hai phần:
    điểm = comBM25(câu hỏi) + W · comBM25(chuỗi khái niệm)
"""
from __future__ import annotations

import re

HE_THONG = """Bạn là luật sư Việt Nam. Người dùng đưa một câu hỏi pháp luật viết bằng lời đời thường; câu hỏi thuộc phạm vi
Bộ luật Hình sự 2015, Bộ luật Tố tụng hình sự 2015, Bộ luật Dân sự 2015 hoặc Bộ luật Tố tụng dân sự 2015.
Hãy nhận diện các vấn đề pháp lý mà câu trả lời cần tới, và viết chúng thành các khái niệm pháp lý ngắn, gọi đúng tên
như cách bốn bộ luật trên dùng. Ví dụ: tên tội danh ("tội trộm cắp tài sản"), giai đoạn thực hiện tội phạm ("phạm tội
chưa đạt"), tình tiết ("tự thú", "tình tiết giảm nhẹ"), hình phạt, chế định dân sự ("bồi thường thiệt hại ngoài hợp
đồng", "thời hiệu khởi kiện"), thủ tục tố tụng ("biện pháp khẩn cấp tạm thời", "thẩm quyền của Tòa án theo lãnh thổ").
Quy tắc:
- Từ 3 đến 8 khái niệm, khái niệm quan trọng nhất đứng trước.
- KHÔNG ghi số Điều, số khoản, tên văn bản; chỉ ghi khái niệm.
- Không giải thích.
Trả về đúng một JSON: {"khai_niem": ["...", "..."]}"""

SO_DIEU = re.compile(r"(?i)\b(điều|khoản|điểm)\s+\d+\w*")


def lam_sach(kq: dict) -> list[str]:
    ds = kq.get("khai_niem") if isinstance(kq, dict) else None
    if not isinstance(ds, list):
        return []
    sach = [re.sub(r"\s+", " ", SO_DIEU.sub(" ", str(x))).strip(" ,.;:-") for x in ds]
    return [x for x in sach if x]


def viec(cau_hoi: list[dict]) -> dict[str, tuple[str, str]]:
    return {q["id"]: (HE_THONG, q["cau_hoi"]) for q in cau_hoi}
