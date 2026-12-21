"""Bước 4: nạp một văn bản hợp nhất (VBHN) để chấm bước 2.

File -> đọc VBHN (vbhn.py: bộ luật nào, đã gộp những văn bản sửa đổi nào, toàn văn các Điều)
-> lấy bản gốc ở kho, chỉ áp đúng những văn bản sửa đổi VBHN đã gộp -> so từng Điều (cham.py)
-> lưu kết quả ở data/b4_doi_chieu/. VBHN không được dùng để sửa kho.
"""
from __future__ import annotations

from pathlib import Path

from experiments.data_processing.b4_doi_chieu.cham import cham
from experiments.data_processing.b4_doi_chieu.vbhn import doc_vbhn
from experiments.data_processing import kho


def nap(path: str | Path, xem_truoc: bool = False) -> dict:
    v = doc_vbhn(path)
    goc = kho.doc("b1_goc", v["bo_luat"]) if v["bo_luat"] else None
    if not goc:
        return {"vbhn": v["so_hieu"], "file": Path(path).name, "bo_luat": v["bo_luat"],
                "canh_bao": [f"bộ luật {v['bo_luat'] or '?'} chưa nạp ở bước 1: chưa chấm được"]}
    kq = {"file": Path(path).name, "ngay_ky": v["ngay_ky"], **cham(v, goc, list(kho.tat_ca("b2_sua_doi"))), "canh_bao": []}
    if kq["chua_nap"]:
        kq["canh_bao"].append(f"VBHN đã gộp văn bản chưa nạp ở bước 2: {', '.join(kq['chua_nap'])}")
    if not xem_truoc:
        kq["khoa"] = f"{v['bo_luat']} {v['so_hieu']}"   # hai bộ luật có thể có VBHN trùng số
        kho.ghi("b4_doi_chieu", kq["khoa"], kq)
    return kq
