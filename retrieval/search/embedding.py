"""Khớp nghĩa: mã hóa văn bản thành vector đã chuẩn hóa độ dài, điểm là cosine. Model chạy trên máy (CPU).

Cùng một model mã hóa hai phía:
  lúc lập chỉ mục  mọi chunk và mọi câu doc2query; vector cất ở data/emb_<tên>.npz
  lúc tìm          câu hỏi và từng khái niệm pháp lý (luu=False: không ghi xuống đĩa)

Vector cất theo mã băm của văn bản: thêm, bớt hay đổi thứ tự văn bản chỉ phải mã hóa văn bản chưa gặp.
"""
from __future__ import annotations

import hashlib
import os
import threading
from pathlib import Path
from typing import Callable

import numpy as np

from retrieval.index.chunk import DATA

MODELS = Path(os.environ.get("MODELS_DIR", "E:/models"))


class MoHinh:
    def __init__(self, ten: str, thu_muc: str, so_token: int, tach_tu: Callable[[str], str] | None = None):
        """so_token: độ dài tối đa model đọc. tach_tu: hàm tách từ tiếng Việt, cho model cần văn bản đã tách từ."""
        self.file = DATA / f"emb_{ten}.npz"
        self.thu_muc, self.so_token, self.tach_tu = thu_muc, so_token, tach_tu
        self._model = None                                      # nạp khi có văn bản mới cần mã hóa
        self._da_co: dict[str, np.ndarray] | None = None        # {mã băm văn bản: vector}
        self._khoa = threading.Lock()                           # agent hay gọi hai lệnh tìm song song

    def chay(self, van_ban: list[str]) -> np.ndarray:
        """Chạy model trên mọi văn bản, không đọc cũng không ghi phần đã cất."""
        from sentence_transformers import SentenceTransformer
        if self._model is None:
            self._model = SentenceTransformer(str(MODELS / self.thu_muc), device="cpu")
            self._model.max_seq_length = self.so_token
        if self.tach_tu:
            van_ban = [self.tach_tu(v) for v in van_ban]
        return self._model.encode(van_ban, batch_size=8, normalize_embeddings=True, convert_to_numpy=True,
                                  show_progress_bar=len(van_ban) > 100).astype(np.float32)

    def ma_hoa(self, van_ban: list[str], luu: bool = True) -> np.ndarray:
        """Ma trận vector, mỗi văn bản một dòng. Chỉ chạy model cho văn bản chưa có vector."""
        khoa = [hashlib.sha1(v.encode()).hexdigest()[:16] for v in van_ban]
        with self._khoa:                                        # đọc file và nạp model một lần, lệnh sau chờ lệnh trước
            if self._da_co is None:
                self._da_co = {}
                if self.file.exists():
                    da_cat = np.load(self.file)
                    self._da_co = dict(zip(da_cat["khoa"].tolist(), da_cat["vec"]))
            moi = {k: v for k, v in zip(khoa, van_ban) if k not in self._da_co}
            if moi:
                self._da_co.update(zip(moi, self.chay(list(moi.values()))))
                if luu:
                    np.savez(self.file, khoa=np.array(list(self._da_co)), vec=np.stack(list(self._da_co.values())))
            return np.stack([self._da_co[k] for k in khoa])


VN_LAW = MoHinh("vn_law", "truro7__vn-law-embedding", 512)      # halong_embedding tinh chỉnh trên hỏi đáp luật, 768 chiều
