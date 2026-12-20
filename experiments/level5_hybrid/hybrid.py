"""Cấp 5: kết hợp cấp 3 (comBM25, khớp chữ) và cấp 4 (embedding, khớp nghĩa).

Hai loại điểm khác thang (comBM25 từ 0 tới vài chục, cosine từ -1 tới 1), nên mỗi loại được đưa về [0, 1] theo từng câu
hỏi (min-max trên mọi chunk) rồi cộng có trọng số:
    điểm = α · comBM25' + (1 − α) · cosine'
α = 1 là cấp 3, α = 0 là cấp 4. α chọn trên phần dev của bộ câu hỏi thật.
"""
from __future__ import annotations

import numpy as np

ALPHA = 0.5


def ve_0_1(x: np.ndarray) -> np.ndarray:
    """Min-max theo hàng (mỗi hàng một câu hỏi)."""
    lo, hi = x.min(axis=-1, keepdims=True), x.max(axis=-1, keepdims=True)
    return (x - lo) / np.where(hi > lo, hi - lo, 1)


def ket_hop(bm25: np.ndarray, cosine: np.ndarray, alpha: float = ALPHA) -> np.ndarray:
    return alpha * ve_0_1(bm25) + (1 - alpha) * ve_0_1(cosine)
