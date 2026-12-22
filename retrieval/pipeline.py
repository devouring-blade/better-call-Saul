"""Một câu hỏi đi qua cả tầng truy xuất. Đọc file này trước.

  Bước 1  index/        đã chạy sẵn: kho luật -> chunk, vector, câu hỏi đời thường, bảng Điều đi kèm
  Bước 2  search/       tìm 50 Điều khớp câu hỏi (5 tín hiệu, gộp RRF)
  Bước 3  companion.py  giữ 35 Điều đầu, đề cử thêm 15 Điều tòa hay áp dụng kèm -> 50 ứng viên
  Bước 4  filter.py     LLM chọn trong 50 ứng viên những Điều cần viện dẫn (trung bình 7-8 Điều)

Agent trả lời gọi truy_xuat(). Khi đo (evaluate.py), ba bước 2-4 cũng là các hàm này, chỉ khác là câu trả lời của LLM
đọc từ phần đã cất.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cache

from retrieval import companion, filter
from retrieval.index.chunk import doc_dieu, ma
from retrieval.search.searcher import TimKiem


@dataclass
class KetQua:
    chon: list[str]          # mã các Điều cần viện dẫn, quan trọng nhất trước
    ung_vien: list[dict]     # 50 ứng viên: ma, nguon (truy_xuat / di_kem / ca_hai), ly_do (các cạnh kéo nó)
    da_loc: bool             # False: không lọc được, chon là 10 Điều đầu của bộ tìm


@cache
def bo_tim() -> TimKiem:
    """Bộ tìm, nạp chỉ mục một lần."""
    return TimKiem()


@cache
def dieu_hien_hanh() -> dict[str, dict]:
    """{mã Điều: Điều} đang có hiệu lực."""
    return {ma(d): d for d in doc_dieu()}


def truy_xuat(cau_hoi: str, khai_niem: list[str] | None = None) -> KetQua:
    tim_duoc = bo_tim().tim(cau_hoi, khai_niem)
    ung_vien = companion.de_cu(tim_duoc)
    cac_ma = [x["ma"] for x in ung_vien]
    try:
        chon = filter.loc(cau_hoi, cac_ma, dieu_hien_hanh())
    except Exception:                                   # không gọi được LLM: dùng thẳng kết quả tìm
        chon = []
    return KetQua(chon or cac_ma[:10], ung_vien, da_loc=bool(chon))
