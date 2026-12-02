"""Hàng chờ duyệt, đề xuất, xác nhận tự duyệt, chỉ dẫn và nhập tay, rà soát hướng dẫn."""
from __future__ import annotations

import argparse
import difflib
import html
import io
import json
import re
import sys
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markupsafe import Markup
from urllib.parse import quote
from lawdata.nen import config, db, quan_tri
from lawdata.truy_van import truy_van
from lawdata.doc import vi_tri as VT
from lawdata.duyet import duyet as D
from lawdata.nen.thoi_gian import hom_nay
from functools import lru_cache
from fastapi.responses import Response
from urllib.parse import quote
from web import van_ban_goc as VBG
from fastapi import APIRouter

from web.chung import *  # noqa: F401,F403
from web.chung import GOC, NGUOI_DUYET, _khoang, _nguoi, _tach_tu, _ten_nguoi_duyet, diff_dong, diff_hai_cot  # noqa: F401

router = APIRouter()


@router.get("/hang-cho", response_class=HTMLResponse)
def hang_cho(request: Request, nguon: str = "", bang: str = "", thong_bao: str = ""):
    sql = "SELECT * FROM de_xuat WHERE trang_thai='cho_duyet'"
    tham = []
    if nguon:
        sql += " AND so_hieu_nguon=%s"; tham.append(nguon)
    if bang:
        sql += " AND bang_dich=%s"; tham.append(bang)
    with db.ket_noi() as conn:
        ds = conn.execute(sql + " ORDER BY valid_from, id LIMIT 1000", tham).fetchall()
        nguon_ds = conn.execute("SELECT so_hieu_nguon, count(*) n FROM de_xuat WHERE trang_thai='cho_duyet'"
                                " GROUP BY 1 ORDER BY 1").fetchall()
    return tpl.TemplateResponse(request, "hang_cho.html", {"ds": ds, "nguon": nguon, "nguon_ds": nguon_ds,
                                                            "thong_bao": thong_bao})


@router.post("/hang-cho/duyet")
async def duyet_hang_loat(request: Request):
    """Duyệt hàng loạt các đề xuất được tick (theo thứ tự ngày hiệu lực)."""
    form = await request.form()
    ids = sorted({int(x) for x in form.getlist("id")})
    nguon = form.get("nguon", "")
    ok, loi = 0, []
    with db.ket_noi() as conn:
        thu_tu = [r["id"] for r in conn.execute(
            "SELECT id FROM de_xuat WHERE id = ANY(%s) AND trang_thai='cho_duyet' ORDER BY valid_from, id",
            (ids,)).fetchall()] if ids else []
        for i in thu_tu:
            try:
                D.duyet(conn, i, NGUOI_DUYET)
                ok += 1
            except D.LoiDuyet as e:
                loi.append(f"#{i}: {e}")
    tb = (f"Đã duyệt {ok} đề xuất." + (f" Lỗi {len(loi)}: " + "; ".join(loi[:5]) if loi else "")) if ids else "Chưa chọn đề xuất nào."
    return RedirectResponse(f"/hang-cho?nguon={quote(nguon)}&thong_bao={quote(tb)}", status_code=303)


@router.get("/de-xuat/{id}", response_class=HTMLResponse)
def xem_de_xuat(request: Request, id: int, thong_bao: str = ""):
    with db.ket_noi() as conn:
        dx = conn.execute("SELECT * FROM de_xuat WHERE id=%s", (id,)).fetchone()
        if not dx:
            return HTMLResponse("Không có đề xuất này", 404)
        ke = conn.execute("SELECT id FROM de_xuat WHERE trang_thai='cho_duyet' AND so_hieu_nguon=%s AND id<>%s"
                          " ORDER BY valid_from, id LIMIT 1", (dx["so_hieu_nguon"], id)).fetchone()
    diff = diff_hai_cot(dx["noi_dung_cu"], dx["noi_dung_de_xuat"])
    td = diff_dong(dx["tieu_de_cu"] or "", dx["tieu_de_de_xuat"] or "") if dx["tieu_de_cu"] != dx["tieu_de_de_xuat"] else None
    return tpl.TemplateResponse(request, "de_xuat.html", {"dx": dx, "diff": diff, "td": td, "ke": ke,
                                                           "thong_bao": thong_bao, "nguoi": _nguoi(request),
                                                           "mo_ta": VT.mo_ta})


