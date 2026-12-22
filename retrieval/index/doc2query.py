"""doc2query - với mỗi Điều, LLM viết sẵn 5 câu hỏi đời thường mà câu trả lời cần tới Điều đó.

Người hỏi kể chuyện bằng lời đời thường, luật viết bằng thuật ngữ. Lúc tìm, câu hỏi của người dùng được so với các câu
viết sẵn này (tín hiệu dq_emb trong search/searcher.py). Làm một lần cho cả kho, cất ở data/doc2query.json.
"""
from __future__ import annotations

from pydantic import BaseModel

from retrieval import llm
from retrieval.index.chunk import TEN_BO, ma

LOI_NHAC = """Bạn giúp xây hệ thống tra cứu pháp luật Việt Nam. Người dùng đưa một Điều luật.
Hãy viết 5 câu hỏi khác nhau mà người dân bình thường (không học luật) có thể hỏi luật sư, và câu trả lời cần viện dẫn
Điều luật này. Viết bằng lời đời thường, kể tình huống cụ thể (ai, làm gì, chuyện gì xảy ra), giống câu hỏi gửi lên
diễn đàn tư vấn pháp luật. Mỗi câu chạm một khía cạnh khác của Điều luật.
Quy tắc: không nhắc số Điều, không nhắc tên bộ luật, không chép nguyên câu của Điều luật.
Trả về đúng một JSON: {"cau_hoi": ["...", "..."]}"""


class TraLoi(BaseModel):
    cau_hoi: list[str]


def doc2query(dieu: list[dict], goi: bool = False) -> dict[str, list[str]]:
    """Các Điều -> {mã Điều: [câu hỏi đời thường]}; LLM chỉ đọc 700 âm tiết đầu của Điều, không đọc câu hỏi benchmark."""
    de = {}
    for d in dieu:
        dau_dieu = " ".join(f"{d['tieu_de'] or ''}\n{d['noi_dung'] or ''}".split()[:700])
        de[ma(d)] = f"{TEN_BO[d['bo_luat']]}, Điều {d['so_dieu']}. {dau_dieu}"
    tra_loi = llm.chay("doc2query", LOI_NHAC, TraLoi, de, goi)
    return {m: llm.sach(x.cau_hoi) for m, x in tra_loi.items()}
