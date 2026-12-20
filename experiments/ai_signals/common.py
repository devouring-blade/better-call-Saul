"""Phần dùng chung cho tín hiệu LLM trên bộ câu hỏi AI và cho phép đối chiếu 2×2.

Câu lệnh hệ thống chép nguyên văn từ query_rewrite/__main__.py (HE_THONG_1) và rerank_g1/__main__.py (HE_THONG_G1);
tách vấn đề dùng thẳng query_decompose/signals.py (HE_THONG, lam_sach). tin_hieu() tính các tín hiệu cấp Điều như
fusion_all/signals.py và query_decompose/signals.py (tach_y = cách gộp "max", uu_tien 0) nhưng từ câu trả lời LLM
truyền vào, theo khối câu hỏi để đỡ tốn bộ nhớ.
"""
from __future__ import annotations

import random
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from experiments.BM25.combm25 import ComBM25
from experiments.evaluate import doc_chunks, ma_dieu
from experiments.level4_embedding.embedding import ma_hoa
from experiments.level5_hybrid.hybrid import ket_hop, ve_0_1
from experiments.query_decompose import signals as QD

GOC = Path(__file__).resolve().parent.parent
LAM, MODEL, ALPHA = 0.3, "vn_law", 0.2
SO_DIEU = re.compile(r"(?i)\b(điều|khoản|điểm)\s+\d+\w*")
KHOI = 500
SO_TU = 150
TEN_BO = {"BLHS": "Bộ luật Hình sự", "BLTTHS": "Bộ luật Tố tụng hình sự", "BLDS": "Bộ luật Dân sự",
          "BLTTDS": "Bộ luật Tố tụng dân sự"}
TIN_HIEU = ["nen", "tach_y", "kn_hyb", "kn_bm", "hyde_bm", "ten_bm"]
TRONG_SO = {"tach_y": 1.3, "kn_hyb": 0.7, "kn_bm": 0.3, "hyde_bm": 0.3, "ten_bm": 0.1}
CHI_SO = ["precision@1", "precision@3", "precision@5", "recall@3", "recall@5", "recall@10", "recall@20",
          "recall@50", "mrr"]

HE_THONG_1 = """Bạn là luật sư Việt Nam. Người dùng đưa một câu hỏi pháp luật viết bằng lời đời thường; câu hỏi thuộc phạm vi
Bộ luật Hình sự 2015, Bộ luật Tố tụng hình sự 2015, Bộ luật Dân sự 2015 hoặc Bộ luật Tố tụng dân sự 2015.
Làm hai việc:
1. "khai_niem": 3 đến 8 khái niệm pháp lý ngắn mà câu trả lời cần tới, gọi đúng tên như bốn bộ luật trên dùng (tên tội
   danh, giai đoạn thực hiện tội phạm, tình tiết, hình phạt, chế định dân sự, thủ tục tố tụng...), quan trọng nhất trước.
2. "doan": một đoạn 50-80 từ viết theo đúng văn phong điều luật, như thể trích nguyên văn từ Điều luật quy định đúng
   vấn đề của câu hỏi (câu kiểu "Người nào ... thì bị ...", "Đương sự có quyền ...").
KHÔNG ghi số Điều, số khoản, tên văn bản.
Chỉ trả về đúng một đối tượng JSON {"khai_niem": ["...", "..."], "doan": "..."}. Không giải thích, không viết gì
trước hay sau JSON, không dùng ```."""

