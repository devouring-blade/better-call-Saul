"""Truy vấn chuẩn (đặc tả mục 8). Mọi thành phần khác (tầng 2, agent, web) chỉ đọc dữ liệu qua các hàm này.

  python -m lawdata.kho.truy_van lay_dieu --so-hieu 100/2015/QH13 --dieu 65 [--ngay 2025-03-15]
  python -m lawdata.kho.truy_van lay_dieu --so-hieu BLTTHS --dieu 3 --ngay 2027-03-01   # tự chọn bộ luật đang hiệu lực
  python -m lawdata.kho.truy_van lich_su --so-hieu 100/2015/QH13 --dieu 9
  python -m lawdata.kho.truy_van thay_doi_boi --van-ban 86/2025/QH15
  python -m lawdata.kho.truy_van sap_thay_doi --tu 2026-01-01 --den 2026-12-31
  python -m lawdata.kho.truy_van huong_dan --so-hieu 100/2015/QH13 --dieu 65
"""
from __future__ import annotations

import argparse
import sys
from datetime import date

from lawdata.kho import db
from lawdata.kho.thoi_gian import hom_nay


def _ngay(ngay: date | None) -> date:
    return ngay or hom_nay()


def lay_dieu(conn, so_hieu: str, so_dieu: str, ngay: date | None = None) -> dict | None:
    return conn.execute(
        "SELECT * FROM dieu_luat WHERE so_hieu=%s AND so_dieu=%s AND valid_from <= %s AND (valid_to IS NULL OR %s < valid_to)",
        (so_hieu, so_dieu, _ngay(ngay), _ngay(ngay))).fetchone()


def bo_luat_tai(conn, ten: str, ngay: date | None = None) -> str | None:
    """Tên ("BLTTHS" hoặc "Bộ luật Tố tụng hình sự") -> số hiệu bộ luật đang có hiệu lực tại ngày đó."""
    r = conn.execute("SELECT so_hieu FROM bo_luat WHERE (lower(ten) = lower(%s) OR split_part(ten_ngan, ' ', 1) = upper(%s))"
                     " AND ngay_hieu_luc <= %s ORDER BY ngay_hieu_luc DESC LIMIT 1", (ten, ten, _ngay(ngay))).fetchone()
    return r["so_hieu"] if r else None


def lay_dieu_cuoi_truoc(conn, so_hieu: str, so_dieu: str, ngay: date | None = None) -> dict | None:
    """Dùng khi lay_dieu rỗng: Điều đã bị bãi bỏ (trả dòng có lenh_ket_thuc) hay chưa từng tồn tại (None)."""
    return conn.execute(
        "SELECT * FROM dieu_luat WHERE so_hieu=%s AND so_dieu=%s AND valid_to <= %s ORDER BY valid_to DESC LIMIT 1",
        (so_hieu, so_dieu, _ngay(ngay))).fetchone()


def lich_su(conn, so_hieu: str, so_dieu: str) -> list[dict]:
    return conn.execute(
        "SELECT * FROM dieu_luat WHERE so_hieu=%s AND so_dieu=%s ORDER BY valid_from, valid_to NULLS LAST",
        (so_hieu, so_dieu)).fetchall()


def lay_phien_ban(conn, hash_: str) -> dict | None:
    return conn.execute("SELECT * FROM dieu_luat WHERE hash=%s", (hash_,)).fetchone()


def thay_doi_boi(conn, so_hieu_vb: str) -> list[dict]:
    return conn.execute(
        "SELECT 'tao_ra' AS vai_tro, * FROM dieu_luat WHERE nguon_thay_doi @> %s::jsonb"
        " UNION ALL SELECT 'ket_thuc' AS vai_tro, * FROM dieu_luat WHERE lenh_ket_thuc->>'so_hieu' = %s"
        " ORDER BY so_hieu, so_dieu",
        (db.Jsonb([{"so_hieu": so_hieu_vb}]), so_hieu_vb)).fetchall()


