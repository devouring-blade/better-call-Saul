"""Văn bản hướng dẫn (nghị quyết HĐTP, nghị định, thông tư...): hướng dẫn những Điều nào của bộ luật nào.

Đọc các cụm "Điều 51 của Bộ luật Hình sự", "Điều 66 và Điều 106 của Bộ luật Hình sự số 100/2015/QH13",
"khoản 3 Điều 7 Bộ luật hình sự". Tên bộ luật -> số hiệu: số viết ngay sau tên; không có thì bộ luật cùng tên
trong kho đang có hiệu lực ngày văn bản hướng dẫn ban hành.
"""
from __future__ import annotations

import re

RE_TEN = re.compile(r"Bộ luật (Tố tụng hình sự|Tố tụng dân sự|Hình sự|Dân sự|Lao động)(?: số (\d+/\d{4}/QH\d+)| năm (\d{4}))?", re.I)
RE_DIEU = re.compile(r"\b(?:các )?[Đđ]iều (\d+[a-zđ]?(?:\s*(?:,|và)\s*\d+[a-zđ]?)*)")
RE_NGAT = re.compile(r"[.;]\s|Nghị quyết|Luật (?!sửa)|Bộ luật|Pháp lệnh|Nghị định")


def _chon_bo_luat(ten: str, so: str | None, nam: str | None, ngay: str | None, cac_bo_luat: list[dict]) -> str | None:
    if so:
        return so
    cung_ten = [b for b in cac_bo_luat if (b["ten"] or "").lower() == f"bộ luật {ten.lower()}"]
    if nam:
        cung_ten = [b for b in cung_ten if b["so_hieu"].split("/")[1] == nam] or cung_ten
    da_co = [b for b in cung_ten if not ngay or (b["ngay_hieu_luc"] or "") <= ngay] or cung_ten
    return max(da_co, key=lambda b: b["ngay_hieu_luc"] or "")["so_hieu"] if da_co else None


def lien_ket(vb: dict, cac_bo_luat: list[dict]) -> dict[str, list[str]]:
    """{số hiệu bộ luật: [số Điều được hướng dẫn]} đọc từ tên văn bản và toàn văn các Điều của nó."""
    out: dict[str, list[str]] = {}
    chu = [vb.get("ten") or ""] + [f"{d['tieu_de']}\n{d['noi_dung']}" for d in vb["dieu"]]
    for doan in chu:
        for s in doan.split("\n"):
            for m in RE_TEN.finditer(s):
                bl = _chon_bo_luat(m.group(1), m.group(2), m.group(3), vb.get("ngay_ban_hanh"), cac_bo_luat)
                if not bl:
                    continue
                # Các "Điều N" đứng ngay trước tên bộ luật, trong cùng một vế câu
                truoc = s[:m.start()]
                cat_o = max((x.end() for x in RE_NGAT.finditer(truoc)), default=0)
                for x in RE_DIEU.finditer(truoc[cat_o:]):
                    for so in re.split(r"\s*(?:,|và)\s*", x.group(1)):
                        if so not in out.setdefault(bl, []):
                            out[bl].append(so)
    trong_kho = {b["so_hieu"] for b in cac_bo_luat}   # bỏ tham chiếu tới bộ luật cũ không có trong kho
    return {k: v for k, v in out.items() if v and k in trong_kho}
