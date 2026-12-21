"""Tìm theo nghĩa: mã hóa văn bản thành vector đã chuẩn hóa độ dài, điểm là cosine. Model chạy trên máy (CPU).

  vn_law  truro7/vn-law-embedding           halong_embedding tinh chỉnh trên hỏi đáp luật, 768 chiều
  dek21   huyydangg/DEk21_hcmute_embedding  PhoBERT, 768 chiều, tối đa 256 token, cần tách từ (pyvi)

Vector của từng văn bản cất theo mã băm trong data/emb_<model>.npz: thêm, bớt hay đổi thứ tự văn bản chỉ phải mã hóa
văn bản chưa gặp.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parent / "data"
MODELS = Path(os.environ.get("MODELS_DIR", "E:/models"))
MO_HINH = {"vn_law": ("truro7__vn-law-embedding", 512, False),          # tên: (thư mục, số token tối đa, tách từ)
           "dek21": ("huyydangg__DEk21_hcmute_embedding", 256, True)}
_model, _da = {}, {}   # model đã nạp; vector đã có {model: {mã băm: vector}}


def _chay(ten: str, van_ban: list[str]) -> np.ndarray:
    from sentence_transformers import SentenceTransformer
    thu_muc, toi_da, tach = MO_HINH[ten]
    if ten not in _model:
        _model[ten] = SentenceTransformer(str(MODELS / thu_muc), device="cpu")
        _model[ten].max_seq_length = toi_da
    if tach:
        from pyvi import ViTokenizer
        van_ban = [ViTokenizer.tokenize(v) for v in van_ban]
    return _model[ten].encode(van_ban, batch_size=8, normalize_embeddings=True, convert_to_numpy=True,
                              show_progress_bar=len(van_ban) > 100).astype(np.float32)


def ma_hoa(ten: str, van_ban: list[str], luu: bool = True) -> np.ndarray:
    """Ma trận vector cho danh sách văn bản. luu=False (câu hỏi lúc chạy): không ghi vector mới xuống đĩa."""
    f = DATA / f"emb_{ten}.npz"
    if ten not in _da:                           # lần đầu: nạp các vector đã cất
        _da[ten] = {}
        if f.exists():
            da_cat = np.load(f)
            _da[ten] = dict(zip(da_cat["khoa"].tolist(), da_cat["vec"]))
    da = _da[ten]
    khoa = [hashlib.sha1(v.encode()).hexdigest()[:16] for v in van_ban]
    moi = {k: v for k, v in zip(khoa, van_ban) if k not in da}
    if moi:
        da.update(zip(moi, _chay(ten, list(moi.values()))))
        if luu:
            np.savez(f, khoa=np.array(list(da)), vec=np.stack(list(da.values())))
    return np.stack([da[k] for k in khoa])
