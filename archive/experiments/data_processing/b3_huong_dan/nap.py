"""Bước 3: nạp một văn bản hướng dẫn (nghị quyết HĐTP, nghị định, thông tư...).

File -> thông tin (ngày hiệu lực chung) -> cắt Điều -> đọc nó hướng dẫn Điều nào của bộ luật nào (lien_ket.py)
-> lưu data/b3_huong_dan/. Văn bản hướng dẫn dùng nguyên bản: có hiệu lực từ ngày hiệu lực chung của nó cho tới khi
một văn bản khác trong kho ghi là thay thế nó.
"""
from __future__ import annotations

from pathlib import Path

from experiments.data_processing.b3_huong_dan.lien_ket import lien_ket
from experiments.data_processing import kho
from experiments.data_processing.van_ban import doc_van_ban


def nap(path: str | Path, xem_truoc: bool = False) -> dict:
    vb, _ = doc_van_ban(path)
    vb["buoc"] = "b3_huong_dan"
    vb["huong_dan_cho"] = lien_ket(vb, list(kho.tat_ca("b1_goc")))
    if not vb["huong_dan_cho"]:
        vb["canh_bao"].append("không thấy văn bản này hướng dẫn Điều nào của bộ luật trong kho")
    if not vb["so_hieu"] or not vb["dieu"]:
        vb["canh_bao"].append("KHÔNG lưu: thiếu số hiệu hoặc không cắt được Điều nào")
        return vb
    if not xem_truoc:
        kho.ghi("b3_huong_dan", vb["so_hieu"], vb)
    return vb


def gan_lai() -> int:
    """Đọc lại liên kết của mọi văn bản hướng dẫn (sau khi nạp thêm bộ luật). Trả số văn bản."""
    bo_luat = list(kho.tat_ca("b1_goc"))
    ds = list(kho.tat_ca("b3_huong_dan"))
    for vb in ds:
        vb["huong_dan_cho"] = lien_ket(vb, bo_luat)
        kho.ghi("b3_huong_dan", vb["so_hieu"], vb)
    return len(ds)
