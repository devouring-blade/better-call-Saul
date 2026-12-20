"""Tìm theo chữ: comBM25 = λ · BM25 trên âm tiết + (1 − λ) · BM25 trên cặp âm tiết liền nhau.

Theo bài "Tối ưu hóa các chiến lược truy xuất cho các hệ thống RAG pháp lý tiếng Việt" (N. T. Giang và cộng sự).
Âm tiết đơn bắt được từ đơn và câu hỏi ngắn; cặp âm tiết gần với từ ghép hơn ("tài sản" khác "sản xuất").
Cặp chỉ ghép trong cùng một đoạn giữa hai dấu câu. k1 = 1,2; b = 0,75; λ = 0,4 (chọn khi quét λ trong thí nghiệm).
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

import numpy as np

LAMBDA = 0.4
AM_TIET = re.compile(r"\w+", re.U)
DAU_CAU = re.compile(r"[^\w\s]+", re.U)


def chuan_hoa(van_ban: str) -> str:
    return unicodedata.normalize("NFC", van_ban).lower()


def tach_am_tiet(van_ban: str) -> list[str]:
    return AM_TIET.findall(chuan_hoa(van_ban))


def tach_cap(van_ban: str) -> list[str]:
    cap = []
    for doan in DAU_CAU.split(chuan_hoa(van_ban)):
        a = AM_TIET.findall(doan)
        cap += [f"{x}_{y}" for x, y in zip(a, a[1:])]
    return cap


class BM25:
    def __init__(self, van_ban: list[str], tach=tach_am_tiet, k1: float = 1.2, b: float = 0.75):
        self.tach = tach
        dem = [Counter(tach(v)) for v in van_ban]
        self.so_vb = len(dem)
        dai = np.array([sum(c.values()) for c in dem], dtype=float)
        chuan = k1 * (1 - b + b * dai / dai.mean())
        tho: dict[str, list[tuple[int, int]]] = {}
        for i, c in enumerate(dem):
            for t, f in c.items():
                tho.setdefault(t, []).append((i, f))
        self.chi_muc = {}   # từ -> (các văn bản chứa nó, điểm BM25 của từ đó trong từng văn bản)
        for t, ds in tho.items():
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


class ComBM25:
    def __init__(self, van_ban: list[str]):
        self.don, self.cap = BM25(van_ban), BM25(van_ban, tach=tach_cap)

    def diem(self, cau_hoi: str) -> np.ndarray:
        return LAMBDA * self.don.diem(cau_hoi) + (1 - LAMBDA) * self.cap.diem(cau_hoi)