def sap_thay_doi(conn, tu_ngay: date, den_ngay: date) -> list[dict]:
    return conn.execute(
        "SELECT * FROM dieu_luat WHERE valid_from BETWEEN %s AND %s OR valid_to BETWEEN %s AND %s"
        " ORDER BY coalesce(valid_from, valid_to)", (tu_ngay, den_ngay, tu_ngay, den_ngay)).fetchall()


def huong_dan_cho_dieu(conn, so_hieu: str, so_dieu: str, ngay: date | None = None) -> list[dict]:
    return conn.execute(
        "SELECT * FROM huong_dan WHERE huong_dan_cho @> %s::jsonb AND valid_from <= %s AND (valid_to IS NULL OR %s < valid_to)"
        " ORDER BY so_hieu, so_dieu",
        (db.Jsonb([{"so_hieu": so_hieu, "so_dieu": so_dieu}]), _ngay(ngay), _ngay(ngay))).fetchall()


def huong_dan_cho_chuyen_tiep(conn, hash_: str) -> list[dict]:
    return conn.execute(
        "SELECT h.* FROM dieu_luat d, jsonb_array_elements(d.chuyen_tiep) ct, huong_dan h"
        " WHERE d.hash = %s AND h.huong_dan_cho @> jsonb_build_array(jsonb_build_object('so_hieu', ct->>'so_hieu'))",
        (hash_,)).fetchall()


def an_le_cho_dieu(conn, so_hieu: str, so_dieu: str, ngay: date | None = None) -> list[dict]:
    return conn.execute(
        "SELECT * FROM an_le WHERE dieu_lien_quan @> %s::jsonb AND ngay_ap_dung <= %s"
        " AND (ngay_het_ap_dung IS NULL OR %s < ngay_het_ap_dung)",
        (db.Jsonb([{"so_hieu": so_hieu, "so_dieu": so_dieu}]), _ngay(ngay), _ngay(ngay))).fetchall()


def vbhn_chua(conn, hash_: str) -> list[dict]:
    return conn.execute(
        "SELECT v.so_hieu, v.moc_hop_nhat, v.ngay_ky FROM van_ban_hop_nhat v JOIN dieu_luat d ON d.so_hieu = v.bo_luat"
        " WHERE d.hash = %s AND d.valid_from <= v.moc_hop_nhat AND (d.valid_to IS NULL OR v.moc_hop_nhat < d.valid_to)",
        (hash_,)).fetchall()


def toan_van(conn, so_hieu: str) -> dict | None:
    for bang in ("bo_luat", "van_ban_sua_doi", "nghi_quyet_hdtp", "an_le", "van_ban_hop_nhat"):
        r = conn.execute(f"SELECT so_hieu, toan_van FROM {bang} WHERE so_hieu=%s", (so_hieu,)).fetchone()
        if r:
            return {**r, "bang": bang}
    return None


def trich_dan(conn, dong: dict) -> str:
    """'Điều {so_dieu} {ten bộ luật} {năm}', + '(sửa đổi, bổ sung theo {vi_tri} {so_hieu})' cho mỗi lệnh khác ban_goc."""
    bl = conn.execute("SELECT ten, ngay_ban_hanh FROM bo_luat WHERE so_hieu=%s", (dong["so_hieu"],)).fetchone()
    s = f"Điều {dong['so_dieu']} {bl['ten']} {bl['ngay_ban_hanh'].year}"
    nguon = [l for l in dong["nguon_thay_doi"] if l.get("loai_lenh") != "ban_goc"]
    da = []
    for l in nguon:
        k = f"{l.get('vi_tri', '')} {l['so_hieu']}".strip()
        if k not in da:
            da.append(k)
    if da:
        s += f" (sửa đổi, bổ sung theo {'; '.join(da)}, hiệu lực từ {dong['valid_from'].strftime('%d/%m/%Y')})"
    return s


