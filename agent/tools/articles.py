"""Công cụ đọc Điều luật trong kho luật theo thời gian: toàn văn tại một ngày, lịch sử, so hai bản, mục lục."""
from __future__ import annotations

import difflib
import re
from datetime import date

from langchain_core.tools import tool

from agent.tools.schemas import DocDieuLuat, LichSuDieuLuat, MucLuc, SoSanhDieu
from agent.tools.shared import SO_HIEU, TEN_BO, cat
from law_builder import store
from retrieval import pipeline


def _ban_tai(bo_luat: str, so_dieu: str, ngay: date | None) -> dict | None:
    """Bản của Điều có hiệu lực vào ngày đó (None = hôm nay)."""
    return store.lay_dieu(SO_HIEU[bo_luat], so_dieu, ngay.isoformat() if ngay else None)


@tool(args_schema=DocDieuLuat)
def doc_dieu_luat(bo_luat: str, so_dieu: str, ngay: date | None = None) -> dict:
    """Đọc toàn văn một Điều luật, bản có hiệu lực vào ngày chỉ định (mặc định hôm nay), kèm văn bản đã sửa nó và các
    văn bản hướng dẫn đang áp dụng. Dùng ngày xảy ra hành vi / giao dịch khi cần xác định luật áp dụng tại thời điểm đó."""
    d = _ban_tai(bo_luat, so_dieu, ngay)
    cac_ban = store.lich_su(SO_HIEU[bo_luat], so_dieu)
    if not cac_ban:
        return {"loi": f"{TEN_BO[bo_luat]} không có Điều {so_dieu}."}
    if not d:
        return {"loi": f"Điều {so_dieu} {TEN_BO[bo_luat]} không có hiệu lực vào ngày {ngay or 'hôm nay'} "
                       f"(chưa có hiệu lực, hết hiệu lực hoặc bị bãi bỏ). Xem lich_su_dieu_luat."}
    huong_dan = store.huong_dan(SO_HIEU[bo_luat], so_dieu, ngay.isoformat() if ngay else None)
    return {"dieu": f"Điều {so_dieu}. {d.get('tieu_de') or ''}", "bo_luat": TEN_BO[bo_luat],
            "vi_tri": " / ".join(x for x in (d.get("phan"), d.get("chuong"), d.get("muc")) if x),
            "hieu_luc": {"tu": d["tu"], "den": d["den"], "theo_van_ban": d["nguon"]},
            "noi_dung": d.get("noi_dung") or "",
            "van_ban_huong_dan": [{"so_hieu": h["so_hieu"], "ten": h["ten"]} for h in huong_dan],
            "so_ban_trong_lich_su": len(cac_ban)}


@tool(args_schema=LichSuDieuLuat)
def lich_su_dieu_luat(bo_luat: str, so_dieu: str) -> dict:
    """Danh sách các bản của một Điều luật theo thời gian (ngày hiệu lực, văn bản sửa đổi, bãi bỏ); nội dung mỗi bản
    bị cắt ngắn. Chỉ dùng để biết Điều đã được sửa khi nào. Muốn biết sửa chỗ nào thì dùng so_sanh_dieu; muốn đọc
    toàn văn bản cũ thì dùng doc_dieu_luat với ngay."""
    cac_ban = store.lich_su(SO_HIEU[bo_luat], so_dieu)
    if not cac_ban:
        return {"loi": f"{TEN_BO[bo_luat]} không có Điều {so_dieu}."}
    return {"dieu": f"Điều {so_dieu} {TEN_BO[bo_luat]}",
            "cac_ban": [{"tu": b["tu"], "den": b["den"], "theo_van_ban": b["nguon"], "bai_bo": b["bai_bo"],
                         "tieu_de": b.get("tieu_de"), "noi_dung": cat(b.get("noi_dung") or "", 600)} for b in cac_ban]}


