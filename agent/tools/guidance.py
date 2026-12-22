"""Công cụ cho văn bản hướng dẫn áp dụng luật (nghị quyết của Hội đồng Thẩm phán): tìm và đọc."""
from __future__ import annotations

from functools import cache

from langchain_core.tools import tool

from agent.tools.schemas import DocVanBanHuongDan, TimVanBanHuongDan
from agent.tools.shared import SO_HIEU, cat
from law_builder import store
from retrieval.search.bm25 import BM25


@cache
def _chi_muc() -> tuple[list[dict], BM25]:
    """Từng Điều của mọi văn bản hướng dẫn, và chỉ mục BM25 trên chúng; dựng một lần khi cần."""
    muc = [{"so_hieu": vb["so_hieu"], "ten_van_ban": vb["ten"], "dieu": d["so"],
            "chu": f"{d.get('tieu_de') or ''}\n{d.get('noi_dung') or ''}"}
           for vb in store.tat_ca(store.HUONG_DAN) for d in vb.get("dieu") or []]
    return muc, BM25([f"{x['ten_van_ban']} {x['chu']}" for x in muc])


@tool(args_schema=TimVanBanHuongDan)
def tim_van_ban_huong_dan(truy_van: str, so_ket_qua: int = 5) -> dict:
    """Tìm trong các văn bản hướng dẫn áp dụng (Nghị quyết Hội đồng Thẩm phán TANDTC ...) có trong kho."""
    muc, bm25 = _chi_muc()
    diem = bm25.diem(truy_van)
    dung_dau = [muc[i] for i in diem.argsort()[::-1][:so_ket_qua] if diem[i] > 0]
    return {"ket_qua": [{"so_hieu": x["so_hieu"], "ten_van_ban": x["ten_van_ban"], "dieu": x["dieu"],
                         "trich": cat(x["chu"], 80)} for x in dung_dau]}


@tool(args_schema=DocVanBanHuongDan)
def doc_van_ban_huong_dan(so_hieu: str, dieu: str | None = None) -> dict:
    """Đọc một văn bản hướng dẫn theo số hiệu: không có dieu thì trả danh sách Điều, có dieu thì trả toàn văn Điều đó."""
    vb = store.doc(store.HUONG_DAN, so_hieu.strip())
    if not vb:
        ds = [v["so_hieu"] for v in store.tat_ca(store.HUONG_DAN)]
        return {"loi": f"Không có văn bản {so_hieu}. Các văn bản hướng dẫn trong kho: {ds}"}
    ten_tat = {so: bo for bo, so in SO_HIEU.items()}
    dau = {"so_hieu": vb["so_hieu"], "ten": vb["ten"], "co_quan": vb.get("co_quan"),
           "hieu_luc_tu": vb.get("ngay_hieu_luc"), "het_hieu_luc": None,
           "huong_dan_cho": {ten_tat.get(k, k): v for k, v in (vb.get("huong_dan_cho") or {}).items()}}
    cac_dieu = vb.get("dieu") or []
    if not dieu:
        return dau | {"cac_dieu": [f"Điều {d['so']}. {d.get('tieu_de') or ''}" for d in cac_dieu]}
    d = next((x for x in cac_dieu if x["so"] == dieu), None)
    if not d:
        return dau | {"loi": f"Văn bản không có Điều {dieu}."}
    return dau | {"dieu": f"Điều {dieu}. {d.get('tieu_de') or ''}", "noi_dung": d.get("noi_dung") or ""}
