"""Chấm từng model embedding trên hai bộ câu hỏi; ghi data/<model>_<bộ>.csv (từng câu) và data/summary.json.
Model chưa có (thiếu thư mục trong E:/models) thì bỏ qua. Có thể chỉ chạy vài model:
python -m experiments.level4_embedding vn_law dek21"""
import csv
import json
import sys
import time

import numpy as np

from experiments.evaluate import BO_CAU_HOI, COT, cham, doc_cau_hoi, doc_chunks, gop_ve_dieu, in_bang, ma_dieu
from experiments.level4_embedding.embedding import DATA, MO_HINH, co_san, ma_hoa

chunks = doc_chunks()
co_trong_kho = {ma_dieu(c) for c in chunks}
cau = {bo: doc_cau_hoi(bo, co_trong_kho) for bo in BO_CAU_HOI}
f_tong = DATA / "summary.json"

for ten in sys.argv[1:] or list(MO_HINH):
    if not co_san(ten):
        print(f"bỏ qua {ten}: chưa có model")
        continue
    t0 = time.time()
    kho = ma_hoa(ten, [c["text"] for c in chunks], "chunks")
    tong = {}
    for bo, ds in cau.items():
        q = ma_hoa(ten, [x["cau_hoi"] for x in ds], bo)
        diem = q @ kho.T
        thu_tu = np.argsort(-diem, axis=1)[:, :300]   # 300 chunk đầu đủ cho 50 Điều
        dong = []
        for x, tt in zip(ds, thu_tu):
            dieu = gop_ve_dieu(tt.tolist(), chunks)
            dong.append({"id": x["id"], "nhan": "; ".join(x["nhan"])} | cham(dieu, x["nhan"])
                        | {"top10": "; ".join(dieu[:10])})
        with (DATA / f"{ten}_{bo}.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(dong[0]))
            w.writeheader()
            w.writerows(dong)
        tong[bo] = {"so_cau": len(dong)} | {c: round(sum(d[c] for d in dong) / len(dong), 4) for c in COT}
    in_bang(f"cap 4: {ten} ({time.time() - t0:.0f} giây)", tong)
    print()
    tat_ca = json.loads(f_tong.read_text(encoding="utf-8")) if f_tong.exists() else {}
    tat_ca[ten] = tong
    f_tong.write_text(json.dumps(tat_ca, ensure_ascii=False, indent=1), encoding="utf-8")
