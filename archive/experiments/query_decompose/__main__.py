"""Tách câu hỏi thành vấn đề pháp lý (signals.py) rồi cộng vào nền: điểm Điều = nền + γ · tín hiệu, γ = 0 ... 2.

Nền: hybrid cấp 5 (comBM25 cộng thẳng điểm gốc, λ = 0,3; vn_law; α = 0,2), điểm Điều = chunk tốt nhất.
Tín hiệu: các cách gộp max / sum / rrf / noi, với uu_tien bộ luật 0; 0,5; 1 (noi không dùng bộ luật).
Chỉ chạy trên bộ câu hỏi thật, không chia dev/test; mỗi cách gộp chọn γ theo MRR và riêng theo recall@20
(hòa thì γ nhỏ hơn). Gọi LLM thử SO_THU câu trước, ước tính tiền cho cả bộ; vượt TRAN thì dừng.
Ghi data/sweep.csv, data/summary.json.
"""
import csv
import json

import numpy as np

from experiments.evaluate import COT, TOP, cham, doc_cau_hoi, doc_chunks, ma_dieu
from experiments.query_decompose import llm_call, signals

DATA = llm_call.DATA
DATA.mkdir(exist_ok=True)
TRAN, SO_THU = 0.40, 20  # USD
CAC_G = [round(i * 0.1, 1) for i in range(21)]
CAC_UU_TIEN = [0.0, 0.5, 1.0]
THEM_K = (20, 30, 50)
CHI_SO = COT + [f"recall@{k}" for k in THEM_K]

chunks = doc_chunks()
cau = doc_cau_hoi("thuc_te", {ma_dieu(c) for c in chunks})

# ---------- gọi LLM có trần ----------
viec = signals.viec(cau)
buoc = max(1, len(cau) // SO_THU)
llm_call.chay_nhieu(signals.TEN, {q["id"]: viec[q["id"]] for q in cau[::buoc][:SO_THU]}, signals.TOI_DA)
uoc = llm_call.du_kien(signals.TEN, len(cau))
print(f"  ước tính cho {len(cau)} câu: {uoc:.4f} USD (trần {TRAN})")
if uoc > TRAN:
    raise SystemExit("vượt trần, dừng")
llm_call.chay_nhieu(signals.TEN, viec, signals.TOI_DA)
vd = signals.van_de(cau)
thieu = sum(not v for v in vd.values())


def danh_gia(diem: np.ndarray) -> dict:
    ten = signals.dieu()
    tong = dict.fromkeys(CHI_SO, 0.0)
    for q, h in zip(cau, diem):
        ds = [ten[j] for j in np.argsort(-h, kind="stable")[:TOP]]
        kq = cham(ds, q["nhan"])
        for k in THEM_K:
            kq[f"recall@{k}"] = sum(n in ds[:k] for n in q["nhan"]) / len(q["nhan"])
        for c in CHI_SO:
            tong[c] += kq[c]
    return {c: round(tong[c] / len(cau), 4) for c in CHI_SO}


nen = signals.ve_dieu(signals.hybrid([q["cau_hoi"] for q in cau], "thuc_te"))
kq_nen = danh_gia(nen)
assert abs(kq_nen["mrr"] - 0.6962) < 5e-4, kq_nen

dong = [{"cach": "nen", "uu_tien": "", "gamma": 0.0} | kq_nen]
for cach in ("max", "sum", "rrf", "noi"):
    for u in CAC_UU_TIEN if cach != "noi" else [0.0]:
        th = signals.tin_hieu(cau, cach, u)
        for g in CAC_G[1:]:
            dong.append({"cach": cach, "uu_tien": u, "gamma": g} | danh_gia(nen + g * th))
        print(f"  {cach} uu_tien {u}: mrr tốt nhất {max(d['mrr'] for d in dong if d['cach'] == cach and d['uu_tien'] == u):.4f}")

with (DATA / "sweep.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(dong[0]))
    w.writeheader()
    w.writerows(dong)


def tot(cach: str, chi_so: str) -> dict:
    ung = [d for d in dong if d["cach"] == cach]
    return max(ung, key=lambda d: (d[chi_so], -d["gamma"], -dong.index(d)))


usage = json.loads((DATA / "usage.json").read_text(encoding="utf-8"))
tong = {
    "nen": {"lambda": signals.LAM, "model": signals.MODEL, "alpha": signals.ALPHA, "so_cau": len(cau)},
    "chi_phi_usd": round(sum(v["usd"] for v in usage.values()), 4),
    "usage": usage,
    "cau_khong_co_van_de": thieu,
    "so_van_de_trung_binh": round(sum(map(len, vd.values())) / len(cau), 2),
    "bang": {"nen": kq_nen} | {f"{c}_theo_{m}": tot(c, m) for c in ("max", "sum", "rrf", "noi")
                               for m in ("mrr", "recall@20")},
}
(DATA / "summary.json").write_text(json.dumps(tong, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(tong["bang"], ensure_ascii=False, indent=1))
