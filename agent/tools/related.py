"""Công cụ tìm Điều liên quan tới một Điều đã biết: theo dẫn chiếu trong luật, và theo thống kê bản án."""
from __future__ import annotations

from langchain_core.tools import tool

from agent.tools.schemas import DieuDiKem, DieuLienQuan
from agent.tools.shared import do_thi_dan_chieu
from retrieval import companion, pipeline


@tool(args_schema=DieuLienQuan)
def dieu_lien_quan(bo_luat: str, so_dieu: str) -> dict:
    """Các Điều được Điều này dẫn chiếu tới hoặc dẫn chiếu tới Điều này (kể cả giữa các bộ luật), và các Điều cùng
    chương. Dùng để không bỏ sót quy định đi kèm (vd tình tiết giảm nhẹ, thủ tục)."""
    dieu, m = pipeline.dieu_hien_hanh(), f"{bo_luat} - {so_dieu}"
    if m not in dieu:
        return {"loi": f"Không có {m} trong kho hiện hành."}

    def mo_ta(x: str) -> dict:
        return {"dieu": x, "ten_dieu": dieu[x]["tieu_de"]} if x in dieu else {"dieu": x}

    chuong = dieu[m]["chuong"]
    cung_chuong = [x for x, d in dieu.items() if d["bo_luat"] == bo_luat and d["chuong"] == chuong]
    return {"dieu": m, "ten_dieu": dieu[m]["tieu_de"], "chuong": chuong,
            "dan_chieu": [mo_ta(x) for x in sorted(do_thi_dan_chieu().get(m, ()))],
            "cung_chuong": [mo_ta(x) for x in cung_chuong][:60]}


@tool(args_schema=DieuDiKem)
def dieu_di_kem(bo_luat: str, so_dieu: str, loai_an: str | None = None) -> dict:
    """Các Điều tòa án thường áp dụng kèm một Điều, thống kê từ phần quyết định của bản án (đã bỏ Điều thủ tục). Dùng
    sau khi đã xác định Điều chính (tội danh, loại hợp đồng, căn cứ bồi thường ...) để biết các Điều phần chung tòa
    thường áp dụng kèm, và để quyết định có cần hỏi thêm tình tiết không. muc: gan_nhu_luon (từ 80% bản án),
    tuy_tinh_tiet (30-80%, có áp dụng hay không tùy tình tiết vụ việc), hiem (dưới 30%)."""
    dieu, m = pipeline.dieu_hien_hanh(), f"{bo_luat} - {so_dieu}"
    if m not in dieu:
        return {"loi": f"Không có {m} trong kho hiện hành."}
    di_kem = [x | {"ten": (dieu.get(x["ma"]) or {}).get("tieu_de")} for x in companion.dieu_di_kem(m, loai_an)]
    ghi_chu = ("confidence = tỉ lệ bản án áp dụng Điều chính mà tòa áp dụng cả Điều này; support = số bản án đó. "
               "Đây là thống kê thực tiễn, không phải căn cứ pháp lý: đọc toàn văn Điều trước khi viện dẫn."
               if di_kem else "Kho bản án có quá ít vụ áp dụng Điều này nên không có thống kê.")
    return {"dieu": m, "ten_dieu": dieu[m]["tieu_de"], "di_kem": di_kem, "ghi_chu": ghi_chu}
