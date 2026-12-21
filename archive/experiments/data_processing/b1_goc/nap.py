"""Bước 1: nạp bộ luật gốc.

File -> số hiệu, tên, ngày ban hành, ngày hiệu lực (một ngày chung), bộ luật cũ bị thay -> cắt Điều / khoản / điểm
-> lưu data/b1_goc/ -> dựng lịch sử Điều (áp luôn các văn bản sửa đổi đã nạp, nếu có).
"""
from __future__ import annotations

from pathlib import Path

from experiments.data_processing import kho
from experiments.data_processing.van_ban import doc_van_ban


def nap(path: str | Path, xem_truoc: bool = False) -> dict:
    vb, _ = doc_van_ban(path)
    vb["buoc"] = "b1_goc"
    if not vb["so_hieu"] or not vb["dieu"]:
        vb["canh_bao"].append("KHÔNG lưu: thiếu số hiệu hoặc không cắt được Điều nào")
        return vb
    if not xem_truoc:
        kho.ghi("b1_goc", vb["so_hieu"], vb)
        for cu in vb["thay_the"]:          # bộ luật cũ trong kho: đóng lại từ ngày bộ luật mới có hiệu lực
            kho.dung_lich_su(cu)
        kho.dung_lich_su(vb["so_hieu"])
    return vb
