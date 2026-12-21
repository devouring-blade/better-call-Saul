"""Cấp 1: BM25 (Okapi) trên âm tiết.

Văn bản mỗi chunk là trường text_bm25 (vị trí "điều N khoản M ..." + tên Điều + câu dẫn + nội dung, chữ thường).
Tách từ: mỗi âm tiết là một từ. Câu hỏi cũng chuẩn hóa NFC, chữ thường rồi tách như vậy.
k1 = 1.2, b = 0.75 (giá trị mặc định thường dùng).
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

from pathlib import Path
from experiments.evaluate import chay, doc_chunks

import numpy as np

AM_TIET = re.compile(r"\w+", re.U)


def chuan_hoa(van_ban: str) -> str:
    return unicodedata.normalize("NFC", van_ban).lower()


def tach_am_tiet(van_ban: str) -> list[str]:
    return AM_TIET.findall(chuan_hoa(van_ban))


class BM25:
    def __init__(self, van_ban: list[str], tach=tach_am_tiet, k1: float = 1.2, b: float = 0.75):
        self.tach = tach
        dem = [Counter(tach(v)) for v in van_ban]
        self.so_vb = len(dem)
        dai = np.array([sum(c.values()) for c in dem], dtype=float)
        chuan = k1 * (1 - b + b * dai / dai.mean())
        chi_muc: dict[str, list[tuple[int, int]]] = {}
        for i, c in enumerate(dem):
            for t, f in c.items():
                chi_muc.setdefault(t, []).append((i, f))
        # mỗi từ -> (các văn bản chứa nó, điểm BM25 của từ đó trong từng văn bản)
        self.chi_muc = {}
        for t, ds in chi_muc.items():
            idx = np.array([i for i, _ in ds])
            tf = np.array([f for _, f in ds], dtype=float)
            idf = math.log(1 + (self.so_vb - len(ds) + 0.5) / (len(ds) + 0.5))
            self.chi_muc[t] = (idx, idf * tf * (k1 + 1) / (tf + chuan[idx]))

    def diem(self, cau_hoi: str) -> np.ndarray:
        d = np.zeros(self.so_vb)
        for t, so_lan in Counter(self.tach(cau_hoi)).items():
            if t in self.chi_muc:
                idx, w = self.chi_muc[t]
                d[idx] += so_lan * w
        return d

    def tim(self, cau_hoi: str) -> list[int]:
        d = self.diem(cau_hoi)
        return [int(i) for i in np.argsort(-d, kind="stable") if d[i] > 0]


if __name__ == "__main__":
    he = BM25([c["text_bm25"] for c in doc_chunks()])
    chay("cap 1: bm25 am tiet", he.tim, Path(__file__).parent, "bm25_unigram")
