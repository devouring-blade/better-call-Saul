"""Bước 4 - lọc: LLM đọc câu hỏi cùng danh sách ứng viên (companion.de_cu) và chọn những Điều câu trả lời cần viện dẫn.

Bộ tìm biết Điều nào giống câu hỏi, bảng tra biết Điều nào hay đi cùng nhau; Điều nào thật sự hợp câu hỏi là việc của
bước này. Khi trả lời, agent chỉ nhận các Điều được chọn. Khi đo, các Điều được chọn xếp lên đầu danh sách.
"""
from __future__ import annotations

from pydantic import BaseModel

from retrieval import llm

LOI_NHAC = """Bạn là luật sư Việt Nam. Người dùng đưa một câu hỏi pháp luật và một danh sách Điều luật ứng viên (mã, tên Điều, đoạn đầu).
Danh sách gồm các Điều bộ tìm thấy khớp câu hỏi và các Điều mà tòa án thường áp dụng kèm với chúng.
Hãy chọn những Điều mà câu trả lời cho câu hỏi này cần viện dẫn. Chọn cả Điều quy định trực tiếp vấn đề được hỏi lẫn Điều
phần chung thực sự cần cho tình huống (ví dụ tình tiết giảm nhẹ, tăng nặng, hình phạt, tuổi chịu trách nhiệm, thời hiệu,
điều kiện có hiệu lực của giao dịch) nếu tình tiết trong câu hỏi cho thấy cần. Không chọn Điều chỉ cùng chủ đề mà không cần dùng.
Xếp Điều quan trọng nhất trước. Chỉ dùng mã có trong danh sách.
Trả về đúng một JSON: {"chon": ["BLHS - 173", "..."]}"""


class TraLoi(BaseModel):
    chon: list[str]


def de_bai(cau_hoi: str, ung_vien: list[str], dieu: dict[str, dict], ly_do: dict[str, list[dict]] | None = None) -> str:
    """Nội dung gửi LLM: câu hỏi và mỗi ứng viên một dòng (mã | tên Điều | 45 âm tiết đầu).
    ly_do: {mã Điều đi kèm: các cạnh kéo nó (companion.de_cu)}; có thì dòng của Điều đó ghi thêm vì sao nó được đề cử."""
    dong = []
    for m in ung_vien:
        dau_dieu = " ".join((dieu[m]["noi_dung"] or "").split()[:45])
        them = ""
        if ly_do and ly_do.get(m):
            them = " | đề cử vì " + "; ".join(f"tòa áp dụng {c['tu']} thì {c['confidence']:.0%} có áp dụng kèm Điều này"
                                              for c in ly_do[m])
        dong.append(f"{m} | {dieu[m]['tieu_de']} | {dau_dieu}{them}")
    return f"Câu hỏi: {cau_hoi}\n\nỨng viên:\n" + "\n".join(dong)


def duoc_chon(ung_vien: list[str], tra_loi: TraLoi | None) -> list[str]:
    """Các Điều LLM chọn, theo thứ tự LLM xếp; mã ngoài danh sách ứng viên và mã lặp lại bị bỏ."""
    chon = []
    for m in llm.sach(tra_loi.chon) if tra_loi else []:
        if m in ung_vien and m not in chon:
            chon.append(m)
    return chon


def loc(cau_hoi: str, ung_vien: list[str], dieu: dict[str, dict]) -> list[str]:
    """Lọc cho một câu hỏi của người dùng (gọi LLM, không cất)."""
    return duoc_chon(ung_vien, llm.hoi(LOI_NHAC, TraLoi, de_bai(cau_hoi, ung_vien, dieu)))


def loc_ca_bo(ten: str, de: dict[str, str], goi: bool = False) -> dict[str, TraLoi]:
    """Lọc cho cả bộ câu hỏi khi đo: {id: đề bài} -> {id: câu trả lời}, cất ở data/<ten>.json."""
    return llm.chay(ten, LOI_NHAC, TraLoi, de, goi)