HE_THONG_G1 = """Bạn là luật sư Việt Nam. Người dùng đưa một câu hỏi pháp luật, các vấn đề pháp lý đã tách từ câu hỏi
(chỉ để gợi ý cần tìm gì, có thể thiếu hoặc sai) và một danh sách Điều luật được đánh số, thuộc Bộ luật Hình sự,
Bộ luật Tố tụng hình sự, Bộ luật Dân sự hoặc Bộ luật Tố tụng dân sự 2015.
Chỉ chọn những Điều mà câu trả lời đúng cho câu hỏi phải viện dẫn:
  muc 2: Điều dùng trực tiếp để trả lời câu hỏi;
  muc 1: Điều có thể cần (ví dụ quy định chung đi kèm Điều chính).
Bỏ mọi Điều không liên quan. Với mỗi Điều chọn, ghi "tinh_tiet": tình tiết cụ thể trong câu hỏi khớp với Điều đó
(tối đa 10 từ); không chỉ ra được tình tiết khớp thì không chọn. Danh sách có thể không có Điều nào phù hợp: khi đó
trả danh sách rỗng.
Chỉ trả về đúng một đối tượng JSON {"chon": [{"so": n, "muc": 2, "tinh_tiet": "..."}]}.
Không giải thích, không viết gì trước hay sau JSON, không dùng ```."""

# câu lệnh phải trùng nguyên văn với bản gốc
assert HE_THONG_1 in (GOC / "query_rewrite" / "__main__.py").read_text(encoding="utf-8")
assert HE_THONG_G1 in (GOC / "rerank_g1" / "__main__.py").read_text(encoding="utf-8")
assert HE_THONG_G1 in (GOC / "window_rerank" / "__main__.py").read_text(encoding="utf-8")


@lru_cache(maxsize=None)
def kho() -> dict:
    chunks = doc_chunks()
    dieu = sorted({ma_dieu(c) for c in chunks})
    vi_tri = {m: i for i, m in enumerate(dieu)}
    ten = {}
    vb = {}
    for c in chunks:
        m = ma_dieu(c)
        ten.setdefault(m, c["ten_dieu"])
        if m not in vb:
            vb[m] = [c["ten_dieu"]] + ([c["cau_dan"]] if c["cau_dan"] else [])
        vb[m].append(c["noi_dung"])
    ten_ds = [ten[m] for m in dieu]
    return {"chunks": chunks, "dieu": dieu, "vi_tri": vi_tri,
            "cua": np.array([vi_tri[ma_dieu(c)] for c in chunks]),
            "he": ComBM25([c["text_bm25"] for c in chunks]),
            "vec": ma_hoa(MODEL, [c["text"] for c in chunks], "chunks"),
            "he_ten": ComBM25(ten_ds),
            "van_ban_dieu": {m: " ".join(v) for m, v in vb.items()}}


def _bm25(he: ComBM25, van_ban: list[str]) -> np.ndarray:
    d1, d2 = zip(*(he.hai_diem(v) for v in van_ban))
    return LAM * np.array(d1) + (1 - LAM) * np.array(d2)


def _ve_dieu_tho(diem_chunk: np.ndarray) -> np.ndarray:
    k = kho()
    d = np.full((len(diem_chunk), len(k["dieu"])), -np.inf)
    np.maximum.at(d, (slice(None), k["cua"]), diem_chunk)
    return d


def van_ban_viet_lai(tra: dict, cau: list[dict], loai: str) -> list[str]:
    """Như fusion_all/signals.van_ban_viet_lai, với tra = {id câu: JSON}."""
    ra = []
    for q in cau:
        kq = tra.get(q["id"])
        if not isinstance(kq, dict):
            ra.append("")
        elif loai == "kn":
            ds = kq.get("khai_niem") if isinstance(kq.get("khai_niem"), list) else []
            sach = [re.sub(r"\s+", " ", SO_DIEU.sub(" ", str(x))).strip(" ,.;:-") for x in ds]
            ra.append(" ; ".join(x for x in sach if x))
        else:
            ra.append(re.sub(r"\s+", " ", SO_DIEU.sub(" ", str(kq.get("doan") or ""))).strip())
    return ra


