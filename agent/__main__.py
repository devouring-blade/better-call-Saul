"""Ứng dụng chat của agent luật sư (FastAPI), http://127.0.0.1:8002.

Người dùng đăng ký, đăng nhập (cookie phiên), mỗi người có các cuộc trò chuyện riêng lưu trong SQLite (db.py). Câu trả
lời gửi về dần dần, mỗi dòng một sự kiện JSON: công cụ đang gọi, câu trả lời, file văn bản đã soạn.

Hội thoại đầy đủ gửi cho Claude (kể cả kết quả công cụ) giữ trong bộ nhớ khi server đang chạy. Sau khi khởi động lại,
hội thoại cũ được dựng lại từ câu hỏi và câu trả lời đã lưu, nên agent vẫn nhớ nội dung nhưng phải đọc lại Điều luật.
"""
from __future__ import annotations

import json
import re
import threading
from functools import cache
from pathlib import Path

import uvicorn
from fastapi import Cookie, Depends, FastAPI, HTTPException, Response
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel

from agent import db, tools
from agent.lawyer import LuatSu

THU_MUC = Path(__file__).resolve().parent
TEN_HOP_LE = re.compile(r"[A-Za-z0-9_.-]{3,30}")
app = FastAPI(title="Better Call Saul - luật sư AI")
lich_su: dict[int, list] = {}            # id hội thoại -> hội thoại đầy đủ đang gửi cho Claude
khoa: dict[int, threading.Lock] = {}


@cache
def luat_su() -> LuatSu:
    return LuatSu()


class TaiKhoan(BaseModel):
    ten: str
    mat_khau: str


class DoiMatKhau(BaseModel):
    mat_khau_cu: str
    mat_khau_moi: str


class Hoi(BaseModel):
    hoi_thoai: int | None = None
    cau_hoi: str


def nguoi_dung(phien: str | None = Cookie(None)) -> dict:
    nguoi = db.nguoi_cua_phien(phien)
    if not nguoi:
        raise HTTPException(401, "chưa đăng nhập")
    return nguoi


def hoi_thoai_cua(id_: int, nguoi: dict = Depends(nguoi_dung)) -> int:
    if not db.cua_nguoi(nguoi["id"], id_):
        raise HTTPException(404, "không có cuộc trò chuyện này")
    return id_


def _kiem_do_dai(mat_khau: str) -> None:
    if len(mat_khau) < 8:
        raise HTTPException(400, "Mật khẩu cần ít nhất 8 ký tự")


def _vao(tra: Response, nguoi: int, ten: str) -> dict:
    tra.set_cookie("phien", db.mo_phien(nguoi), max_age=db.HAN_PHIEN, httponly=True, samesite="lax")
    return {"ten": ten}


@app.get("/", response_class=HTMLResponse)
def trang_chu():
    return (THU_MUC / "index.html").read_text(encoding="utf-8")


# ---------- tài khoản ----------

@app.post("/api/dang-ky")
def dang_ky(t: TaiKhoan, tra: Response):
    if not TEN_HOP_LE.fullmatch(t.ten):
        raise HTTPException(400, "Tên đăng nhập gồm 3-30 chữ cái không dấu, chữ số hoặc dấu _ . -")
    _kiem_do_dai(t.mat_khau)
    nguoi = db.dang_ky(t.ten, t.mat_khau)
    if nguoi is None:
        raise HTTPException(409, "Tên đăng nhập này đã có người dùng")
    return _vao(tra, nguoi, t.ten)


@app.post("/api/dang-nhap")
def dang_nhap(t: TaiKhoan, tra: Response):
    nguoi = db.kiem_mat_khau(t.ten, t.mat_khau)
    if nguoi is None:
        raise HTTPException(401, "Sai tên đăng nhập hoặc mật khẩu")
    return _vao(tra, nguoi, t.ten)


@app.post("/api/dang-xuat")
def dang_xuat(tra: Response, phien: str | None = Cookie(None)):
    if phien:
        db.dong_phien(phien)
    tra.delete_cookie("phien")
    return {"ok": True}


