"""Trang Tổng quan và nút chạy lệnh nạp (/ , /chay)."""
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


def _chay(ham, *args) -> str:
    """Chạy một lệnh CLI và gom output để hiện trên trang."""
    buf = io.StringIO()
    with redirect_stdout(buf):
        try:
            ham(list(args))
        except SystemExit:
            pass
        except Exception as e:  # noqa: BLE001
            print(f"LỖI: {type(e).__name__}: {e}")
    return buf.getvalue()


@router.get("/", response_class=HTMLResponse)
def tong_quan(request: Request):
    from lawdata.cong.chung import danh_sach
    so_dong = quan_tri.dem_dong()
    chua_tao = any(v < 0 for v in so_dong.values())
    bo_luat, vb, nq, tk_xn, day_du = {}, {}, {}, None, None
    if not chua_tao:
        with db.ket_noi() as conn:
            bo_luat = {r["so_hieu"]: r for r in conn.execute(
                "SELECT b.so_hieu, b.ten, b.ngay_hieu_luc, (SELECT count(*) FROM dieu_luat d WHERE d.so_hieu=b.so_hieu) AS n"
                " FROM bo_luat b").fetchall()}
            vb = {r["so_hieu"]: r for r in conn.execute(
                "SELECT v.so_hieu, v.trang_thai_xu_ly,"
                " (SELECT count(*) FROM chi_dan c WHERE c.so_hieu_nguon=v.so_hieu AND NOT c.la_cha) AS n_cd,"
                " (SELECT count(*) FROM chi_dan c WHERE c.so_hieu_nguon=v.so_hieu AND c.trang_thai IN ('khong_nhan_dien','loi')) AS n_loi,"
                " (SELECT count(*) FROM de_xuat x WHERE x.so_hieu_nguon=v.so_hieu AND x.trang_thai='cho_duyet') AS n_cho"
                " FROM van_ban_sua_doi v").fetchall()}
            nq = {r["so_hieu"]: r for r in conn.execute(
                "SELECT n.so_hieu, n.trang_thai_xu_ly,"
                " (SELECT count(*) FROM de_xuat x WHERE x.so_hieu_nguon=n.so_hieu AND x.trang_thai='cho_duyet') AS n_cho"
                " FROM nghi_quyet_hdtp n").fetchall()}
            from lawdata.duyet import xac_nhan as XN
            from lawdata.kiem_chung import do_day_du as DD
            tk_xn = XN.thong_ke(conn)
            day_du = {"vbhn": DD.tu_vbhn(conn, DD._da_khai_bao()), "data_raw": DD.tu_data_raw(),
                      "so_tra": DD.tu_so_tra(DD.hom_nay())}
    return tpl.TemplateResponse(request, "tong_quan.html", {
        "so_dong": so_dong, "chua_tao": chua_tao, "cfg_bo_luat": config.doc_nguon()["bo_luat"],
        "bo_luat": bo_luat, "ds_vb": danh_sach(), "ds_nq_sua": danh_sach("nghi_quyet_hdtp_sua_doi"), "vb": vb, "nq": nq,
        "cfg_nq": config.doc_nguon()["nghi_quyet_hdtp"], "cfg_vbhn": config.doc_nguon()["van_ban_hop_nhat"],
        "nguoi": _nguoi(request), "tk_xn": tk_xn, "day_du": day_du})


@router.post("/chay", response_class=HTMLResponse)
def chay(request: Request, lenh: str = Form(...), so_hieu: str = Form(""), xem_truoc: str = Form(""),
         dong_y: str = Form("")):
    from lawdata import dung_lai
    from lawdata.cong import chung
    from lawdata.truy_van import job_trang_thai
    # Nút nạp trên trang Tổng quan -> cổng nạp (lawdata/cong/chung.py), cùng hàm với lệnh python -m lawdata.cong
    cong = {"nap_bo_luat": "bo_luat", "xu_ly_sua_doi": "sua_doi", "nap_hdtp": "huong_dan"}.get(lenh)
    if cong == "sua_doi" and any(v["so_hieu"] == so_hieu for v in config.doc_nguon().get("nghi_quyet_hdtp_sua_doi") or []):
        cong = "huong_dan"  # nghị quyết sửa nghị quyết đi qua cổng hướng dẫn
    if lenh == "tao_bang":
        out = _chay(quan_tri.main, "tao_bang")
    elif cong:
        def _nap(_args):
            try:
                return chung.nap(cong, so_hieu, tat_ca=not so_hieu, xem_truoc=bool(xem_truoc))
            except chung.LoiCong as e:
                print(f"LỖI: {e}")
        out = _chay(_nap)
    elif lenh == "job_trang_thai":
        out = _chay(job_trang_thai.main)
    elif lenh == "dung_lai":
        out = _chay(dung_lai.main, "--dong-y") if dong_y else "Chưa đánh dấu xác nhận nên không dựng lại."
    elif lenh == "dung_lai_tiep":
        out = _chay(dung_lai.main, "--tiep")
    else:
        out = f"Lệnh không hỗ trợ: {lenh}"
    return tpl.TemplateResponse(request, "ket_qua_lenh.html", {"lenh": lenh, "so_hieu": so_hieu, "out": out,
                                                                "xem_truoc": bool(xem_truoc)})