def tin_hieu(cau: list[dict], viet_lai: dict, van_de: dict[str, list], nhom: str) -> dict[str, np.ndarray]:
    """Các ma trận câu × Điều (float32) trong TIN_HIEU. viet_lai = {id: JSON viết lại};
    van_de = {id: [(truy vấn, bộ luật)]} (đã qua QD.lam_sach)."""
    k = kho()
    n, nd = len(cau), len(k["dieu"])
    q_txt = [q["cau_hoi"] for q in cau]
    kn = van_ban_viet_lai(viet_lai, cau, "kn")
    hy = van_ban_viet_lai(viet_lai, cau, "hyde")
    cap = [(qi, t) for qi, q in enumerate(cau) for t, _ in van_de.get(q["id"], [])]
    # mã hóa trước một lượt (cất theo từng văn bản)
    v_q = ma_hoa(MODEL, q_txt, nhom)
    v_kn = ma_hoa(MODEL, [v or q for v, q in zip(kn, q_txt)], f"{nhom}_kn")
    v_hy = ma_hoa(MODEL, [v or q for v, q in zip(hy, q_txt)], f"{nhom}_hyde")
    v_vd = ma_hoa(MODEL, [t for _, t in cap], f"{nhom}_tach") if cap else np.zeros((0, k["vec"].shape[1]), np.float32)
    ra = {t: np.zeros((n, nd), np.float32) for t in TIN_HIEU}
    co_kn = np.array([bool(v) for v in kn])
    co_hy = np.array([bool(v) for v in hy])
    cap_cua = {}
    for j, (qi, _) in enumerate(cap):
        cap_cua.setdefault(qi, []).append(j)
    for a in range(0, n, KHOI):
        b = min(n, a + KHOI)
        sl = slice(a, b)
        bm = _bm25(k["he"], q_txt[a:b])
        ra["nen"][sl] = ve_0_1(_ve_dieu_tho(ket_hop(bm, v_q[sl] @ k["vec"].T, ALPHA)))
        bm = _bm25(k["he"], [v or q for v, q in zip(kn[a:b], q_txt[a:b])])
        ra["kn_hyb"][sl] = ve_0_1(_ve_dieu_tho(ket_hop(bm, v_kn[sl] @ k["vec"].T, ALPHA))) * co_kn[sl, None]
        ra["kn_bm"][sl] = ve_0_1(_ve_dieu_tho(ve_0_1(bm))) * co_kn[sl, None]
        bm = _bm25(k["he"], [v or q for v, q in zip(hy[a:b], q_txt[a:b])])
        ra["hyde_bm"][sl] = ve_0_1(_ve_dieu_tho(ve_0_1(bm))) * co_hy[sl, None]
        ra["ten_bm"][sl] = ve_0_1(_bm25(k["he_ten"], q_txt[a:b]).astype(np.float32))
        js = [j for qi in range(a, b) for j in cap_cua.get(qi, [])]
        if js:
            bm = _bm25(k["he"], [cap[j][1] for j in js])
            tung = _ve_dieu_tho(ket_hop(bm, v_vd[js] @ k["vec"].T, ALPHA))
            gop = np.zeros((b - a, nd))
            da_co = np.zeros(b - a, bool)
            for d, j in zip(tung, js):
                r = cap[j][0] - a
                gop[r] = np.maximum(gop[r], d) if da_co[r] else d
                da_co[r] = True
            ra["tach_y"][sl] = QD._ve_0_1(gop) * da_co[:, None]
    return ra


def diem_ung_vien(th: dict[str, np.ndarray], w: dict[str, float]) -> np.ndarray:
    diem = th["nen"].astype(np.float64)
    for t, v in w.items():
        if v:
            diem += v * th[t]
    return diem


def top50(diem: np.ndarray) -> np.ndarray:
    """50 Điều đầu mỗi hàng, cùng thứ tự với fusion_all/signals.danh_gia (hòa: Điều đứng trước trước)."""
    top = np.argpartition(-diem, 50, axis=1)[:, :50]
    return np.take_along_axis(top, np.lexsort((top, -np.take_along_axis(diem, top, 1)), axis=1), 1)


