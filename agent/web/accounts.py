"""Tài khoản: đăng ký, đăng nhập, đăng xuất, đổi mật khẩu. Đăng nhập xong trình duyệt giữ mã phiên trong cookie "phien";
các đường dẫn khác dùng nguoi_dung() để biết ai đang gọi."""
from __future__ import annotations

import re

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response

from agent import db
from agent.web.schemas import DoiMatKhau, TaiKhoan

TEN_HOP_LE = re.compile(r"[A-Za-z0-9_.-]{3,30}")
duong = APIRouter(prefix="/api")


def nguoi_dung(phien: str | None = Cookie(None)) -> dict:
    """{"id", "ten"} của người đang gọi; chưa đăng nhập thì trả lỗi 401."""
    nguoi = db.nguoi_cua_phien(phien)
    if not nguoi:
        raise HTTPException(401, "chưa đăng nhập")
    return nguoi


def _kiem_do_dai(mat_khau: str) -> None:
    if len(mat_khau) < 8:
        raise HTTPException(400, "Mật khẩu cần ít nhất 8 ký tự")


def _mo_phien(tra: Response, nguoi: int, ten: str) -> dict:
    tra.set_cookie("phien", db.mo_phien(nguoi), max_age=db.HAN_PHIEN, httponly=True, samesite="lax")
    return {"ten": ten}


@duong.post("/dang-ky")
def dang_ky(t: TaiKhoan, tra: Response):
    if not TEN_HOP_LE.fullmatch(t.ten):
        raise HTTPException(400, "Tên đăng nhập gồm 3-30 chữ cái không dấu, chữ số hoặc dấu _ . -")
    _kiem_do_dai(t.mat_khau)
    nguoi = db.dang_ky(t.ten, t.mat_khau)
    if nguoi is None:
        raise HTTPException(409, "Tên đăng nhập này đã có người dùng")
    return _mo_phien(tra, nguoi, t.ten)


@duong.post("/dang-nhap")
def dang_nhap(t: TaiKhoan, tra: Response):
    nguoi = db.kiem_mat_khau(t.ten, t.mat_khau)
    if nguoi is None:
        raise HTTPException(401, "Sai tên đăng nhập hoặc mật khẩu")
    return _mo_phien(tra, nguoi, t.ten)


@duong.post("/dang-xuat")
def dang_xuat(tra: Response, phien: str | None = Cookie(None)):
    if phien:
        db.dong_phien(phien)
    tra.delete_cookie("phien")
    return {"ok": True}


@duong.post("/doi-mat-khau")
def doi_mat_khau(d: DoiMatKhau, tra: Response, nguoi: dict = Depends(nguoi_dung)):
    if db.kiem_mat_khau(nguoi["ten"], d.mat_khau_cu) is None:
        raise HTTPException(401, "Mật khẩu hiện tại không đúng")
    _kiem_do_dai(d.mat_khau_moi)
    db.doi_mat_khau(nguoi["id"], d.mat_khau_moi)                         # mọi phiên cũ bị đóng
    return _mo_phien(tra, nguoi["id"], nguoi["ten"])                     # mở phiên mới cho trình duyệt này


@duong.get("/toi")
def toi(nguoi: dict = Depends(nguoi_dung)):
    return {"ten": nguoi["ten"]}
