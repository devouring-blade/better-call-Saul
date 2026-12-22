"""Đầu vào của 12 công cụ, mỗi công cụ một schema. LangChain dùng schema này cho hai việc:

  gửi cho model   tên tham số, kiểu và lời tả (Field description), để model biết phải điền gì
  kiểm đầu vào    model điền sai thì công cụ không chạy; model nhận câu báo lỗi và tự gọi lại
Hàm công cụ vì vậy nhận dữ liệu đã sạch: số Điều dạng "173", ngày là kiểu date.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field


# ---------- kiểu dùng chung ----------

def _doc_so_dieu(x) -> str:
    """'Điều 173.', 173 -> '173'."""
    so = re.search(r"\d+[a-z]?", str(x))
    if not so:
        raise ValueError("phải là số Điều, ví dụ 173")
    return so.group()


def _doc_ngay(x) -> date:
    try:
        return x if isinstance(x, date) else date.fromisoformat(x)
    except (TypeError, ValueError):
        raise ValueError("phải là ngày có thật, dạng YYYY-MM-DD, ví dụ 2026-01-31") from None


def _trong_la_none(doc):
    """Cho phép bỏ trống: model hay điền "" thay vì bỏ hẳn tham số."""
    return lambda x: None if x is None or x == "" else doc(x)


BoLuat = Literal["BLHS", "BLTTHS", "BLDS", "BLTTDS"]
SoDieu = Annotated[str, BeforeValidator(_doc_so_dieu)]
SoDieuHoacTrong = Annotated[str | None, BeforeValidator(_trong_la_none(_doc_so_dieu))]
Ngay = Annotated[date, BeforeValidator(_doc_ngay)]
NgayHoacTrong = Annotated[date | None, BeforeValidator(_trong_la_none(_doc_ngay))]


class MotDieu(BaseModel):
    """Phần chung của các công cụ làm việc trên một Điều."""
    bo_luat: BoLuat = Field(description="BLHS, BLTTHS, BLDS hoặc BLTTDS")
    so_dieu: SoDieu = Field(description="số Điều, ví dụ 173")


# ---------- search.py ----------

class TimDieuLuat(BaseModel):
    cau_hoi: str = Field(description="câu hỏi hoặc tình tiết cần tìm, viết đầy đủ bằng tiếng Việt")
    khai_niem: list[str] | None = Field(None, description=(
        "3-8 khái niệm pháp lý mà vấn đề đụng tới, gọi đúng tên như bộ luật dùng (vd 'tội trộm cắp tài sản', 'phạm tội "
        "chưa đạt', 'thời hiệu khởi kiện'); không ghi số Điều"))


# ---------- articles.py ----------

class DocDieuLuat(MotDieu):
    ngay: NgayHoacTrong = Field(None, description="YYYY-MM-DD; bỏ trống = hôm nay")


class LichSuDieuLuat(MotDieu):
    pass


class SoSanhDieu(MotDieu):
    ngay_cu: Ngay = Field(description="YYYY-MM-DD, thường là ngày xảy ra vụ việc")
    ngay_moi: NgayHoacTrong = Field(None, description="YYYY-MM-DD; bỏ trống = hôm nay")


class MucLuc(BaseModel):
    bo_luat: BoLuat = Field(description="BLHS, BLTTHS, BLDS hoặc BLTTDS")
    chuong: str = Field("", description="một phần tên chương hoặc số La Mã, vd 'Chương XVI'")


# ---------- related.py ----------

class DieuLienQuan(MotDieu):
    pass


class DieuDiKem(MotDieu):
    loai_an: Literal["hinh_su", "dan_su"] | None = Field(
        None, description="chỉ tính trên án hình sự hoặc án dân sự; bỏ trống = cả hai")


# ---------- guidance.py ----------

class TimVanBanHuongDan(BaseModel):
    truy_van: str = Field(description="vấn đề cần tìm hướng dẫn")
    so_ket_qua: int = Field(5, ge=1, le=15, description="số kết quả, tối đa 15")


class DocVanBanHuongDan(BaseModel):
    so_hieu: str = Field(description="số hiệu văn bản, vd 02/2018/NQ-HĐTP")
    dieu: SoDieuHoacTrong = Field(None, description="số Điều trong văn bản")


# ---------- calculate.py ----------

class TinhNgay(BaseModel):
    ngay_bat_dau: Ngay = Field(description="YYYY-MM-DD")
    so_luong: int = Field(0, description="số ngày / tuần / tháng / năm cần cộng")
    don_vi: Literal["ngay", "tuan", "thang", "nam"] = Field("ngay", description="đơn vị của so_luong")
    ngay_ket_thuc: NgayHoacTrong = Field(
        None, description="YYYY-MM-DD; có thì đếm số ngày giữa hai ngày thay vì cộng")


class TinhLai(BaseModel):
    so_tien: float = Field(description="tiền gốc")
    lai_suat_nam: float = Field(description="phần trăm mỗi năm, vd 10")
    tu_ngay: Ngay = Field(description="YYYY-MM-DD")
    den_ngay: Ngay = Field(description="YYYY-MM-DD")


# ---------- document.py ----------

class SoanVanBan(BaseModel):
    tieu_de: str = Field(description="tên văn bản, vd 'Đơn khởi kiện'")
    noi_dung: str = Field(description="toàn văn; dòng bắt đầu bằng '# ' là đề mục")
