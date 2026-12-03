"""Chuẩn hóa dòng văn bản và tính hash (đặc tả mục 3.1 và mục 2)."""
from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import date

# Ký tự nhìn giống nhau nhưng khác mã: Ð (Eth) -> Đ, khoảng trắng đặc biệt -> space.
_THAY_KY_TU = {
    "Ð": "Đ",  # Ð -> Đ
    "ð": "đ",  # ð -> đ
    " ": " ", "\t": " ", " ": " ", " ": " ", " ": " ",
    "​": "", "﻿": "", "­": "",
}
_BANG_THAY = str.maketrans(_THAY_KY_TU)
_NHIEU_KHOANG_TRANG = re.compile(r" {2,}")
_DONG_SO_TRANG = re.compile(r"^\d+$")
_DONG_CONG_BAO = re.compile(r"^CÔNG BÁO/Số .*$")
_DONG_GACH = re.compile(r"^[_\-–—=.*\s]{4,}$")  # dòng gạch trang trí


def chuan_hoa_dong(s: str) -> str:
    """Bước 1-2 của 3.1: NFC, thay khoảng trắng đặc biệt, gộp khoảng trắng, cắt hai đầu."""
    s = unicodedata.normalize("NFC", s).translate(_BANG_THAY)
    return _NHIEU_KHOANG_TRANG.sub(" ", s).strip()


def la_dong_rac(s: str) -> bool:
    """Bước 4 của 3.1: dòng rác của trang PDF."""
    return bool(_DONG_SO_TRANG.match(s) or _DONG_CONG_BAO.match(s) or _DONG_GACH.match(s))


def chuan_hoa_cac_dong(dong: list[str]) -> list[str]:
    """Áp 3.1 cho danh sách dòng: chuẩn hóa, bỏ dòng rỗng, bỏ dòng rác."""
    out = []
    for d in dong:
        s = chuan_hoa_dong(d)
        if s and not la_dong_rac(s):
            out.append(s)
    return out


def chuan_hoa(noi_dung: str) -> str:
    """chuan_hoa(noi_dung) dùng cho hash và so sánh: bước 1-3 cho từng dòng, nối bằng \\n."""
    return "\n".join(s for s in (chuan_hoa_dong(d) for d in noi_dung.split("\n")) if s)


def tinh_hash(so_hieu: str, so_dieu: str, loai: str, valid_from: date, noi_dung: str) -> str:
    s = "|".join([so_hieu, so_dieu, loai, valid_from.isoformat(), chuan_hoa(noi_dung)])
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


# --- Chỉ dùng khi so sánh với VBHN (pipeline E), không dùng khi lưu ---
_CHU_THICH = re.compile(r"\[\d+\]")
_NGOAC = str.maketrans({"“": '"', "”": '"', "„": '"', "‘": "'", "’": "'"})


def bo_chu_thich(s: str) -> str:
    """Xóa ký hiệu chú thích dạng [12] mà VBHN chèn vào chữ."""
    return _NHIEU_KHOANG_TRANG.sub(" ", _CHU_THICH.sub("", s)).replace(" .", ".").replace(" ,", ",").strip()


def chuan_hoa_so_sanh(s: str) -> str:
    """Chuẩn hóa mạnh hơn để so: thống nhất dấu ngoặc kép, bỏ chú thích."""
    return chuan_hoa(bo_chu_thich(s).translate(_NGOAC))


_DAU_THANH = {"̀", "́", "̃", "̉", "̣"}


def _khoa_tu(tu: str) -> str:
    """Từ -> (chữ không dấu thanh, các dấu thanh): 'tuý' và 'túy' cho cùng một khóa."""
    nfd = unicodedata.normalize("NFD", tu)
    thanh = "".join(sorted(c for c in nfd if c in _DAU_THANH))
    goc = unicodedata.normalize("NFC", "".join(c for c in nfd if c not in _DAU_THANH))
    # i / y cuối âm tiết sau phụ âm là hai cách viết cùng một từ: "sỹ quan" = "sĩ quan", "kỹ" = "kĩ" ("quý" giữ nguyên).
    goc = re.sub(r"(?<=[bcdđghklmnprstvx])y$", "i", goc)
    return goc + ("#" + thanh if thanh else "")


def khoa_bien_tap(s: str) -> str:
    """Khóa so sánh lỏng: bỏ qua viết hoa, vị trí dấu thanh, dấu câu cuối dòng.
    Hai văn bản cùng khóa chỉ khác nhau về biên tập (kỹ thuật trình bày), không khác nội dung."""
    out = []
    for dong in chuan_hoa_so_sanh(s).lower().split("\n"):
        dong = re.sub(r"[.;,:]+$", "", dong.strip())
        out.append(" ".join(_khoa_tu(re.sub(r"[.;,:]+$", "", t)) for t in dong.split()))
    return " ".join(out)  # bỏ qua cả khác biệt ngắt đoạn
