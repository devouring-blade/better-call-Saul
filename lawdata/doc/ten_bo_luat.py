"""Văn bản viết "Bộ luật Hình sự" thì là bộ luật số nào? (bộ luật cũ và bộ luật mới thay nó cùng một tên)

Thứ tự xét: số hiệu viết ngay sau tên -> năm viết ngay sau tên -> số hiệu văn bản đó đã nêu cho tên này ở chỗ khác
-> bộ luật đang có hiệu lực khi văn bản được ban hành.
"""
from __future__ import annotations

import re
from datetime import date
from functools import lru_cache

from lawdata.doc.doc_file import doc_dong
from lawdata.kho import config

# Tên viết thường, không có chữ "Bộ luật" -> số hiệu bộ luật ban đầu
MAC_DINH = {ten.removeprefix("Bộ luật ").lower(): so for so, (ten, _) in config.BO_LUAT.items()}
_TEN = "Tố tụng hình sự|Tố tụng dân sự|Hình sự|Dân sự"
RE_NEU_SO = re.compile(rf"Bộ luật (?P<ten>{_TEN}) số (?P<so>\d+/\d{{4}}/QH\d+)", re.IGNORECASE)
RE_HIEU_LUC = re.compile(r"^(?:\d+\. )?Bộ luật này có hiệu lực (?:thi hành )?(?:kể )?từ ngày "
                         r"(?P<d>\d{1,2}) tháng (?P<m>\d{1,2}) năm (?P<y>\d{4})")


def ten_bo_luat(dong: list[str]) -> str | None:
    """Tên đọc ở tiêu đề: 'BỘ LUẬT' / 'HÌNH SỰ' -> 'Bộ luật Hình sự'. Không phải bộ luật trong phạm vi -> None."""
    dau = " ".join(s for s in dong[:15] if s.isupper())
    m = re.search(rf"(?:^| )BỘ LUẬT ({_TEN.upper()})(?: |$)", dau)
    return f"Bộ luật {m.group(1).capitalize()}" if m and "SỬA ĐỔI" not in dau else None


def ngay_hieu_luc(dong: list[str]) -> date | None:
    for s in reversed(dong):
        m = RE_HIEU_LUC.match(s)
        if m:
            return date(int(m.group("y")), int(m.group("m")), int(m.group("d")))
    return None


@lru_cache(maxsize=None)
def _ngay_tu_file(file: str) -> date | None:
    return ngay_hieu_luc(doc_dong(config.duong_dan(file)))


def theo_so_hoac_nam(ten: str, so: str | None, nam: str | None, bang: dict[str, str]) -> str:
    """Số hiệu của một chỗ nhắc tên: có số thì lấy số, có năm thì tìm theo năm, không thì tra bảng của văn bản."""
    if so:
        return so
    if nam:
        for sh, (t, _) in config.bo_luat().items():
            if t.lower() == f"bộ luật {ten.lower()}" and sh.split("/")[1] == nam:
                return sh
    return bang[ten.lower()]


def bang_cua_van_ban(dong: list[str]) -> dict[str, str]:
    """{tên: số hiệu} dùng cho các chỗ trong văn bản chỉ viết tên bộ luật."""
    bang = dict(MAC_DINH)
    moi = [b for b in config.doc_nguon().get("bo_luat") or [] if b["so_hieu"] not in config.BO_LUAT]
    if not moi:
        return bang
    from lawdata.doc.hieu_luc import doc_ngay_ban_hanh
    ban_hanh = doc_ngay_ban_hanh(dong)
    for b in moi:
        hl = _ngay_tu_file(b["file"])
        if ban_hanh and hl and hl <= ban_hanh:
            bang[b["ten"].removeprefix("Bộ luật ").lower()] = b["so_hieu"]
    neu = {}
    for s in dong:
        for m in RE_NEU_SO.finditer(s):
            if m.group("so") in config.bo_luat():
                neu.setdefault(m.group("ten").lower(), m.group("so"))
    return bang | neu
