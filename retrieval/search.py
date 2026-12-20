"""Bước 2 - bộ tìm Điều luật: gộp 9 tín hiệu bằng RRF có trọng số. Dùng chung cho đánh giá và cho agent trả lời.

Mỗi tín hiệu cho một danh sách Điều xếp hạng (200 Điều đầu; Điều lấy điểm chunk tốt nhất của nó):
  q_bm25         comBM25(câu hỏi) trên chunk
  q_vn_law       cosine(câu hỏi) trên chunk, model vn_law
  q_dek21        cosine(câu hỏi) trên chunk, model dek21
  kn_bm25        comBM25(chuỗi khái niệm pháp lý của câu hỏi)
  kn_bm25_rieng  mỗi khái niệm tìm riêng bằng comBM25 rồi gộp RRF (khái niệm phụ không bị khái niệm chính lấn)
  kn_emb_rieng   như trên với vn_law
  hyde_bm25      comBM25(đoạn giả làm Điều luật trả lời câu hỏi)
  hyde_emb       cosine(đoạn giả), vn_law
  dq_emb         cosine(câu hỏi) trên các câu hỏi đời thường sinh sẵn từ từng Điều (doc2query), vn_law
Khái niệm và đoạn giả do LLM viết (llm.py khi đánh giá, chính agent khi trả lời); thiếu thì bỏ các tín hiệu đó.

Gộp:  điểm(Điều) = Σ tín hiệu  w · 1 / (60 + hạng của Điều trong tín hiệu đó)
RRF chỉ dùng thứ hạng nên không cần đưa các loại điểm về cùng thang. Trọng số W chọn trên tập dev trong thí nghiệm
(leo đồi, mức 0 / 0,5 / 1 / 2); hai tín hiệu được trọng số 0 (cosine chuỗi khái niệm, comBM25 trên doc2query) đã bỏ.
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np

from retrieval.bm25 import ComBM25
from retrieval import llm
from retrieval.chunk import doc_chunks, doc_dieu, ma
from retrieval.embedding import ma_hoa

N, K_RRF = 200, 60
W = {"q_bm25": 1, "q_vn_law": 1, "q_dek21": 1, "kn_bm25": 2, "kn_bm25_rieng": 1, "kn_emb_rieng": 1,
     "hyde_bm25": 2, "hyde_emb": 2, "dq_emb": 1}


def rrf(xep: dict[str, list[int]], w: dict[str, float], so_dieu: int) -> np.ndarray:
    d = np.zeros(so_dieu)
    for ten, ds in xep.items():
        if w.get(ten, 0) and ds:
            d[np.asarray(ds)] += w[ten] / (K_RRF + np.arange(1, len(ds) + 1))
    return d


class TimKiem:
    def __init__(self):
        self.chunks = doc_chunks()
        self.ten_dieu = sorted({ma(c) for c in self.chunks})
        vi_tri = {m: i for i, m in enumerate(self.ten_dieu)}
        self.cua_dieu = np.array([vi_tri[ma(c)] for c in self.chunks])       # chunk -> Điều
        self.chunk_cua = defaultdict(list)
        for i, c in enumerate(self.chunks):
            self.chunk_cua[ma(c)].append(i)
        self.bm = ComBM25([c["text_bm25"] for c in self.chunks])
        self.vec = {m: ma_hoa(m, [c["text"] for c in self.chunks]) for m in ("vn_law", "dek21")}
        dq = llm.doc2query(doc_dieu())                                       # {mã Điều: [câu hỏi đời thường]}, đã cất sẵn
        cau = [c for k in sorted(dq) for c in dq[k]]
        self.dq_dieu = np.array([vi_tri[k] for k in sorted(dq) for _ in dq[k]], dtype=int)
        self.dq_vec = ma_hoa("vn_law", cau) if cau else None

    def xep(self, diem: np.ndarray, cua: np.ndarray | None = None, chi_duong: bool = False) -> list[int]:
        """Điểm từng chunk (hoặc từng Điều nếu cua=False) -> N Điều đầu."""
        if cua is not False:
            d = np.full(len(self.ten_dieu), -np.inf)
            np.maximum.at(d, self.cua_dieu if cua is None else cua, diem)
            diem = d
        return [int(i) for i in np.argsort(-diem, kind="stable")[:N] if np.isfinite(diem[i]) and (diem[i] > 0 or not chi_duong)]

    def bm25_xep(self, van_ban: str) -> list[int]:
        return self.xep(self.bm.diem(van_ban), chi_duong=True) if van_ban.strip() else []

    def gop(self, xep: dict[str, list[int]], w: dict[str, float]) -> list[int]:
        return self.xep(rrf(xep, w, len(self.ten_dieu)), cua=False, chi_duong=True)

    def tin_hieu(self, cau_hoi: str, khai_niem: list[str] | None = None, doan: str = "") -> dict[str, list[int]]:
        khai_niem = [k for k in (khai_niem or []) if k.strip()]
        vq = ma_hoa("vn_law", [cau_hoi], luu=False)[0]
        x = {"q_bm25": self.bm25_xep(cau_hoi),
             "q_vn_law": self.xep(self.vec["vn_law"] @ vq),
             "q_dek21": self.xep(self.vec["dek21"] @ ma_hoa("dek21", [cau_hoi], luu=False)[0]),
             "kn_bm25": self.bm25_xep(" ; ".join(khai_niem)),
             "hyde_bm25": self.bm25_xep(doan)}
        if khai_niem:
            rieng = lambda ds: self.gop({str(i): r for i, r in enumerate(ds)}, {str(i): 1.0 for i in range(len(ds))})
            x["kn_bm25_rieng"] = rieng([self.bm25_xep(k) for k in khai_niem])
            x["kn_emb_rieng"] = rieng([self.xep(self.vec["vn_law"] @ v) for v in ma_hoa("vn_law", khai_niem, luu=False)])
        if doan.strip():
            x["hyde_emb"] = self.xep(self.vec["vn_law"] @ ma_hoa("vn_law", [doan], luu=False)[0])
        if self.dq_vec is not None:
            x["dq_emb"] = self.xep(self.dq_vec @ vq, self.dq_dieu)
        return x

    def tim(self, cau_hoi: str, khai_niem: list[str] | None = None, doan: str = "", top: int = 50,
            w: dict[str, float] = W) -> list[tuple[str, float]]:
        """[(mã Điều, điểm RRF)] giảm dần."""
        d = rrf(self.tin_hieu(cau_hoi, khai_niem, doan), w, len(self.ten_dieu))
        return [(self.ten_dieu[i], float(d[i])) for i in self.xep(d, cua=False, chi_duong=True)[:top]]

    def doan_khop(self, m: str, van_ban: str) -> str:
        """Chunk của Điều m khớp van_ban nhất (comBM25), để hiện kèm kết quả."""
        s = self.bm.diem(van_ban)
        return self.chunks[max(self.chunk_cua[m], key=lambda j: s[j])]["text"]
