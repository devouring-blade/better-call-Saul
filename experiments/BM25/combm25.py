"""Cấp 3: comBM25, kết hợp cấp 1 (âm tiết) và cấp 2 (cặp âm tiết) bằng tổng có trọng số.

Theo bài "Tối ưu hóa các chiến lược truy xuất cho các hệ thống RAG pháp lý tiếng Việt" (N. T. Giang và cộng sự):
    comBM25(q, d) = λ · BM25(q, d) + (1 − λ) · biBM25(q, d)
BM25 là điểm cấp 1, biBM25 là điểm cấp 2, cộng thẳng điểm gốc như trong bài. λ = 1 trở về cấp 1, λ = 0 trở về cấp 2.
Âm tiết đơn bắt được từ đơn và câu hỏi ngắn; cặp âm tiết bắt được từ ghép ("tài sản" khác "sản xuất").
λ được chọn bằng cách thử các giá trị 0; 0,1; ...; 1 trên cả hai bộ câu hỏi.
"""
from __future__ import annotations

import numpy as np

from experiments.BM25 import bm25_bigram
from experiments.BM25.bm25_unigram import BM25

LAMBDA = 0.4  # tốt nhất hoặc gần tốt nhất trên cả hai bộ khi quét λ (data/combm25_lambda.csv)


def xep_hang(diem: np.ndarray) -> list[int]:
    return [int(i) for i in np.argsort(-diem, kind="stable") if diem[i] > 0]


class ComBM25:
    def __init__(self, van_ban: list[str], lam: float = LAMBDA):
        self.don = BM25(van_ban)
        self.cap = bm25_bigram.tao(van_ban)
        self.lam = lam

    def hai_diem(self, cau_hoi: str) -> tuple[np.ndarray, np.ndarray]:
        return self.don.diem(cau_hoi), self.cap.diem(cau_hoi)

    def tim(self, cau_hoi: str, lam: float | None = None) -> list[int]:
        lam = self.lam if lam is None else lam
        d1, d2 = self.hai_diem(cau_hoi)
        return xep_hang(lam * d1 + (1 - lam) * d2)


if __name__ == "__main__":
    # quét λ = 0; 0,1; ...; 1 (ghi data/combm25_lambda.csv), rồi chấm chi tiết với LAMBDA
    import csv
    from pathlib import Path

    from experiments.evaluate import BO_CAU_HOI, COT, cham, chay, doc_chunks, doc_cau_hoi, gop_ve_dieu, ma_dieu

    THU_MUC = Path(__file__).parent
    chunks = doc_chunks()
    he = ComBM25([c["text_bm25"] for c in chunks])
    co_trong_kho = {ma_dieu(c) for c in chunks}
    cac_lam = [i / 10 for i in range(11)]

    dong = []
    for bo in BO_CAU_HOI:
        cau = doc_cau_hoi(bo, co_trong_kho)
        tong = {lam: dict.fromkeys(COT, 0.0) for lam in cac_lam}
        for q in cau:
            d1, d2 = he.hai_diem(q["cau_hoi"])   # tính một lần, dùng cho mọi λ
            for lam in cac_lam:
                kq = cham(gop_ve_dieu(xep_hang(lam * d1 + (1 - lam) * d2), chunks), q["nhan"])
                for c in COT:
                    tong[lam][c] += kq[c]
        for lam in cac_lam:
            dong.append({"bo": bo, "lambda": lam} | {c: round(tong[lam][c] / len(cau), 4) for c in COT})

    (THU_MUC / "data").mkdir(exist_ok=True)
    with (THU_MUC / "data" / "combm25_lambda.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(dong[0]))
        w.writeheader()
        w.writerows(dong)
    print(f"{'bo':10}{'lambda':>8}" + "".join(f"{c:>13}" for c in COT))
    for d in dong:
        print(f"{d['bo']:10}{d['lambda']:>8}" + "".join(f"{d[c]:>13.4f}" for c in COT))
    print()

    chay(f"cap 3: comBM25, lambda = {LAMBDA}", he.tim, THU_MUC, "combm25")
