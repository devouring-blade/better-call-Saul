"""Hội thoại đã lưu: danh sách, mở lại, xóa, và tải file Word agent đã soạn. Ai chỉ xem được của người đó."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from agent import db, lawyer
from agent.tools import document
from agent.web.accounts import nguoi_dung

duong = APIRouter()


def hoi_thoai_cua(id_: int, nguoi: dict = Depends(nguoi_dung)) -> int:
    """id_ nếu là hội thoại của người đang gọi; không thì trả lỗi 404."""
    if not db.cua_nguoi(nguoi["id"], id_):
        raise HTTPException(404, "không có cuộc trò chuyện này")
    return id_


@duong.get("/api/hoi-thoai")
def cac_hoi_thoai(nguoi: dict = Depends(nguoi_dung)):
    return db.cac_hoi_thoai(nguoi["id"])


@duong.get("/api/hoi-thoai/{id_}")
def mot_hoi_thoai(id_: int = Depends(hoi_thoai_cua)):
    return db.cac_tin(id_)


@duong.delete("/api/hoi-thoai/{id_}")
def xoa_hoi_thoai(id_: int = Depends(hoi_thoai_cua)):
    db.xoa_hoi_thoai(id_)
    lawyer.luat_su().quen(id_)
    return {"ok": True}


@duong.get("/tai/{ten}")
def tai(ten: str, nguoi: dict = Depends(nguoi_dung)):
    f = (document.DATA / ten).resolve()
    if f.parent != document.DATA.resolve() or not f.is_file() or not db.co_file(nguoi["id"], f"/tai/{ten}"):
        raise HTTPException(404)
    return FileResponse(f, filename=ten)
