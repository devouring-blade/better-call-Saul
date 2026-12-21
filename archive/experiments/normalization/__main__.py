"""Chuẩn hóa điểm trước khi cộng trong comBM25, so với cách cộng thẳng điểm gốc (cấp 3), ở cấp 3 và ở hybrid (cấp 5).

comBM25 = λ · f(BM25 âm tiết) + (1 − λ) · f(BM25 cặp âm tiết), f áp riêng cho từng loại điểm, theo từng câu hỏi, trên
mọi chunk:
  goc      f(x) = x (cách cũ, như cấp 3)
  minmax   đưa về [0, 1]
  zscore   trừ trung bình, chia độ lệch chuẩn (độ lệch 0 thì để 0)
  rrf      1 / (60 + hạng), chunk điểm 0 đóng góp 0
Ở cấp 3 chỉ xếp các chunk có ít nhất một thành phần (đã nhân trọng số) khác 0, như cấp 3.
Hybrid giữ công thức cấp 5: min-max comBM25 và cosine theo từng câu rồi α · bm' + (1 − α) · cos'. Model embedding:
vn_law, dek21.

Không chia dev/test: λ (rồi α) quét 0; 0,1; ...; 1 và chọn theo MRR trên toàn bộ bộ câu hỏi thật (hòa thì gần 0,5).
Bộ AI chỉ chấm tại tham số đã chọn, để tham khảo. Ghi data/sweep.csv (mọi λ, α trên bộ thật) và data/summary.json
(chỉ số tại tham số chọn, kèm thang điểm thực tế của hai loại BM25).
"""
import csv
import gc
import json
from pathlib import Path

import numpy as np

from experiments.BM25.combm25 import ComBM25
from experiments.evaluate import COT, cham, doc_cau_hoi, doc_chunks, gop_ve_dieu, ma_dieu
from experiments.level4_embedding.embedding import co_san, ma_hoa
from experiments.level5_hybrid.hybrid import ket_hop, ve_0_1

DATA = Path(__file__).parent / "data"
DATA.mkdir(exist_ok=True)
CAC_GIA_TRI = [i / 10 for i in range(11)]
KIEU = ["goc", "minmax", "zscore", "rrf"]
MODEL = ["vn_law", "dek21"]
KHOI = 500

chunks = doc_chunks()
co_trong_kho = {ma_dieu(c) for c in chunks}
he = ComBM25([c["text_bm25"] for c in chunks])
cau = {bo: doc_cau_hoi(bo, co_trong_kho) for bo in ("thuc_te", "ai")}


def hai_diem(ds: list[dict]) -> tuple[np.ndarray, np.ndarray]:
    d1, d2 = zip(*(he.hai_diem(q["cau_hoi"]) for q in ds))
    return np.array(d1), np.array(d2)


def chuan_hoa(x: np.ndarray, kieu: str) -> np.ndarray:
    if kieu == "goc":
        return x
    if kieu == "minmax":
        return ve_0_1(x)
    if kieu == "zscore":
        do_lech = x.std(axis=1, keepdims=True)
        return np.where(do_lech > 0, (x - x.mean(axis=1, keepdims=True)) / np.where(do_lech > 0, do_lech, 1), 0.0)
    hang = np.empty_like(x)
    thu_tu = np.argsort(-x, axis=1, kind="stable")
    np.put_along_axis(hang, thu_tu, np.arange(1, x.shape[1] + 1, dtype=x.dtype)[None, :].repeat(len(x), 0), axis=1)
    return np.where(x > 0, 1 / (60 + hang), 0.0)


def com(d1, d2, n1, n2, lam: float) -> np.ndarray:
    """Điểm comBM25 cấp 3; chunk không có thành phần nào khác 0 thì -inf (không xếp)."""
    diem = lam * n1 + (1 - lam) * n2
    return np.where((lam * d1 > 0) | ((1 - lam) * d2 > 0), diem, -np.inf)


def danh_gia(ds: list[dict], diem: np.ndarray) -> dict:
    thu_tu = np.argsort(-diem, axis=1, kind="stable")[:, :300]
    tong = dict.fromkeys(COT, 0.0)
    for q, tt, hang in zip(ds, thu_tu, diem):
        kq = cham(gop_ve_dieu([int(i) for i in tt if np.isfinite(hang[i])], chunks), q["nhan"])
        for c in COT:
            tong[c] += kq[c]
    return tong


def trung_binh(tong: dict, n: int) -> dict:
    return {"so_cau": n} | {c: round(tong[c] / n, 4) for c in COT}


def chon(ket: dict) -> float:
    return max(ket, key=lambda v: (ket[v]["mrr"], -abs(v - 0.5)))


def danh_gia_ai(tinh) -> dict:
    """tinh(d1, d2, cos_theo_model) -> điểm của một khối câu AI; chấm theo khối để đỡ tốn RAM."""
    tong = dict.fromkeys(COT, 0.0)
    for s in range(0, len(cau["ai"]), KHOI):
        ds = cau["ai"][s:s + KHOI]
        d1, d2 = ai_d1[s:s + KHOI], ai_d2[s:s + KHOI]
        diem = tinh(d1, d2, {m: ai_cos[m][s:s + KHOI] for m in ai_cos})
        t = danh_gia(ds, diem)
        for c in COT:
            tong[c] += t[c]
        del diem
    return trung_binh(tong, len(cau["ai"]))


# ---- điểm bộ thật
d1, d2 = hai_diem(cau["thuc_te"])
n_tt = len(cau["thuc_te"])
max1, max2 = d1.max(axis=1), d2.max(axis=1)
thang = {"trung_vi_max_am_tiet": round(float(np.median(max1)), 3),
         "trung_vi_max_cap_am_tiet": round(float(np.median(max2)), 3),
         "trung_vi_ti_le_cap_tren_am_tiet": round(float(np.median(max2[max1 > 0] / max1[max1 > 0])), 3)}
