"""Cấp 2: BM25 trên cặp âm tiết liền nhau (bigram).

Tiếng Việt viết từ ghép thành nhiều âm tiết ("tài sản", "khởi kiện"), nên cặp âm tiết gần với từ hơn âm tiết đơn và
phân biệt được "tài sản" với "sản xuất". Cặp chỉ ghép trong cùng một đoạn: văn bản được cắt ở dấu câu trước, để không
ghép âm tiết cuối câu này với âm tiết đầu câu sau. Chỉ dùng cặp, không dùng âm tiết đơn (âm tiết đơn là cấp 1).
Đoạn chỉ có một âm tiết thì không sinh từ nào.
"""
from __future__ import annotations

import re

from experiments.BM25.bm25_unigram import AM_TIET, BM25, chuan_hoa

DOAN = re.compile(r"[^\w\s]+", re.U)  # dấu câu cắt đoạn


def tach_cap(van_ban: str) -> list[str]:
    cap = []
    for doan in DOAN.split(chuan_hoa(van_ban)):
        a = AM_TIET.findall(doan)
        cap += [f"{x}_{y}" for x, y in zip(a, a[1:])]
    return cap


def tao(van_ban: list[str]) -> BM25:
    return BM25(van_ban, tach=tach_cap)


if __name__ == "__main__":
    from pathlib import Path
    from experiments.evaluate import chay, doc_chunks
    he = tao([c["text_bm25"] for c in doc_chunks()])
    chay("cap 2: bm25 cap am tiet", he.tim, Path(__file__).parent, "bm25_bigram")
