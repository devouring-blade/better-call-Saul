"""Công cụ tìm Điều luật. Việc tìm nằm ở retrieval/pipeline.py; file này chỉ trình bày kết quả cho model đọc."""
from __future__ import annotations

from langchain_core.tools import tool

from agent.tools.schemas import TimDieuLuat
from agent.tools.shared import TEN_BO, cat
from retrieval import pipeline

GHI_CHU = ("; đây mới là đoạn khớp nhất, hãy đọc toàn văn Điều (doc_dieu_luat) trước khi viện dẫn. nguon: "
           "truy_xuat = khớp câu hỏi; di_kem = không khớp câu hỏi nhưng tòa hay áp dụng kèm một Điều đứng "
           "đầu; ca_hai = cả hai. co_the_lien_quan là các Điều tòa hay áp dụng kèm nhưng chưa đủ tình tiết "
           "để viện dẫn: không viện dẫn chúng, chỉ dùng để biết cần hỏi người dùng thêm tình tiết nào. "
           "ly_do là thống kê từ bản án, không phải căn cứ pháp lý.")


def _ly_do(cac_ly_do: list[dict], hang: dict[str, int]) -> str:
    """Một câu, theo Điều neo đứng cao nhất trong kết quả tìm (gần với Điều chính của vụ việc nhất)."""
    r = min(cac_ly_do, key=lambda x: hang.get(x["tu"], len(hang)))
    bo, so = r["tu"].split(" - ")
    cach = "nhắc cùng Điều {} trong nhận định của" if r["bang"] == "nhan_dinh" else "đi kèm Điều {} trong"
    return f"{cach.format(f'{so} {bo}')} {r['confidence']:.0%} bản án ({r['support']} bản án)"


@tool(args_schema=TimDieuLuat)
def tim_dieu_luat(cau_hoi: str, khai_niem: list[str] | None = None) -> dict:
    """Tìm các Điều luật liên quan trong 4 bộ luật (BLHS, BLTTHS, BLDS, BLTTDS 2015, bản hiện hành). Bộ tìm gộp nhiều
    tín hiệu: khớp chữ, khớp nghĩa, khái niệm pháp lý và câu hỏi đời thường. Kết quả tốt hơn hẳn khi điền
    khai_niem. Có thể gọi nhiều lần với các vấn đề khác nhau của cùng một vụ việc. Sau khi tìm,
    hệ thống thêm các Điều tòa hay áp dụng kèm rồi lọc lại theo câu hỏi: ket_qua là các Điều cần viện dẫn (số Điều,
    tên, đoạn khớp nhất); co_the_lien_quan là các Điều hay đi kèm nhưng câu hỏi chưa đủ tình tiết, dùng để hỏi lại."""
    kq = pipeline.truy_xuat(cau_hoi, khai_niem)
    bo_tim, dieu = pipeline.bo_tim(), pipeline.dieu_hien_hanh()
    ung_vien = {x["ma"]: x for x in kq.ung_vien}
    hang = {m: i for i, m in enumerate(ung_vien)}
    truy = " ".join([cau_hoi, *(khai_niem or [])])

    def mo_ta(m: str) -> dict:
        return {"dieu": m, "bo_luat": TEN_BO[m.split(" - ")[0]], "ten_dieu": (dieu.get(m) or {}).get("tieu_de")}

    def ly_do(m: str) -> dict:
        cac_canh = ung_vien[m]["ly_do"]
        return {"ly_do": _ly_do(cac_canh, hang)} if cac_canh else {}

    ket_qua = [mo_ta(m) | {"doan_khop": cat(bo_tim.doan_khop(m, truy), 90), "nguon": ung_vien[m]["nguon"]} | ly_do(m)
               for m in kq.chon]
    khong_chon = [m for m in ung_vien if ung_vien[m]["nguon"] == "di_kem" and m not in kq.chon]
    dau = ("ket_qua là các Điều đã được lọc là cần cho câu hỏi" if kq.da_loc else
           "Không lọc được, ket_qua là 10 Điều khớp câu hỏi nhất")
    return {"ket_qua": ket_qua, "co_the_lien_quan": [mo_ta(m) | ly_do(m) for m in khong_chon[:5]],
            "ghi_chu": dau + GHI_CHU}