def de_bai_g1(q: dict, uv: list[str], van_de: list) -> tuple[str, list[str]]:
    """Như rerank_g1/__main__.de_bai (nhóm G1 của window_rerank)."""
    vbd = kho()["van_ban_dieu"]
    ds = uv[0:20]
    random.Random(f"{q['id']}|G1").shuffle(ds)
    dong = [f"[{i}] {TEN_BO[m.split(' - ')[0]]} - {' '.join(vbd[m].split()[:SO_TU])}"
            for i, m in enumerate(ds, 1)]
    goi_y = "\n".join(f"- {t}" + (f" ({b_})" if b_ else "") for t, b_ in van_de) or "- (không có)"
    return (f"Câu hỏi: {q['cau_hoi']}\n\nCác vấn đề pháp lý đã tách:\n{goi_y}\n\nCác Điều luật:\n"
            + "\n".join(dong)), ds


def lam_sach_g1(kq, thu_tu: list[str]) -> dict[str, int] | None:
    """Như rerank_g1/__main__.lam_sach: câu trả lời -> {Điều: muc}; None nếu thiếu hoặc sai dạng."""
    ds = kq.get("chon") if isinstance(kq, dict) else None
    if not isinstance(ds, list):
        return None
    ra = {}
    for x in ds:
        if not isinstance(x, dict):
            continue
        so, muc, tt = x.get("so"), x.get("muc"), x.get("tinh_tiet")
        if isinstance(so, bool) or not isinstance(so, int) or not 1 <= so <= len(thu_tu):
            continue
        if muc not in (1, 2) or isinstance(muc, bool) or not isinstance(tt, str) or not tt.strip():
            continue
        m = thu_tu[so - 1]
        ra[m] = max(ra.get(m, 0), muc)
    return ra


def ma_tran_muc(cau: list[dict], muc: dict[str, dict[str, int]]) -> np.ndarray:
    """{id: {Điều: muc}} -> ma trận câu × Điều int8 (0 = không thưởng)."""
    vt = kho()["vi_tri"]
    G = np.zeros((len(cau), len(vt)), np.int8)
    for i, q in enumerate(cau):
        for m, x in (muc.get(q["id"]) or {}).items():
            G[i, vt[m]] = x
    return G


def ma_tran_nhan(cau: list[dict]) -> np.ndarray:
    vt = kho()["vi_tri"]
    L = np.full((len(cau), max(len(q["nhan"]) for q in cau)), -1)
    for i, q in enumerate(cau):
        L[i, :len(q["nhan"])] = [vt[n] for n in q["nhan"]]
    return L


def cham(ds: np.ndarray, L: np.ndarray) -> dict[str, float]:
    """ds: câu × 50 chỉ số Điều đã xếp; L: nhãn (-1 = trống)."""
    trung = ds[:, :, None] == L[:, None, :]  # câu × 50 × nhãn
    co = trung.any(1)
    hang = np.where(co, trung.argmax(1) + 1, 10 ** 6)  # câu × nhãn
    so_nhan = (L >= 0).sum(1)
    kq = {}
    for k in (1, 3, 5):
        kq[f"precision@{k}"] = float(((hang <= k).sum(1) / k).mean())
    for k in (3, 5, 10, 20, 50):
        kq[f"recall@{k}"] = float(((hang <= k).sum(1) / so_nhan).mean())
    mn = hang.min(1)
    kq["mrr"] = float(np.where(mn <= 50, 1 / mn, 0.0).mean())
    return {c: round(kq[c], 4) for c in CHI_SO}


def xep(th: dict[str, np.ndarray], w: dict[str, float], b1: float, b2: float, G: np.ndarray | None) -> np.ndarray:
    """Danh sách cuối (câu × 50 chỉ số Điều): final = s' + b2·[muc 2] + b1·[muc 1], s' = min-max trên top 50."""
    diem = diem_ung_vien(th, w)
    top = top50(diem)
    if G is None or (b1 == 0 and b2 == 0):
        return top
    s = np.take_along_axis(diem, top, 1)
    lo, hi = s.min(1, keepdims=True), s.max(1, keepdims=True)
    s = (s - lo) / np.where(hi > lo, hi - lo, 1)
    g = np.take_along_axis(G, top, 1)
    f = s + b2 * (g == 2) + b1 * (g == 1)
    return np.take_along_axis(top, np.argsort(-f, axis=1, kind="stable"), 1)
