"""Dữ liệu trình duyệt gửi lên, FastAPI kiểm trước khi vào hàm."""
from __future__ import annotations

from pydantic import BaseModel


class TaiKhoan(BaseModel):
    ten: str
    mat_khau: str


class DoiMatKhau(BaseModel):
    mat_khau_cu: str
    mat_khau_moi: str


class Hoi(BaseModel):
    hoi_thoai: int | None = None        # None = mở cuộc trò chuyện mới
    cau_hoi: str
