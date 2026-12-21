"""Bỏ phiếu theo Chương: dùng top k Điều của hybrid để đoán Chương của câu hỏi, rồi xếp lại Điều.

Nền: hybrid cấp 5 không chuẩn hóa BM25 (comBM25 cộng thẳng điểm gốc, λ = 0,3; vn_law; α = 0,2), là cấu hình tốt nhất
trên bộ thật ở thí nghiệm experiments/normalization. Điểm của một Điều = điểm chunk tốt nhất của nó; giữ 50 Điều đầu.

Chương của một Điều = bộ luật + ba mức đầu của dòng ngữ cảnh (Bộ luật > Phần > Chương), bỏ Mục.
Điểm Chương, tính trên k Điều đầu (k = 10, 20, 50), hai cách:
  phieu   số Điều của Chương trong top k / k
  tong    tổng điểm hybrid các Điều của Chương trong top k / tổng điểm của cả top k
Xếp lại 50 Điều: điểm mới = điểm hybrid + β · điểm Chương chứa nó. β = 0 là hybrid gốc.

Đo hai thứ, trên toàn bộ bộ câu hỏi thật (không chia dev/test):
  1. độ đúng của việc đoán Chương: tỉ lệ câu có ít nhất một nhãn thuộc top 1 / 3 / 5 Chương
  2. chỉ số truy xuất sau khi xếp lại; k, cách tính và β chọn theo MRR (hòa thì β nhỏ hơn)
Bộ AI chỉ chấm tại tham số đã chọn. Ghi data/doan_chuong.csv, data/sweep.csv, data/summary.json.
"""
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from experiments.BM25.combm25 import ComBM25
from experiments.evaluate import COT, TOP, cham, doc_cau_hoi, doc_chunks, ma_dieu
from experiments.level4_embedding.embedding import ma_hoa
from experiments.level5_hybrid.hybrid import ket_hop

DATA = Path(__file__).parent / "data"
DATA.mkdir(exist_ok=True)
LAM, MODEL, ALPHA = 0.3, "vn_law", 0.2
CAC_K = [10, 20, 50]
CACH = ["phieu", "tong"]
CAC_BETA = [round(i * 0.05, 2) for i in range(21)]
KHOI = 500

chunks = doc_chunks()
co_trong_kho = {ma_dieu(c) for c in chunks}
chuong = {ma_dieu(c): c["bo_luat"] + " | " + " > ".join(c["ngu_canh"].split(" > ")[:3]) for c in chunks}
cau = {bo: doc_cau_hoi(bo, co_trong_kho) for bo in ("thuc_te", "ai")}
he = ComBM25([c["text_bm25"] for c in chunks])
kho = ma_hoa(MODEL, [c["text"] for c in chunks], "chunks")


def top_dieu(ds: list[dict], ten: str) -> list[list[tuple[str, float]]]:
    """Mỗi câu: 50 Điều đầu của hybrid, kèm điểm (điểm chunk tốt nhất)."""
    ket = []
    vec = ma_hoa(MODEL, [q["cau_hoi"] for q in ds], ten)
    for s in range(0, len(ds), KHOI):
        k = ds[s:s + KHOI]
        d1, d2 = zip(*(he.hai_diem(q["cau_hoi"]) for q in k))
        bm = LAM * np.array(d1) + (1 - LAM) * np.array(d2)
        cos = vec[s:s + KHOI] @ kho.T
        diem = ket_hop(bm, cos, ALPHA)
        for hang in diem:
            ds_dieu, da = [], set()
            for i in np.argsort(-hang, kind="stable"):
                d = ma_dieu(chunks[i])
                if d not in da:
                    da.add(d)
                    ds_dieu.append((d, float(hang[i])))
                    if len(ds_dieu) == TOP:
                        break
            ket.append(ds_dieu)
    return ket


def diem_chuong(ds_dieu: list[tuple[str, float]], k: int, cach: str) -> dict[str, float]:
    dau = ds_dieu[:k]
    ket = defaultdict(float)
    for d, s in dau:
        ket[chuong[d]] += 1 if cach == "phieu" else s
    tong = len(dau) if cach == "phieu" else sum(s for _, s in dau) or 1
    return {c: v / tong for c, v in ket.items()}


def xep_lai(ds_dieu, dc: dict[str, float], beta: float) -> list[str]:
    moi = [(d, s + beta * dc.get(chuong[d], 0.0)) for d, s in ds_dieu]
    return [d for d, _ in sorted(moi, key=lambda x: -x[1])]  # sorted ổn định: hòa giữ thứ tự cũ


def danh_gia(ds, tops, k, cach, beta) -> dict:
    tong = dict.fromkeys(COT, 0.0)
    for q, t in zip(ds, tops):
        kq = cham(xep_lai(t, diem_chuong(t, k, cach), beta), q["nhan"])
        for c in COT:
            tong[c] += kq[c]
    return {"so_cau": len(ds)} | {c: round(tong[c] / len(ds), 4) for c in COT}


def do_doan_chuong(ds, tops) -> list[dict]:
    dong = []
    for k in CAC_K:
        for cach in CACH:
            trung = {1: 0, 3: 0, 5: 0}
            for q, t in zip(ds, tops):
                dc = diem_chuong(t, k, cach)
                xh = sorted(dc, key=lambda c: -dc[c])
                can = {chuong[n] for n in q["nhan"]}
                for n in trung:
                    trung[n] += bool(can & set(xh[:n]))
            dong.append({"k": k, "cach": cach} | {f"dung_top{n}": round(v / len(ds), 4) for n, v in trung.items()})
    return dong


tops = {bo: top_dieu(cau[bo], bo) for bo in cau}
so_nhan_chuong = [len({chuong[n] for n in q["nhan"]}) for q in cau["thuc_te"]]

doan = {bo: do_doan_chuong(cau[bo], tops[bo]) for bo in cau}
with (DATA / "doan_chuong.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["bo"] + list(doan["thuc_te"][0]))
    w.writeheader()
    for bo in doan:
        w.writerows({"bo": bo} | d for d in doan[bo])

dong, ket = [], {}
for k in CAC_K:
    for cach in CACH:
        for beta in CAC_BETA:
            r = danh_gia(cau["thuc_te"], tops["thuc_te"], k, cach, beta)
            ket[(k, cach, beta)] = r
            dong.append({"k": k, "cach": cach, "beta": beta} | r)
with (DATA / "sweep.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(dong[0]))
    w.writeheader()
    w.writerows(dong)

goc = ket[(CAC_K[0], CACH[0], 0.0)]
tot = max(ket, key=lambda x: (ket[x]["mrr"], -x[2]))
tong = {
    "nen": {"lambda": LAM, "model": MODEL, "alpha": ALPHA},
    "so_chuong_trong_kho": len(set(chuong.values())),
    "trung_binh_so_chuong_cua_nhan_bo_thuc_te": round(float(np.mean(so_nhan_chuong)), 3),
    "ti_le_cau_nhan_mot_chuong_bo_thuc_te": round(float(np.mean([n == 1 for n in so_nhan_chuong])), 4),
    "doan_chuong": doan,
    "hybrid_goc": {"thuc_te": goc, "ai": danh_gia(cau["ai"], tops["ai"], CAC_K[0], CACH[0], 0.0)},
    "chapter_voting": {"k": tot[0], "cach": tot[1], "beta": tot[2], "thuc_te": ket[tot],
                       "ai": danh_gia(cau["ai"], tops["ai"], *tot)},
}
(DATA / "summary.json").write_text(json.dumps(tong, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(tong, ensure_ascii=False, indent=1))
