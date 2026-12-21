"""Bước 2: nạp một văn bản sửa đổi.

File -> thông tin (ngày hiệu lực chung) -> đọc các chỉ dẫn thành lệnh (doc_lenh.py; câu code không hiểu thì llm.py)
-> lưu data/b2_sua_doi/ -> áp lại mọi văn bản sửa đổi vào bản gốc của văn bản bị sửa (ap_dung.py) -> data/lich_su/.
Nạp văn bản sửa đổi theo thứ tự nào cũng được: khi áp, máy luôn xếp theo ngày hiệu lực.
"""
from __future__ import annotations

from pathlib import Path

from experiments.data_processing.b2_sua_doi.doc_lenh import doc_lenh
from experiments.data_processing import kho
from experiments.data_processing.van_ban import doc_van_ban


def nap(path: str | Path, xem_truoc: bool = False, dung_llm: bool = True) -> dict:
    vb, dong = doc_van_ban(path)
    vb["buoc"] = "b2_sua_doi"
    vb.update(doc_lenh(vb["so_hieu"] or Path(path).stem, dong, dung_llm=dung_llm))
    if not vb["so_hieu"] or not vb["ngay_hieu_luc"]:
        vb["canh_bao"].append("KHÔNG lưu: thiếu số hiệu hoặc ngày hiệu lực")
        return vb
    if not xem_truoc:
        kho.ghi("b2_sua_doi", vb["so_hieu"], vb)
        vb["loi_ap"] = []
        co_lenh = {x["dich_van_ban"] for x in vb["lenh"]}
        for dich in vb["sua"]:
            kq = kho.dung_lich_su(dich)
            if kq:
                vb["loi_ap"] += [x for x in kq["loi_ap"] if x["nguon"] == vb["so_hieu"]]
            elif dich in co_lenh:
                vb["canh_bao"].append(f"{dich} chưa có trong kho (nạp bản gốc ở bước 1 / 3): lệnh chờ, sẽ áp khi nạp")
    return vb
