"""Bộ tìm Điều luật: gộp 5 tín hiệu bằng RRF có trọng số. Dùng chung cho đánh giá và cho agent trả lời.

Mỗi tín hiệu cho một danh sách Điều xếp hạng (200 Điều đầu; Điều lấy điểm chunk tốt nhất của nó):
  q_bm25        chữ của câu hỏi với chữ của chunk (comBM25)
  q_vn_law      nghĩa của câu hỏi với nghĩa của chunk (cosine)
  kn_bm25       chữ của chuỗi khái niệm pháp lý với chữ của chunk
  kn_emb_rieng  nghĩa của từng khái niệm với nghĩa của chunk, mỗi khái niệm một danh sách rồi gộp RRF
                (khái niệm phụ không bị khái niệm chính lấn)
  dq_emb        nghĩa của câu hỏi với các câu hỏi đời thường viết sẵn cho từng Điều (doc2query)
Khái niệm do LLM viết (concepts.py khi đo, chính agent khi trả lời); thiếu thì bỏ hai tín hiệu kn_.

Gộp:  điểm(Điều) = Σ tín hiệu  w · 1 / (60 + hạng của Điều trong tín hiệu đó)
RRF chỉ dùng thứ hạng nên không cần đưa các loại điểm về cùng thang. Trước đây có 9 tín hiệu; 4 tín hiệu đã bỏ và lý do
nằm ở experiments/extra_signals.py và experiments/signal_pruning.py.
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np

from retrieval.index.chunk import doc_chunks, doc_dieu, ma
from retrieval.index.doc2query import doc2query
from retrieval.search.bm25 import ComBM25
from retrieval.search.embedding import VN_LAW

N, K_RRF = 200, 60
W = {"q_bm25": 1, "q_vn_law": 1, "kn_bm25": 2, "kn_emb_rieng": 1, "dq_emb": 1}


def rrf(xep: dict[str, list[int]], w: dict[str, float], so_dieu: int, k: int = K_RRF) -> np.ndarray:
    """{tín hiệu: danh sách Điều đã xếp hạng} -> điểm RRF của từng Điều."""
    diem = np.zeros(so_dieu)
    for ten, ds in xep.items():
        if w.get(ten, 0) and ds:
            hang = np.arange(1, len(ds) + 1)
            diem[np.asarray(ds)] += w[ten] / (k + hang)
    return diem


class TimKiem:
    def __init__(self):
        self.chunks = doc_chunks()
        self.ten_dieu = sorted({ma(c) for c in self.chunks})                 # Điều thứ i có mã ten_dieu[i]
        vi_tri = {m: i for i, m in enumerate(self.ten_dieu)}
        self.cua_dieu = np.array([vi_tri[ma(c)] for c in self.chunks])       # chunk thứ j thuộc Điều cua_dieu[j]
        self.chunk_cua = defaultdict(list)                                   # mã Điều -> các chunk của nó
        for j, c in enumerate(self.chunks):
            self.chunk_cua[ma(c)].append(j)
        self.bm = ComBM25([c["text_bm25"] for c in self.chunks])
        self.vec = VN_LAW.ma_hoa([c["text"] for c in self.chunks])           # dòng j là vector của chunk j

        dq = doc2query(doc_dieu())                                           # {mã Điều: [câu hỏi đời thường]}, đã cất sẵn
        cau, cua_cau = [], []                                                # câu doc2query thứ j thuộc Điều cua_cau[j]
        for m in sorted(dq):
            cau += dq[m]
            cua_cau += [vi_tri[m]] * len(dq[m])
        self.dq_dieu = np.array(cua_cau, dtype=int)
        self.dq_vec = VN_LAW.ma_hoa(cau) if cau else None

    # ---------- từ điểm tới danh sách xếp hạng ----------

    def diem_dieu(self, diem: np.ndarray, cua: np.ndarray | None = None) -> np.ndarray:
        """Điểm từng chunk -> điểm từng Điều: Điều lấy điểm chunk tốt nhất của nó.
        cua: phần tử thứ j của diem thuộc Điều nào (mặc định: diem là điểm của các chunk)."""
        d = np.full(len(self.ten_dieu), -np.inf)
        np.maximum.at(d, self.cua_dieu if cua is None else cua, diem)
        return d

    def dau_bang(self, diem: np.ndarray, chi_duong: bool = False) -> list[int]:
        """Điểm từng Điều -> N Điều điểm cao nhất. Bỏ Điều không có điểm; chi_duong: bỏ cả Điều điểm 0."""
        ket = []
        for i in np.argsort(-diem, kind="stable")[:N]:
            if np.isfinite(diem[i]) and (diem[i] > 0 or not chi_duong):
                ket.append(int(i))
        return ket

    def bm25_xep(self, van_ban: str) -> list[int]:
        """Xếp Điều theo comBM25 giữa van_ban và các chunk."""
        if not van_ban.strip():
            return []
        return self.dau_bang(self.diem_dieu(self.bm.diem(van_ban)), chi_duong=True)

    def emb_xep(self, vec: np.ndarray) -> list[int]:
        """Xếp Điều theo cosine giữa vec và các chunk."""
        return self.dau_bang(self.diem_dieu(self.vec @ vec))

    def gop(self, xep: dict[str, list[int]], w: dict[str, float]) -> list[int]:
        """Gộp các danh sách xếp hạng bằng RRF với trọng số w."""
        return self.dau_bang(rrf(xep, w, len(self.ten_dieu)), chi_duong=True)

    def gop_deu(self, cac_ds: list[list[int]]) -> list[int]:
        """Gộp các danh sách xếp hạng bằng RRF, trọng số bằng nhau."""
        xep = {str(i): ds for i, ds in enumerate(cac_ds)}
        return self.gop(xep, dict.fromkeys(xep, 1.0))

    # ---------- tìm ----------

    def tin_hieu(self, cau_hoi: str, khai_niem: list[str] | None = None) -> dict[str, list[int]]:
        """{tên tín hiệu: danh sách Điều đã xếp hạng} cho một câu hỏi."""
        khai_niem = [k for k in (khai_niem or []) if k.strip()]
        vec_hoi = VN_LAW.ma_hoa([cau_hoi], luu=False)[0]
        x = {"q_bm25": self.bm25_xep(cau_hoi),
             "q_vn_law": self.emb_xep(vec_hoi),
             "kn_bm25": self.bm25_xep(" ; ".join(khai_niem))}
        if khai_niem:
            x["kn_emb_rieng"] = self.gop_deu([self.emb_xep(v) for v in VN_LAW.ma_hoa(khai_niem, luu=False)])
        if self.dq_vec is not None:
            x["dq_emb"] = self.dau_bang(self.diem_dieu(self.dq_vec @ vec_hoi, self.dq_dieu))
        return x

    def xep_hang(self, tin_hieu: dict[str, list[int]], w: dict[str, float] = W, top: int = 50) -> list[tuple[str, float]]:
        """Các tín hiệu của một câu -> [(mã Điều, điểm RRF)] giảm dần."""
        diem = rrf(tin_hieu, w, len(self.ten_dieu))
        return [(self.ten_dieu[i], float(diem[i])) for i in self.dau_bang(diem, chi_duong=True)[:top]]

    def tim(self, cau_hoi: str, khai_niem: list[str] | None = None, top: int = 50) -> list[tuple[str, float]]:
        """[(mã Điều, điểm RRF)] giảm dần cho một câu hỏi."""
        return self.xep_hang(self.tin_hieu(cau_hoi, khai_niem), top=top)

    def doan_khop(self, m: str, van_ban: str) -> str:
        """Chunk của Điều m khớp van_ban nhất (comBM25), để hiện kèm kết quả."""
        diem = self.bm.diem(van_ban)
        tot_nhat = max(self.chunk_cua[m], key=lambda j: diem[j])
        return self.chunks[tot_nhat]["text"]
