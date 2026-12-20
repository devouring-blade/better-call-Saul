"""Áp các văn bản sửa đổi vào bản gốc -> lịch sử từng Điều theo ngày.

Thời điểm dùng chung: mọi lệnh của một văn bản sửa đổi có hiệu lực từ ngày hiệu lực chung của văn bản đó.
Văn bản sửa đổi được áp theo thứ tự ngày hiệu lực (cùng ngày: theo số hiệu).
Một văn bản đổi ngày hiệu lực của bộ luật (vd NQ 41/2017/QH14 lùi BLHS 2015 tới 01/01/2018): bản gốc mở từ ngày mới.
"""
from __future__ import annotations

import copy
import re
from collections import defaultdict

from experiments.data_processing.b2_sua_doi.hieu_cau.ap_vao_cay import LoiLenh, TrangThaiDieu, ap_nhom
from experiments.data_processing.b2_sua_doi.hieu_cau.cay_dieu import khoa_so, phan_tich_dieu


def _thanh_dict(tt: TrangThaiDieu) -> dict:
    if tt.cay is None:
        return {"tieu_de": "", "phan": tt.phan, "chuong": tt.chuong, "muc": tt.muc, "noi_dung": "", "khoan": []}
    return {"tieu_de": tt.tieu_de, "phan": tt.phan, "chuong": tt.chuong, "muc": tt.muc, "noi_dung": tt.noi_dung(),
            "khoan": [{"so": k.so, "noi_dung": "\n".join(k.van_ban + k.van_ban_sau),
                       "diem": [{"so": p.so, "noi_dung": "\n".join(p.van_ban)} for p in k.diem]} for k in tt.cay.khoan]}


def _ban(tt: TrangThaiDieu, tu: str, nguon: str, cau_dan: list[str]) -> dict:
    return {"tu": tu, "den": None, "nguon": nguon, "cau_dan": cau_dan, "bai_bo": tt.bai_bo, **_thanh_dict(tt)}


def _ngay_goc(goc: dict, cac_sua_doi: list[dict]) -> str:
    doi = [sd["doi_hieu_luc"][goc["so_hieu"]] for sd in cac_sua_doi if goc["so_hieu"] in sd.get("doi_hieu_luc", {})]
    return max(doi) if doi else goc["ngay_hieu_luc"]


def _vi_tri_moi(trang_thai: dict[str, TrangThaiDieu], so: str, lenh: dict) -> tuple:
    """Phần/Chương/Mục của Điều mới bổ sung: của Điều neo, hoặc Điều liền trước theo số."""
    neo = (lenh.get("neo") or {}).get("so_dieu")
    if not neo or neo not in trang_thai:
        nho_hon = [s for s in trang_thai if khoa_so(s) < khoa_so(so)]
        neo = max(nho_hon, key=khoa_so) if nho_hon else None
    t = trang_thai.get(neo)
    return (t.phan, t.chuong, t.muc) if t else (None, None, None)


def _theo_dieu(lenh: list[dict], trang_thai: dict[str, TrangThaiDieu]) -> dict[str, list[dict]]:
    """Tách lệnh theo Điều. Đích là chương / mục / toàn bộ luật -> mọi Điều đang có thuộc đó."""
    nhom: dict[str, list[dict]] = defaultdict(list)
    for l in sorted(lenh, key=lambda x: x["thu_tu"]):
        theo: dict[str, list] = defaultdict(list)
        for x in l["dich"]:
            if x.get("so_dieu"):
                theo[x["so_dieu"]].append(x)
                continue
            for so, t in trang_thai.items():
                if t.bai_bo or t.cay is None:
                    continue
                # "Chương XII" không được khớp nhầm "Chương XIII"
                if x.get("chuong") and not re.match(rf"Chương {x['chuong']}(?: |$)", t.chuong or ""):
                    continue
                if x.get("muc") and not re.match(rf"Mục {x['muc']}(?: |$)", t.muc or ""):
                    continue
                theo[so].append({"so_dieu": so, "khoan": None, "diem": None})
        for so, dich in theo.items():
            lc = copy.deepcopy(l)
            lc["dich"] = dich
            nhom[so].append(lc)
    return nhom


def ap(goc: dict, cac_sua_doi: list[dict], chi_gom: set[str] | None = None, het_hieu_luc: str | None = None
       ) -> tuple[dict[str, list[dict]], list[dict]]:
    """(lịch sử {số Điều: [phiên bản]}, lỗi [{nguon, so_dieu, loi, cau_dan}]).
    chi_gom: chỉ áp các văn bản sửa đổi có số hiệu trong tập này (để chấm với một VBHN)."""
    so_goc = goc["so_hieu"]
    ngay_goc = _ngay_goc(goc, cac_sua_doi)
    trang_thai = {d["so"]: TrangThaiDieu(d["so"], phan_tich_dieu(d["so"], d["tieu_de"], d["noi_dung"]),
                                         d["phan"], d["chuong"], d["muc"]) for d in goc["dieu"]}
    ls = {so: [_ban(t, ngay_goc, so_goc, [])] for so, t in trang_thai.items()}
    loi = []
    sua = [sd for sd in cac_sua_doi if any(l["dich_van_ban"] == so_goc for l in sd["lenh"])
           and (chi_gom is None or sd["so_hieu"] in chi_gom)]
    for sd in sorted(sua, key=lambda x: (x["ngay_hieu_luc"] or "", x["so_hieu"])):
        ngay = max(sd["ngay_hieu_luc"], ngay_goc)
        for so, ds in _theo_dieu([l for l in sd["lenh"] if l["dich_van_ban"] == so_goc], trang_thai).items():
            truoc = trang_thai.get(so)
            if truoc is None or truoc.cay is None or truoc.bai_bo:
                vt = _vi_tri_moi(trang_thai, so, ds[0])
                truoc = TrangThaiDieu(so, None, *vt) if truoc is None else \
                    TrangThaiDieu(so, None, *vt) if truoc.bai_bo else truoc
            try:
                moi = ap_nhom(truoc, ds)
            except LoiLenh as e:
                loi.append({"nguon": sd["so_hieu"], "so_dieu": so, "loi": f"{e.ma}: {e.chi_tiet}",
                            "cau_dan": ds[getattr(e, "chi_so_lenh", 0)]["cau_dan"]})
                continue
            trang_thai[so] = moi
            cau = list(dict.fromkeys(l["cau_dan"] for l in ds))
            ban = _ban(moi, ngay, sd["so_hieu"], cau)
            dang = ls.setdefault(so, [])
            if dang and dang[-1]["tu"] == ngay:      # cùng ngày: gộp vào phiên bản đó
                ban["nguon"] = f"{dang[-1]['nguon']}, {sd['so_hieu']}" if dang[-1]["nguon"] != so_goc else sd["so_hieu"]
                ban["cau_dan"] = dang[-1]["cau_dan"] + cau
                dang.pop()
            dang.append(ban)
    for ds in ls.values():
        for a, b in zip(ds, ds[1:]):
            a["den"] = b["tu"]
        if het_hieu_luc and ds[-1]["den"] is None:
            ds[-1]["den"] = het_hieu_luc
    return dict(sorted(ls.items(), key=lambda x: khoa_so(x[0]))), loi
