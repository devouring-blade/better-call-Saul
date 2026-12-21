"""Dựng kho theo thời gian: bộ luật gốc + các văn bản sửa đổi -> mỗi Điều một danh sách bản (chunk).

Chunk = một bản của một Điều: tu, den, nguon + tieu_de, noi_dung, khoan[...]. Sửa luật không ghi đè:
bản cũ được đóng ngày (den), bản mới thêm vào sau nó.

  dung()      áp lệnh của từng văn bản theo thứ tự ngày hiệu lực, trả về các bản của từng Điều
  dung_kho()  dựng kho chính thức (chỉ lệnh đã duyệt) và ghi data/law_store/3_store
"""
from __future__ import annotations

from law_builder.parse.splitter import cat
from law_builder.store.commands import LoiLenh, ap_lenh, thu_tu
from law_builder.store.files import CHO, DE_XUAT, DUYET, GOC, KHO, ghi, tat_ca


def _mo(chunk: dict | None) -> dict | None:
    """Chunk trong kho -> Điều ở dạng ap_lenh dùng: {tieu_de, dong, bai_bo}."""
    if not chunk:
        return chunk
    dong = chunk["noi_dung"].split("\n") if chunk["noi_dung"] else []
    return {"tieu_de": chunk["tieu_de"], "dong": dong, "bai_bo": bool(chunk.get("bai_bo"))}


def _dong(so: str, d: dict, cu: dict | None, vb: dict) -> dict:
    """Điều sau khi sửa -> chunk mới: cắt lại khoản, điểm bằng bộ cắt của Module 1."""
    moi = cat([f"Điều {so}. {d['tieu_de']}", *d["dong"]])[0]
    vi_tri = {cap: (cu or {}).get(cap) for cap in ("phan", "chuong", "muc", "tieu_muc")}
    return {"tu": vb["ngay_hieu_luc"], "den": None, "nguon": vb["so_hieu"], **moi, **vi_tri, "bai_bo": d["bai_bo"]}


def trang_thai(vb: dict, bo_luat: str, dieu: str) -> str:
    return vb.get("duyet", {}).get(f"{bo_luat} {dieu}", CHO)


def dung(goc: dict, cac_vb: list[dict], nhan=(DUYET,), chi_gom: set[str] | None = None) -> tuple[dict, list[str]]:
    """Bộ luật gốc + các văn bản sửa đổi -> ({số Điều: [chunk theo thời gian]}, [lỗi áp]).

    nhan: chỉ áp đề xuất có trạng thái này (kho chính thức: đã duyệt; chấm agent: cả đang chờ).
    chi_gom: chỉ áp những văn bản này (chấm với một văn bản hợp nhất).
    """
    bo = goc["so_hieu"]
    cac_vb = sorted(cac_vb, key=lambda v: v["ngay_hieu_luc"])
    if chi_gom is not None:
        cac_vb = [v for v in cac_vb if v["so_hieu"] in chi_gom]

    lenh_cua = {}                                   # số hiệu văn bản -> các lệnh của nó được áp vào bộ luật này
    for vb in cac_vb:
        lenh_cua[vb["so_hieu"]] = [x for x in vb["lenh"]
                                   if x["bo_luat"] == bo and trang_thai(vb, bo, x["dieu"]) in nhan]

    bat_dau = goc["ngay_hieu_luc"]                  # ngày bắt đầu có hiệu lực: lệnh doi_ngay sau cùng, nếu có
    for cac_lenh in lenh_cua.values():
        for x in cac_lenh:
            if x["lenh"] == "doi_ngay":
                bat_dau = x["ngay"]

    dieu = {so: [{**cac_ban[0], "tu": bat_dau}] for so, cac_ban in goc["dieu"].items()}
    loi = []
    for vb in cac_vb:
        theo_dieu: dict[str, list[dict]] = {}       # số Điều -> các lệnh văn bản này sửa Điều đó
        for x in lenh_cua[vb["so_hieu"]]:
            if x["lenh"] != "doi_ngay":
                theo_dieu.setdefault(x["dieu"], []).append(x)
        for so, cac_lenh in theo_dieu.items():
            cu = dieu[so][-1] if so in dieu else None
            try:
                moi = _mo(cu)
                for x in cac_lenh:
                    moi = ap_lenh(moi, x)
            except LoiLenh as e:
                loi.append(f"{vb['so_hieu']} → Điều {so}: {e}")
                continue
            if cu:
                ke = cu
                cu["den"] = vb["ngay_hieu_luc"]     # đóng chunk cũ
            else:                                   # Điều mới 217a: nằm cùng chương với Điều 217
                ke = dieu.get(str(thu_tu(so)[0]), [None])[-1]
            dieu.setdefault(so, []).append(_dong(so, moi, ke, vb))
    return dict(sorted(dieu.items(), key=lambda muc: thu_tu(muc[0]))), loi


def dung_kho() -> None:
    """Dựng lại kho chính thức từ gốc + mọi đề xuất đã duyệt."""
    cac_vb = tat_ca(DE_XUAT)
    for goc in tat_ca(GOC):
        dieu, loi = dung(goc, cac_vb)
        for so, cac_ban in dieu.items():
            dieu[so] = [c for c in cac_ban if c["tu"] != c["den"]]          # bỏ chunk 0 ngày
        ghi(KHO, {**goc, "dieu": dieu, "loi_ap": loi})
