"""Rà soát hướng dẫn và án lệ khi Điều luật chúng trỏ tới bị sửa (báo cáo thiết kế 7.4, 8.3).

Theo Luật Ban hành VBQPPL 2025, văn bản hướng dẫn KHÔNG tự hết hiệu lực khi Điều luật được hướng dẫn thay đổi,
nên hệ thống không tự tắt nó mà gắn cờ can_ra_soat để người xem lại.

Quy tắc (tính theo ngày, không phụ thuộc thứ tự nạp):
  Một phiên bản hướng dẫn đang mở CẦN RÀ SOÁT khi có Điều luật nó trỏ tới (huong_dan_cho) mang một phiên bản
  SỬA ĐỔI (hoặc bị cả bộ luật mới thay) bắt đầu sau ngày hướng dẫn có hiệu lực và sau mốc người duyệt đã rà soát tới (da_ra_soat_den).
  Án lệ: như trên, so với ngày bắt đầu áp dụng án lệ.
Bấm "Đã rà soát" = ghi da_ra_soat_den = ngày bắt đầu của lần sửa mới nhất đã xem; lần sửa sau mốc đó lại bật cờ.

  python -m lawdata.duyet.ra_soat_huong_dan            # liệt kê hướng dẫn / án lệ cần rà soát
"""
from __future__ import annotations

import argparse
import sys

from lawdata.kho import db

# (bảng, khóa, cột liên kết, cột ngày bắt đầu, điều kiện "đang dùng")
BANG = {
    "huong_dan": ("hash", "huong_dan_cho", "valid_from", "{a}.valid_to IS NULL"),
    "an_le": ("so_hieu", "dieu_lien_quan", "ngay_ap_dung", "{a}.ngay_het_ap_dung IS NULL"),
}


# Các lần đổi của Điều luật: phiên bản sửa đổi, hoặc cả bộ luật bị bộ luật mới thay
LAN_DOI = ("(SELECT so_hieu, so_dieu, valid_from, hash, nguon_thay_doi FROM dieu_luat WHERE loai = 'sua_doi'"
           " UNION ALL SELECT so_hieu, so_dieu, valid_to, hash, jsonb_build_array(lenh_ket_thuc) FROM dieu_luat"
           " WHERE lenh_ket_thuc->>'loai_lenh' = 'thay_bo_luat')")


def _sql_lan_sua(bang: str, bi_danh: str = "h") -> str:
    """Các phiên bản sửa đổi của Điều luật được trỏ tới, bắt đầu sau ngày hiệu lực và sau mốc đã rà soát."""
    _, lien_ket, ngay, _ = BANG[bang]
    return (f"SELECT d.so_hieu, d.so_dieu, d.valid_from, d.hash, d.nguon_thay_doi FROM jsonb_array_elements({bi_danh}.{lien_ket}) t"
            f" JOIN {LAN_DOI} d ON d.so_hieu = t->>'so_hieu' AND d.so_dieu = t->>'so_dieu'"
            f" WHERE d.valid_from > greatest({bi_danh}.{ngay}, coalesce({bi_danh}.da_ra_soat_den, {bi_danh}.{ngay}))")


def tinh_lai(conn) -> dict[str, int]:
    """Tính lại cờ can_ra_soat cho mọi hướng dẫn / án lệ. Trả số dòng đang cần rà soát."""
    out = {}
    with conn.transaction():
        for bang, (khoa, _, _, dang_dung) in BANG.items():
            conn.execute(
                f"UPDATE {bang} h SET can_ra_soat = x.can FROM (SELECT h2.{khoa} AS k,"
                f" ({dang_dung.format(a='h2')}"
                f"  AND EXISTS ({_sql_lan_sua(bang, 'h2')})) AS can FROM {bang} h2) x"
                f" WHERE h.{khoa} = x.k AND h.can_ra_soat IS DISTINCT FROM x.can")
            out[bang] = conn.execute(f"SELECT count(*) AS n FROM {bang} WHERE can_ra_soat").fetchone()["n"]
    return out


