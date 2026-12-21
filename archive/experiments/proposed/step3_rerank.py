"""Bước 3: LLM xếp lại K Điều đứng đầu sau bước 2.

LLM nhận câu hỏi và K Điều đánh số [1]..[K]. Mỗi Điều được trình bày bằng tên bộ luật và đoạn khớp câu hỏi nhất của nó:
chunk có điểm comBM25 cao nhất (tên Điều + câu dẫn + nội dung khoản / điểm). Điều được đồ thị kéo vào mà không khớp
chunk nào thì dùng phần đầu của Điều. Số Điều không hiện ra, để LLM chọn theo nội dung chứ không theo trí nhớ về số Điều.

LLM trả các số của những Điều cần để trả lời, Điều quan trọng nhất trước. Danh sách cuối: các Điều LLM chọn theo thứ tự
LLM, rồi các Điều còn lại trong K theo thứ tự cũ, rồi phần sau K giữ nguyên. Bước này chỉ đổi thứ tự, không làm mất Điều.
"""
from __future__ import annotations

TEN_BO = {"BLHS": "Bộ luật Hình sự", "BLTTHS": "Bộ luật Tố tụng hình sự", "BLDS": "Bộ luật Dân sự",
          "BLTTDS": "Bộ luật Tố tụng dân sự"}
SO_TU = 150  # số âm tiết tối đa đưa cho mỗi Điều

HE_THONG = """Bạn là luật sư Việt Nam. Người dùng đưa một câu hỏi pháp luật và một danh sách Điều luật được đánh số.
Hãy chọn những Điều mà câu trả lời đúng cho câu hỏi cần viện dẫn, xếp Điều quan trọng nhất trước. Chỉ chọn trong danh
sách; bỏ những Điều không cần. Trả về đúng một JSON: {"lien_quan": [số, số, ...]}"""


def de_bai(cau_hoi: str, ung_vien: list[str], doan: dict[str, str]) -> str:
    """doan: {Điều: văn bản đại diện}; mã Điều dạng "BLHS - 173"."""
    dong = []
    for i, m in enumerate(ung_vien, 1):
        bo = m.split(" - ")[0]
        dong.append(f"[{i}] {TEN_BO.get(bo, bo)} - {' '.join(doan[m].split()[:SO_TU])}")
    return f"Câu hỏi: {cau_hoi}\n\nCác Điều luật:\n" + "\n".join(dong)


def xep_lai(danh_sach: list[str], k: int, kq: dict | None) -> list[str]:
    ung_vien, sau = danh_sach[:k], danh_sach[k:]
    chon = []
    for x in (kq or {}).get("lien_quan") or []:
        if isinstance(x, int) and 1 <= x <= len(ung_vien) and ung_vien[x - 1] not in chon:
            chon.append(ung_vien[x - 1])
    return chon + [m for m in ung_vien if m not in chon] + sau