@app.post("/api/doi-mat-khau")
def doi_mat_khau(d: DoiMatKhau, tra: Response, nguoi: dict = Depends(nguoi_dung)):
    if db.kiem_mat_khau(nguoi["ten"], d.mat_khau_cu) is None:
        raise HTTPException(401, "Mật khẩu hiện tại không đúng")
    _kiem_do_dai(d.mat_khau_moi)
    db.doi_mat_khau(nguoi["id"], d.mat_khau_moi)                         # mọi phiên cũ bị đóng
    return _vao(tra, nguoi["id"], nguoi["ten"])                          # mở phiên mới cho trình duyệt này


@app.get("/api/toi")
def toi(nguoi: dict = Depends(nguoi_dung)):
    return {"ten": nguoi["ten"]}


# ---------- hội thoại ----------

@app.get("/api/hoi-thoai")
def cac_hoi_thoai(nguoi: dict = Depends(nguoi_dung)):
    return db.cac_hoi_thoai(nguoi["id"])


@app.get("/api/hoi-thoai/{id_}")
def mot_hoi_thoai(id_: int = Depends(hoi_thoai_cua)):
    return db.cac_tin(id_)


@app.delete("/api/hoi-thoai/{id_}")
def xoa_hoi_thoai(id_: int = Depends(hoi_thoai_cua)):
    db.xoa_hoi_thoai(id_)
    lich_su.pop(id_, None)
    return {"ok": True}


def dung_lai(id_: int) -> list:
    """Hội thoại gửi cho Claude, dựng từ phần đã lưu: mỗi lượt chỉ còn câu hỏi và câu trả lời cuối."""
    ds = []
    for t in db.cac_tin(id_):
        if t["vai"] == "nguoi":
            ds.append({"role": "user", "content": t["noi_dung"]})
        else:
            chu = "\n\n".join(s["noi_dung"] for s in t["noi_dung"] if s["loai"] == "tra_loi")
            ds.append({"role": "assistant", "content": chu or "(Lượt này không có câu trả lời vì lỗi.)"})
    return ds


@app.post("/api/chat")
def chat(h: Hoi, nguoi: dict = Depends(nguoi_dung)):
    cau = h.cau_hoi.strip()
    if not cau:
        raise HTTPException(400, "câu hỏi trống")
    if h.hoi_thoai is None:
        ht = db.tao_hoi_thoai(nguoi["id"], cau)
    elif db.cua_nguoi(nguoi["id"], h.hoi_thoai):
        ht = {"id": h.hoi_thoai}
    else:
        raise HTTPException(404, "không có cuộc trò chuyện này")
    id_ = ht["id"]

    def luong():
        yield json.dumps({"loai": "hoi_thoai"} | ht, ensure_ascii=False) + "\n"
        su_kien = []
        with khoa.setdefault(id_, threading.Lock()):
            if id_ not in lich_su:
                lich_su[id_] = dung_lai(id_)
            db.them_tin(id_, "nguoi", cau)
            try:
                for su in luat_su().tra_loi(lich_su[id_], cau):
                    if su["loai"] != "ket_qua" or su["loi"]:
                        su_kien.append(su)
                    yield json.dumps(su, ensure_ascii=False, default=str) + "\n"
            except Exception as e:  # noqa: BLE001 - báo lỗi lên giao diện thay vì cắt kết nối
                su_kien.append({"loai": "loi", "noi_dung": f"Lỗi: {e}"})
                yield json.dumps(su_kien[-1], ensure_ascii=False) + "\n"
            finally:                                                     # lưu cả khi người dùng đóng trang giữa chừng
                db.them_tin(id_, "luat_su", su_kien or [{"loai": "loi", "noi_dung": "Lượt trả lời bị ngắt."}])

    return StreamingResponse(luong(), media_type="application/x-ndjson")


@app.get("/tai/{ten}")
def tai(ten: str, nguoi: dict = Depends(nguoi_dung)):
    f = (tools.DATA / ten).resolve()
    if f.parent != tools.DATA.resolve() or not f.is_file() or not db.co_file(nguoi["id"], f"/tai/{ten}"):
        raise HTTPException(404)
    return FileResponse(f, filename=ten)


if __name__ == "__main__":
    threading.Thread(target=lambda: tools.tim_kiem().tim("khởi động"), daemon=True).start()  # nạp chỉ mục, model
    uvicorn.run(app, host="127.0.0.1", port=8002)
