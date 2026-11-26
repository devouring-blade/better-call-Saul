"""Ngày 'hôm nay' theo giờ Việt Nam và hàm trạng thái dùng chung (đặc tả 5.10)."""
from __future__ import annotations

import os
from datetime import date, datetime
from zoneinfo import ZoneInfo

VN = ZoneInfo("Asia/Ho_Chi_Minh")


def hom_nay() -> date:
    """Có thể ghi đè bằng biến môi trường DULIEU_HOM_NAY=YYYY-MM-DD (dùng khi kiểm thử)."""
    gia_tri = os.environ.get("DULIEU_HOM_NAY")
    if gia_tri:
        return date.fromisoformat(gia_tri)
    return datetime.now(VN).date()


def trang_thai_tai(valid_from: date, valid_to: date | None, lenh_ket_thuc: dict | None, ngay: date) -> str:
    if ngay < valid_from:
        return "chua_hieu_luc"
    if valid_to is None or ngay < valid_to:
        return "hieu_luc"
    if lenh_ket_thuc and lenh_ket_thuc.get("loai_lenh") == "bai_bo":
        return "bai_bo"
    return "het_hieu_luc"
