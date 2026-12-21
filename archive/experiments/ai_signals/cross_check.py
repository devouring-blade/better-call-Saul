"""Đối chiếu 2×2: tham số chỉnh trên bộ thật và trên bộ AI, mỗi bộ tham số chấm trên cả hai bộ.

Điểm s = nền + Σ w_t · tín hiệu_t (tach_y, kn_hyb, kn_bm, hyde_bm, ten_bm); 50 Điều đầu theo s;
final = s' + b2 · [muc 2] + b1 · [muc 1], s' = s min-max trên 50 Điều đó; muc là điểm Haiku G1 đã cất theo
(câu, Điều) — Điều chưa từng được chấm cho câu đó không được thưởng.
  Bộ thật: tín hiệu của fusion_all/query_decompose (đã cất), điểm G1 từ rerank_g1/data/g1.json (dựng lại đề bài
           như rerank_g1 để tra khóa).
  Bộ AI:   data/th_ai_*.npy và data/muc_ai.json (__main__.py).
Dò theo tọa độ cả 7 tham số (5 trọng số, b1, b2), lưới 0 ... 2 bước 0,1, bắt đầu từ trọng số hiện tại (b1 0,3,
b2 0,6), chỉ đổi khi MRR tăng hẳn, lặp tới khi một lượt không đổi gì.
Ghi data/params_real.json, data/params_ai.json, data/bang_2x2.json.
"""
import hashlib
import json

import numpy as np

from experiments.ai_signals import common as C
from experiments.ai_signals import llm_call
from experiments.evaluate import doc_cau_hoi
from experiments.fusion_all import signals as S
from experiments.query_decompose import signals as QD

DATA = llm_call.DATA
RG1 = C.GOC / "rerank_g1" / "data"
assert (RG1 / "summary.json").exists(), "rerank_g1 chưa xong"
CAC_V = [round(i * 0.1, 1) for i in range(21)]
THAM_SO = list(C.TRONG_SO) + ["b1", "b2"]
BAT_DAU = C.TRONG_SO | {"b1": 0.3, "b2": 0.6}
SO_LUOT = 10

k = C.kho()
assert k["dieu"] == S.dieu() == QD.dieu()


def bo_that() -> dict:
    cau = doc_cau_hoi("thuc_te", set(k["dieu"]))
    th = {"nen": S.nen(cau), "tach_y": QD.tin_hieu(cau, "max", 0.0).astype(np.float32), "kn_hyb": S.kn_hyb(cau),
          "kn_bm": S.kn_bm(cau), "hyde_bm": S.hyde_bm(cau), "ten_bm": S.ten_bm(cau)}
    vd = QD.van_de(cau)
    top = C.top50(C.diem_ung_vien(th, C.TRONG_SO))
    cache = json.loads((RG1 / "g1.json").read_text(encoding="utf-8"))
    muc, thieu = {}, 0
    for q, t in zip(cau, top):
        nd, ds = C.de_bai_g1(q, [k["dieu"][j] for j in t], vd[q["id"]])
        khoa = f"{q['id']}#G1|{hashlib.sha1((C.HE_THONG_G1 + nd).encode()).hexdigest()[:12]}"
        thieu += khoa not in cache
        muc[q["id"]] = C.lam_sach_g1(cache.get(khoa), ds)
    print(f"bộ thật: {len(cau)} câu, {thieu} câu không có câu trả lời G1 trong cache")
    return {"cau": cau, "th": th, "G": C.ma_tran_muc(cau, muc), "L": C.ma_tran_nhan(cau),
            "g1_thieu_hoac_hong": sum(v is None for v in muc.values())}


def bo_ai() -> dict:
    cau = doc_cau_hoi("ai", set(k["dieu"]))
    th = {t: np.load(DATA / f"th_ai_{t}.npy") for t in C.TIN_HIEU}
    muc = json.loads((DATA / "muc_ai.json").read_text(encoding="utf-8"))["muc"]
    return {"cau": cau, "th": th, "G": C.ma_tran_muc(cau, muc), "L": C.ma_tran_nhan(cau),
            "g1_thieu_hoac_hong": sum(v is None for v in muc.values())}


def danh_gia(bo: dict, p: dict) -> dict:
    w = {t: p[t] for t in C.TRONG_SO}
    return C.cham(C.xep(bo["th"], w, p["b1"], p["b2"], bo["G"]), bo["L"])


def do_toa_do(bo: dict, ten: str) -> dict:
    p = dict(BAT_DAU)
    nho = {}

    def mrr(x):
        khoa = tuple(x[t] for t in THAM_SO)
        if khoa not in nho:
            nho[khoa] = danh_gia(bo, x)["mrr"]
        return nho[khoa]

    tot = mrr(p)
    print(f"[{ten}] bắt đầu mrr {tot:.4f}")
    for luot in range(1, SO_LUOT + 1):
        doi = False
        for t in THAM_SO:
            for v in CAC_V:
                thu = p | {t: v}
                m = mrr(thu)
                if m > tot:
                    tot, p, doi = m, thu, True
        print(f"[{ten}] lượt {luot}: mrr {tot:.4f} {p}")
        if not doi:
            break
    return {"tham_so": p, "so_luot": luot, "mrr_khi_chinh": tot, "so_cau_hinh_da_thu": len(nho)}


that, ai = bo_that(), bo_ai()
bo = {"thuc_te": that, "ai": ai}
p_real, p_ai = do_toa_do(that, "thuc_te"), do_toa_do(ai, "ai")
(DATA / "params_real.json").write_text(json.dumps(p_real, ensure_ascii=False, indent=1), encoding="utf-8")
(DATA / "params_ai.json").write_text(json.dumps(p_ai, ensure_ascii=False, indent=1), encoding="utf-8")

bang = {"hang_la_bo_chinh_tham_so__cot_la_bo_cham": True}
for ten_p, p in (("chinh_tren_thuc_te", p_real["tham_so"]), ("chinh_tren_ai", p_ai["tham_so"]),
                 ("tham_so_hien_tai", BAT_DAU)):
    bang[ten_p] = {"tham_so": p} | {b: danh_gia(x, p) for b, x in bo.items()}
bang["khong_rerank_trong_so_hien_tai"] = {b: danh_gia(x, C.TRONG_SO | {"b1": 0, "b2": 0}) for b, x in bo.items()}
bang["so_cau"] = {b: len(x["cau"]) for b, x in bo.items()}
bang["g1_thieu_hoac_hong"] = {b: x["g1_thieu_hoac_hong"] for b, x in bo.items()}
(DATA / "bang_2x2.json").write_text(json.dumps(bang, ensure_ascii=False, indent=1), encoding="utf-8")
for ten_p in ("chinh_tren_thuc_te", "chinh_tren_ai", "tham_so_hien_tai", "khong_rerank_trong_so_hien_tai"):
    for b in bo:
        x = bang[ten_p][b]
        print(f"{ten_p:32}{b:10}" + " ".join(f"{c} {x[c]:.4f}" for c in C.CHI_SO))
