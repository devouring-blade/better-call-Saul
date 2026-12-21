"""Văn bản viết "Bộ luật Hình sự" thì là bộ luật số nào? (bộ luật cũ và bộ luật mới thay nó cùng một tên)

Thứ tự xét: số hiệu viết ngay sau tên -> năm viết ngay sau tên -> số hiệu văn bản đó đã nêu cho tên này ở chỗ khác
-> bộ luật đang có hiệu lực khi văn bản được ban hành (bộ luật mới lấy từ kho bước 1).
"""
from __future__ import annotations

import re

BO_LUAT = {
    "100/2015/QH13": "Bộ luật Hình sự",
    "101/2015/QH13": "Bộ luật Tố tụng hình sự",
    "91/2015/QH13": "Bộ luật Dân sự",
    "92/2015/QH13": "Bộ luật Tố tụng dân sự",
}
# Tên viết thường, không có chữ "Bộ luật" -> số hiệu bộ luật ban đầu
MAC_DINH = {ten.removeprefix("Bộ luật ").lower(): so for so, ten in BO_LUAT.items()}
_TEN = "Tố tụng hình sự|Tố tụng dân sự|Hình sự|Dân sự"
RE_NEU_SO = re.compile(rf"Bộ luật (?P<ten>{_TEN}) số (?P<so>\d+/\d{{4}}/QH\d+)", re.IGNORECASE)


def _bo_luat_trong_kho() -> dict[str, dict]:
    """Số hiệu -> {ten, ngay_hieu_luc} của 4 bộ luật ban đầu và bộ luật đã nạp ở bước 1."""
    from experiments.data_processing import kho
    out = {so: {"ten": ten, "ngay_hieu_luc": None} for so, ten in BO_LUAT.items()}
    for vb in kho.tat_ca("b1_goc"):
        out[vb["so_hieu"]] = {"ten": vb.get("ten") or "", "ngay_hieu_luc": vb.get("ngay_hieu_luc")}
    return out


def theo_so_hoac_nam(ten: str, so: str | None, nam: str | None, bang: dict[str, str]) -> str:
    """Số hiệu của một chỗ nhắc tên: có số thì lấy số, có năm thì tìm theo năm, không thì tra bảng của văn bản."""
    if so:
        return so
    if nam:
        for sh, x in _bo_luat_trong_kho().items():
            if x["ten"].lower() == f"bộ luật {ten.lower()}" and sh.split("/")[1] == nam:
                return sh
    return bang[ten.lower()]


def bang_cua_van_ban(dong: list[str]) -> dict[str, str]:
    """{tên: số hiệu} dùng cho các chỗ trong văn bản chỉ viết tên bộ luật."""
    bang = dict(MAC_DINH)
    from experiments.data_processing.b2_sua_doi.hieu_cau.hieu_luc import doc_ngay_ban_hanh
    ban_hanh = doc_ngay_ban_hanh(dong)
    ds = _bo_luat_trong_kho()
    for so, x in ds.items():
        ten = x["ten"].removeprefix("Bộ luật ").lower()
        if so not in BO_LUAT and ten in MAC_DINH and ban_hanh and x["ngay_hieu_luc"] \
                and x["ngay_hieu_luc"] <= ban_hanh.isoformat():
            bang[ten] = so
    neu = {}
    for s in dong:
        for m in RE_NEU_SO.finditer(s):
            if m.group("so") in ds:
                neu.setdefault(m.group("ten").lower(), m.group("so"))
    return bang | neu