# ---------------- CLI ----------------
def _in_dieu(conn, r: dict, day_du: bool = True) -> None:
    print(f"Điều {r['so_dieu']}. {r['tieu_de']}")
    print(f"  [{r['trang_thai']}] hiệu lực [{r['valid_from']}, {r['valid_to'] or '…'})  loại {r['loai']}  hash {r['hash'][:12]}…")
    print(f"  Trích dẫn: {trich_dan(conn, r)}")
    if r["lenh_ket_thuc"]:
        lk = r["lenh_ket_thuc"]
        print(f"  Kết thúc bởi: {lk.get('loai_lenh')} theo {lk.get('vi_tri')} {lk.get('so_hieu')}")
    if r["chuyen_tiep"]:
        print(f"  Điều khoản chuyển tiếp: {', '.join(c['vi_tri'] + ' ' + c['so_hieu'] for c in r['chuyen_tiep'])}")
    if day_du:
        for s in r["noi_dung"].split("\n"):
            print("    | " + s)


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m lawdata.kho.truy_van", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    db.them_tham_so_db(p)
    sp = p.add_subparsers(dest="cmd", required=True)
    for ten in ("lay_dieu", "lich_su", "huong_dan"):
        x = sp.add_parser(ten)
        x.add_argument("--so-hieu", required=True)
        x.add_argument("--dieu", required=True)
        x.add_argument("--ngay", type=date.fromisoformat)
    x = sp.add_parser("thay_doi_boi"); x.add_argument("--van-ban", required=True)
    x = sp.add_parser("sap_thay_doi"); x.add_argument("--tu", type=date.fromisoformat, required=True)
    x.add_argument("--den", type=date.fromisoformat, required=True)
    a = p.parse_args(argv)
    db.ap_tham_so_db(a)
    with db.ket_noi() as conn:
        from lawdata.kho.job_trang_thai import dam_bao_hom_nay
        dam_bao_hom_nay(conn)
        if "/" not in getattr(a, "so_hieu", "/"):
            a.so_hieu = bo_luat_tai(conn, a.so_hieu, a.ngay) or a.so_hieu
            print(f"({a.so_hieu})")
        if a.cmd == "lay_dieu":
            r = lay_dieu(conn, a.so_hieu, a.dieu, a.ngay)
            if r:
                _in_dieu(conn, r)
                for v in vbhn_chua(conn, r["hash"]):
                    print(f"  Có trong VBHN: {v['so_hieu']} (mốc {v['moc_hop_nhat']})")
            else:
                c = lay_dieu_cuoi_truoc(conn, a.so_hieu, a.dieu, a.ngay)
                print("Không có phiên bản hiệu lực tại ngày này. " +
                      (f"Điều đã hết hiệu lực/bãi bỏ từ {c['valid_to']}." if c else "Điều chưa từng tồn tại."))
        elif a.cmd == "lich_su":
            ds = lich_su(conn, a.so_hieu, a.dieu)
            print(f"{len(ds)} phiên bản của Điều {a.dieu} ({a.so_hieu}):")
            for r in ds:
                print("-" * 70)
                _in_dieu(conn, r, day_du=False)
                nguon = [f"{l['loai_lenh']} {l.get('vi_tri', '')} {l['so_hieu']}" for l in r["nguon_thay_doi"]]
                print(f"  Tạo bởi: {'; '.join(nguon)}")
        elif a.cmd == "huong_dan":
            for h in huong_dan_cho_dieu(conn, a.so_hieu, a.dieu, a.ngay):
                print(f"- Điều {h['so_dieu']} {h['so_hieu']}: {h['tieu_de']}{'  ⚠ CẦN RÀ SOÁT' if h['can_ra_soat'] else ''}")
        elif a.cmd == "thay_doi_boi":
            for r in thay_doi_boi(conn, a.van_ban):
                print(f"{r['vai_tro']:9s} Điều {r['so_dieu']:>5} ({r['so_hieu']}) [{r['valid_from']}, {r['valid_to'] or '…'}) {r['trang_thai']}")
        elif a.cmd == "sap_thay_doi":
            for r in sap_thay_doi(conn, a.tu, a.den):
                print(f"Điều {r['so_dieu']:>5} ({r['so_hieu']}) [{r['valid_from']}, {r['valid_to'] or '…'}) {r['trang_thai']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