def _ke_tiep(conn, id: int):
    return conn.execute("SELECT x.id FROM de_xuat x JOIN de_xuat y ON y.id=%s WHERE x.trang_thai='cho_duyet'"
                        " AND x.id<>y.id AND x.so_hieu_nguon=y.so_hieu_nguon"
                        " ORDER BY x.valid_from, x.id LIMIT 1", (id,)).fetchone()


def _ve(id: int, tb: str, tiep: bool, ke) -> RedirectResponse:
    if tiep and ke and not tb.startswith("LỖI"):
        return RedirectResponse(f"/de-xuat/{ke['id']}?thong_bao={quote(tb)}", status_code=303)
    return RedirectResponse(f"/de-xuat/{id}?thong_bao={quote(tb)}", status_code=303)


@router.post("/de-xuat/{id}/duyet")
def duyet_de_xuat(id: int, tiep: str = Form("")):
    with db.ket_noi() as conn:
        try:
            D.duyet(conn, id, NGUOI_DUYET)
            tb = f"Đã duyệt #{id}."
        except D.LoiDuyet as e:
            tb = f"LỖI: {e}"
        ke = _ke_tiep(conn, id)
    return _ve(id, tb, bool(tiep), ke)


@router.post("/de-xuat/{id}/tu-choi")
def tu_choi_de_xuat(id: int, ly_do: str = Form(...), tiep: str = Form("")):
    with db.ket_noi() as conn:
        try:
            D.tu_choi(conn, id, NGUOI_DUYET, ly_do)
            tb = f"Đã từ chối #{id}."
        except D.LoiDuyet as e:
            tb = f"LỖI: {e}"
        ke = _ke_tiep(conn, id)
    return _ve(id, tb, bool(tiep), ke)


@router.get("/xac-nhan", response_class=HTMLResponse)
def trang_xac_nhan(request: Request, nguon: str = "", thong_bao: str = ""):
    from lawdata.duyet import xac_nhan as XN
    with db.ket_noi() as conn:
        tk = XN.thong_ke(conn)
        ds = XN.ds_de_xuat(conn, nguon)[:500]
        nhap_tay = XN.ds_nhap_tay(conn)
        nguon_ds = conn.execute("SELECT so_hieu_nguon, count(*) n FROM de_xuat WHERE trang_thai IN ('da_duyet','tu_choi')"
                                " AND nguoi_duyet = ANY(%s) GROUP BY 1 ORDER BY 1", (list(XN.NGUOI_TU_DONG),)).fetchall()
    return tpl.TemplateResponse(request, "xac_nhan.html", {"tk": tk, "ds": ds, "nhap_tay": nhap_tay, "nguon": nguon,
                                                            "nguon_ds": nguon_ds, "thong_bao": thong_bao})


@router.post("/xac-nhan")
async def xac_nhan_hang_loat(request: Request):
    from lawdata.duyet import xac_nhan as XN
    form = await request.form()
    ids = [int(x) for x in form.getlist("id")]
    cds = [int(x) for x in form.getlist("chi_dan")]
    ok, loi = 0, []
    with db.ket_noi() as conn:
        for i in ids:
            try:
                XN.xac_nhan(conn, i, NGUOI_DUYET); ok += 1
            except XN.LoiXacNhan as e:
                loi.append(f"#{i}: {e}")
        for i in cds:
            try:
                XN.xac_nhan_nhap_tay(conn, i, NGUOI_DUYET); ok += 1
            except XN.LoiXacNhan as e:
                loi.append(f"chỉ dẫn #{i}: {e}")
    tb = f"Đã xác nhận {ok} mục." + (f" LỖI {len(loi)}: " + "; ".join(loi[:5]) if loi else "")
    return RedirectResponse(f"/xac-nhan?nguon={quote(form.get('nguon', ''))}&thong_bao={quote(tb)}", status_code=303)


