"""BM25 (Okapi) viết tay trên numpy, tất định. Kho nhỏ (~2.400 phiên bản Điều) nên không cần thư viện ngoài.

Tách từ tiếng Việt: theo âm tiết (ngram=1) hoặc thêm cặp âm tiết liền nhau (ngram=2, gần với từ ghép).
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

import numpy as np

from retrieval.kho import Kho

RE_TU = re.compile(r"\w+", re.U)


def tach_tu(van_ban: str, ngram: int = 1) -> list[str]:
    am_tiet = RE_TU.findall(unicodedata.normalize("NFC", van_ban).lower())
    tu = list(am_tiet)
    for n in range(2, ngram + 1):
        tu += ["_".join(am_tiet[i:i + n]) for i in range(len(am_tiet) - n + 1)]
    return tu


class BM25:
    def __init__(self, ten: str, ngram: int = 1, k1: float = 1.2, b: float = 0.75):
        self.ten, self.ngram, self.k1, self.b = ten, ngram, k1, b

    def chuan_bi(self, kho: Kho) -> None:
        self.so_vb = len(kho)
        dem = [Counter(tach_tu(p.van_ban, self.ngram)) for p in kho.ds]
        dai = np.array([sum(c.values()) for c in dem], dtype=float)
        chuan = self.k1 * (1 - self.b + self.b * dai / dai.mean())
        chi_muc: dict[str, list[tuple[int, int]]] = {}
        for i, c in enumerate(dem):
            for t, f in c.items():
                chi_muc.setdefault(t, []).append((i, f))
        self.chi_muc = {}
        for t, ds in chi_muc.items():
            idx = np.array([i for i, _ in ds])
            tf = np.array([f for _, f in ds], dtype=float)
            idf = math.log(1 + (self.so_vb - len(ds) + 0.5) / (len(ds) + 0.5))
            self.chi_muc[t] = (idx, idf * tf * (self.k1 + 1) / (tf + chuan[idx]))

    def cham_diem(self, cau_hoi: str) -> np.ndarray:
        diem = np.zeros(self.so_vb)
        for t, so_lan in Counter(tach_tu(cau_hoi, self.ngram)).items():
            if t in self.chi_muc:
                idx, w = self.chi_muc[t]
                diem[idx] += so_lan * w
        return diem
