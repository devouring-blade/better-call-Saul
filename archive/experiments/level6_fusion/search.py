"""Bộ tìm Điều luật cuối cùng (cấp 6): gộp mọi tín hiệu bằng RRF có trọng số. Dùng chung cho đánh giá và cho agent.

Mỗi tín hiệu cho một danh sách Điều xếp hạng (N Điều đầu; Điều lấy điểm chunk tốt nhất của nó):
  q_bm25        comBM25(câu hỏi) trên chunk                                   (cấp 3)
  q_vn_law      cosine(câu hỏi) trên chunk, model vn_law                     (cấp 4)
  q_dek21       cosine(câu hỏi) trên chunk, model dek21                      (cấp 4)
  kn_bm25       comBM25(chuỗi khái niệm pháp lý)                             (bước 1 của phương pháp đề xuất)
  kn_emb        cosine(chuỗi khái niệm), vn_law
  kn_bm25_rieng mỗi khái niệm tìm riêng bằng comBM25 rồi gộp RRF (multi-query: khái niệm phụ không bị khái niệm chính lấn)
  kn_emb_rieng  như trên với vn_law
  hyde_bm25     comBM25(đoạn giả làm Điều luật)                              (hyde.py)
  hyde_emb      cosine(đoạn giả), vn_law
  dq_bm25       comBM25(câu hỏi) trên các câu hỏi đời thường sinh từ Điều   (doc2query.py)
  dq_emb        cosine(câu hỏi) trên các câu hỏi đời thường, vn_law

Gộp bằng Reciprocal Rank Fusion có trọng số:
    điểm(Điều) = Σ_tín hiệu  w · 1 / (60 + hạng của Điều trong tín hiệu đó)
RRF chỉ dùng thứ hạng, nên không cần đưa các loại điểm khác thang về cùng thang như min-max của cấp 5, và thêm tín
hiệu mới không làm lệch các tín hiệu cũ. Sau đó, nếu biết câu hỏi thuộc bộ luật nào, Điều của bộ khác bị nhân hệ số
he_so_bo (1 = không đổi, 0 = loại). Trọng số và he_so_bo chọn trên dev (data/weights.json).
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from experiments.BM25.combm25 import LAMBDA, ComBM25
from experiments.evaluate import doc_chunks, ma_dieu
from experiments.level4_embedding.embedding import MO_HINH, MODELS, ma_hoa
from experiments.level6_fusion import doc2query

DATA = Path(__file__).resolve().parent / "data"
N = 200        # số Điều đầu của mỗi tín hiệu đưa vào RRF
K_RRF = 60
EMB_CAU_HOI = ("vn_law", "dek21")   # model cho câu hỏi; khái niệm, đoạn giả, doc2query dùng model đầu
TIN_HIEU = ("q_bm25", "q_vn_law", "q_dek21", "kn_bm25", "kn_emb", "kn_bm25_rieng", "kn_emb_rieng",
            "hyde_bm25", "hyde_emb", "dq_bm25", "dq_emb")


class MaHoa:
    """Mã hóa vài câu một lúc và giữ model trong bộ nhớ (cho agent). Cùng cách mã hóa như cấp 4."""

    def __init__(self):
        self.m = {}

    def __call__(self, ten: str, van_ban: list[str]) -> np.ndarray:
        from sentence_transformers import SentenceTransformer
        thu_muc, toi_da, tach = MO_HINH[ten]
        if ten not in self.m:
            self.m[ten] = SentenceTransformer(str(MODELS / thu_muc), device="cpu")
            self.m[ten].max_seq_length = toi_da
        if tach:
            from pyvi import ViTokenizer
            van_ban = [ViTokenizer.tokenize(v) for v in van_ban]
        return self.m[ten].encode(van_ban, normalize_embeddings=True, convert_to_numpy=True).astype(np.float32)


def rrf(xep: dict[str, list[int]], w: dict[str, float], so_dieu: int) -> np.ndarray:
    d = np.zeros(so_dieu)
    for ten, ds in xep.items():
        if w.get(ten, 0) and ds:
            d[np.asarray(ds)] += w[ten] / (K_RRF + np.arange(1, len(ds) + 1))
    return d


class TimKiem:
    def __init__(self):
        self.chunks = doc_chunks()
        self.ten_dieu = sorted({ma_dieu(c) for c in self.chunks})
        vi_tri = {m: i for i, m in enumerate(self.ten_dieu)}
        self.bo_cua = np.array([m.split(" - ")[0] for m in self.ten_dieu])
        self.cua_dieu = np.array([vi_tri[ma_dieu(c)] for c in self.chunks])
        self.chunk_cua = defaultdict(list)
        for i, c in enumerate(self.chunks):
            self.chunk_cua[ma_dieu(c)].append(i)
        self.bm = ComBM25([c["text_bm25"] for c in self.chunks])
        self.vec = {m: ma_hoa(m, [c["text"] for c in self.chunks], "chunks") for m in EMB_CAU_HOI}
        dq = {k: v for k, v in doc2query.doc().items() if k in vi_tri}
        self.dq_text = [c for k in sorted(dq) for c in dq[k]]
        self.dq_dieu = np.array([vi_tri[k] for k in sorted(dq) for _ in dq[k]], dtype=int)
        self.dq_bm = ComBM25(self.dq_text) if self.dq_text else None
        self.dq_vec = ma_hoa(EMB_CAU_HOI[0], self.dq_text, "doc2query") if self.dq_text else None
        f = DATA / "weights.json"
        cau_hinh = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        self.w = cau_hinh.get("w") or dict.fromkeys(TIN_HIEU, 1.0)
        self.he_so_bo = cau_hinh.get("he_so_bo", 1.0)
        self._ma_hoa = None

    # ---------- điểm từng tín hiệu ----------

    def combm25(self, van_ban: str) -> np.ndarray:
        d1, d2 = self.bm.hai_diem(van_ban)
        return LAMBDA * d1 + (1 - LAMBDA) * d2

    def len_dieu(self, s: np.ndarray, cua: np.ndarray | None = None) -> np.ndarray:
        d = np.full(len(self.ten_dieu), -np.inf)
        np.maximum.at(d, self.cua_dieu if cua is None else cua, s)
        return d

    @staticmethod
    def xep(d: np.ndarray, chi_duong: bool = False) -> list[int]:
        tt = np.argsort(-d, kind="stable")[:N]
        return [int(i) for i in tt if np.isfinite(d[i]) and (d[i] > 0 or not chi_duong)]

    def bm25_xep(self, van_ban: str) -> list[int]:
        return self.xep(self.len_dieu(self.combm25(van_ban)), chi_duong=True) if van_ban.strip() else []

    def cos_xep(self, v: np.ndarray | None, model: str = EMB_CAU_HOI[0]) -> list[int]:
        return [] if v is None else self.xep(self.len_dieu(self.vec[model] @ v))

    def tin_hieu(self, cau_hoi: str, khai_niem: list[str], doan: str, vq: dict) -> dict[str, list[int]]:
        """vq: vector đã mã hóa {"q:<model>": v, "kn": v, "kn_rieng": ma trận, "doan": v} (thiếu thì bỏ tín hiệu đó)."""
        kn = " ; ".join(khai_niem)
        x = {"q_bm25": self.bm25_xep(cau_hoi),
             "kn_bm25": self.bm25_xep(kn),
             "kn_bm25_rieng": self.gop([self.bm25_xep(k) for k in khai_niem]),
             "hyde_bm25": self.bm25_xep(doan),
             "kn_emb": self.cos_xep(vq.get("kn")),
             "kn_emb_rieng": self.gop([self.cos_xep(v) for v in vq.get("kn_rieng", [])]),
             "hyde_emb": self.cos_xep(vq.get("doan"))}
        for m in EMB_CAU_HOI:
            x[f"q_{m}"] = self.cos_xep(vq.get(f"q:{m}"), m)
        if self.dq_bm is not None:
            d1, d2 = self.dq_bm.hai_diem(cau_hoi)
            x["dq_bm25"] = self.xep(self.len_dieu(LAMBDA * d1 + (1 - LAMBDA) * d2, self.dq_dieu), chi_duong=True)
            v = vq.get(f"q:{EMB_CAU_HOI[0]}")
            x["dq_emb"] = [] if v is None else self.xep(self.len_dieu(self.dq_vec @ v, self.dq_dieu))
        return x

    def gop(self, cac_xep: list[list[int]]) -> list[int]:
        cac_xep = [x for x in cac_xep if x]
        if not cac_xep:
            return []
        return self.xep(rrf({str(i): x for i, x in enumerate(cac_xep)}, {str(i): 1.0 for i in range(len(cac_xep))},
                            len(self.ten_dieu)), chi_duong=True)

    def gop_cuoi(self, xep: dict[str, list[int]], w: dict, bo_luat: list[str] | None = None,
                 he_so_bo: float = 1.0) -> list[str]:
        d = rrf(xep, w, len(self.ten_dieu))
        if bo_luat and he_so_bo < 1:
            d = np.where(np.isin(self.bo_cua, bo_luat), d, d * he_so_bo)
        return [self.ten_dieu[i] for i in self.xep(d, chi_duong=True)]

    # ---------- cho agent: một câu hỏi ----------

    def tim(self, cau_hoi: str, khai_niem: list[str] | None = None, doan_gia_dinh: str = "",
            bo_luat: list[str] | None = None, top: int = 10) -> list[str]:
        if self._ma_hoa is None:
            self._ma_hoa = MaHoa()
        khai_niem = [k for k in (khai_niem or []) if k.strip()]
        vq = {f"q:{m}": self._ma_hoa(m, [cau_hoi])[0] for m in EMB_CAU_HOI}
        m0 = EMB_CAU_HOI[0]
        if khai_niem:
            vq["kn"] = self._ma_hoa(m0, [" ; ".join(khai_niem)])[0]
            vq["kn_rieng"] = list(self._ma_hoa(m0, khai_niem))
        if doan_gia_dinh.strip():
            vq["doan"] = self._ma_hoa(m0, [doan_gia_dinh])[0]
        xep = self.tin_hieu(cau_hoi, khai_niem, doan_gia_dinh, vq)
        return self.gop_cuoi(xep, self.w, bo_luat, self.he_so_bo)[:top]

    def doan_dai_dien(self, m: str, van_ban: str) -> str:
        """Chunk của Điều m khớp van_ban nhất (comBM25), để hiện kèm kết quả."""
        s = self.combm25(van_ban)
        i = max(self.chunk_cua[m], key=lambda j: s[j])
        return self.chunks[i]["text"]
