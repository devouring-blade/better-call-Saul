"""Lưu quyết định của người duyệt để dựng lại kho mà không phải duyệt lại (bảng duyet_da_luu).

Mỗi đề xuất đã duyệt / từ chối được lưu bằng "dấu vết" = mã băm của mọi thứ người duyệt nhìn thấy; lệnh nhập tay và
chỉ dẫn bị từ chối được lưu theo (văn bản, đích, vị trí, nguyên văn câu dẫn). Dùng bởi lawdata/dung_lai.py (áp lại khi
dựng lại) và duyet/xac_nhan.py (người thật xác nhận quyết định tự duyệt).
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter

from lawdata.nen import db


def _bam(x) -> str:
    return hashlib.sha256(json.dumps(x, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def dau_vet(dx: dict) -> str:
    """Dấu vết của một đề xuất: đổi bất kỳ thứ gì người duyệt nhìn thấy thì dấu vết đổi."""
    return _bam([dx["bang_dich"], dx["so_hieu_nguon"], dx["so_hieu"], dx["so_dieu"], dx["hanh_dong"],
                 dx["valid_from"], dx["valid_to"], dx["tieu_de_de_xuat"], dx["noi_dung_de_xuat"],
                 dx["vi_tri_de_xuat"], dx["huong_dan_cho"], dx["chuyen_tiep"]])


def khoa_chi_dan(cd: dict) -> str:
    return "|".join([cd["so_hieu_nguon"], cd["so_hieu_dich"], cd["vi_tri"],
                     _bam([cd["cau_dan"], cd["noi_dung_trich"]])])


# ---------------- lưu kết quả duyệt ----------------
def _ghi_luu(conn, loai: str, khoa: str, du_lieu: dict) -> None:
    conn.execute("INSERT INTO duyet_da_luu (loai, khoa, du_lieu) VALUES (%s,%s,%s)"
                 " ON CONFLICT (loai, khoa) DO UPDATE SET du_lieu=excluded.du_lieu, luu_luc=now()",
                 (loai, khoa, db.Jsonb(du_lieu)))


def luu_ket_qua_duyet(conn) -> Counter:
    """Chép mọi quyết định của người duyệt vào duyet_da_luu (gộp với lần lưu trước, không xóa gì)."""
    n = Counter()
    with conn.transaction():
        # Bỏ qua đề xuất người duyệt "không đồng ý" (duyet/xac_nhan.py): quyết định mới của họ đã nằm sẵn trong
        # duyet_da_luu, còn trạng thái trên de_xuat vẫn là quyết định cũ của máy cho tới khi dựng lại.
        for dx in conn.execute("SELECT * FROM de_xuat WHERE trang_thai IN ('da_duyet','tu_choi')"
                               " AND coalesce(ly_do, '') NOT LIKE 'KHÔNG ĐỒNG Ý%'").fetchall():
            _ghi_luu(conn, "de_xuat", dau_vet(dx), {
                "trang_thai": dx["trang_thai"], "nguoi_duyet": dx["nguoi_duyet"], "ly_do": dx["ly_do"],
                "ngay_duyet": dx["ngay_duyet"].isoformat() if dx["ngay_duyet"] else None,
                "so_hieu_nguon": dx["so_hieu_nguon"], "so_hieu": dx["so_hieu"], "so_dieu": dx["so_dieu"]})
            n["de_xuat_" + dx["trang_thai"]] += 1
        for cd in conn.execute("SELECT * FROM chi_dan WHERE lenh @> '[{\"mau\": \"nhap_tay\"}]'::jsonb").fetchall():
            _ghi_luu(conn, "nhap_tay", khoa_chi_dan(cd), {"lenh": cd["lenh"], "nguoi": cd["lenh"][0].get("nguoi_nhap")})
            n["nhap_tay"] += 1
        # Chỉ dẫn bị từ chối TRỰC TIẾP (không phải hệ quả của việc từ chối một đề xuất).
        for cd in conn.execute(
                "SELECT * FROM chi_dan c WHERE trang_thai='tu_choi' AND NOT EXISTS (SELECT 1 FROM de_xuat d"
                " WHERE c.id = ANY(d.chi_dan_ids) AND d.trang_thai='tu_choi')").fetchall():
            _ghi_luu(conn, "tu_choi_chi_dan", khoa_chi_dan(cd), {"ly_do": cd["ly_do"]})
            n["tu_choi_chi_dan"] += 1
        # Kết quả rà soát hướng dẫn / án lệ (việc 1.3): theo vân tay hướng dẫn, số hiệu án lệ.
        for bang, khoa in (("huong_dan", "trim(hash)"), ("an_le", "so_hieu")):
            for r in conn.execute(f"SELECT {khoa} AS k, da_ra_soat_den, nguoi_ra_soat, ngay_ra_soat, ghi_chu_ra_soat"
                                  f" FROM {bang} WHERE da_ra_soat_den IS NOT NULL").fetchall():
                _ghi_luu(conn, "ra_soat", f"{bang}|{r['k']}", {
                    "da_ra_soat_den": r["da_ra_soat_den"].isoformat(), "nguoi": r["nguoi_ra_soat"],
                    "ngay": r["ngay_ra_soat"].isoformat() if r["ngay_ra_soat"] else None, "ghi_chu": r["ghi_chu_ra_soat"]})
                n["ra_soat"] += 1
        for r in conn.execute("SELECT so_hieu, so_dieu, hash, ngay_duyet FROM dieu_luat WHERE loai='goc'").fetchall():
            _ghi_luu(conn, "ban_goc", f"{r['so_hieu']}|{r['so_dieu']}",
                     {"hash": r["hash"].strip(), "ngay_duyet": r["ngay_duyet"].isoformat() if r["ngay_duyet"] else None})
    return n
