"""Tìm bằng embedding: biến câu hỏi và văn bản thành vector, xếp theo độ giống (cosine).

- Nhà cung cấp (API): openai, gemini, cohere. Khóa lấy từ biến môi trường, không ghi vào code.
- Model local (tinh chỉnh luật Việt): làm sau, chỉ cần thêm một lớp có hàm `ma_hoa(ds_van_ban, loai)`.

Vector được lưu đệm theo (model, sha256 văn bản) vào retrieval/eval/cache/, nên chạy lại thí nghiệm không gọi API lần nữa.
`chia="khoan"`: mỗi khoản một vector, điểm của Điều = điểm khoản giống nhất (Điều dài vượt giới hạn model).
"""
from __future__ import annotations

import hashlib
import json
import os
import urllib.request
from pathlib import Path

import numpy as np

from retrieval.kho import Kho

THU_MUC_DEM = Path(__file__).resolve().parent.parent / "retrieval" / "eval" / "cache"


class Loi(RuntimeError):
    pass


def _post(url: str, body: dict, headers: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


TEP_ENV = Path(__file__).resolve().parent.parent / ".env"


def _khoa(bien: str) -> str:
    """Lấy khóa từ biến môi trường, không có thì đọc dòng BIEN=... trong tệp .env ở gốc project (đã gitignore)."""
    k = os.environ.get(bien)
    if not k and TEP_ENV.exists():
        for dong in TEP_ENV.read_text(encoding="utf-8-sig").splitlines():
            ten, _, gia_tri = dong.partition("=")
            if ten.strip() == bien:
                k = gia_tri.strip().strip('"').strip("'")
    if not k:
        raise Loi(f"chưa có khóa {bien} (biến môi trường hoặc tệp .env)")
    return k


class OpenAI:
    """POST /v1/embeddings. model ví dụ: text-embedding-3-large."""
    lo = 64

    def __init__(self, model: str):
        self.model = model

    def ma_hoa(self, ds: list[str], loai: str) -> list[list[float]]:
        kq = _post("https://api.openai.com/v1/embeddings", {"model": self.model, "input": ds},
                   {"Authorization": f"Bearer {_khoa('OPENAI_API_KEY')}"})
        return [d["embedding"] for d in sorted(kq["data"], key=lambda d: d["index"])]


class Gemini:
    """batchEmbedContents. model ví dụ: gemini-embedding-001."""
    lo = 64

    def __init__(self, model: str):
        self.model = model

    def ma_hoa(self, ds: list[str], loai: str) -> list[list[float]]:
        task = "RETRIEVAL_QUERY" if loai == "cau_hoi" else "RETRIEVAL_DOCUMENT"
        kq = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:batchEmbedContents",
                   {"requests": [{"model": f"models/{self.model}", "content": {"parts": [{"text": t}]}, "taskType": task}
                                 for t in ds]},
                   {"x-goog-api-key": _khoa("GEMINI_API_KEY")})
        return [e["values"] for e in kq["embeddings"]]


class Cohere:
    """POST /v2/embed. model ví dụ: embed-multilingual-v3.0."""
    lo = 64

    def __init__(self, model: str):
        self.model = model

    def ma_hoa(self, ds: list[str], loai: str) -> list[list[float]]:
        kq = _post("https://api.cohere.com/v2/embed",
                   {"model": self.model, "texts": ds, "embedding_types": ["float"],
                    "input_type": "search_query" if loai == "cau_hoi" else "search_document"},
                   {"Authorization": f"Bearer {_khoa('COHERE_API_KEY')}"})
        return kq["embeddings"]["float"]


NHA_CUNG_CAP = {"openai": OpenAI, "gemini": Gemini, "cohere": Cohere}


class BoDem:
    """Lưu đệm vector trên đĩa: một tệp .npz cho mỗi model, khóa = sha256(loại + văn bản)."""

    def __init__(self, ten: str, thu_muc: Path = THU_MUC_DEM):
        self.tep = thu_muc / f"{ten.replace('/', '_')}.npz"
        self.dl: dict[str, np.ndarray] = {}
        if self.tep.exists():
            with np.load(self.tep) as f:
                self.dl = {k: f[k] for k in f.files}
        self.doi = False

    @staticmethod
    def khoa(van_ban: str, loai: str) -> str:
        return hashlib.sha256(f"{loai}\n{van_ban}".encode()).hexdigest()

    def lay(self, ma_hoa, ds: list[str], loai: str, lo: int) -> np.ndarray:
        khoa = [self.khoa(t, loai) for t in ds]
        thieu = sorted({k: t for k, t in zip(khoa, ds) if k not in self.dl}.items())
        for i in range(0, len(thieu), lo):
            phan = thieu[i:i + lo]
            for (k, _), v in zip(phan, ma_hoa([t for _, t in phan], loai)):
                self.dl[k] = np.asarray(v, dtype=np.float32)
            self.doi = True
            self.luu()   # lưu từng lô: lỗi giữa chừng không mất phần đã trả tiền
        m = np.stack([self.dl[k] for k in khoa])
        return m / np.linalg.norm(m, axis=1, keepdims=True)

    def luu(self) -> None:
        if self.doi:
            self.tep.parent.mkdir(parents=True, exist_ok=True)
            np.savez(self.tep, **self.dl)
            self.doi = False


class BoTimEmbedding:
    def __init__(self, ten: str, bo_ma_hoa, chia: str = "dieu", bo_dem: BoDem | None = None):
        if chia not in ("dieu", "khoan"):
            raise ValueError("chia phải là 'dieu' hoặc 'khoan'")
        self.ten, self.bo_ma_hoa, self.chia = ten, bo_ma_hoa, chia
        self.bo_dem = bo_dem or BoDem(f"{type(bo_ma_hoa).__name__}_{getattr(bo_ma_hoa, 'model', '')}")
        self.lo = getattr(bo_ma_hoa, "lo", 32)

    def chuan_bi(self, kho: Kho) -> None:
        doan, thuoc = [], []
        for i, p in enumerate(kho.ds):
            ds = p.cac_doan() if self.chia == "khoan" else [p.van_ban]
            doan += ds
            thuoc += [i] * len(ds)
        self.so_vb = len(kho)
        self.thuoc = np.array(thuoc)
        self.vec = self.bo_dem.lay(self.bo_ma_hoa.ma_hoa, doan, "van_ban", self.lo)

    def ma_hoa_cau_hoi(self, ds: list[str]) -> None:
        """Gọi trước khi chấm để mã hóa cả bộ câu hỏi theo lô (đỡ gọi API từng câu)."""
        self.bo_dem.lay(self.bo_ma_hoa.ma_hoa, ds, "cau_hoi", self.lo)

    def cham_diem(self, cau_hoi: str) -> np.ndarray:
        q = self.bo_dem.lay(self.bo_ma_hoa.ma_hoa, [cau_hoi], "cau_hoi", self.lo)[0]
        giong = self.vec @ q
        diem = np.full(self.so_vb, -np.inf)
        np.maximum.at(diem, self.thuoc, giong)
        return diem
