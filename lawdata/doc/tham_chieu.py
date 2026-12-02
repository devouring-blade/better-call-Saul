"""Bộ bắt tham chiếu (đặc tả 6.1): tìm mọi chỗ văn bản nhắc tới Điều của bộ luật hoặc của luật sửa đổi.

Ví dụ: "khoản 1 Điều 468 của Bộ luật Dân sự" -> {so_hieu: 91/2015/QH13, so_dieu: 468, khoan: 1, diem: None}
Bí danh: "... Bộ luật Hình sự số 100/2015/QH13 ... (sau đây viết tắt là Bộ luật Hình sự)" hoặc "(sau đây gọi tắt
là BLHS)" được thay bằng tên đầy đủ trước khi quét.
"""
from __future__ import annotations

import re

from lawdata.doc import vi_tri as VT
from lawdata.doc.ten_bo_luat import MAC_DINH, theo_so_hoac_nam

TEN_LUAT = re.compile(
    r"(?:Bộ luật (?P<ten>Tố tụng hình sự|Tố tụng dân sự|Hình sự|Dân sự)(?P<cu>\s+(?:năm|số)\s+(?:1999|2003|2004|15/1999|19/2003|24/2004|33/2005))?"
    r"(?:\s+số\s+(?P<so_bl>\d+/\d{4}/QH\d+)|\s+năm\s+(?P<nam>\d{4}))?"
    r"|Luật (?:số )?(?P<so>\d+/\d{4}/QH\d+))", re.IGNORECASE)
BI_DANH = re.compile(
    r"(?P<day_du>Bộ luật (?:Tố tụng hình sự|Tố tụng dân sự|Hình sự|Dân sự))[^()]{0,250}?"
    r"\(sau đây (?:gọi tắt là|gọi là|viết tắt là)\s+(?P<bi_danh>[^)]+)\)", re.IGNORECASE)
_TU_VI_TRI = {"điểm", "khoản", "điều", "các", "và", "những", "đoạn"}
_RE_KY_HIEU = re.compile(r"^(?:\d+[a-zđ]?|[a-zđ]\d*)[,;]?$")


def _vi_tri_truoc(s: str, ket_thuc: int) -> str | None:
    """Lấy cụm vị trí đứng ngay trước tên luật: đi lùi qua các từ điểm/khoản/Điều/số/và/,"""
    tu = s[:ket_thuc].split()
    while tu and tu[-1].lower() in ("của", "tại", "theo", "quy", "định"):
        if tu[-1].lower() in ("quy", "định"):
            return None
        tu.pop()
    gom = []
    while tu:
        t = tu[-1]
        tl = t.lower().rstrip(",;")
        if tl in _TU_VI_TRI or _RE_KY_HIEU.match(t.lower()):
            gom.append(tu.pop())
        else:
            break
    gom.reverse()
    # bỏ từ nối thừa ở đầu
    while gom and gom[0].lower() in ("và", "các", "những"):
        if gom[0].lower() in ("các", "những"):
            break
        gom.pop(0)
    cum = " ".join(gom).strip(" ,;")
    if not re.search(r"(?i)\bđiều\b", cum):
        return None
    return cum


def bang_bi_danh(s: str) -> dict[str, str]:
    out = {}
    for m in BI_DANH.finditer(s):
        bd = m.group("bi_danh").strip().strip("“”\"")
        if bd and bd.lower() != m.group("day_du").lower():
            out[bd] = m.group("day_du")
    return out


def bat_tham_chieu(s: str, ten: dict[str, str] = MAC_DINH) -> list[dict]:
    """Trả danh sách {so_hieu, so_dieu, khoan, diem} không trùng, theo thứ tự xuất hiện. ten: bang_cua_van_ban()."""
    for bd, day_du in sorted(bang_bi_danh(s).items(), key=lambda kv: -len(kv[0])):
        s = re.sub(rf"(?<![\wđ]){re.escape(bd)}(?![\wđ])", day_du, s)
    out, da_co = [], set()
    for m in TEN_LUAT.finditer(s):
        if m.group("cu"):
            continue  # bộ luật cũ (1999, 2003, 2004) không thuộc phạm vi
        so_hieu = (theo_so_hoac_nam(m.group("ten"), m.group("so_bl"), m.group("nam"), ten) if m.group("ten")
                   else m.group("so"))
        cum = _vi_tri_truoc(s, m.start())
        if not cum:
            continue
        try:
            ds = VT.phan_tich(cum)
        except VT.LoiViTri:
            continue
        for x in ds:
            if not x.get("so_dieu"):
                continue
            k = (so_hieu, x["so_dieu"], x.get("khoan"), x.get("diem"))
            if k not in da_co:
                da_co.add(k)
                out.append({"so_hieu": so_hieu, "so_dieu": x["so_dieu"], "khoan": x.get("khoan"), "diem": x.get("diem")})
    return out
