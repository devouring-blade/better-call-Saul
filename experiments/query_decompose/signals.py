"""Tín hiệu tách vấn đề: Haiku tách câu hỏi thành 1-4 vấn đề pháp lý, mỗi vấn đề một truy vấn ngắn bằng thuật ngữ của
bốn bộ luật (kèm bộ luật khả dĩ). Mỗi truy vấn được chấm bằng hybrid như nền (comBM25 cộng thẳng điểm gốc, λ = 0,3;
vn_law; α = 0,2), điểm Điều = điểm chunk tốt nhất; rồi gộp các truy vấn của một câu:
  max  điểm cao nhất qua các truy vấn
  sum  tổng điểm các truy vấn
  rrf  tổng 1 / (K_RRF + hạng của Điều) qua các truy vấn
  noi  một truy vấn duy nhất là mọi vấn đề nối lại (để so)
uu_tien ∈ [0, 1]: Điều thuộc bộ luật khác bộ luật vấn đề ghi kèm bị nhân (1 − uu_tien) trước khi gộp; 1 là chỉ giữ
bộ luật ghi kèm. Ma trận trả về: câu hỏi × Điều (thứ tự Điều = DIEU), min-max theo câu; câu không có vấn đề nào
(LLM lỗi) là hàng 0. Chỉ đọc câu trả lời đã cất trong data/, không gọi LLM.
"""
from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache

import numpy as np

from experiments.evaluate import doc_chunks, ma_dieu
from experiments.query_decompose import llm_call

LAM, MODEL, ALPHA, K_RRF = 0.3, "vn_law", 0.2, 60
BO_LUAT = ("BLHS", "BLTTHS", "BLDS", "BLTTDS")
TEN = "tach_van_de"
SO_DIEU = re.compile(r"(?i)\b(điều|khoản|điểm)\s+\d+\w*")

HE_THONG = """Bạn là luật sư Việt Nam. Người dùng đưa một câu hỏi pháp luật (thường kể tình huống dài, lời đời thường)
thuộc phạm vi Bộ luật Hình sự 2015 (BLHS), Bộ luật Tố tụng hình sự 2015 (BLTTHS), Bộ luật Dân sự 2015 (BLDS) hoặc
Bộ luật Tố tụng dân sự 2015 (BLTTDS).
Tách câu hỏi thành 1 đến 4 vấn đề pháp lý riêng mà luật sư phải viện dẫn khi trả lời, quan trọng nhất trước. Mỗi vấn đề
viết thành một truy vấn ngắn (4-15 từ) bằng đúng thuật ngữ của bốn bộ luật (tên tội danh, chế định, quyền và nghĩa vụ,
thủ tục, thẩm quyền...), ví dụ "tội lạm dụng tín nhiệm chiếm đoạt tài sản", "nghĩa vụ trả nợ của bên vay".
Khi tình tiết có gợi tới, thêm cả quy định chung mà luật sư hay viện dẫn: tình tiết giảm nhẹ hoặc tăng nặng trách nhiệm
hình sự, thời hiệu truy cứu trách nhiệm hình sự, phân loại tội phạm, tuổi chịu trách nhiệm hình sự, năng lực hành vi
dân sự, thời hiệu khởi kiện, thẩm quyền của Tòa án...
Ghi kèm bộ luật chứa vấn đề. KHÔNG ghi số Điều, số khoản.
Chỉ trả về đúng một đối tượng JSON {"van_de": [{"truy_van": "...", "bo_luat": "BLHS|BLTTHS|BLDS|BLTTDS"}]}.
Không giải thích, không viết gì trước hay sau JSON, không dùng ```."""
TOI_DA = 300


def viec(cau: list[dict]) -> dict[str, tuple[str, str]]:
    return {q["id"]: (HE_THONG, q["cau_hoi"]) for q in cau}


def lam_sach(kq) -> list[tuple[str, str | None]]:
    """Câu trả lời JSON -> [(truy vấn, bộ luật hoặc None)], tối đa 4, đã xóa số Điều."""
    ds = kq.get("van_de") if isinstance(kq, dict) else None
    if not isinstance(ds, list):
        return []
    ra = []
    for x in ds[:4]:
        t, b = (x.get("truy_van"), x.get("bo_luat")) if isinstance(x, dict) else (x, None)
        t = re.sub(r"\s+", " ", SO_DIEU.sub(" ", str(t or ""))).strip(" ,.;:-")
        b = str(b or "").strip().upper()
        if t:
            ra.append((t, b if b in BO_LUAT else None))
    return ra


