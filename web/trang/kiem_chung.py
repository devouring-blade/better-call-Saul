"""Benchmark VBHN và chấm liên kết hướng dẫn."""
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


@router.get("/lien-ket", response_class=HTMLResponse)
def trang_lien_ket(request: Request, thong_bao: str = ""):
    from lawdata.kiem_chung import lien_ket as LK
    from lawdata.truy_van import truy_van as TV
    da_xem = LK.doc_da_xem()
    with db.ket_noi() as conn:
        kq = LK.cham(conn)
        ds = LK.mau(LK.tat_ca_lien_ket(conn))
        noi_dung_hd = {}
        for x in ds:
            h, t = x["huong_dan"], x["dich"]
            if h["hash"] not in noi_dung_hd:
                noi_dung_hd[h["hash"]] = conn.execute("SELECT noi_dung FROM huong_dan WHERE hash=%s", (h["hash"],)).fetchone()["noi_dung"]
            # bản Điều luật tại ngày hướng dẫn có hiệu lực; chưa có (C03) thì bản hiện hành
            d = TV.lay_dieu(conn, t["so_hieu"], str(t["so_dieu"]), h["valid_from"])                 or TV.lay_dieu(conn, t["so_hieu"], str(t["so_dieu"]))
            x["dieu_luat"] = d
            x["noi_dung_hd"] = noi_dung_hd[h["hash"]]
            x["mo_ta"] = LK.mo_ta_dich(t)
            x["kl"] = da_xem.get(x["khoa"])
    return tpl.TemplateResponse(request, "lien_ket.html", {"kq": kq, "ds": ds, "thong_bao": thong_bao})


@router.post("/lien-ket")
def ghi_lien_ket(khoa: str = Form(...), ket_luan: str = Form(""), ghi_chu: str = Form("")):
    from lawdata.kiem_chung import lien_ket as LK
    LK.ghi_ket_luan(khoa, ket_luan, NGUOI_DUYET, ghi_chu)
    tb = "Đã lưu." if ket_luan else "Đã xóa kết luận."
    return RedirectResponse(f"/lien-ket?thong_bao={quote(tb)}#k-{quote(khoa, safe='')}", status_code=303)


@router.get("/benchmark", response_class=HTMLResponse)
def benchmark(request: Request, vbhn: str = "", xem: str = "", thong_bao: str = ""):
    """Benchmark VBHN: mỗi VBHN một dòng (bấm Đối chiếu để chấm lại); chọn một VBHN để xem từng Điều chưa khớp,
    mở ra thấy nguyên văn bản kho và bản VBHN cạnh nhau. xem=da_sua: các chỗ đã sửa trực tiếp trong file nguồn."""
    from lawdata.kiem_chung import ra_soat as RS
    from lawdata.kiem_chung import sua_chinh_ta as SC
    ctx = {"vbhn": vbhn, "xem": xem, "thong_bao": thong_bao, "ket_luan": RS.KET_LUAN, "so_da_sua": len(SC.danh_sach())}
    if xem == "da_sua":
        ctx["da_sua"] = SC.da_sua()
        for x in ctx["da_sua"]:
            x["bang"] = diff_hai_cot(x["truoc"], x["sau"], "Trước khi sửa", "Sau khi sửa")
        return tpl.TemplateResponse(request, "benchmark.html", ctx)
    try:
        with db.ket_noi() as conn:
            ctx["tong_hop"] = RS.tong_hop(conn)
            ct = RS.chi_tiet(conn, vbhn) if vbhn else None
    except Exception as e:  # noqa: BLE001 — DB chưa tạo bảng
        ctx.update(tong_hop=[], loi=str(e))
        ct = None
    if ct:
        for h in ct["ds_khac"] + ct["ds_bien_tap"]:
            ve = f"Kho hệ thống (phiên bản từ {date.fromisoformat(h['tu_ngay']).strftime('%d/%m/%Y')})" if h.get("tu_ngay") else "Kho hệ thống"
            h["bang"] = diff_hai_cot(h.get("kho"), h.get("vbhn"), ve, f"Văn bản hợp nhất {vbhn}")
    ctx["ct"] = ct
    return tpl.TemplateResponse(request, "benchmark.html", ctx)


@router.post("/benchmark/doi-chieu")
def benchmark_doi_chieu(so_hieu: str = Form("")):
    """Chấm lại một VBHN (so_hieu) hoặc tất cả (so_hieu rỗng) trên DB đang mở."""
    from lawdata.kiem_chung.doi_chieu_vbhn import LoiVBHN, doi_chieu as dc
    ds = [config.tim("van_ban_hop_nhat", so_hieu)] if so_hieu else config.doc_nguon()["van_ban_hop_nhat"]
    tb = []
    with db.ket_noi() as conn:
        for cfg in ds:
            try:
                kq = dc(conn, cfg)
                tb.append(f"{cfg['so_hieu']}: khớp nội dung {kq['ti_le_noi_dung']:.2%}")
            except (LoiVBHN, FileNotFoundError) as e:
                tb.append(f"{cfg['so_hieu']}: không chấm được — {e}")
    dich = f"/benchmark?vbhn={quote(so_hieu)}&" if so_hieu else "/benchmark?"
    return RedirectResponse(dich + "thong_bao=" + quote(" · ".join(tb)), status_code=303)


@router.post("/benchmark/ket-luan")
def benchmark_ket_luan(vbhn: str = Form(...), bo_luat: str = Form(...), dieu: str = Form(...),
                       ket_luan: str = Form(""), ghi_chu: str = Form("")):
    from lawdata.kiem_chung import ra_soat as RS
    RS.ghi_ket_luan(bo_luat, dieu, ket_luan, ghi_chu)
    tb = f"Đã lưu kết luận cho Điều {dieu}." if ket_luan else f"Đã xóa kết luận của Điều {dieu}."
    return RedirectResponse(f"/benchmark?vbhn={quote(vbhn)}&thong_bao={quote(tb)}#d-{dieu}", status_code=303)


@router.get("/doi-chieu")
@router.get("/ra-soat")
def _trang_cu():
    return RedirectResponse("/benchmark", status_code=301)
