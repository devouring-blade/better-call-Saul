"""Tạo bộ benchmark: python -m benchmark

benchmark/raw_data/*.docx → benchmark/benchmark.csv
Cột: id, linh_vuc, nguon, cau_hoi, nhan, tra_loi, ngay, url

Mỗi câu đi qua 3 bước, hỏng bước nào thì vứt câu đó, không ghi vào file:
  1. tach.py  tách câu hỏi, câu trả lời...
  2. nhan.py  rút nhãn (các Điều được trích trong câu trả lời). Không rút được Điều nào → vứt.
  3. kiểm kho: nhãn trỏ tới Điều không có trong kho thì bỏ nhãn đó. Không còn nhãn nào → vứt.
Vậy trong file, câu nào cũng có nhãn.
"""
from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

from benchmark.nhan import SO_HIEU, rut_nhan
from benchmark.tach import tach_thu_muc
from data_processing import kho

THU_MUC = Path(__file__).resolve().parent
COT = ["id", "linh_vuc", "nguon", "cau_hoi", "nhan", "tra_loi", "ngay", "url"]


def main() -> None:
    dieu_co = {ten: set(kho.lich_su(so)["dieu"]) for ten, so in SO_HIEU.items()}
    if not any(dieu_co.values()):
        raise SystemExit("Chưa có kho, chạy trước: python -m data_processing tat_ca")

    cac_cau = tach_thu_muc(THU_MUC / "raw_data")                          # bước 1
    giu, vut_khong_trich, vut_khong_co_trong_kho = [], [], []
    for c in cac_cau:
        nhan = rut_nhan(c["tra_loi"], c["cau_hoi"])                        # bước 2
        if not nhan:
            vut_khong_trich.append(c["id"])
            continue
        nhan = [n for n in nhan if n.split(" - ")[1] in dieu_co[n.split(" - ")[0]]]   # bước 3
        if not nhan:
            vut_khong_co_trong_kho.append(c["id"])
            continue
        giu.append(c | {"nhan": "; ".join(nhan)})

    ra = THU_MUC / "benchmark.csv"
    with open(ra, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COT)
        w.writeheader()
        w.writerows(giu)

    print(f"Đọc {len(cac_cau)} câu -> ghi {len(giu)} câu vào {ra}")
    print(f"  vứt {len(vut_khong_trich)} câu: câu trả lời không trích Điều nào của 4 bộ luật")
    print(f"  vứt {len(vut_khong_co_trong_kho)} câu: Điều được trích không có trong kho ({', '.join(vut_khong_co_trong_kho)})")
    print("Theo lĩnh vực:", dict(Counter(c["linh_vuc"] for c in giu)))
    print("Theo nguồn:", dict(Counter(c["nguon"] for c in giu)))
    print("Số nhãn theo bộ luật:", dict(Counter(n.split(" - ")[0] for c in giu for n in c["nhan"].split("; "))))


if __name__ == "__main__":
    main()
