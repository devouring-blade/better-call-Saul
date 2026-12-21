"""Mốc so sánh cho bước 3: xếp lại bằng cross-encoder (model reranker thông thường) thay cho LLM.

Cross-encoder đọc cặp (câu hỏi, đoạn văn) và cho một điểm liên quan. Để so công bằng với LLM, nó nhận đúng K Điều
ứng viên và đúng đoạn đại diện mà LLM nhận (tên bộ luật + đoạn khớp nhất, tối đa SO_TU âm tiết), rồi xếp K Điều đó
theo điểm; phần sau K giữ nguyên. Chạy trên CPU, model trong E:/models:
  bge_reranker  BAAI/bge-reranker-v2-m3        đa ngôn ngữ, 568M tham số
  vn_reranker   AITeamVN/Vietnamese_Reranker   bge-reranker-v2-m3 tinh chỉnh tiếng Việt
Điểm của từng cặp (câu hỏi, đoạn) được cất trong data/ce_<tên>.json, nên nguồn ứng viên khác nhau dùng lại được.
"""
from __future__ import annotations

import hashlib
import json

from experiments.level4_embedding.embedding import MODELS
from experiments.proposed.llm import DATA
from experiments.proposed.step3_rerank import SO_TU, TEN_BO

MO_HINH = {"bge_reranker": "BAAI__bge-reranker-v2-m3", "vn_reranker": "AITeamVN__Vietnamese_Reranker"}
_da_nap = {}


def doan_van(m: str, doan: str) -> str:
    bo = m.split(" - ")[0]
    return f"{TEN_BO.get(bo, bo)} - {' '.join(doan.split()[:SO_TU])}"


def xep_lai_nhieu(ten: str, viec: dict[str, tuple[str, list[str], dict[str, str]]], k: int,
                  danh_sach: dict[str, list[str]]) -> dict[str, list[str]]:
    """viec: {id: (câu hỏi, K ứng viên, {Điều: đoạn đại diện})}; danh_sach: {id: danh sách đầy đủ}. Trả danh sách mới."""
    f = DATA / f"ce_{ten}.json"
    da = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}

    def khoa(cau_hoi, van):
        return hashlib.sha1(f"{cau_hoi}\x00{van}".encode()).hexdigest()[:16]

    can = {}
    for cau_hoi, uv, doan in viec.values():
        for m in uv:
            v = doan_van(m, doan[m])
            if khoa(cau_hoi, v) not in da:
                can[khoa(cau_hoi, v)] = (cau_hoi, v)
    if can:
        if ten not in _da_nap:
            from sentence_transformers import CrossEncoder
            _da_nap.clear()  # máy 8 GB RAM: chỉ giữ một reranker trong bộ nhớ
            _da_nap[ten] = CrossEncoder(str(MODELS / MO_HINH[ten]), device="cpu", max_length=512)
        print(f"  [{ten}] chấm {len(can)} cặp (câu hỏi, đoạn)")
        ds = list(can.items())
        for i in range(0, len(ds), 100):
            lo = ds[i:i + 100]
            for (kh, _), d in zip(lo, _da_nap[ten].predict([c for _, c in lo], batch_size=20)):
                da[kh] = float(d)
            f.write_text(json.dumps(da), encoding="utf-8")
            print(f"  [{ten}] {min(i + 100, len(ds))}/{len(ds)}")
    ra = {}
    for qid, (cau_hoi, uv, doan) in viec.items():
        diem = {m: da[khoa(cau_hoi, doan_van(m, doan[m]))] for m in uv}
        ra[qid] = sorted(uv, key=lambda m: -diem[m]) + danh_sach[qid][k:]
    return ra
