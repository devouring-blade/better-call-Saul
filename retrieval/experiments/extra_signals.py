"""Bốn tín hiệu từng nằm trong bộ tìm, đã bỏ ngày 22/12/2026. Giữ ở đây để các thí nghiệm cũ vẫn chạy trên đủ 9 tín hiệu.

  q_dek21        nghĩa của câu hỏi với nghĩa của chunk, model embedding thứ hai (PhoBERT, cần tách từ)
  hyde_bm25      chữ của đoạn giả làm Điều luật (HyDE, do LLM viết) với chữ của chunk
  hyde_emb       nghĩa của đoạn giả với nghĩa của chunk
  kn_bm25_rieng  mỗi khái niệm tìm riêng bằng comBM25 rồi gộp RRF
Vì sao bỏ: signal_pruning.py. W9 là bộ trọng số của 9 tín hiệu, chọn trên tập dev (leo đồi, mức 0 / 0,5 / 1 / 2).
"""
from __future__ import annotations

from pydantic import BaseModel

from retrieval import llm
from retrieval.search.embedding import VN_LAW, MoHinh
from retrieval.search.searcher import TimKiem

W9 = {"q_bm25": 1, "q_vn_law": 1, "q_dek21": 1, "kn_bm25": 2, "kn_bm25_rieng": 1, "kn_emb_rieng": 1,
      "hyde_bm25": 2, "hyde_emb": 2, "dq_emb": 1}

HYDE = """Bạn là luật sư Việt Nam. Người dùng đưa một câu hỏi pháp luật bằng lời đời thường; câu hỏi thuộc phạm vi
Bộ luật Hình sự 2015 (BLHS), Bộ luật Tố tụng hình sự 2015 (BLTTHS), Bộ luật Dân sự 2015 (BLDS) hoặc Bộ luật Tố tụng dân
sự 2015 (BLTTDS).
1. Chọn bộ luật mà câu trả lời cần viện dẫn (một hoặc vài bộ, bộ quan trọng nhất trước).
2. Viết một đoạn 80-150 từ theo đúng văn phong điều luật của các bộ luật trên, như thể trích nguyên văn từ Điều luật
   quy định đúng vấn đề của câu hỏi (dùng thuật ngữ pháp lý, câu kiểu "Người nào ... thì bị ...", "Đương sự có quyền
   ..."). KHÔNG ghi số Điều, số khoản.
Trả về đúng một JSON: {"bo_luat": ["BLHS", ...], "doan": "..."}"""


class TraLoiHyDE(BaseModel):
    doan: str


def hyde(cau: dict[str, str], goi: bool = False) -> dict[str, str]:
    """{id: câu hỏi} -> {id: đoạn giả làm Điều luật}, cất ở data/hyde.json."""
    return {k: x.doan.strip() for k, x in llm.chay("hyde", HYDE, TraLoiHyDE, cau, goi).items()}


def _tach_tu(van_ban: str) -> str:
    from pyvi import ViTokenizer
    return ViTokenizer.tokenize(van_ban)


DEK21 = MoHinh("dek21", "huyydangg__DEk21_hcmute_embedding", 256, _tach_tu)


class TimKiem9(TimKiem):
    """Bộ tìm của hệ thống cộng thêm bốn tín hiệu đã bỏ."""

    def __init__(self):
        super().__init__()
        self.vec_dek21 = DEK21.ma_hoa([c["text"] for c in self.chunks])

    def tin_hieu(self, cau_hoi: str, khai_niem: list[str] | None = None, doan: str = "") -> dict[str, list[int]]:
        x = super().tin_hieu(cau_hoi, khai_niem)
        vec_hoi = DEK21.ma_hoa([cau_hoi], luu=False)[0]
        x["q_dek21"] = self.dau_bang(self.diem_dieu(self.vec_dek21 @ vec_hoi))
        x["hyde_bm25"] = self.bm25_xep(doan)
        khai_niem = [k for k in (khai_niem or []) if k.strip()]
        if khai_niem:
            x["kn_bm25_rieng"] = self.gop_deu([self.bm25_xep(k) for k in khai_niem])
        if doan.strip():
            x["hyde_emb"] = self.emb_xep(VN_LAW.ma_hoa([doan], luu=False)[0])
        return x
