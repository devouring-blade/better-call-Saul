"""Tra cứu kho: các hàm mà phần truy xuất và agent trả lời gọi.

  lay_dieu()   bản của một Điều có hiệu lực vào một ngày
  lich_su()    mọi bản của một Điều
  cac_dieu()   mọi Điều có hiệu lực vào một ngày
  huong_dan()  các văn bản hướng dẫn một Điều
"""
from __future__ import annotations

from datetime import date

from law_builder.store.files import HUONG_DAN, KHO, doc, tat_ca


def tai_ngay(dieu: dict[str, list[dict]], ngay: str) -> dict[str, dict]:
    """{số Điều: chunk} đang có hiệu lực vào ngày 'YYYY-MM-DD'."""
    ket = {}
    for so, cac_ban in dieu.items():
        for c in cac_ban:
            trong_khoang = c["tu"] <= ngay and (c["den"] is None or ngay < c["den"])
            if trong_khoang and not c.get("bai_bo"):
                ket[so] = c
    return ket


def hom_nay() -> str:
    return date.today().isoformat()


def lich_su(bo_luat: str, so_dieu: str) -> list[dict]:
    """Mọi chunk của một Điều theo thời gian."""
    bo = doc(KHO, bo_luat)
    return bo["dieu"].get(so_dieu, []) if bo else []


def lay_dieu(bo_luat: str, so_dieu: str, ngay: str | None = None) -> dict | None:
    """Chunk của Điều có hiệu lực vào ngày đó, bỏ trống = hôm nay (None: chưa có, đã bãi bỏ)."""
    c = tai_ngay({so_dieu: lich_su(bo_luat, so_dieu)}, ngay or hom_nay()).get(so_dieu)
    if not c:
        return c
    return {"so_hieu": bo_luat, "so_dieu": so_dieu, **c}


def cac_dieu(ngay: str | None = None) -> list[dict]:
    """Mọi Điều của mọi bộ luật đang có hiệu lực vào ngày đó (để lập chỉ mục truy xuất)."""
    ket = []
    for bo in tat_ca(KHO):
        for so, c in tai_ngay(bo["dieu"], ngay or hom_nay()).items():
            ket.append({"so_hieu": bo["so_hieu"], "so_dieu": so, **c})
    return ket


def huong_dan(bo_luat: str, so_dieu: str, ngay: str | None = None) -> list[dict]:
    """Văn bản hướng dẫn Điều đó, đã có hiệu lực vào ngày đó."""
    ngay = ngay or hom_nay()
    ket = []
    for vb in tat_ca(HUONG_DAN):
        co_huong_dan = so_dieu in vb["huong_dan_cho"].get(bo_luat, [])
        if co_huong_dan and (vb["ngay_hieu_luc"] or "") <= ngay:
            ket.append({"so_hieu": vb["so_hieu"], "ten": vb["ten"], "ngay_hieu_luc": vb["ngay_hieu_luc"]})
    return ket