def danh_sach(conn) -> list[dict]:
    """Mọi hướng dẫn / án lệ đang cần rà soát, kèm các lần sửa Điều luật đã làm bật cờ."""
    out = []
    for r in conn.execute(
            "SELECT 'huong_dan' AS bang, hash AS khoa, so_hieu, so_dieu, tieu_de, noi_dung, valid_from AS tu_ngay,"
            " huong_dan_cho AS lien_ket, da_ra_soat_den, nguoi_ra_soat, ngay_ra_soat FROM huong_dan WHERE can_ra_soat"
            " UNION ALL SELECT 'an_le', so_hieu, so_hieu, NULL, ten, giai_phap, ngay_ap_dung, dieu_lien_quan,"
            " da_ra_soat_den, nguoi_ra_soat, ngay_ra_soat FROM an_le WHERE can_ra_soat"
            " ORDER BY so_hieu, so_dieu").fetchall():
        lan_sua = conn.execute(
            "SELECT DISTINCT d.so_hieu, d.so_dieu, d.valid_from, d.hash, d.nguon_thay_doi FROM jsonb_array_elements(%s::jsonb) t"
            f" JOIN {LAN_DOI} d ON d.so_hieu = t->>'so_hieu' AND d.so_dieu = t->>'so_dieu'"
            " WHERE d.valid_from > greatest(%s::date, coalesce(%s::date, %s::date))"
            " ORDER BY d.valid_from, d.so_dieu",
            (db.Jsonb(r["lien_ket"]), r["tu_ngay"], r["da_ra_soat_den"], r["tu_ngay"])).fetchall()
        for x in lan_sua:
            x["van_ban"] = sorted({l["so_hieu"] for l in x["nguon_thay_doi"] if l.get("loai_lenh") != "ban_goc"})
            # bản Điều luật ngay trước lần sửa này, để người rà soát thấy đúng chỗ đã đổi
            x["ban_truoc"] = conn.execute(
                "SELECT noi_dung, valid_from FROM dieu_luat WHERE so_hieu=%s AND so_dieu=%s AND valid_to = %s"
                " ORDER BY valid_from DESC LIMIT 1", (x["so_hieu"], x["so_dieu"], x["valid_from"])).fetchone()
            x["ban_sau"] = conn.execute("SELECT noi_dung FROM dieu_luat WHERE hash=%s", (x["hash"],)).fetchone()["noi_dung"]
        out.append({**r, "lan_sua": lan_sua})
    return out


def da_ra_soat(conn, bang: str, khoa: str, nguoi: str, ghi_chu: str = "") -> None:
    """Người duyệt xác nhận đã xem: ghi mốc = ngày bắt đầu của lần sửa mới nhất đang làm bật cờ."""
    if bang not in BANG:
        raise ValueError(f"bảng không hợp lệ: {bang}")
    k, lien_ket, ngay, _ = BANG[bang]
    with conn.transaction():
        r = conn.execute(f"SELECT (SELECT max(valid_from) FROM ({_sql_lan_sua(bang, 'h')}) s) AS moc FROM {bang} h"
                         f" WHERE h.{k} = %s", (khoa,)).fetchone()
        if r is None or r["moc"] is None:
            raise ValueError("không có lần sửa nào cần rà soát cho mục này")
        conn.execute(f"UPDATE {bang} SET da_ra_soat_den=%s, nguoi_ra_soat=%s, ngay_ra_soat=now(), ghi_chu_ra_soat=%s,"
                     f" can_ra_soat=false WHERE {k}=%s", (r["moc"], nguoi, ghi_chu.strip() or None, khoa))


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m lawdata.duyet.ra_soat_huong_dan", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    db.them_tham_so_db(p)
    a = p.parse_args(argv)
    db.ap_tham_so_db(a)
    with db.ket_noi() as conn:
        n = tinh_lai(conn)
        print(f"[{db.ten_db()}] Cần rà soát: {n['huong_dan']} hướng dẫn, {n['an_le']} án lệ.")
        for r in danh_sach(conn):
            sua = "; ".join(f"Điều {x['so_dieu']} {x['so_hieu']} sửa từ {x['valid_from']} ({', '.join(x['van_ban'])})"
                            for x in r["lan_sua"])
            print(f"- {r['so_hieu']} Điều {r['so_dieu'] or ''} (từ {r['tu_ngay']}): {sua}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