def van_de(cau: list[dict]) -> dict[str, list[tuple[str, str | None]]]:
    """Các vấn đề đã cất của từng câu (câu chưa có câu trả lời: danh sách rỗng)."""
    f = llm_call.DATA / f"{TEN}.json"
    da = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    ra = {}
    for q in cau:
        k = f"{q['id']}|{hashlib.sha1((HE_THONG + q['cau_hoi']).encode()).hexdigest()[:12]}"
        ra[q["id"]] = lam_sach(da.get(k))
    return ra


@lru_cache(maxsize=1)
def _kho():
    from experiments.BM25.combm25 import ComBM25
    from experiments.level4_embedding.embedding import ma_hoa
    chunks = doc_chunks()
    dieu = sorted({ma_dieu(c) for c in chunks})
    vt = {m: i for i, m in enumerate(dieu)}
    return (chunks, dieu, np.array([vt[ma_dieu(c)] for c in chunks]),
            np.array([BO_LUAT.index(m.split(" - ")[0]) for m in dieu]),
            ComBM25([c["text_bm25"] for c in chunks]), ma_hoa(MODEL, [c["text"] for c in chunks], "chunks"))


def dieu() -> list[str]:
    return _kho()[1]


def ve_dieu(diem_chunk: np.ndarray) -> np.ndarray:
    """Điểm chunk (hàng × chunk) -> điểm Điều (hàng × Điều) = chunk tốt nhất."""
    _, ds, cua, *_ = _kho()
    d = np.full((len(diem_chunk), len(ds)), -np.inf)
    np.maximum.at(d, (slice(None), cua), diem_chunk)
    return d


def hybrid(van_ban: list[str], nhom: str) -> np.ndarray:
    """Hybrid như nền cho danh sách văn bản, trên chunk."""
    from experiments.level4_embedding.embedding import ma_hoa
    from experiments.level5_hybrid.hybrid import ket_hop
    *_, he, kho = _kho()
    if not van_ban:
        return np.zeros((0, len(kho)))
    d1, d2 = zip(*(he.hai_diem(v) for v in van_ban))
    return ket_hop(LAM * np.array(d1) + (1 - LAM) * np.array(d2), ma_hoa(MODEL, van_ban, nhom) @ kho.T, ALPHA)


def _ve_0_1(x: np.ndarray) -> np.ndarray:
    lo, hi = x.min(axis=1, keepdims=True), x.max(axis=1, keepdims=True)
    return (x - lo) / np.where(hi > lo, hi - lo, 1)


@lru_cache(maxsize=4)
def _diem_tung_truy_van(ids: tuple[str, ...], cau_hoi: tuple[str, ...]):
    vd = van_de([{"id": i, "cau_hoi": c} for i, c in zip(ids, cau_hoi)])
    cap = [(qi, t, b) for qi, i in enumerate(ids) for t, b in vd[i]]
    tung = ve_dieu(hybrid([t for _, t, _ in cap], "tach_van_de"))
    noi = [" ; ".join(t for t, _ in vd[i]) for i in ids]
    co = np.array([bool(x) for x in noi])
    d_noi = ve_dieu(hybrid([x or c for x, c in zip(noi, cau_hoi)], "tach_van_de_noi")) * co[:, None]
    return cap, tung, d_noi


def tin_hieu(cau: list[dict], cach: str = "max", uu_tien: float = 0.0) -> np.ndarray:
    """Ma trận câu × Điều của tín hiệu tách vấn đề, min-max theo câu (xem đầu tệp)."""
    cap, tung, d_noi = _diem_tung_truy_van(tuple(q["id"] for q in cau), tuple(q["cau_hoi"] for q in cau))
    if cach == "noi":
        return _ve_0_1(d_noi)
    bo = _kho()[3]
    ra = np.zeros((len(cau), tung.shape[1] if len(cap) else len(dieu())))
    da_co = np.zeros(len(cau), bool)
    for (qi, _, b), d in zip(cap, tung):
        if b is not None and uu_tien:
            d = np.where(bo == BO_LUAT.index(b), d, d * (1 - uu_tien))
        if cach == "rrf":
            hang = np.empty(len(d))
            hang[np.argsort(-d, kind="stable")] = np.arange(1, len(d) + 1)
            d = 1 / (K_RRF + hang)
        if cach == "max":
            ra[qi] = np.maximum(ra[qi], d) if da_co[qi] else d
        elif cach in ("sum", "rrf"):
            ra[qi] += d
        else:
            raise ValueError(cach)
        da_co[qi] = True
    return _ve_0_1(ra) * da_co[:, None]
