"""Với từng model embedding đã có ở cấp 4: quét α = 0; 0,1; ...; 1, chọn α theo MRR trên dev của bộ câu hỏi thật, rồi
chấm với α đó. Ghi data/alpha.csv (mọi α), data/<model>_<bộ>.csv (từng câu, α đã chọn) và data/summary.json.
Bộ thật báo cáo trên phần test (và cả bộ để so với cấp 1-4); bộ AI chấm cả bộ."""
import csv
import json
import sys
from pathlib import Path

import numpy as np

from experiments.evaluate import (BO_CAU_HOI, COT, cham, chia_dev_test, doc_cau_hoi, doc_chunks, gop_ve_dieu, in_bang,
                                ma_dieu)
from experiments.BM25.combm25 import LAMBDA, ComBM25
from experiments.level4_embedding.embedding import MO_HINH, co_san, ma_hoa
from experiments.level5_hybrid.hybrid import ket_hop

THU_MUC = Path(__file__).parent
DATA = THU_MUC / "data"
DATA.mkdir(exist_ok=True)
chunks = doc_chunks()
co_trong_kho = {ma_dieu(c) for c in chunks}
he = ComBM25([c["text_bm25"] for c in chunks])
cau = {bo: doc_cau_hoi(bo, co_trong_kho) for bo in BO_CAU_HOI}
dev, test = chia_dev_test(cau["thuc_te"])
phan = {"thuc_te_dev": dev, "thuc_te_test": test, "thuc_te": cau["thuc_te"], "ai": cau["ai"]}
bm = {bo: np.array([LAMBDA * a + (1 - LAMBDA) * b for a, b in map(he.hai_diem, (q["cau_hoi"] for q in ds))])
      for bo, ds in cau.items()}
cac_alpha = [i / 10 for i in range(11)]


def danh_gia(bo: str, diem: np.ndarray) -> dict[str, dict]:
    """{id: điểm các chỉ số + top10} cho mọi câu của bộ."""
    thu_tu = np.argsort(-diem, axis=1)[:, :300]
    kq = {}
    for q, tt in zip(cau[bo], thu_tu):
        dieu = gop_ve_dieu(tt.tolist(), chunks)
        kq[q["id"]] = cham(dieu, q["nhan"]) | {"top10": "; ".join(dieu[:10])}
    return kq


def tb(kq: dict, ds: list[dict]) -> dict:
    return {"so_cau": len(ds)} | {c: round(sum(kq[q["id"]][c] for q in ds) / len(ds), 4) for c in COT}


dong, tong = [], {}
for ten in sys.argv[1:] or list(MO_HINH):
    if not co_san(ten):
        continue
    kho = ma_hoa(ten, [c["text"] for c in chunks], "chunks")
    cos = {bo: ma_hoa(ten, [q["cau_hoi"] for q in ds], bo) @ kho.T for bo, ds in cau.items()}
    theo_alpha = {}
    for a in cac_alpha:
        kq = {bo: danh_gia(bo, ket_hop(bm[bo], cos[bo], a)) for bo in cau}
        theo_alpha[a] = kq
        for p, ds in phan.items():
            dong.append({"model": ten, "alpha": a, "phan": p} | tb(kq["ai" if p == "ai" else "thuc_te"], ds))
    a_tot = max(cac_alpha, key=lambda a: (tb(theo_alpha[a]["thuc_te"], dev)["mrr"], -abs(a - 0.5)))
    kq = theo_alpha[a_tot]
    tong[ten] = {"alpha": a_tot} | {p: tb(kq["ai" if p == "ai" else "thuc_te"], ds) for p, ds in phan.items()}
    for bo in cau:
        with (DATA / f"{ten}_{bo}.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["id", "nhan"] + COT + ["top10"])
            w.writeheader()
            w.writerows({"id": q["id"], "nhan": "; ".join(q["nhan"])} | kq[bo][q["id"]] for q in cau[bo])
    in_bang(f"cap 5: comBM25 + {ten}, alpha = {a_tot} (chon tren dev)",
            {p: tong[ten][p] for p in ("thuc_te_dev", "thuc_te_test", "thuc_te", "ai")})
    print()

with (DATA / "alpha.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(dong[0]))
    w.writeheader()
    w.writerows(dong)
(DATA / "summary.json").write_text(json.dumps(tong, ensure_ascii=False, indent=1), encoding="utf-8")