@router.post("/de-xuat/{id}/xac-nhan")
def xac_nhan_mot(id: int, ly_do: str = Form(""), khong_dong_y: str = Form("")):
    from lawdata.duyet import xac_nhan as XN
    with db.ket_noi() as conn:
        try:
            if khong_dong_y:
                XN.khong_dong_y(conn, id, NGUOI_DUYET, ly_do)
                tb = f"Đã lưu ý kiến không đồng ý với #{id}. Dựng lại kho (trang Tổng quan) để áp quyết định mới."
            else:
                XN.xac_nhan(conn, id, NGUOI_DUYET)
                tb = f"Đã xác nhận #{id}."
        except XN.LoiXacNhan as e:
            tb = f"LỖI: {e}"
        ke = conn.execute("SELECT x.id FROM de_xuat x JOIN de_xuat y ON y.id=%s WHERE x.nguoi_duyet = ANY(%s)"
                          " AND x.trang_thai IN ('da_duyet','tu_choi') AND x.so_hieu_nguon=y.so_hieu_nguon AND x.id<>y.id"
                          " ORDER BY x.valid_from, x.id LIMIT 1", (id, list(XN.NGUOI_TU_DONG))).fetchone()
    return _ve(id, tb, True, ke)


@router.get("/ra-soat-huong-dan", response_class=HTMLResponse)
def ra_soat_huong_dan(request: Request, thong_bao: str = ""):
    """Hướng dẫn / án lệ có Điều luật được trỏ tới đã bị sửa sau khi chúng ra đời: xem bản Điều luật trước và
    sau khi sửa, rồi bấm Đã rà soát."""
    from lawdata.duyet import ra_soat_huong_dan as R
    with db.ket_noi() as conn:
        R.tinh_lai(conn)
        ds = R.danh_sach(conn)
        da = conn.execute("SELECT so_hieu, so_dieu, da_ra_soat_den, nguoi_ra_soat, ngay_ra_soat, ghi_chu_ra_soat"
                          " FROM huong_dan WHERE ngay_ra_soat IS NOT NULL ORDER BY ngay_ra_soat DESC LIMIT 50").fetchall()
    for r in ds:
        for x in r["lan_sua"]:
            tr = x["ban_truoc"]
            x["bang"] = diff_hai_cot(tr["noi_dung"] if tr else None, x["ban_sau"],
                                     f"Điều {x['so_dieu']} trước lần sửa" + (f" (bản từ {tr['valid_from'].strftime('%d/%m/%Y')})" if tr else ""),
                                     f"Điều {x['so_dieu']} sau khi sửa (từ {x['valid_from'].strftime('%d/%m/%Y')})")
    return tpl.TemplateResponse(request, "ra_soat_huong_dan.html", {"ds": ds, "da": da, "thong_bao": thong_bao})


@router.post("/ra-soat-huong-dan")
async def ra_soat_huong_dan_luu(request: Request):
    from lawdata.duyet import ra_soat_huong_dan as R
    form = await request.form()
    chon = [form["mot"]] if form.get("mot") else form.getlist("chon")
    ghi_chu = str(form.get("ghi_chu") or "")
    n, loi = 0, []
    with db.ket_noi() as conn:
        for x in chon:
            bang, khoa = str(x).split("|", 1)
            try:
                R.da_ra_soat(conn, bang, khoa, _nguoi(request), ghi_chu)
                n += 1
            except ValueError as e:
                loi.append(str(e))
    tb = f"Đã ghi rà soát {n} mục." + (f" LỖI: {'; '.join(loi)}" if loi else "") if chon else "Chưa chọn mục nào."
    return RedirectResponse(f"/ra-soat-huong-dan?thong_bao={quote(tb)}", status_code=303)


