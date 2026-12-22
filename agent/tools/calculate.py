"""Công cụ tính ngày và tính lãi, để model không phải tính nhẩm."""
from __future__ import annotations

import calendar
from datetime import date, timedelta

from langchain_core.tools import tool

from agent.tools.schemas import TinhLai, TinhNgay

THU = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ nhật"]


def _cong_thang(d: date, n: int) -> date:
    """Cộng n tháng; ngày không có trong tháng mới (31/02) thì lấy ngày cuối tháng."""
    thang = d.month - 1 + n
    nam, thang = d.year + thang // 12, thang % 12 + 1
    return date(nam, thang, min(d.day, calendar.monthrange(nam, thang)[1]))


@tool(args_schema=TinhNgay)
def tinh_ngay(ngay_bat_dau: date, so_luong: int = 0, don_vi: str = "ngay", ngay_ket_thuc: date | None = None) -> dict:
    """Tính ngày: cộng so_luong ngày / tuần / tháng / năm vào ngay_bat_dau, hoặc đếm số ngày từ ngay_bat_dau tới
    ngay_ket_thuc. Chỉ là phép tính lịch; quy tắc bắt đầu tính thời hạn, ngày nghỉ... phải tự áp theo luật (BLDS Điều
    144-148)."""
    if ngay_ket_thuc:
        return {"tu": ngay_bat_dau.isoformat(), "den": ngay_ket_thuc.isoformat(),
                "so_ngay": (ngay_ket_thuc - ngay_bat_dau).days}
    try:
        if don_vi in ("ngay", "tuan"):
            kq = ngay_bat_dau + timedelta(days=so_luong * (7 if don_vi == "tuan" else 1))
        else:
            kq = _cong_thang(ngay_bat_dau, so_luong * (12 if don_vi == "nam" else 1))
    except (ValueError, OverflowError):                 # kết quả nằm ngoài năm 1-9999
        return {"loi": f"cộng {so_luong} {don_vi} thì ra ngày nằm ngoài lịch"}
    return {"ngay_bat_dau": ngay_bat_dau.isoformat(), "cong": f"{so_luong} {don_vi}", "ket_qua": kq.isoformat(),
            "thu": THU[kq.weekday()]}


@tool(args_schema=TinhLai)
def tinh_lai(so_tien: float, lai_suat_nam: float, tu_ngay: date, den_ngay: date) -> dict:
    """Tính tiền lãi đơn: gốc × lãi suất năm (%) × số ngày / 365."""
    so_ngay = (den_ngay - tu_ngay).days
    lai = so_tien * lai_suat_nam / 100 * so_ngay / 365
    return {"so_ngay": so_ngay, "lai_suat_nam_phan_tram": lai_suat_nam, "tien_lai": round(lai),
            "tong_goc_va_lai": round(so_tien + lai), "cach_tinh": "gốc × lãi suất năm × số ngày / 365"}
