"""Tạo bộ benchmark: python -m benchmark

benchmark/raw_data/*.docx → benchmark/benchmark.csv
Cột: id, linh_vuc, nguon, cau_hoi, nhan, tra_loi, ngay, url
nhan = các Điều phải truy xuất ra, dạng "BLHS - 173; BLHS - 51". Câu không có nhãn thì không ghi vào file.
Nhãn trỏ tới Điều không có trong kho (data_processing/kho) thì bỏ và in ra.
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
    cac_cau = tach_thu_muc(THU_MUC / "raw_data")
    dieu_co = {ten: set(kho.lich_su(so)["dieu"]) for ten, so in SO_HIEU.items()}
    co_kho = any(dieu_co.values())
    if not co_kho:
        print("Chưa có kho (chạy: python -m data_processing tat_ca) -> không kiểm nhãn với kho.")
    bo = []
    for c in cac_cau:
        nhan = rut_nhan(c["tra_loi"], c["cau_hoi"])
        if co_kho:
            bo += [(c["id"], n) for n in nhan if n.split(" - ")[1] not in dieu_co[n.split(" - ")[0]]]
            nhan = [n for n in nhan if n.split(" - ")[1] in dieu_co[n.split(" - ")[0]]]
        c["nhan"] = "; ".join(nhan)

    co_nhan = [c for c in cac_cau if c["nhan"]]
    ra = THU_MUC / "benchmark.csv"
    with open(ra, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COT)
        w.writeheader()
        w.writerows(co_nhan)

    print(f"Ghi {ra}: {len(co_nhan)} câu có nhãn (bỏ {len(cac_cau) - len(co_nhan)} câu không có nhãn / {len(cac_cau)} câu đọc được).")
    print("Theo lĩnh vực (có nhãn / tổng):",
          {k: f"{Counter(c['linh_vuc'] for c in co_nhan)[k]}/{v}" for k, v in Counter(c["linh_vuc"] for c in cac_cau).items()})
    print("Theo nguồn (có nhãn / tổng):",
          {k: f"{Counter(c['nguon'] for c in co_nhan)[k]}/{v}" for k, v in Counter(c["nguon"] for c in cac_cau).items()})
    print("Số nhãn theo bộ luật:", dict(Counter(n.split(" - ")[0] for c in co_nhan for n in c["nhan"].split("; "))))
    if bo:
        print(f"Bỏ {len(bo)} nhãn không có trong kho:", ", ".join(f"{i}: {n}" for i, n in bo))


if __name__ == "__main__":
    main()