@router.get("/chi-dan", response_class=HTMLResponse)
def chi_dan(request: Request, nguon: str, trang_thai: str = "", thong_bao: str = ""):
    sql = "SELECT * FROM chi_dan WHERE so_hieu_nguon=%s"
    tham = [nguon]
    if trang_thai:
        sql += " AND trang_thai=%s"; tham.append(trang_thai)
    with db.ket_noi() as conn:
        ds = conn.execute(sql + " ORDER BY thu_tu", tham).fetchall()
        vb = conn.execute("SELECT * FROM van_ban_sua_doi WHERE so_hieu=%s", (nguon,)).fetchone()
        tk = conn.execute("SELECT trang_thai, count(*) n FROM chi_dan WHERE so_hieu_nguon=%s AND NOT la_cha GROUP BY 1",
                          (nguon,)).fetchall()
    return tpl.TemplateResponse(request, "chi_dan.html", {"ds": ds, "nguon": nguon, "vb": vb, "tk": tk,
                                                           "trang_thai": trang_thai, "thong_bao": thong_bao,
                                                           "nguoi": _nguoi(request), "mo_ta": VT.mo_ta})


@router.get("/chi-dan/{id}/nhap-tay", response_class=HTMLResponse)
def form_nhap_tay(request: Request, id: int, loi: str = ""):
    with db.ket_noi() as conn:
        cd = conn.execute("SELECT * FROM chi_dan WHERE id=%s", (id,)).fetchone()
    return tpl.TemplateResponse(request, "nhap_tay.html", {"cd": cd, "loi": loi, "nguoi": _nguoi(request)})


@router.post("/chi-dan/{id}/nhap-tay")
def luu_nhap_tay(id: int, loai_lenh: str = Form(...), dich: str = Form(...),
                 cum_tu_cu: str = Form(""), cum_tu_moi: str = Form(""), ngu_canh_vi_tri: str = Form(""),
                 ngu_canh_cum_tu: str = Form(""), neo: str = Form(""), noi_dung: str = Form("")):
    try:
        ds_dich = VT.phan_tich(dich)
        lenh = {"loai_lenh": loai_lenh, "dich": ds_dich}
        if cum_tu_cu:
            lenh["cum_tu_cu"] = cum_tu_cu
        if cum_tu_moi or loai_lenh == "bo_cum_tu":
            lenh["cum_tu_moi"] = cum_tu_moi
        if ngu_canh_vi_tri:
            lenh["ngu_canh"] = {"vi_tri": ngu_canh_vi_tri, "cum_tu": ngu_canh_cum_tu or None}
        if noi_dung.strip():
            lenh["noi_dung"] = noi_dung.strip().replace("\r\n", "\n")
        if loai_lenh == "bo_sung":
            lenh["neo"] = VT.phan_tich(neo)[0] if neo.strip() else {"cuoi_cua": {}}
        with db.ket_noi() as conn:
            tk = D.nhap_tay(conn, id, [lenh], NGUOI_DUYET)
            nguon = conn.execute("SELECT so_hieu_nguon FROM chi_dan WHERE id=%s", (id,)).fetchone()["so_hieu_nguon"]
    except (D.LoiDuyet, VT.LoiViTri, ValueError) as e:
        return RedirectResponse(f"/chi-dan/{id}/nhap-tay?loi={e}", status_code=303)
    return RedirectResponse(f"/chi-dan?nguon={nguon}&thong_bao=Đã lưu lệnh nhập tay; sinh đề xuất: {tk}", status_code=303)


@router.post("/chi-dan/{id}/tu-choi")
def tu_choi_cd(id: int, ly_do: str = Form(...)):
    with db.ket_noi() as conn:
        nguon = conn.execute("SELECT so_hieu_nguon FROM chi_dan WHERE id=%s", (id,)).fetchone()["so_hieu_nguon"]
        D.tu_choi_chi_dan(conn, id, ly_do)
    return RedirectResponse(f"/chi-dan?nguon={nguon}&thong_bao=Đã từ chối chỉ dẫn #{id}", status_code=303)
