"""Cấp 4: tìm bằng embedding (vector ngữ nghĩa).

Mỗi chunk (trường text: tên Điều + câu dẫn + nội dung) và mỗi câu hỏi được mã hóa thành một vector đã chuẩn hóa độ dài;
điểm của chunk là cosine với câu hỏi. Vector của kho và của câu hỏi được cất trong data/, chạy lại không mã hóa lại.

Model:
  vn_embedding  AITeamVN/Vietnamese_Embedding   bge-m3 tinh chỉnh tiếng Việt, 568M tham số, 1024 chiều  (E:/models)
  vn_law        truro7/vn-law-embedding         halong_embedding tinh chỉnh trên hỏi đáp luật, 278M, 768 chiều
  dek21         huyydangg/DEk21_hcmute_embedding PhoBERT, 135M, 768 chiều, tối đa 256 token; cần tách từ (pyvi)
Chỉ dùng model chạy trên máy. Model embedding qua API (OpenAI text-embedding-3-small) đã thử và bỏ: kém nhất ở cả cấp 4
và cấp 5 so với các model chuyên tiếng Việt / luật.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parent / "data"
MODELS = Path(os.environ.get("MODELS_DIR", "E:/models"))
# tên: (thư mục model trong MODELS, số token tối đa, tách từ)
MO_HINH = {
    "vn_embedding": ("AITeamVN__Vietnamese_Embedding", 1024, False),
    "vn_law": ("truro7__vn-law-embedding", 512, False),
    "dek21": ("huyydangg__DEk21_hcmute_embedding", 256, True),
}
def _local(ten: str, van_ban: list[str]) -> np.ndarray:
    """Nạp model, mã hóa, rồi bỏ model ngay (máy 8 GB RAM, không giữ model lớn trong bộ nhớ)."""
    from sentence_transformers import SentenceTransformer
    thu_muc, toi_da, tach = MO_HINH[ten]
    m = SentenceTransformer(str(MODELS / thu_muc), device="cpu")
    m.max_seq_length = toi_da
    if tach:
        from pyvi import ViTokenizer
        van_ban = [ViTokenizer.tokenize(v) for v in van_ban]
    return m.encode(van_ban, batch_size=8, normalize_embeddings=True, show_progress_bar=len(van_ban) > 100,
                    convert_to_numpy=True).astype(np.float32)


def _khoa(v: str) -> str:
    return hashlib.sha1(v.encode()).hexdigest()[:16]


def ma_hoa(ten: str, van_ban: list[str], nhom: str) -> np.ndarray:
    """Vector (đã chuẩn hóa) cho danh sách văn bản. Mỗi văn bản cất riêng theo mã băm của nó trong
    data/<ten>_tung_cau.npz, nên thêm, bớt hay đổi thứ tự văn bản chỉ phải mã hóa văn bản chưa gặp.
    Tệp cũ data/<ten>_<nhom>_<băm cả danh sách>.npy (cách cất trước đây) vẫn được dùng nếu khớp."""
    cu = DATA / f"{ten}_{nhom}_{hashlib.sha1(chr(0).join(van_ban).encode()).hexdigest()[:12]}.npy"
    if cu.exists():
        return np.load(cu)
    f = DATA / f"{ten}_tung_cau.npz"
    da = dict(zip(*(lambda z: (z["khoa"].tolist(), z["vec"]))(np.load(f)))) if f.exists() else {}
    khoa = [_khoa(v) for v in van_ban]
    moi = {k: v for k, v in zip(khoa, van_ban) if k not in da}
    if moi:
        print(f"  [{ten}] mã hóa {len(moi)}/{len(van_ban)} {nhom}")
        vec = _local(ten, list(moi.values()))
        vec /= np.linalg.norm(vec, axis=1, keepdims=True)
        da.update(zip(moi, vec))
        DATA.mkdir(exist_ok=True)
        tam = f.with_name(f"{f.stem}_{os.getpid()}.tmp.npz")  # ghi tệp tạm rồi thay, hai tiến trình cùng ghi không hỏng tệp
        np.savez(tam, khoa=np.array(list(da)), vec=np.stack(list(da.values())))
        os.replace(tam, f)
    return np.stack([da[k] for k in khoa]).astype(np.float32)


def co_san(ten: str) -> bool:
    return (MODELS / MO_HINH[ten][0] / "config.json").exists()
