"""Tạo bộ benchmark: python -m benchmark

benchmark/raw_data/*.docx, *.csv → benchmark/benchmark.csv
Cột: id, linh_vuc, nguon, cau_hoi, nhan, tra_loi, ngay, url

Mỗi câu đi qua 5 bước, hỏng bước nào thì vứt câu đó, không ghi vào file:
  1. tach.py  tách câu hỏi, câu trả lời...
  2. nhan.py  rút nhãn (các Điều được trích trong câu trả lời). Không rút được Điều nào → vứt.
  3. sua_nhan.py  sửa tay các nhãn gán nhầm bộ luật. Không còn nhãn nào → vứt.
  4. kiểm kho: nhãn trỏ tới Điều không có trong kho thì bỏ nhãn đó. Không còn nhãn nào → vứt.
  5. cau_loai.csv  danh sách câu loại riêng, kèm lý do: dựa trên luật cũ, căn cứ ở luật khác, nhãn chép cả danh sách...
Vậy trong file, câu nào cũng có nhãn.
"""
from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

from benchmark.nhan import SO_HIEU, rut_nhan
from benchmark.sua_nhan import sua_nhan
from benchmark.tach import tach_thu_muc
from law_builder import store

THU_MUC = Path(__file__).resolve().parent
COT = ["id", "linh_vuc", "nguon", "cau_hoi", "nhan", "tra_loi", "ngay", "url"]


def main() -> None:
    dieu_co = {ten: set((store.doc(store.KHO, so) or {"dieu": {}})["dieu"]) for ten, so in SO_HIEU.items()}
    if not any(dieu_co.values()):
        raise SystemExit("Chưa có kho, chạy trước: python -m law_builder build")

    with open(THU_MUC / "cau_loai.csv", encoding="utf-8-sig", newline="") as f:
        loai = {r["id"]: r["loai"] for r in csv.DictReader(f)}

    cac_cau = tach_thu_muc(THU_MUC / "raw_data")                          # bước 1
    giu, vut_khong_trich, vut_sau_sua, vut_khong_co_trong_kho, vut_da_loai = [], [], [], [], []
    for c in cac_cau:
        nhan = rut_nhan(c["tra_loi"], c["cau_hoi"])                        # bước 2
        if not nhan:
            vut_khong_trich.append(c["id"])
            continue
        nhan = sua_nhan(c["id"], nhan)                                     # bước 3
        if not nhan:
            vut_sau_sua.append(c["id"])
            continue
        nhan = [n for n in nhan if n.split(" - ")[1] in dieu_co[n.split(" - ")[0]]]   # bước 4
        if not nhan:
            vut_khong_co_trong_kho.append(c["id"])
            continue
        if c["id"] in loai:                                                # bước 5
            vut_da_loai.append(loai[c["id"]])
            continue
        linh_vuc = c["linh_vuc"] or ("hinh_su" if any(n.startswith(("BLHS", "BLTTHS")) for n in nhan) else "dan_su")
        giu.append(c | {"nhan": "; ".join(nhan), "linh_vuc": linh_vuc})

    ra = THU_MUC / "benchmark.csv"
    with open(ra, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COT)
        w.writeheader()
        w.writerows(giu)

    print(f"Đọc {len(cac_cau)} câu -> ghi {len(giu)} câu vào {ra}")
    print(f"  vứt {len(vut_khong_trich)} câu: câu trả lời không trích Điều nào của 4 bộ luật")
    print(f"  vứt {len(vut_sau_sua)} câu: sửa tay xong không còn nhãn ({', '.join(vut_sau_sua)})")
    print(f"  vứt {len(vut_khong_co_trong_kho)} câu: Điều được trích không có trong kho ({', '.join(vut_khong_co_trong_kho)})")
    print(f"  vứt {len(vut_da_loai)} câu có trong cau_loai.csv: {dict(Counter(vut_da_loai))}")
    print("Theo lĩnh vực:", dict(Counter(c["linh_vuc"] for c in giu)))
    print("Theo nguồn:", dict(Counter(c["nguon"] for c in giu)))
    print("Số nhãn theo bộ luật:", dict(Counter(n.split(" - ")[0] for c in giu for n in c["nhan"].split("; "))))


if __name__ == "__main__":
    main()