print("thang diem:", thang)

# kiểm tra: kiểu goc, λ = 0,4 trùng ComBM25.tim của cấp 3 (trên 50 câu đầu)
for i, q in enumerate(cau["thuc_te"][:50]):
    tt = np.argsort(-com(d1[i:i + 1], d2[i:i + 1], d1[i:i + 1], d2[i:i + 1], 0.4), axis=1, kind="stable")[0]
    a = [int(j) for j in tt[:300] if d1[i, j] * 0.4 + d2[i, j] * 0.6 > 0]
    assert gop_ve_dieu(a, chunks)[:10] == gop_ve_dieu(he.tim(q["cau_hoi"], 0.4), chunks)[:10], q["id"]

cos = {}
for m in MODEL:
    if co_san(m):
        kho = ma_hoa(m, [c["text"] for c in chunks], "chunks")
        cos[m] = ma_hoa(m, [q["cau_hoi"] for q in cau["thuc_te"]], "thuc_te") @ kho.T
        del kho

dong, tong = [], {"thang_diem_bo_thuc_te": thang}
chon_lam = {}
for kieu in KIEU:
    n1, n2 = chuan_hoa(d1, kieu), chuan_hoa(d2, kieu)
    ket = {}
    for lam in CAC_GIA_TRI:
        ket[lam] = trung_binh(danh_gia(cau["thuc_te"], com(d1, d2, n1, n2, lam)), n_tt)
        dong.append({"cau_hinh": f"combm25_{kieu}", "lambda": lam, "alpha": ""} | ket[lam])
    lam = chon(ket)
    chon_lam[kieu] = lam
    tong[f"combm25_{kieu}"] = {"lambda": lam, "thuc_te": ket[lam]}
    print(kieu, "lambda", lam, ket[lam])
    bm = lam * n1 + (1 - lam) * n2
    for m in cos:
        if kieu == "goc" and lam == 0.4:
            assert np.allclose(ket_hop(bm, cos[m], 0.5), 0.5 * ve_0_1(bm) + 0.5 * ve_0_1(cos[m]))
        ket = {}
        for a in CAC_GIA_TRI:
            ket[a] = trung_binh(danh_gia(cau["thuc_te"], ket_hop(bm, cos[m], a)), n_tt)
            dong.append({"cau_hinh": f"hybrid_{kieu}_{m}", "lambda": lam, "alpha": a} | ket[a])
        a = chon(ket)
        tong[f"hybrid_{kieu}_{m}"] = {"lambda": lam, "alpha": a, "thuc_te": ket[a]}
        print(" ", m, "alpha", a, ket[a])
    del n1, n2, bm
    gc.collect()

for m in cos:
    kq = trung_binh(danh_gia(cau["thuc_te"], cos[m]), n_tt)
    tong[m] = {"thuc_te": kq}
    print(m, kq)

# kiểm tra: hybrid goc λ = 0,4 tính lại đúng cách của cấp 5 (argsort không lọc)
if "vn_law" in cos:
    bm_cu = 0.4 * d1 + 0.6 * d2
    tt_cu = np.argsort(-ket_hop(bm_cu, cos["vn_law"], 0.5), axis=1)[:, :300]
    mrr_cu = sum(cham(gop_ve_dieu(t.tolist(), chunks), q["nhan"])["mrr"] for q, t in zip(cau["thuc_te"], tt_cu)) / n_tt
    mrr_moi = danh_gia(cau["thuc_te"], ket_hop(bm_cu, cos["vn_law"], 0.5))["mrr"] / n_tt
    tong["kiem_tra_hybrid_goc_0.4_vn_law_alpha_0.5"] = {"cach_cap5": round(mrr_cu, 4), "o_day": round(mrr_moi, 4)}
    print("kiem tra hybrid:", mrr_cu, mrr_moi)
    del bm_cu, tt_cu

with (DATA / "sweep.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(dong[0]))
    w.writeheader()
    w.writerows(dong)

# ---- bộ AI, chỉ tại tham số đã chọn
del d1, d2, cos
gc.collect()
ai_d1, ai_d2 = hai_diem(cau["ai"])
ai_cos = {}
for m in MODEL:
    if co_san(m):
        kho = ma_hoa(m, [c["text"] for c in chunks], "chunks")
        ai_cos[m] = (ma_hoa(m, [q["cau_hoi"] for q in cau["ai"]], "ai") @ kho.T).astype(np.float32)
        del kho
for kieu in KIEU:
    lam = chon_lam[kieu]

    def bm_khoi(a1, a2, lam=lam, kieu=kieu):
        return lam * chuan_hoa(a1, kieu) + (1 - lam) * chuan_hoa(a2, kieu)

    tong[f"combm25_{kieu}"]["ai"] = danh_gia_ai(
        lambda a1, a2, c, lam=lam, kieu=kieu: com(a1, a2, chuan_hoa(a1, kieu), chuan_hoa(a2, kieu), lam))
    for m in ai_cos:
        a = tong[f"hybrid_{kieu}_{m}"]["alpha"]
        tong[f"hybrid_{kieu}_{m}"]["ai"] = danh_gia_ai(lambda a1, a2, c, m=m, a=a, f=bm_khoi: ket_hop(f(a1, a2), c[m], a))
    print("ai", kieu, "xong")
for m in ai_cos:
    tong[m]["ai"] = danh_gia_ai(lambda a1, a2, c, m=m: c[m])

(DATA / "summary.json").write_text(json.dumps(tong, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(tong, ensure_ascii=False, indent=1))
