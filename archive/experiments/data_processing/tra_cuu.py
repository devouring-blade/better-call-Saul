"""Hàm đọc kho cho tầng 2 (và dòng lệnh). Ngày dạng 'YYYY-MM-DD'; bỏ trống = hôm nay.

  lay_dieu(so_hieu, so_dieu, ngay)   bản của Điều có hiệu lực vào ngày đó (None: chưa có / hết hiệu lực / bãi bỏ)
  lich_su(so_hieu, so_dieu)          mọi bản của Điều theo thời gian (tu, den, nguon, cau_dan, noi_dung...)
  cac_dieu(ngay)                     mọi Điều của mọi bộ luật đang có hiệu lực vào ngày đó (để tầng 2 lập chỉ mục)
  huong_dan(so_hieu, so_dieu, ngay)  văn bản hướng dẫn Điều đó, đang có hiệu lực vào ngày đó
  van_ban(so_hieu)                   thông tin một văn bản (mọi bước)
"""
from __future__ import annotations

from datetime import date

from experiments.data_processing import kho


def _ngay(ngay: str | None) -> str:
    return ngay or date.today().isoformat()


def van_ban(so_hieu: str) -> dict | None:
    for b in ("b1_goc", "b2_sua_doi", "b3_huong_dan"):
        vb = kho.doc(b, so_hieu)
        if vb:
            return {k: v for k, v in vb.items() if k not in ("dieu", "lenh")} | {"het_hieu_luc": kho.het_hieu_luc_tu(so_hieu)}
    return None


def lich_su(so_hieu: str, so_dieu: str) -> list[dict]:
    return kho.lich_su(so_hieu)["dieu"].get(so_dieu, [])


def lay_dieu(so_hieu: str, so_dieu: str, ngay: str | None = None) -> dict | None:
    ngay = _ngay(ngay)
    ban = next((b for b in lich_su(so_hieu, so_dieu) if b["tu"] <= ngay and (b["den"] is None or ngay < b["den"])), None)
    return {"so_hieu": so_hieu, "so_dieu": so_dieu, **ban} if ban and not ban["bai_bo"] else None


def cac_dieu(ngay: str | None = None) -> list[dict]:
    ngay = _ngay(ngay)
    return [d for vb in kho.tat_ca("b1_goc") for so in kho.lich_su(vb["so_hieu"])["dieu"]
            if (d := lay_dieu(vb["so_hieu"], so, ngay))]


def huong_dan(so_hieu: str, so_dieu: str, ngay: str | None = None) -> list[dict]:
    ngay = _ngay(ngay)
    out = []
    for vb in kho.tat_ca("b3_huong_dan"):
        het = kho.het_hieu_luc_tu(vb["so_hieu"])
        if so_dieu in vb["huong_dan_cho"].get(so_hieu, []) and (vb["ngay_hieu_luc"] or "") <= ngay and not (het and het <= ngay):
            out.append({"so_hieu": vb["so_hieu"], "ten": vb["ten"], "ngay_hieu_luc": vb["ngay_hieu_luc"], "het_hieu_luc": het})
    return out
