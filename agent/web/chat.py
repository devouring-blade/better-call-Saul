"""Một lượt hỏi đáp: nhận câu hỏi, gọi agent, gửi từng sự kiện về trình duyệt ngay khi có, rồi lưu cả lượt.

Mỗi dòng gửi về là một JSON: mở đầu là {"loai": "hoi_thoai"}, sau đó là các sự kiện của LuatSu.tra_loi (lawyer.py).

Có hai thứ được lưu cho mỗi cuộc trò chuyện, cùng trong một file SQLite: phần hiển thị (db.py: câu hỏi và các bước của
từng lượt trả lời) và trí nhớ của agent (lawyer.py: toàn bộ tin nhắn, kể cả kết quả công cụ). Nếu trí nhớ của một cuộc
trò chuyện không có, agent được nhắc lại các lượt cũ từ phần hiển thị.
"""
from __future__ import annotations

import json
import threading

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from agent import db, lawyer
from agent.web.accounts import nguoi_dung
from agent.web.schemas import Hoi

duong = APIRouter()
khoa: dict[int, threading.Lock] = {}     # mỗi cuộc trò chuyện một lượt trả lời tại một thời điểm


@duong.post("/api/chat")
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
    return StreamingResponse(_mot_luot(ht, cau), media_type="application/x-ndjson")


def _mot_luot(ht: dict, cau: str):
    """Sinh ra từng dòng JSON của lượt trả lời, và lưu câu hỏi cùng các sự kiện vào hội thoại ht."""
    yield _dong({"loai": "hoi_thoai"} | ht)
    id_, da_gui = ht["id"], []
    with khoa.setdefault(id_, threading.Lock()):
        truoc = cac_luot_cu(id_)
        db.them_tin(id_, "nguoi", cau)
        try:
            for su in lawyer.luat_su().tra_loi(id_, cau, truoc):
                if su["loai"] != "ket_qua" or su["loi"]:                 # công cụ chạy xong không lỗi thì không cần lưu
                    da_gui.append(su)
                yield _dong(su)
        except Exception as e:  # noqa: BLE001 - báo lỗi lên giao diện thay vì cắt kết nối
            da_gui.append({"loai": "loi", "noi_dung": f"Lỗi: {e}"})
            yield _dong(da_gui[-1])
        finally:                                                         # lưu cả khi người dùng đóng trang giữa chừng
            db.them_tin(id_, "luat_su", da_gui or [{"loai": "loi", "noi_dung": "Lượt trả lời bị ngắt."}])


def _dong(su: dict) -> str:
    return json.dumps(su, ensure_ascii=False, default=str) + "\n"


def cac_luot_cu(id_: int) -> list[tuple[str, str]]:
    """Các lượt đã lưu dạng [(vai, văn bản)]: mỗi lượt chỉ còn câu hỏi và câu trả lời cuối."""
    ds = []
    for t in db.cac_tin(id_):
        if t["vai"] == "nguoi":
            ds.append(("user", t["noi_dung"]))
        else:
            chu = "\n\n".join(s["noi_dung"] for s in t["noi_dung"] if s["loai"] == "tra_loi")
            ds.append(("assistant", chu or "(Lượt này không có câu trả lời vì lỗi.)"))
    return ds