def _cho_khac(cu: str, moi: str) -> list[dict]:
    """Từng chỗ bị bỏ / được thêm giữa hai bản, so theo từng chữ; ngu_canh là 10 chữ đứng trước trong bản cũ."""
    a, b = re.findall(r"\S+", cu), re.findall(r"\S+", moi)
    return [{"ngu_canh": " ".join(a[max(0, i1 - 10):i1]),
             "bo": cat(" ".join(a[i1:i2]), 80), "them": cat(" ".join(b[j1:j2]), 80)}
            for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op != "equal"]


@tool(args_schema=SoSanhDieu)
def so_sanh_dieu(bo_luat: str, so_dieu: str, ngay_cu: date, ngay_moi: date | None = None) -> dict:
    """So sánh hai bản của một Điều luật: bản có hiệu lực ngày ngay_cu và bản có hiệu lực ngày ngay_moi (mặc định hôm
    nay). Trả về đủ từng chỗ bị bỏ / được thêm, trên toàn văn. Đây là cách chính để xem một Điều đã thay đổi gì: dùng
    mỗi khi vụ việc xảy ra trước ngày Điều được sửa (doc_dieu_luat báo so_ban_trong_lich_su > 1), để xem luật cũ hay
    luật mới có lợi hơn (BLHS Điều 7)."""
    cu, moi = _ban_tai(bo_luat, so_dieu, ngay_cu), _ban_tai(bo_luat, so_dieu, ngay_moi)
    for ban, ngay in ((cu, ngay_cu), (moi, ngay_moi or "hôm nay")):
        if not ban:
            return {"loi": f"Điều {so_dieu} {TEN_BO[bo_luat]} không có hiệu lực vào ngày {ngay}. Xem lich_su_dieu_luat."}

    def mo_ta(b: dict) -> dict:
        return {"tu": b["tu"], "den": b["den"], "theo_van_ban": b["nguon"], "tieu_de": b.get("tieu_de")}

    kq = {"dieu": f"Điều {so_dieu} {TEN_BO[bo_luat]}", "ban_cu": mo_ta(cu), "ban_moi": mo_ta(moi)}
    if cu["tu"] == moi["tu"]:
        return kq | {"thay_doi": [], "ghi_chu": "Hai ngày rơi vào cùng một bản: Điều không thay đổi."}
    return kq | {"thay_doi": _cho_khac(cu.get("noi_dung") or "", moi.get("noi_dung") or "")[:40],
                 "ghi_chu": "'ngu_canh' là các chữ đứng ngay trước chỗ sửa trong bản cũ. Đọc toàn văn từng bản bằng "
                            "doc_dieu_luat trước khi viện dẫn; với BLHS cân nhắc bản có lợi cho người phạm tội."}


@tool(args_schema=MucLuc)
def muc_luc(bo_luat: str, chuong: str = "") -> dict:
    """Mục lục một bộ luật: không có chuong thì trả danh sách Phần / Chương; có chuong thì trả các Điều trong chương đó."""
    cua_bo = [d for d in pipeline.dieu_hien_hanh().values() if d["bo_luat"] == bo_luat]
    if not chuong:
        cac_chuong = dict.fromkeys((d["phan"] or "", d["chuong"] or "") for d in cua_bo)      # bỏ trùng, giữ thứ tự
        return {"bo_luat": TEN_BO[bo_luat], "cac_chuong": [{"phan": p, "chuong": c} for p, c in cac_chuong]}
    khop = [d for d in cua_bo if chuong.lower() in (d["chuong"] or "").lower()]
    if not khop:
        return {"loi": "Không thấy chương nào khớp; gọi muc_luc không có chuong để xem danh sách."}
    return {"bo_luat": TEN_BO[bo_luat], "chuong": khop[0]["chuong"],
            "cac_dieu": [{"dieu": f"Điều {d['so_dieu']}", "ten": d["tieu_de"], "muc": d["muc"]} for d in khop]}
