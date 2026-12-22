"""Khái niệm pháp lý của câu hỏi: LLM đọc câu hỏi như một luật sư và gọi tên các vấn đề pháp lý, không ghi số Điều.

Dùng cho hai tín hiệu kn_bm25 và kn_emb_rieng của bộ tìm. File này chỉ chạy khi đo trên benchmark (câu trả lời cất ở
data/khai_niem.json); khi trả lời người dùng, chính agent viết khái niệm rồi đưa vào công cụ tìm.
"""
from __future__ import annotations

import re

from pydantic import BaseModel

from retrieval import llm

SO_DIEU = re.compile(r"(?i)\b(điều|khoản|điểm)\s+\d+\w*")

LOI_NHAC = """Bạn là luật sư Việt Nam. Người dùng đưa một câu hỏi pháp luật viết bằng lời đời thường; câu hỏi thuộc phạm vi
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


class TraLoi(BaseModel):
    khai_niem: list[str]


def _bo_so_dieu(s: str) -> str:
    """Xóa mọi "Điều N", "khoản N", "điểm N" khỏi một khái niệm."""
    return re.sub(r"\s+", " ", SO_DIEU.sub(" ", s)).strip(" ,.;:-")


def khai_niem(cau: dict[str, str], goi: bool = False) -> dict[str, list[str]]:
    """{id: câu hỏi} -> {id: [khái niệm]}; mọi "Điều N" lọt vào bị xóa, để kết quả không nhờ trí nhớ về số Điều."""
    ket = {}
    for id_, x in llm.chay("khai_niem", LOI_NHAC, TraLoi, cau, goi).items():
        ket[id_] = [k for k in (_bo_so_dieu(s) for s in llm.sach(x.khai_niem)) if k]
    return ket
