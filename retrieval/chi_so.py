"""Chỉ số chấm truy xuất (nhãn nhị phân: một Điều hoặc đúng hoặc không) và kiểm định so hai hệ thống.

  hit@k     trong k kết quả đầu có ít nhất 1 Điều đúng (1/0)
  recall@k  tỉ lệ Điều đúng tìm được trong k kết quả đầu
  mrr@k     1 / hạng của Điều đúng đầu tiên (0 nếu không có trong k)
  ndcg@k    như recall nhưng Điều đúng xếp càng cao càng nhiều điểm (1 = mọi Điều đúng đứng đầu)
"""
from __future__ import annotations

import math

import numpy as np

TEN_CHI_SO = ("hit", "recall", "mrr", "ndcg")


def bo_trung(ds: list) -> list:
    """Giữ lần xuất hiện đầu (khi không lọc thời gian, một Điều có thể có nhiều phiên bản trong danh sách)."""
    da, kq = set(), []
    for x in ds:
        if x not in da:
            da.add(x)
            kq.append(x)
    return kq


def cham(ds: list, dung: set, k: int) -> dict[str, float]:
    if not dung:
        raise ValueError("câu hỏi không có nhãn")
    dau = ds[:k]
    trung = [i for i, x in enumerate(dau) if x in dung]
    dcg = sum(1 / math.log2(i + 2) for i in trung)
    idcg = sum(1 / math.log2(i + 2) for i in range(min(len(dung), k)))
    return {"hit": float(bool(trung)), "recall": len(trung) / len(dung),
            "mrr": 1 / (trung[0] + 1) if trung else 0.0, "ndcg": dcg / idcg}


def ghep_cap(a: list[float], b: list[float], lan: int = 10000, seed: int = 0) -> dict[str, float]:
    """So hệ thống A với B trên cùng bộ câu hỏi.
    p: kiểm định hoán vị dấu (đảo ngẫu nhiên A/B từng câu) — p < 0,05 thì chênh lệch khó là do ngẫu nhiên.
    khoảng tin cậy 95% của chênh lệch trung bình: bootstrap lấy lại câu hỏi."""
    d = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    rng = np.random.default_rng(seed)
    tb = d.mean()
    dau = rng.choice([-1.0, 1.0], size=(lan, len(d)))
    p = float((np.abs((dau * d).mean(axis=1)) >= abs(tb) - 1e-12).mean())
    boot = d[rng.integers(0, len(d), size=(lan, len(d)))].mean(axis=1)
    return {"chenh": float(tb), "p": p, "duoi": float(np.percentile(boot, 2.5)), "tren": float(np.percentile(boot, 97.5))}
